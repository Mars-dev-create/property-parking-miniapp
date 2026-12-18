from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.domains.governance.audit_schemas import (
    AuditLogDetailData,
    AuditLogFilters,
    AuditLogListData,
    AuditLogListItemData,
)
from app.models.audit_outbox import AuditLog
from app.models.identity_organization import UserProfile

SENSITIVE_AUDIT_KEYS = frozenset(
    {
        "access_token",
        "address",
        "address_ciphertext",
        "authorization",
        "ciphertext",
        "full_number",
        "full_phone_number",
        "full_plate_number",
        "note",
        "openid",
        "password",
        "phone_number",
        "plate_number",
        "refresh_token",
        "secret",
        "session_key",
        "unionid",
        "wechat_code",
    }
)


class AuditLogNotFoundError(RuntimeError):
    pass


@dataclass(frozen=True)
class AuditActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID


def _safe_summary(value: object) -> object:
    if isinstance(value, dict):
        return {
            str(key): (
                "[已脱敏]" if str(key).lower() in SENSITIVE_AUDIT_KEYS else _safe_summary(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_safe_summary(item) for item in value]
    return value


class PostgresAuditLogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(
        self,
        *,
        actor: AuditActorScope,
        filters: AuditLogFilters,
    ) -> AuditLogListData:
        conditions = self._conditions(actor=actor, filters=filters)
        filter_signature = (
            f"{filters.action or ''}|{filters.actor_user_id or ''}|"
            f"{filters.resource_type or ''}|"
            f"{filters.from_time.isoformat() if filters.from_time else ''}|"
            f"{filters.to_time.isoformat() if filters.to_time else ''}"
        )
        if filters.cursor is not None:
            payload = decode_cursor(filters.cursor)
            try:
                cursor_created_at = datetime.fromisoformat(str(payload["created_at"]))
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("audit cursor is invalid") from error
            if cursor_created_at.tzinfo is None or cursor_filter != filter_signature:
                raise InvalidCursorError("audit cursor does not match current filters")
            conditions.append(
                or_(
                    AuditLog.created_at < cursor_created_at,
                    and_(AuditLog.created_at == cursor_created_at, AuditLog.id < cursor_id),
                )
            )
        page = list(
            (
                await self.session.execute(
                    select(AuditLog, UserProfile.nickname)
                    .join(UserProfile, UserProfile.id == AuditLog.actor_user_id)
                    .where(*conditions)
                    .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
                    .limit(filters.page_size + 1)
                )
            ).all()
        )
        has_more = len(page) > filters.page_size
        rows = page[: filters.page_size]
        next_cursor = None
        if has_more and rows:
            last_log = rows[-1][0]
            next_cursor = encode_cursor(
                {
                    "created_at": last_log.created_at.isoformat(),
                    "id": str(last_log.id),
                    "filter": filter_signature,
                }
            )
        return AuditLogListData(
            items=[self._list_item(log=log, nickname=nickname) for log, nickname in rows],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get(self, *, actor: AuditActorScope, audit_id: UUID) -> AuditLogDetailData:
        row = (
            await self.session.execute(
                select(AuditLog, UserProfile.nickname)
                .join(UserProfile, UserProfile.id == AuditLog.actor_user_id)
                .where(
                    AuditLog.id == audit_id,
                    AuditLog.tenant_id == actor.tenant_id,
                    AuditLog.community_id == actor.community_id,
                )
            )
        ).one_or_none()
        if row is None:
            raise AuditLogNotFoundError("audit log is unavailable in current scope")
        log, nickname = row
        return AuditLogDetailData(
            **self._list_item(log=log, nickname=nickname).model_dump(),
            before_summary=self._summary_dict(log.before_json),
            after_summary=self._summary_dict(log.after_json),
        )

    @staticmethod
    def _conditions(*, actor: AuditActorScope, filters: AuditLogFilters) -> list[Any]:
        conditions: list[Any] = [
            AuditLog.tenant_id == actor.tenant_id,
            AuditLog.community_id == actor.community_id,
        ]
        if filters.action is not None:
            conditions.append(AuditLog.action == filters.action)
        if filters.actor_user_id is not None:
            conditions.append(AuditLog.actor_user_id == filters.actor_user_id)
        if filters.resource_type is not None:
            conditions.append(AuditLog.resource_type == filters.resource_type)
        if filters.from_time is not None:
            conditions.append(AuditLog.created_at >= filters.from_time)
        if filters.to_time is not None:
            conditions.append(AuditLog.created_at <= filters.to_time)
        return conditions

    @staticmethod
    def _list_item(*, log: AuditLog, nickname: str | None) -> AuditLogListItemData:
        return AuditLogListItemData(
            audit_id=log.id,
            action=log.action,
            resource_type=log.resource_type,
            resource_id=log.resource_id,
            actor_user_id=log.actor_user_id,
            actor_display_name=nickname or f"成员 {str(log.actor_user_id)[:8]}",
            reason=log.reason,
            request_id=log.request_id,
            created_at=log.created_at,
        )

    @staticmethod
    def _summary_dict(value: dict[str, object]) -> dict[str, object]:
        sanitized = _safe_summary(value)
        return sanitized if isinstance(sanitized, dict) else {}
