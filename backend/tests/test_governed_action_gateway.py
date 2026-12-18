import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.operational_metrics import (
    operational_metrics_snapshot,
    reset_operational_metrics,
)
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
    SensitiveGovernancePayloadError,
)
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.identity_organization import Community, Group, GroupMember, Tenant, UserProfile
from app.models.workspace_persistence import IdempotencyRecord

SECURITY_CLEANER_ROLE_ID = UUID("ef439689-460c-5374-afe9-9e1fecba8ba2")


async def create_scope(session_factory):
    actor_id = uuid4()
    tenant_id = uuid4()
    community_id = uuid4()
    group_id = uuid4()
    member_id = uuid4()
    async with session_factory() as session:
        session.add(
            UserProfile(
                id=actor_id,
                wechat_openid_hash=uuid4().hex * 2,
                wechat_openid_ciphertext=b"encrypted-governance-actor",
                status="active",
            )
        )
        await session.flush()
        session.add(
            Tenant(id=tenant_id, name="虚构治理物业", owner_user_id=actor_id, status="active")
        )
        await session.flush()
        session.add(
            Community(
                id=community_id,
                tenant_id=tenant_id,
                name="虚构治理小区",
                status="active",
            )
        )
        await session.flush()
        session.add(
            Group(
                id=group_id,
                tenant_id=tenant_id,
                primary_community_id=community_id,
                name="虚构治理群组",
                status="active",
            )
        )
        await session.flush()
        session.add(
            GroupMember(
                id=member_id,
                tenant_id=tenant_id,
                group_id=group_id,
                user_id=actor_id,
                role_id=SECURITY_CLEANER_ROLE_ID,
                data_scope_type="TENANT_ALL",
                status="active",
            )
        )
        await session.commit()
    return actor_id, tenant_id, community_id, member_id


def build_command(actor_id, tenant_id, community_id, member_id, *, key=None, fingerprint="a" * 64):
    now = datetime.now(UTC)
    return GovernedActionCommand(
        tenant_id=tenant_id,
        community_id=community_id,
        actor_user_id=actor_id,
        actor_member_id=member_id,
        request_id=f"req_{uuid4().hex}",
        action="tenant.profile.update",
        idempotency_key=key or uuid4(),
        request_fingerprint=fingerprint,
        expires_at=now + timedelta(days=1),
    )


def rename_mutation(tenant_id, *, expected_version, next_name):
    async def mutate(session):
        current = await session.get(Tenant, tenant_id)
        assert current is not None
        before = {"name": current.name, "version": current.version}
        result = await session.execute(
            update(Tenant)
            .where(Tenant.id == tenant_id, Tenant.version == expected_version)
            .values(name=next_name, version=Tenant.version + 1)
        )
        if result.rowcount != 1:
            raise GovernedVersionConflictError("tenant version changed")
        return GovernedActionOutcome(
            response_status=200,
            response_data={"tenant_id": str(tenant_id), "name": next_name},
            resource_type="tenant",
            resource_id=tenant_id,
            before=before,
            after={"name": next_name, "version": expected_version + 1},
            event_type="tenant.profile.updated",
            event_payload={"tenant_id": str(tenant_id), "version": expected_version + 1},
            reason="测试物业名称更新",
        )

    return mutate


@pytest.mark.anyio
async def test_governed_action_commits_once_and_replays_without_duplicate_side_effects() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for governed action checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    actor_id, tenant_id, community_id, member_id = await create_scope(factory)
    command = build_command(actor_id, tenant_id, community_id, member_id)

    reset_operational_metrics()
    try:
        async with factory() as session:
            first = await PostgresGovernedActionGateway(session).execute(
                command,
                rename_mutation(tenant_id, expected_version=1, next_name="虚构治理物业已更新"),
                now=datetime.now(UTC),
            )
        assert first.idempotency_replayed is False

        callback_called = False

        async def must_not_run(_session):
            nonlocal callback_called
            callback_called = True
            raise AssertionError("replay must not execute mutation")

        async with factory() as session:
            replay = await PostgresGovernedActionGateway(session).execute(
                command, must_not_run, now=datetime.now(UTC)
            )
            assert replay.idempotency_replayed is True
            assert callback_called is False
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(AuditLog)
                    .where(AuditLog.tenant_id == tenant_id)
                )
                == 1
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(OutboxEvent)
                    .where(OutboxEvent.tenant_id == tenant_id)
                )
                == 1
            )
            tenant = await session.get(Tenant, tenant_id)
            assert tenant is not None and tenant.version == 2
            audit = await session.scalar(select(AuditLog).where(AuditLog.tenant_id == tenant_id))
            outbox = await session.scalar(
                select(OutboxEvent).where(OutboxEvent.tenant_id == tenant_id)
            )
            assert audit is not None and audit.request_id == command.request_id
            assert outbox is not None
            assert outbox.headers_json == {
                "request_id": command.request_id,
                "actor_user_id": str(actor_id),
            }

        assert any(
            item.name == "idempotency"
            and item.outcome == "replayed"
            and item.reason == "tenant.profile.update"
            and item.count == 1
            for item in operational_metrics_snapshot()
        )

        changed = build_command(
            actor_id,
            tenant_id,
            community_id,
            member_id,
            key=command.idempotency_key,
            fingerprint="b" * 64,
        )
        async with factory() as session:
            with pytest.raises(IdempotencyConflictError):
                await PostgresGovernedActionGateway(session).execute(
                    changed, must_not_run, now=datetime.now(UTC)
                )
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_governed_action_rolls_back_mutation_and_governance_facts_on_failure() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for governed action checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    actor_id, tenant_id, community_id, member_id = await create_scope(factory)
    failed_command = build_command(actor_id, tenant_id, community_id, member_id)

    async def failing_mutation(session):
        await session.execute(update(Tenant).where(Tenant.id == tenant_id).values(name="不应提交"))
        raise RuntimeError("synthetic mutation failure")

    try:
        async with factory() as session:
            with pytest.raises(RuntimeError, match="synthetic"):
                await PostgresGovernedActionGateway(session).execute(
                    failed_command, failing_mutation, now=datetime.now(UTC)
                )

        async with factory() as session:
            tenant = await session.get(Tenant, tenant_id)
            assert tenant is not None and tenant.name == "虚构治理物业"
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(IdempotencyRecord)
                    .where(IdempotencyRecord.idempotency_key == failed_command.idempotency_key)
                )
                == 0
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(AuditLog)
                    .where(AuditLog.tenant_id == tenant_id)
                )
                == 0
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(OutboxEvent)
                    .where(OutboxEvent.tenant_id == tenant_id)
                )
                == 0
            )

        conflict_command = build_command(actor_id, tenant_id, community_id, member_id)
        async with factory() as session:
            with pytest.raises(GovernedVersionConflictError):
                await PostgresGovernedActionGateway(session).execute(
                    conflict_command,
                    rename_mutation(tenant_id, expected_version=99, next_name="版本冲突"),
                    now=datetime.now(UTC),
                )

        sensitive_command = build_command(actor_id, tenant_id, community_id, member_id)

        async def sensitive_mutation(_session):
            return GovernedActionOutcome(
                response_status=200,
                response_data={"plate_number": "粤B12345"},
                resource_type="tenant",
                resource_id=tenant_id,
                before={},
                after={},
                event_type="tenant.profile.updated",
                event_payload={},
            )

        async with factory() as session:
            with pytest.raises(SensitiveGovernancePayloadError):
                await PostgresGovernedActionGateway(session).execute(
                    sensitive_command, sensitive_mutation, now=datetime.now(UTC)
                )
    finally:
        await engine.dispose()
