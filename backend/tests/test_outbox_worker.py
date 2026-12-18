import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.domains.governance.outbox_worker import (
    LocalOutboxProjector,
    OutboxWorkerPolicy,
    PostgresOutboxWorker,
)
from app.models.audit_outbox import OutboxEvent
from app.models.notifications import Notification


class AlwaysFailProjector(LocalOutboxProjector):
    async def project(self, session: AsyncSession, event: OutboxEvent, *, now: datetime) -> None:
        del session, event, now
        raise RuntimeError("sensitive-payload-must-not-be-stored")


async def insert_scope(session: AsyncSession):
    user_id = uuid4()
    tenant_id = uuid4()
    community_id = uuid4()
    await session.execute(
        text(
            """
            INSERT INTO user_profiles (
                id, wechat_openid_hash, wechat_openid_ciphertext, status
            ) VALUES (:user_id, :openid_hash, :ciphertext, 'active')
            """
        ),
        {
            "user_id": user_id,
            "openid_hash": uuid4().hex + uuid4().hex,
            "ciphertext": b"outbox-runtime-test",
        },
    )
    await session.execute(
        text(
            "INSERT INTO tenants (id, name, owner_user_id, status) "
            "VALUES (:tenant_id, 'Outbox 验收物业', :user_id, 'active')"
        ),
        {"tenant_id": tenant_id, "user_id": user_id},
    )
    await session.execute(
        text(
            "INSERT INTO communities (id, tenant_id, name, status) "
            "VALUES (:community_id, :tenant_id, 'Outbox 验收小区', 'active')"
        ),
        {"community_id": community_id, "tenant_id": tenant_id},
    )
    return user_id, tenant_id, community_id


def event(
    *,
    tenant_id,
    community_id,
    user_id,
    event_type: str = "group_member.updated",
    status: str = "pending",
    now: datetime,
) -> OutboxEvent:
    return OutboxEvent(
        tenant_id=tenant_id,
        community_id=community_id,
        aggregate_type="group_member",
        aggregate_id=uuid4(),
        event_type=event_type,
        payload_json={"user_id": str(user_id)},
        headers_json={"actor_user_id": str(user_id), "request_id": "req_outbox_test"},
        dedup_key=uuid4().hex,
        status=status,
        attempt_count=0,
        available_at=now,
    )


@pytest.mark.anyio
async def test_outbox_claim_process_is_locked_idempotent_and_observable() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for Outbox worker checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            session_factory = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                async with session_factory() as session, session.begin():
                    await session.execute(text("DELETE FROM outbox_events"))
                    user_id, tenant_id, community_id = await insert_scope(session)
                    pending = event(
                        tenant_id=tenant_id,
                        community_id=community_id,
                        user_id=user_id,
                        now=now,
                    )
                    stale = event(
                        tenant_id=tenant_id,
                        community_id=community_id,
                        user_id=user_id,
                        event_type="building.updated",
                        status="processing",
                        now=now,
                    )
                    stale.locked_at = now - timedelta(minutes=2)
                    stale.locked_by = "dead-worker"
                    session.add_all([pending, stale])

                policy = OutboxWorkerPolicy(batch_size=10, lock_timeout_seconds=30)
                first_worker = PostgresOutboxWorker(
                    session_factory,
                    worker_id="worker-a",
                    policy=policy,
                )
                second_worker = PostgresOutboxWorker(
                    session_factory,
                    worker_id="worker-b",
                    policy=policy,
                )
                claimed = await first_worker.claim(now=now)
                assert {item.event_id for item in claimed} == {pending.id, stale.id}
                assert await second_worker.claim(now=now) == []

                for item in claimed:
                    result = await first_worker.process(
                        item.event_id,
                        now=now + timedelta(seconds=1),
                    )
                    assert result.status == "published"
                await first_worker.heartbeat(
                    status="idle",
                    started_at=now,
                    now=now + timedelta(seconds=2),
                    last_success_at=now + timedelta(seconds=1),
                )

                async with session_factory() as session:
                    assert await session.scalar(select(func.count()).select_from(Notification)) == 1
                    assert (
                        await session.scalar(
                            select(func.count())
                            .select_from(OutboxEvent)
                            .where(OutboxEvent.status == "published")
                        )
                        == 2
                    )
                snapshot = await first_worker.health(now=now + timedelta(seconds=2))
                assert snapshot.published_count == 2
                assert snapshot.recent_worker_count == 1
                assert snapshot.dead_letter_count == 0
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_outbox_failure_retries_then_moves_to_dead_letter_without_raw_error() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for Outbox worker checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            session_factory = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                async with session_factory() as session, session.begin():
                    await session.execute(text("DELETE FROM outbox_events"))
                    user_id, tenant_id, community_id = await insert_scope(session)
                    failing = event(
                        tenant_id=tenant_id,
                        community_id=community_id,
                        user_id=user_id,
                        now=now,
                    )
                    session.add(failing)

                worker = PostgresOutboxWorker(
                    session_factory,
                    worker_id="worker-fail",
                    policy=OutboxWorkerPolicy(
                        batch_size=1,
                        max_attempts=2,
                        retry_base_seconds=5,
                        retry_max_seconds=30,
                        lock_timeout_seconds=30,
                    ),
                    projector=AlwaysFailProjector(),
                )
                first_claim = await worker.claim(now=now)
                first_result = await worker.process(first_claim[0].event_id, now=now)
                assert first_result.status == "failed"
                assert first_result.next_available_at == now + timedelta(seconds=5)
                assert await worker.claim(now=now + timedelta(seconds=4)) == []

                second_claim = await worker.claim(now=now + timedelta(seconds=5))
                second_result = await worker.process(
                    second_claim[0].event_id,
                    now=now + timedelta(seconds=5),
                )
                assert second_result.status == "dead_letter"
                assert second_result.next_available_at is None

                async with session_factory() as session:
                    stored = await session.get(OutboxEvent, failing.id)
                    assert stored is not None
                    assert stored.attempt_count == 2
                    assert stored.last_error_code == "OUTBOX_PROCESSING_FAILED"
                    assert stored.last_error_summary == "事件处理失败，将按计划重试。"
                    assert "sensitive-payload" not in stored.last_error_summary
                    assert await session.scalar(select(func.count()).select_from(Notification)) == 0
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
