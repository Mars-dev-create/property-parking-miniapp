import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.infrastructure.rate_limit import (
    PostgresRateLimiter,
    RateLimitExceededError,
    RateLimitPolicy,
)
from app.models.security import RateLimitBucket


@pytest.mark.anyio
async def test_postgres_rate_limit_is_atomic_and_stores_only_hmac() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for rate limit checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    identifier = f"raw-client-{uuid4()}"
    action = f"test.rate.{uuid4()}"
    policy = RateLimitPolicy(maximum=2, window=timedelta(minutes=1))
    now = datetime.now(UTC)

    async def consume() -> object:
        async with session_factory() as session:
            limiter = PostgresRateLimiter(
                session,
                hash_key=SecretStr("rate-limit-test-hash-key-at-least-32-bytes"),
            )
            try:
                await limiter.consume(
                    action=action,
                    identifier=identifier,
                    policy=policy,
                    now=now,
                )
            except Exception as error:
                return error
            return None

    try:
        results = await asyncio.gather(consume(), consume(), consume())
        assert sum(result is None for result in results) == 2
        assert sum(isinstance(result, RateLimitExceededError) for result in results) == 1
        async with session_factory() as session:
            bucket = await session.scalar(
                select(RateLimitBucket).where(RateLimitBucket.action == action)
            )
            assert bucket is not None
            assert bucket.request_count == 3
            assert identifier not in bucket.key_hash
            assert len(bucket.key_hash) == 64
    finally:
        async with session_factory() as session:
            bucket = await session.scalar(
                select(RateLimitBucket).where(RateLimitBucket.action == action)
            )
            if bucket is not None:
                await session.delete(bucket)
                await session.commit()
        await engine.dispose()
