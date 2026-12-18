import asyncio
import json
import os
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.organization.invitation_security import InvitationCodeManager
from app.domains.organization.invitation_service import (
    AcceptInvitationCommand,
    CreateInvitationCommand,
    InvitationActorScope,
    InvitationService,
    RevokeInvitationCommand,
)
from app.domains.organization.postgres_invitation_gateway import (
    InvitationActorUnavailableError,
    InvitationConsumedError,
    InvitationExpiredError,
    InvitationPermissionDeniedError,
    InvitationRevokedError,
    PostgresInvitationGateway,
)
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
from app.models.invitations import Invitation
from app.models.workspace_persistence import IdempotencyRecord

OWNER_ROLE_ID = UUID("e25d4021-8299-54ca-840a-1d65f1394be6")
SECURITY_CLEANER_ROLE_ID = UUID("ef439689-460c-5374-afe9-9e1fecba8ba2")
TEST_INVITATION_KEY = SecretStr("phase-1j-b-invitation-key-at-least-32-bytes")


@dataclass(frozen=True)
class WorkspaceFixture:
    tenant_id: UUID
    community_id: UUID
    group_id: UUID
    owner_user_id: UUID
    owner_session_id: UUID

    @property
    def owner_scope(self) -> InvitationActorScope:
        return InvitationActorScope(
            user_id=self.owner_user_id,
            session_id=self.owner_session_id,
            tenant_id=self.tenant_id,
            community_id=self.community_id,
        )


async def create_user_and_session(
    session_factory: async_sessionmaker,
    *,
    user_id: UUID,
    session_id: UUID,
    tenant_id: UUID | None = None,
    community_id: UUID | None = None,
    access_ttl: timedelta = timedelta(minutes=15),
) -> None:
    now = datetime.now(UTC)
    async with session_factory() as session:
        session.add(
            UserProfile(
                id=user_id,
                wechat_openid_hash=uuid4().hex * 2,
                wechat_openid_ciphertext=b"encrypted-fake-invitation-openid",
                status="active",
            )
        )
        await session.flush()
        session.add(
            Session(
                id=session_id,
                user_id=user_id,
                tenant_id=tenant_id,
                community_id=community_id,
                access_token_hash=uuid4().hex * 2,
                refresh_token_hash=uuid4().hex * 2,
                status="active",
                issued_at=now,
                expires_at=now + access_ttl,
                refresh_expires_at=now + timedelta(days=7),
            )
        )
        await session.commit()


async def create_workspace_fixture(session_factory: async_sessionmaker) -> WorkspaceFixture:
    fixture = WorkspaceFixture(
        tenant_id=uuid4(),
        community_id=uuid4(),
        group_id=uuid4(),
        owner_user_id=uuid4(),
        owner_session_id=uuid4(),
    )
    await create_user_and_session(
        session_factory,
        user_id=fixture.owner_user_id,
        session_id=fixture.owner_session_id,
    )
    async with session_factory() as session:
        session.add(
            Tenant(
                id=fixture.tenant_id,
                name=f"虚构邀请事务物业-{uuid4().hex[:6]}",
                owner_user_id=fixture.owner_user_id,
                status="active",
            )
        )
        await session.flush()
        session.add(
            Community(
                id=fixture.community_id,
                tenant_id=fixture.tenant_id,
                name=f"虚构邀请事务小区-{uuid4().hex[:6]}",
                status="active",
            )
        )
        await session.flush()
        session.add(
            Group(
                id=fixture.group_id,
                tenant_id=fixture.tenant_id,
                primary_community_id=fixture.community_id,
                name=f"虚构邀请事务群组-{uuid4().hex[:6]}",
                status="active",
            )
        )
        await session.flush()
        session.add(
            GroupMember(
                id=uuid4(),
                tenant_id=fixture.tenant_id,
                group_id=fixture.group_id,
                user_id=fixture.owner_user_id,
                role_id=OWNER_ROLE_ID,
                data_scope_type="TENANT_ALL",
                data_scope_json={},
                status="active",
            )
        )
        session.add(
            GroupResourceScope(
                tenant_id=fixture.tenant_id,
                group_id=fixture.group_id,
                community_id=fixture.community_id,
                resource_type="community",
            )
        )
        owner = await session.get(UserProfile, fixture.owner_user_id)
        current_session = await session.get(Session, fixture.owner_session_id)
        assert owner is not None and current_session is not None
        owner.default_tenant_id = fixture.tenant_id
        owner.default_community_id = fixture.community_id
        current_session.tenant_id = fixture.tenant_id
        current_session.community_id = fixture.community_id
        await session.commit()
    return fixture


def invitation_service(session, manager: InvitationCodeManager) -> InvitationService:
    return InvitationService(PostgresInvitationGateway(session, manager), manager)


@pytest.mark.anyio
async def test_create_replays_encrypted_code_and_rejects_member_without_permission() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for invitation gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    manager = InvitationCodeManager(secret_key=TEST_INVITATION_KEY)
    fixture = await create_workspace_fixture(session_factory)
    command = CreateInvitationCommand(
        actor=fixture.owner_scope,
        idempotency_key=uuid4(),
        group_id=fixture.group_id,
        max_uses=3,
        expires_in_hours=24,
    )
    try:
        async with session_factory() as session:
            first = await invitation_service(session, manager).create(
                command,
                now=datetime.now(UTC),
            )
        async with session_factory() as session:
            replay = await invitation_service(session, manager).create(
                command,
                now=datetime.now(UTC) + timedelta(minutes=1),
            )
            assert replay == replace(first, idempotency_replayed=True)
            invitation = await session.get(Invitation, first.invitation_id)
            assert invitation is not None
            plaintext = first.code.get_secret_value()
            assert invitation.code_hash == manager.hash_code(first.code)
            assert plaintext != invitation.code_hash
            record = await session.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.action == "invitation.create",
                    IdempotencyRecord.user_id == fixture.owner_user_id,
                )
            )
            assert record is not None
            assert plaintext not in json.dumps(record.response_json)
            assert "code_ciphertext" in record.response_json
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(Invitation)
                    .where(Invitation.group_id == fixture.group_id)
                )
                == 1
            )

        low_user_id = uuid4()
        low_session_id = uuid4()
        await create_user_and_session(
            session_factory,
            user_id=low_user_id,
            session_id=low_session_id,
            tenant_id=fixture.tenant_id,
            community_id=fixture.community_id,
        )
        async with session_factory() as session:
            session.add(
                GroupMember(
                    id=uuid4(),
                    tenant_id=fixture.tenant_id,
                    group_id=fixture.group_id,
                    user_id=low_user_id,
                    role_id=SECURITY_CLEANER_ROLE_ID,
                    data_scope_type="COMMUNITY_SET",
                    data_scope_json={"community_ids": [str(fixture.community_id)]},
                    status="active",
                )
            )
            await session.commit()
        low_command = replace(
            command,
            actor=InvitationActorScope(
                user_id=low_user_id,
                session_id=low_session_id,
                tenant_id=fixture.tenant_id,
                community_id=fixture.community_id,
            ),
            idempotency_key=uuid4(),
        )
        async with session_factory() as session:
            with pytest.raises(InvitationPermissionDeniedError, match="member.manage"):
                await invitation_service(session, manager).create(
                    low_command,
                    now=datetime.now(UTC),
                )
        invalid_session_command = replace(
            command,
            actor=replace(fixture.owner_scope, session_id=uuid4()),
            idempotency_key=uuid4(),
        )
        async with session_factory() as session:
            with pytest.raises(InvitationActorUnavailableError, match="active user"):
                await invitation_service(session, manager).create(
                    invalid_session_command,
                    now=datetime.now(UTC),
                )
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_owner_can_invite_to_new_empty_group_and_actions_are_governed() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for invitation gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    manager = InvitationCodeManager(secret_key=TEST_INVITATION_KEY)
    fixture = await create_workspace_fixture(session_factory)
    empty_group_id = uuid4()
    joiner_id = uuid4()
    joiner_session_id = uuid4()
    await create_user_and_session(
        session_factory,
        user_id=joiner_id,
        session_id=joiner_session_id,
    )
    try:
        async with session_factory() as session:
            session.add(
                Group(
                    id=empty_group_id,
                    tenant_id=fixture.tenant_id,
                    primary_community_id=fixture.community_id,
                    name=f"空协作组-{uuid4().hex[:6]}",
                    status="active",
                    invite_expires_in_hours=12,
                    invite_max_uses=5,
                )
            )
            await session.commit()
            assert (
                await session.scalar(
                    select(GroupResourceScope.id).where(
                        GroupResourceScope.group_id == empty_group_id
                    )
                )
                is None
            )

        create_command = CreateInvitationCommand(
            actor=fixture.owner_scope,
            idempotency_key=uuid4(),
            group_id=empty_group_id,
            request_id="invitation-new-group-create",
        )
        async with session_factory() as session:
            created = await invitation_service(session, manager).create(
                create_command,
                now=datetime.now(UTC),
            )
            assert created.max_uses == 5
            assert created.expires_at <= datetime.now(UTC) + timedelta(hours=12, minutes=1)

        accept_command = AcceptInvitationCommand(
            user_id=joiner_id,
            session_id=joiner_session_id,
            idempotency_key=uuid4(),
            code=created.code,
            request_id="invitation-new-group-accept",
        )
        async with session_factory() as session:
            accepted = await invitation_service(session, manager).accept(
                accept_command,
                now=datetime.now(UTC),
            )
            assert accepted.group_id == empty_group_id

        async with session_factory() as session:
            audits = list(
                await session.scalars(
                    select(AuditLog)
                    .where(
                        AuditLog.tenant_id == fixture.tenant_id,
                        AuditLog.action.in_(("invitation.create", "invitation.accept")),
                    )
                    .order_by(AuditLog.created_at, AuditLog.id)
                )
            )
            events = list(
                await session.scalars(
                    select(OutboxEvent)
                    .where(
                        OutboxEvent.tenant_id == fixture.tenant_id,
                        OutboxEvent.event_type.in_(("invitation.created", "invitation.accepted")),
                    )
                    .order_by(OutboxEvent.created_at, OutboxEvent.id)
                )
            )
            assert [item.request_id for item in audits] == [
                "invitation-new-group-create",
                "invitation-new-group-accept",
            ]
            assert [item.event_type for item in events] == [
                "invitation.created",
                "invitation.accepted",
            ]
            sensitive_code = created.code.get_secret_value()
            for item in audits:
                assert sensitive_code not in json.dumps(item.before_json)
                assert sensitive_code not in json.dumps(item.after_json)
            for item in events:
                assert sensitive_code not in json.dumps(item.payload_json)
            membership = await session.get(GroupMember, accepted.membership_id)
            assert membership is not None
            assert membership.data_scope_type == "TEAM_SET"
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_accept_is_atomic_idempotent_and_binds_server_scope() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for invitation gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    manager = InvitationCodeManager(secret_key=TEST_INVITATION_KEY)
    fixture = await create_workspace_fixture(session_factory)
    joiner_id = uuid4()
    joiner_session_id = uuid4()
    await create_user_and_session(
        session_factory,
        user_id=joiner_id,
        session_id=joiner_session_id,
        access_ttl=timedelta(hours=3),
    )
    try:
        async with session_factory() as session:
            created = await invitation_service(session, manager).create(
                CreateInvitationCommand(
                    actor=fixture.owner_scope,
                    idempotency_key=uuid4(),
                    group_id=fixture.group_id,
                    max_uses=2,
                ),
                now=datetime.now(UTC),
            )
        command = AcceptInvitationCommand(
            user_id=joiner_id,
            session_id=joiner_session_id,
            idempotency_key=uuid4(),
            code=created.code,
        )
        async with session_factory() as session:
            first = await invitation_service(session, manager).accept(
                command,
                now=datetime.now(UTC),
            )
        async with session_factory() as session:
            replay = await invitation_service(session, manager).accept(
                command,
                now=datetime.now(UTC) + timedelta(minutes=1),
            )
            assert replay == replace(first, idempotency_replayed=True)
            invitation = await session.get(Invitation, created.invitation_id)
            user = await session.get(UserProfile, joiner_id)
            current_session = await session.get(Session, joiner_session_id)
            assert invitation is not None and user is not None and current_session is not None
            assert invitation.used_count == 1
            assert invitation.status == "active"
            assert user.default_tenant_id == fixture.tenant_id
            assert user.default_community_id == fixture.community_id
            assert current_session.tenant_id == fixture.tenant_id
            assert current_session.community_id == fixture.community_id
            assert first.role_code == "SECURITY_CLEANER"
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(GroupMember)
                    .where(
                        GroupMember.group_id == fixture.group_id,
                        GroupMember.user_id == joiner_id,
                    )
                )
                == 1
            )

        async with session_factory() as session:
            with pytest.raises(IdempotencyConflictError):
                await invitation_service(session, manager).accept(
                    replace(command, code=SecretStr("ABC123")),
                    now=datetime.now(UTC),
                )
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_concurrent_accept_never_exceeds_single_use_limit() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for invitation gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    manager = InvitationCodeManager(secret_key=TEST_INVITATION_KEY)
    fixture = await create_workspace_fixture(session_factory)
    joiners = [(uuid4(), uuid4()), (uuid4(), uuid4())]
    for user_id, session_id in joiners:
        await create_user_and_session(
            session_factory,
            user_id=user_id,
            session_id=session_id,
        )
    try:
        async with session_factory() as session:
            created = await invitation_service(session, manager).create(
                CreateInvitationCommand(
                    actor=fixture.owner_scope,
                    idempotency_key=uuid4(),
                    group_id=fixture.group_id,
                    max_uses=1,
                ),
                now=datetime.now(UTC),
            )

        async def accept(user_id: UUID, session_id: UUID):
            async with session_factory() as session:
                return await invitation_service(session, manager).accept(
                    AcceptInvitationCommand(
                        user_id=user_id,
                        session_id=session_id,
                        idempotency_key=uuid4(),
                        code=created.code,
                    ),
                    now=datetime.now(UTC),
                )

        results = await asyncio.gather(
            *(accept(user_id, session_id) for user_id, session_id in joiners),
            return_exceptions=True,
        )
        assert sum(not isinstance(result, Exception) for result in results) == 1
        assert sum(isinstance(result, InvitationConsumedError) for result in results) == 1
        async with session_factory() as session:
            invitation = await session.get(Invitation, created.invitation_id)
            assert invitation is not None
            assert invitation.used_count == 1
            assert invitation.status == "consumed"
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(GroupMember)
                    .where(
                        GroupMember.group_id == fixture.group_id,
                        GroupMember.user_id.in_([item[0] for item in joiners]),
                    )
                )
                == 1
            )
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_revoke_is_idempotent_and_blocks_acceptance() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for invitation gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    manager = InvitationCodeManager(secret_key=TEST_INVITATION_KEY)
    fixture = await create_workspace_fixture(session_factory)
    joiner_id = uuid4()
    joiner_session_id = uuid4()
    await create_user_and_session(
        session_factory,
        user_id=joiner_id,
        session_id=joiner_session_id,
    )
    try:
        async with session_factory() as session:
            created = await invitation_service(session, manager).create(
                CreateInvitationCommand(
                    actor=fixture.owner_scope,
                    idempotency_key=uuid4(),
                    group_id=fixture.group_id,
                    max_uses=2,
                ),
                now=datetime.now(UTC),
            )
        command = RevokeInvitationCommand(
            actor=fixture.owner_scope,
            idempotency_key=uuid4(),
            invitation_id=created.invitation_id,
        )
        async with session_factory() as session:
            first = await invitation_service(session, manager).revoke(
                command,
                now=datetime.now(UTC),
            )
        async with session_factory() as session:
            replay = await invitation_service(session, manager).revoke(
                command,
                now=datetime.now(UTC) + timedelta(minutes=1),
            )
            assert replay == replace(first, idempotency_replayed=True)
        async with session_factory() as session:
            with pytest.raises(InvitationRevokedError):
                await invitation_service(session, manager).accept(
                    AcceptInvitationCommand(
                        user_id=joiner_id,
                        session_id=joiner_session_id,
                        idempotency_key=uuid4(),
                        code=created.code,
                    ),
                    now=datetime.now(UTC),
                )
        async with session_factory() as session:
            invitation = await session.get(Invitation, created.invitation_id)
            assert invitation is not None
            assert invitation.status == "revoked"
            assert invitation.used_count == 0
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(GroupMember)
                    .where(
                        GroupMember.group_id == fixture.group_id,
                        GroupMember.user_id == joiner_id,
                    )
                )
                == 0
            )
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_expired_invitation_is_materialized_and_creates_no_member() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for invitation gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    manager = InvitationCodeManager(secret_key=TEST_INVITATION_KEY)
    fixture = await create_workspace_fixture(session_factory)
    joiner_id = uuid4()
    joiner_session_id = uuid4()
    await create_user_and_session(
        session_factory,
        user_id=joiner_id,
        session_id=joiner_session_id,
        access_ttl=timedelta(hours=3),
    )
    created_at = datetime.now(UTC)
    try:
        async with session_factory() as session:
            created = await invitation_service(session, manager).create(
                CreateInvitationCommand(
                    actor=fixture.owner_scope,
                    idempotency_key=uuid4(),
                    group_id=fixture.group_id,
                    max_uses=2,
                    expires_in_hours=1,
                ),
                now=created_at,
            )
        async with session_factory() as session:
            with pytest.raises(InvitationExpiredError):
                await invitation_service(session, manager).accept(
                    AcceptInvitationCommand(
                        user_id=joiner_id,
                        session_id=joiner_session_id,
                        idempotency_key=uuid4(),
                        code=created.code,
                    ),
                    now=created_at + timedelta(hours=2),
                )
        async with session_factory() as session:
            invitation = await session.get(Invitation, created.invitation_id)
            assert invitation is not None
            assert invitation.status == "expired"
            assert invitation.used_count == 0
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(GroupMember)
                    .where(
                        GroupMember.group_id == fixture.group_id,
                        GroupMember.user_id == joiner_id,
                    )
                )
                == 0
            )
    finally:
        await engine.dispose()
