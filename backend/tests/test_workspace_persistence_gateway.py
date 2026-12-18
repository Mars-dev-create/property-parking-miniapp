import asyncio
import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.domains.organization.initialization_service import (
    IdempotencyConflictError,
    WorkspaceInitializationCommand,
    WorkspaceInitializationService,
)
from app.domains.organization.postgres_gateway import (
    PostgresWorkspaceInitializationGateway,
    WorkspaceActorUnavailableError,
    WorkspaceAlreadyInitializedError,
)
from app.domains.organization.schemas import WorkspaceInitializationRequest
from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    GroupResourceScope,
    Session,
    Tenant,
    UserProfile,
)
from app.models.workspace_persistence import IdempotencyRecord, Subscription


async def create_actor(
    session_factory: async_sessionmaker, *, user_id: UUID, session_id: UUID
) -> None:
    now = datetime.now(UTC)
    async with session_factory() as session:
        session.add(
            UserProfile(
                id=user_id,
                wechat_openid_hash=uuid4().hex * 2,
                wechat_openid_ciphertext=b"encrypted-fake-openid",
                status="active",
            )
        )
        await session.flush()
        session.add(
            Session(
                id=session_id,
                user_id=user_id,
                access_token_hash=uuid4().hex * 2,
                refresh_token_hash=uuid4().hex * 2,
                status="active",
                issued_at=now,
                expires_at=now + timedelta(minutes=15),
                refresh_expires_at=now + timedelta(days=7),
            )
        )
        await session.commit()


def build_command(*, user_id: UUID, session_id: UUID, idempotency_key: UUID, suffix: str = ""):
    return WorkspaceInitializationCommand(
        user_id=user_id,
        session_id=session_id,
        idempotency_key=idempotency_key,
        request_id="workspace-persistence-test",
        request=WorkspaceInitializationRequest(
            tenant_name=f"虚构物业{suffix}",
            community_name=f"虚构小区{suffix}",
        ),
    )


@pytest.mark.anyio
async def test_postgres_gateway_creates_complete_workspace_and_replays_idempotently() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for workspace gateway integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = uuid4()
    session_id = uuid4()
    idempotency_key = uuid4()
    command = build_command(
        user_id=user_id,
        session_id=session_id,
        idempotency_key=idempotency_key,
        suffix=uuid4().hex[:8],
    )
    await create_actor(session_factory, user_id=user_id, session_id=session_id)

    try:
        async with session_factory() as session:
            first = await WorkspaceInitializationService(
                PostgresWorkspaceInitializationGateway(session)
            ).initialize(command, now=datetime.now(UTC))

        async with session_factory() as session:
            replay = await WorkspaceInitializationService(
                PostgresWorkspaceInitializationGateway(session)
            ).initialize(command, now=datetime.now(UTC) + timedelta(minutes=1))

            assert replay == replace(first, idempotency_replayed=True)
            assert (
                await session.scalar(
                    select(func.count()).select_from(Tenant).where(Tenant.id == first.tenant_id)
                )
                == 1
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(AuditLog)
                    .where(
                        AuditLog.tenant_id == first.tenant_id,
                        AuditLog.action == "workspace.initialize",
                        AuditLog.request_id == "workspace-persistence-test",
                    )
                )
                == 1
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(OutboxEvent)
                    .where(
                        OutboxEvent.tenant_id == first.tenant_id,
                        OutboxEvent.event_type == "workspace.initialized",
                    )
                )
                == 1
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(Community)
                    .where(Community.tenant_id == first.tenant_id)
                )
                == 1
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(Group)
                    .where(Group.tenant_id == first.tenant_id)
                )
                == 1
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(GroupMember)
                    .where(GroupMember.tenant_id == first.tenant_id)
                )
                == 1
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(GroupResourceScope)
                    .where(
                        GroupResourceScope.tenant_id == first.tenant_id,
                        GroupResourceScope.group_id == first.group_id,
                        GroupResourceScope.community_id == first.community_id,
                        GroupResourceScope.resource_type == "community",
                    )
                )
                == 1
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(Subscription)
                    .where(Subscription.tenant_id == first.tenant_id)
                )
                == 1
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(IdempotencyRecord)
                    .where(IdempotencyRecord.user_id == user_id)
                )
                == 1
            )

            user = await session.get(UserProfile, user_id)
            current_session = await session.get(Session, session_id)
            assert user is not None and current_session is not None
            assert user.default_tenant_id == first.tenant_id
            assert user.default_community_id == first.community_id
            assert current_session.tenant_id == first.tenant_id
            assert current_session.community_id == first.community_id

        changed = build_command(
            user_id=user_id,
            session_id=session_id,
            idempotency_key=idempotency_key,
            suffix="另一个小区",
        )
        async with session_factory() as session:
            with pytest.raises(IdempotencyConflictError):
                await WorkspaceInitializationService(
                    PostgresWorkspaceInitializationGateway(session)
                ).initialize(changed, now=datetime.now(UTC))
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_postgres_gateway_rolls_back_when_session_is_invalid() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for workspace gateway integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = uuid4()
    valid_session_id = uuid4()
    await create_actor(session_factory, user_id=user_id, session_id=valid_session_id)
    command = build_command(
        user_id=user_id,
        session_id=uuid4(),
        idempotency_key=uuid4(),
        suffix=uuid4().hex[:8],
    )

    try:
        async with session_factory() as session:
            with pytest.raises(
                WorkspaceActorUnavailableError,
                match="active user and current session",
            ):
                await WorkspaceInitializationService(
                    PostgresWorkspaceInitializationGateway(session)
                ).initialize(command, now=datetime.now(UTC))
        async with session_factory() as session:
            assert (
                await session.scalar(
                    select(func.count()).select_from(Tenant).where(Tenant.owner_user_id == user_id)
                )
                == 0
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(IdempotencyRecord)
                    .where(IdempotencyRecord.user_id == user_id)
                )
                == 0
            )
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_postgres_gateway_serializes_concurrent_initialization_for_one_user() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for workspace gateway integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = uuid4()
    session_id = uuid4()
    await create_actor(session_factory, user_id=user_id, session_id=session_id)
    first_command = build_command(
        user_id=user_id,
        session_id=session_id,
        idempotency_key=uuid4(),
        suffix="并发甲",
    )
    second_command = build_command(
        user_id=user_id,
        session_id=session_id,
        idempotency_key=uuid4(),
        suffix="并发乙",
    )

    async def initialize(command):
        async with session_factory() as session:
            return await WorkspaceInitializationService(
                PostgresWorkspaceInitializationGateway(session)
            ).initialize(command, now=datetime.now(UTC))

    try:
        results = await asyncio.gather(
            initialize(first_command),
            initialize(second_command),
            return_exceptions=True,
        )
        assert sum(not isinstance(result, Exception) for result in results) == 1
        assert sum(isinstance(result, WorkspaceAlreadyInitializedError) for result in results) == 1
        async with session_factory() as session:
            tenant_ids = select(Tenant.id).where(Tenant.owner_user_id == user_id)
            assert (
                await session.scalar(
                    select(func.count()).select_from(Tenant).where(Tenant.owner_user_id == user_id)
                )
                == 1
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(Subscription)
                    .where(Subscription.tenant_id.in_(tenant_ids))
                )
                == 1
            )
    finally:
        await engine.dispose()
