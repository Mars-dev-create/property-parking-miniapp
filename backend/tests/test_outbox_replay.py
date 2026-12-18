import json
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.domains.governance.outbox_replay import (
    InvalidOutboxReplayReasonError,
    OutboxReplayStateError,
    OutboxReplayVersionError,
    PostgresOutboxReplayService,
    validate_replay_reason,
)
from app.models.audit_outbox import OutboxEvent


async def insert_scope(session):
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
            "ciphertext": b"outbox-replay-test",
        },
    )
    await session.execute(
        text(
            "INSERT INTO tenants (id, name, owner_user_id, status) "
            "VALUES (:tenant_id, 'Dead Letter 验收物业', :user_id, 'active')"
        ),
        {"tenant_id": tenant_id, "user_id": user_id},
    )
    await session.execute(
        text(
            "INSERT INTO communities (id, tenant_id, name, status) "
            "VALUES (:community_id, :tenant_id, 'Dead Letter 验收小区', 'active')"
        ),
        {"community_id": community_id, "tenant_id": tenant_id},
    )
    return user_id, tenant_id, community_id


def outbox_event(*, user_id, tenant_id, community_id, status: str, now: datetime):
    is_failed = status in {"failed", "dead_letter"}
    return OutboxEvent(
        tenant_id=tenant_id,
        community_id=community_id,
        aggregate_type="building",
        aggregate_id=uuid4(),
        event_type="building.updated",
        payload_json={"private_marker": "must-never-appear-in-operator-output"},
        headers_json={
            "actor_user_id": str(user_id),
            "request_id": "req_outbox_replay_test",
        },
        dedup_key=uuid4().hex,
        status=status,
        attempt_count=5 if is_failed else 0,
        available_at=now,
        version=7,
        last_error_code="OUTBOX_PROCESSING_FAILED" if is_failed else None,
        last_error_summary="事件处理失败，将按计划重试。" if is_failed else None,
    )


def test_replay_reason_is_a_bounded_operational_code() -> None:
    assert validate_replay_reason("projection.fixed") == "projection.fixed"
    for invalid in ("ok", "Contains Spaces", "secret=abc", "a" * 65):
        with pytest.raises(InvalidOutboxReplayReasonError):
            validate_replay_reason(invalid)


@pytest.mark.anyio
async def test_dead_letter_replay_is_dry_run_first_versioned_and_sanitized() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for Outbox replay checks")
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
                    dead_letter = outbox_event(
                        user_id=user_id,
                        tenant_id=tenant_id,
                        community_id=community_id,
                        status="dead_letter",
                        now=now,
                    )
                    pending = outbox_event(
                        user_id=user_id,
                        tenant_id=tenant_id,
                        community_id=community_id,
                        status="pending",
                        now=now,
                    )
                    session.add_all([dead_letter, pending])

                service = PostgresOutboxReplayService(session_factory)
                preview = await service.preview(dead_letter.id)
                assert preview.status == "dead_letter"
                assert preview.version == 7
                serialized_preview = json.dumps(preview.public_record(mode="dry_run"))
                assert "private_marker" not in serialized_preview
                assert str(tenant_id) not in serialized_preview
                assert str(user_id) not in serialized_preview

                async with session_factory() as session:
                    unchanged = await session.get(OutboxEvent, dead_letter.id)
                    assert unchanged is not None
                    assert unchanged.status == "dead_letter"
                    assert unchanged.attempt_count == 5

                with pytest.raises(OutboxReplayStateError):
                    await service.replay(
                        pending.id,
                        expected_version=7,
                        reason="projection.fixed",
                        now=now,
                    )
                with pytest.raises(OutboxReplayVersionError):
                    await service.replay(
                        dead_letter.id,
                        expected_version=6,
                        reason="projection.fixed",
                        now=now,
                    )

                replayed = await service.replay(
                    dead_letter.id,
                    expected_version=7,
                    reason="projection.fixed",
                    now=now,
                )
                assert replayed.status == "pending"
                assert replayed.attempt_count == 0
                assert replayed.version == 8
                assert replayed.replay_count == 1
                assert replayed.replay_reason == "projection.fixed"

                async with session_factory() as session:
                    stored = await session.scalar(
                        select(OutboxEvent).where(OutboxEvent.id == dead_letter.id)
                    )
                    assert stored is not None
                    assert stored.status == "pending"
                    assert stored.attempt_count == 0
                    assert stored.available_at == now
                    assert stored.last_error_code is None
                    assert stored.last_error_summary is None
                    assert stored.locked_at is None
                    assert stored.locked_by is None
                    assert stored.version == 8
                    assert stored.payload_json["private_marker"] == (
                        "must-never-appear-in-operator-output"
                    )
                    assert stored.headers_json["manual_replay"] == {
                        "count": 1,
                        "reason": "projection.fixed",
                        "requested_at": now.isoformat(),
                        "previous_attempt_count": 5,
                        "previous_error_code": "OUTBOX_PROCESSING_FAILED",
                    }
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
