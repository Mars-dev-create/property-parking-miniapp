from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Protocol

from fastapi import Depends, Request
from pydantic import SecretStr
from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.domains.identity.security import SecurityConfigurationError, require_key
from app.infrastructure.database import get_session
from app.models.security import RateLimitBucket


@dataclass(frozen=True)
class RateLimitPolicy:
    maximum: int
    window: timedelta

    def __post_init__(self) -> None:
        if self.maximum <= 0:
            raise ValueError("rate limit maximum must be positive")
        if self.window <= timedelta(0):
            raise ValueError("rate limit window must be positive")


class RateLimitExceededError(RuntimeError):
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("rate limit exceeded")
        self.retry_after_seconds = max(1, retry_after_seconds)


class RateLimiter(Protocol):
    async def consume(
        self,
        *,
        action: str,
        identifier: str,
        policy: RateLimitPolicy,
        now: datetime | None = None,
    ) -> None: ...


class NoopRateLimiter:
    async def consume(
        self,
        *,
        action: str,
        identifier: str,
        policy: RateLimitPolicy,
        now: datetime | None = None,
    ) -> None:
        del action, identifier, policy, now


class PostgresRateLimiter:
    def __init__(self, session: AsyncSession, *, hash_key: SecretStr) -> None:
        self.session = session
        self.hash_key = require_key(hash_key, "RATE_LIMIT_HASH_KEY")

    async def consume(
        self,
        *,
        action: str,
        identifier: str,
        policy: RateLimitPolicy,
        now: datetime | None = None,
    ) -> None:
        checked_at = now or datetime.now(UTC)
        if checked_at.tzinfo is None:
            raise ValueError("rate limit time must be timezone-aware")
        normalized_action = action.strip()
        normalized_identifier = identifier.strip()
        if not normalized_action or len(normalized_action) > 64:
            raise ValueError("rate limit action must contain 1 to 64 characters")
        if not normalized_identifier:
            raise ValueError("rate limit identifier is required")
        key_hash = hmac.new(
            self.hash_key,
            f"{normalized_action}\0{normalized_identifier}".encode(),
            hashlib.sha256,
        ).hexdigest()
        window_seconds = int(policy.window.total_seconds())
        window_epoch = int(checked_at.timestamp()) // window_seconds * window_seconds
        window_start = datetime.fromtimestamp(window_epoch, tz=UTC)
        reset_window = RateLimitBucket.window_started_at < window_start
        statement = (
            insert(RateLimitBucket)
            .values(
                action=normalized_action,
                key_hash=key_hash,
                window_started_at=window_start,
                request_count=1,
                updated_at=checked_at,
            )
            .on_conflict_do_update(
                index_elements=[RateLimitBucket.action, RateLimitBucket.key_hash],
                set_={
                    "window_started_at": case(
                        (reset_window, window_start),
                        else_=RateLimitBucket.window_started_at,
                    ),
                    "request_count": case(
                        (reset_window, 1),
                        else_=RateLimitBucket.request_count + 1,
                    ),
                    "updated_at": checked_at,
                },
            )
            .returning(
                RateLimitBucket.request_count,
                RateLimitBucket.window_started_at,
            )
        )
        try:
            row = (await self.session.execute(statement)).one()
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        if row.request_count > policy.maximum:
            retry_at = row.window_started_at + policy.window
            retry_after = int((retry_at - checked_at).total_seconds()) + 1
            raise RateLimitExceededError(retry_after)


def request_network_identifier(request: Request) -> str:
    if request.client is None or not request.client.host:
        return "unknown-client"
    return request.client.host


def get_rate_limiter(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> RateLimiter:
    settings = get_settings()
    if settings.rate_limit_hash_key is None:
        if settings.app_env in {"staging", "production"}:
            raise AppError(
                status_code=503,
                code=ErrorCode.INTERNAL_ERROR,
                message="安全限流配置暂时不可用",
            )
        return NoopRateLimiter()
    try:
        return PostgresRateLimiter(session, hash_key=settings.rate_limit_hash_key)
    except SecurityConfigurationError as error:
        raise AppError(
            status_code=503,
            code=ErrorCode.INTERNAL_ERROR,
            message="安全限流配置暂时不可用",
        ) from error


RateLimiterDependency = Annotated[RateLimiter, Depends(get_rate_limiter)]


async def enforce_rate_limit(
    limiter: RateLimiter,
    *,
    action: str,
    identifier: str,
    policy: RateLimitPolicy,
) -> None:
    try:
        await limiter.consume(
            action=action,
            identifier=identifier,
            policy=policy,
        )
    except RateLimitExceededError as error:
        raise AppError(
            status_code=429,
            code=ErrorCode.RATE_LIMITED,
            message="请求过于频繁，请稍后重试",
            headers={"Retry-After": str(error.retry_after_seconds)},
        ) from error
