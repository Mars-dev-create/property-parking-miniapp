import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.cursor_pagination import InvalidCursorError
from app.domains.identity.repository import ScopeAccessRepository
from app.domains.organization.group_schemas import (
    CreateGroupRequest,
    GroupActionRequest,
    GroupLeaveRequest,
    GroupTransferOwnerRequest,
    UpdateGroupRequest,
)
from app.domains.organization.invitation_security import InvitationCodeManager
from app.domains.organization.invitation_service import AcceptInvitationCommand
from app.domains.organization.postgres_group_gateway import (
    GroupActorScope,
    GroupLeaveBlockedError,
    GroupPermissionDeniedError,
    GroupProtectedError,
    GroupReferencedError,
    GroupScopeInvalidError,
    PostgresGroupGateway,
)
from app.domains.organization.postgres_invitation_gateway import (
    InvitationCommunityUnavailableError,
    PostgresInvitationGateway,
)
from app.domains.organization.postgres_member_gateway import (
    MemberActorScope,
    PostgresMemberGateway,
)
from app.domains.organization.resource_scope import ResourceScope
from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.buildings import Building
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    GroupMemberPermissionOverride,
    Role,
    Session,
    Tenant,
    UserProfile,
)
from app.models.invitations import Invitation
from app.models.parking import ParkingLedger
from app.models.shops import Shop

TEST_INVITATION_KEY = SecretStr("phase-1j-b-invitation-key-at-least-32-bytes")


@pytest.mark.anyio
async def test_group_crud_policy_team_scope_and_protection() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for group gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_role = await session.scalar(
                    select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
                )
                cleaner_role = await session.scalar(
                    select(Role).where(Role.code == "SECURITY_CLEANER", Role.is_system.is_(True))
                )
                assert owner_role is not None and cleaner_role is not None
                owner = UserProfile(
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"group-owner-openid",
                    nickname="虚构负责人",
                    status="active",
                )
                worker = UserProfile(
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"group-worker-openid",
                    nickname="虚构成员",
                    status="active",
                )
                other_owner = UserProfile(
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"group-other-owner-openid",
                    nickname="跨租户负责人",
                    status="active",
                )
                session.add_all([owner, worker, other_owner])
                await session.flush()
                tenant = Tenant(name="群组测试物业", owner_user_id=owner.id, status="active")
                other_tenant = Tenant(
                    name="跨租户物业", owner_user_id=other_owner.id, status="active"
                )
                session.add_all([tenant, other_tenant])
                await session.flush()
                community = Community(tenant_id=tenant.id, name="群组测试小区", status="active")
                other_community = Community(
                    tenant_id=other_tenant.id, name="跨租户小区", status="active"
                )
                session.add_all([community, other_community])
                await session.flush()
                owner_group = Group(
                    tenant_id=tenant.id,
                    primary_community_id=community.id,
                    name="负责人组",
                    status="active",
                )
                session.add(owner_group)
                await session.flush()
                owner_member = GroupMember(
                    tenant_id=tenant.id,
                    group_id=owner_group.id,
                    user_id=owner.id,
                    role_id=owner_role.id,
                    data_scope_type="TENANT_ALL",
                    data_scope_json={},
                    status="active",
                )
                session.add(owner_member)
                await session.flush()
                actor = GroupActorScope(
                    user_id=owner.id,
                    member_id=owner_member.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    resource_scope=ResourceScope.all(),
                )
                gateway = PostgresGroupGateway(
                    session,
                    InvitationCodeManager(secret_key=TEST_INVITATION_KEY),
                )
                created = await gateway.create(
                    actor=actor,
                    payload=CreateGroupRequest(name="夜班协作组", reason="建立夜班资产范围"),
                    idempotency_key=uuid4(),
                    request_id="group-create",
                    now=now,
                )
                assert created.active_member_count == 1
                assert created.can_delete is True
                assert created.invite_code is not None
                assert len(created.invite_code) == 6
                assert created.invite_code_expires_at is not None
                assert created.invite_code_max_uses == 20
                assert created.invite_code_used_count == 0
                first_code = created.invite_code
                regenerated = await gateway.regenerate_invite_code(
                    actor=actor,
                    group_id=created.group_id,
                    idempotency_key=uuid4(),
                    request_id="group-invite-regenerate",
                    now=now + timedelta(minutes=1),
                )
                assert regenerated.code != first_code
                assert regenerated.expires_at > now
                assert regenerated.used_count == 0
                active_rows = list(
                    await session.scalars(
                        select(Invitation).where(
                            Invitation.group_id == created.group_id,
                            Invitation.status == "active",
                            Invitation.deleted_at.is_(None),
                        )
                    )
                )
                assert len(active_rows) == 1
                assert active_rows[0].code_hash != ""
                assert active_rows[0].code_ciphertext is not None
                old_rows = list(
                    await session.scalars(
                        select(Invitation).where(
                            Invitation.group_id == created.group_id,
                            Invitation.status == "revoked",
                        )
                    )
                )
                assert len(old_rows) == 1
                await gateway.revoke_invite_code(
                    actor=actor,
                    group_id=created.group_id,
                    idempotency_key=uuid4(),
                    request_id="group-invite-revoke",
                    now=now + timedelta(minutes=2),
                )
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(Invitation)
                        .where(
                            Invitation.group_id == created.group_id,
                            Invitation.status == "active",
                        )
                    )
                    == 0
                )
                building = Building(
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="1号楼",
                    unit_count=1,
                    highest_floor=1,
                    start_floor=1,
                    rooms_per_floor=1,
                    generation_config={},
                    status="active",
                )
                shop = Shop(
                    tenant_id=tenant.id,
                    community_id=community.id,
                    shop_no="S-01",
                    floor_no=1,
                    area_sqm="30.00",
                    business_type="retail",
                    operation_status="leased",
                    status="active",
                )
                shop_two = Shop(
                    tenant_id=tenant.id,
                    community_id=community.id,
                    shop_no="S-02",
                    floor_no=1,
                    area_sqm="32.00",
                    business_type="retail",
                    operation_status="vacant",
                    status="active",
                )
                shop_three = Shop(
                    tenant_id=tenant.id,
                    community_id=community.id,
                    shop_no="S-03",
                    floor_no=1,
                    area_sqm="35.00",
                    business_type="office",
                    operation_status="self_operated",
                    status="active",
                )
                ledger = ParkingLedger(
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="地下车库",
                    generation_mode="explicit",
                    generation_config_json={"mode": "explicit", "explicit_spaces": []},
                    preview_fingerprint="1" * 64,
                    total_spaces=0,
                    status="active",
                )
                other_building = Building(
                    tenant_id=other_tenant.id,
                    community_id=other_community.id,
                    name="跨租户楼",
                    unit_count=1,
                    highest_floor=1,
                    start_floor=1,
                    rooms_per_floor=1,
                    generation_config={},
                    status="active",
                )
                session.add_all([building, shop, shop_two, shop_three, ledger, other_building])
                await session.flush()
                tenant_id = tenant.id
                community_id = community.id
                owner_id = owner.id
                owner_member_id = owner_member.id
                worker_id = worker.id
                cleaner_role_id = cleaner_role.id
                building_id = building.id
                shop_id = shop.id
                ledger_id = ledger.id
                other_building_id = other_building.id
                first_group_page = await gateway.overview(actor=actor, page_size=1)
                assert len(first_group_page.groups) == 1
                assert first_group_page.has_more is True
                assert first_group_page.next_cursor is not None
                second_group_page = await gateway.overview(
                    actor=actor,
                    page_size=1,
                    cursor=first_group_page.next_cursor,
                )
                assert len(second_group_page.groups) == 1
                assert second_group_page.groups[0].group_id != first_group_page.groups[0].group_id
                with pytest.raises(InvalidCursorError):
                    await gateway.overview(
                        actor=actor,
                        page_size=1,
                        cursor=first_group_page.next_cursor,
                        query="负责人",
                    )
                first_shop_page = await gateway.list_assets(
                    actor=actor,
                    group_id=created.group_id,
                    asset_type="shop",
                    cursor=None,
                    page_size=2,
                    query=None,
                    selected_only=False,
                )
                assert [item.name for item in first_shop_page.items] == ["S-01", "S-02"]
                assert first_shop_page.has_more is True
                assert first_shop_page.next_cursor is not None
                second_shop_page = await gateway.list_assets(
                    actor=actor,
                    group_id=created.group_id,
                    asset_type="shop",
                    cursor=first_shop_page.next_cursor,
                    page_size=2,
                    query=None,
                    selected_only=False,
                )
                assert [item.name for item in second_shop_page.items] == ["S-03"]
                assert second_shop_page.has_more is False
                updated = await gateway.update(
                    actor=actor,
                    group_id=created.group_id,
                    payload=UpdateGroupRequest(
                        expected_version=created.version,
                        name="夜班协作组",
                        default_role_code="SECURITY_CLEANER",
                        invite_expires_in_hours=12,
                        invite_max_uses=5,
                        building_ids=[building_id],
                        shop_ids=[shop_id],
                        parking_ledger_ids=[ledger_id],
                        reason="配置夜班负责资产",
                    ),
                    idempotency_key=uuid4(),
                    request_id="group-update",
                    now=now,
                )
                assert updated.resources.building_ids == [building_id]
                assert updated.resources.shop_ids == [shop_id]
                assert updated.resources.parking_ledger_ids == [ledger_id]
                selected_shops = await gateway.list_assets(
                    actor=actor,
                    group_id=created.group_id,
                    asset_type="shop",
                    cursor=None,
                    page_size=20,
                    query=None,
                    selected_only=True,
                )
                assert [(item.id, item.selected) for item in selected_shops.items] == [
                    (shop_id, True)
                ]
                first_update_audit = await session.scalar(
                    select(AuditLog).where(
                        AuditLog.tenant_id == tenant_id,
                        AuditLog.request_id == "group-update",
                    )
                )
                assert first_update_audit is not None
                assert first_update_audit.before_json == {
                    "name": "夜班协作组",
                    "status": "active",
                    "default_role_id": str(cleaner_role_id),
                    "invite_expires_in_hours": 24,
                    "invite_max_uses": 20,
                    "resources": {
                        "all_community": False,
                        "building_ids": [],
                        "shop_ids": [],
                        "parking_ledger_ids": [],
                    },
                    "version": created.version,
                }
                with pytest.raises(GroupScopeInvalidError):
                    await gateway.update(
                        actor=actor,
                        group_id=created.group_id,
                        payload=UpdateGroupRequest(
                            expected_version=updated.version,
                            name="夜班协作组",
                            default_role_code="SECURITY_CLEANER",
                            invite_expires_in_hours=12,
                            invite_max_uses=5,
                            building_ids=[other_building_id],
                            reason="验证跨租户资产拒绝",
                        ),
                        idempotency_key=uuid4(),
                        request_id="group-cross-tenant",
                        now=now,
                    )
                team_member = GroupMember(
                    tenant_id=tenant_id,
                    group_id=created.group_id,
                    user_id=worker_id,
                    role_id=cleaner_role_id,
                    data_scope_type="TEAM_SET",
                    data_scope_json={},
                    status="active",
                )
                worker_session = Session(
                    user_id=worker_id,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    access_token_hash=uuid4().hex * 2,
                    refresh_token_hash=uuid4().hex * 2,
                    status="active",
                    issued_at=now,
                    expires_at=now + timedelta(minutes=15),
                    refresh_expires_at=now + timedelta(days=7),
                )
                session.add_all([team_member, worker_session])
                await session.flush()
                team_member_id = team_member.id
                member_gateway = PostgresMemberGateway(session)
                member_actor = MemberActorScope(
                    user_id=owner_id,
                    member_id=owner_member_id,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    resource_scope=ResourceScope.all(),
                )
                member_metadata = await member_gateway.metadata(actor=member_actor, now=now)
                assert member_metadata.total_members == 2
                team_member.status = "suspended"
                await session.flush()
                suspended_metadata = await member_gateway.metadata(actor=member_actor, now=now)
                assert suspended_metadata.total_members == 2
                team_member.status = "active"
                await session.flush()
                role_search = await member_gateway.list_members(
                    actor=member_actor,
                    cursor=None,
                    page_size=20,
                    query="保洁",
                    status=None,
                )
                assert any(item.user_id == worker_id for item in role_search.items)
                group_members = await member_gateway.list_members(
                    actor=member_actor,
                    cursor=None,
                    page_size=20,
                    query=None,
                    status=None,
                    group_id=created.group_id,
                )
                assert group_members.items
                assert all(item.group_id == created.group_id for item in group_members.items)
                target_membership = group_members.items[0]
                exact_member = await member_gateway.list_members(
                    actor=member_actor,
                    cursor=None,
                    page_size=20,
                    query=None,
                    status=None,
                    membership_id=target_membership.membership_id,
                )
                assert [item.membership_id for item in exact_member.items] == [
                    target_membership.membership_id
                ]
                grant = await ScopeAccessRepository(session).resolve(
                    user_id=worker_id,
                    tenant_id=tenant_id,
                    community_id=community_id,
                )
                assert grant is not None
                scope = grant.resource_scope_for("building.read")
                assert scope.building_ids == frozenset({building_id})
                assert scope.shop_ids == frozenset({shop_id})
                assert scope.parking_ledger_ids == frozenset({ledger_id})
                latest = await gateway.overview(actor=actor)
                team_group = next(
                    item for item in latest.groups if item.group_id == created.group_id
                )
                changed = await gateway.update(
                    actor=actor,
                    group_id=created.group_id,
                    payload=UpdateGroupRequest(
                        expected_version=team_group.version,
                        name="夜班协作组",
                        default_role_code="SECURITY_CLEANER",
                        invite_expires_in_hours=8,
                        invite_max_uses=3,
                        building_ids=[building_id],
                        reason="收窄班组资产",
                    ),
                    idempotency_key=uuid4(),
                    request_id="group-scope-shrink",
                    now=now,
                )
                assert (await session.get(Session, worker_session.id)).status == "revoked"  # type: ignore[union-attr]
                with pytest.raises(GroupReferencedError):
                    await gateway.delete(
                        actor=actor,
                        group_id=created.group_id,
                        payload=GroupActionRequest(
                            expected_version=changed.version, reason="验证有成员历史不可删除"
                        ),
                        idempotency_key=uuid4(),
                        request_id="group-delete-referenced",
                        now=now,
                    )
                team_member = await session.get(GroupMember, team_member_id)
                assert team_member is not None
                team_member.status = "removed"
                await session.flush()
                after_removal = next(
                    item
                    for item in (await gateway.overview(actor=actor)).groups
                    if item.group_id == created.group_id
                )
                assert after_removal.can_delete is True
                deleted = await gateway.delete(
                    actor=actor,
                    group_id=created.group_id,
                    payload=GroupActionRequest(
                        expected_version=changed.version, reason="验证移除成员后可删除"
                    ),
                    idempotency_key=uuid4(),
                    request_id="group-delete-empty",
                    now=now,
                )
                assert deleted.deleted is True
                expired_invitation = Invitation(
                    tenant_id=tenant_id,
                    group_id=owner_group.id,
                    code_hash=uuid4().hex * 2,
                    default_role_id=cleaner_role_id,
                    created_by_user_id=owner_id,
                    max_uses=5,
                    used_count=0,
                    status="active",
                    code_ciphertext="expired-test-ciphertext",
                    created_at=now - timedelta(hours=2),
                    expires_at=now - timedelta(hours=1),
                )
                session.add(expired_invitation)
                await session.flush()
                expired_metadata = await member_gateway.metadata(actor=member_actor, now=now)
                assert expired_metadata.active_invitation_count == 0
                assert expired_metadata.unused_invitation_count == 0
                owner_latest = next(
                    item
                    for item in (await gateway.overview(actor=actor)).groups
                    if item.group_id == owner_group.id
                )
                with pytest.raises(GroupProtectedError):
                    await gateway.transition(
                        actor=actor,
                        group_id=owner_group.id,
                        action="deactivate",
                        payload=GroupActionRequest(
                            expected_version=owner_latest.version, reason="验证负责人保护"
                        ),
                        idempotency_key=uuid4(),
                        request_id="group-owner-protect",
                        now=now,
                    )
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(AuditLog)
                        .where(AuditLog.tenant_id == tenant_id, AuditLog.action == "group.update")
                    )
                    == 2
                )
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(OutboxEvent)
                        .where(
                            OutboxEvent.tenant_id == tenant_id,
                            OutboxEvent.event_type == "group.updated",
                        )
                    )
                    == 2
                )
                await session.close()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


async def _seed_group_actor(
    session: AsyncSession,
) -> tuple[UserProfile, UserProfile, Tenant, Community, Group, GroupMember, GroupActorScope, Role]:
    owner_role = await session.scalar(
        select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
    )
    cleaner_role = await session.scalar(
        select(Role).where(Role.code == "SECURITY_CLEANER", Role.is_system.is_(True))
    )
    assert owner_role is not None
    assert cleaner_role is not None
    owner = UserProfile(
        wechat_openid_hash=uuid4().hex * 2,
        wechat_openid_ciphertext=b"leave-owner-openid",
        nickname="虚构退出负责人",
        status="active",
    )
    worker = UserProfile(
        wechat_openid_hash=uuid4().hex * 2,
        wechat_openid_ciphertext=b"leave-worker-openid",
        nickname="虚构退出成员",
        status="active",
    )
    session.add_all([owner, worker])
    await session.flush()
    tenant = Tenant(name="退出测试物业", owner_user_id=owner.id, status="active")
    session.add(tenant)
    await session.flush()
    community = Community(tenant_id=tenant.id, name="退出测试小区", status="active")
    session.add(community)
    await session.flush()
    owner_group = Group(
        tenant_id=tenant.id,
        primary_community_id=community.id,
        name="退出测试负责人组",
        status="active",
    )
    session.add(owner_group)
    await session.flush()
    owner_membership = GroupMember(
        tenant_id=tenant.id,
        group_id=owner_group.id,
        user_id=owner.id,
        role_id=owner_role.id,
        data_scope_type="TENANT_ALL",
        data_scope_json={},
        status="active",
    )
    session.add(owner_membership)
    await session.flush()
    actor = GroupActorScope(
        user_id=owner.id,
        member_id=owner_membership.id,
        tenant_id=tenant.id,
        community_id=community.id,
        resource_scope=ResourceScope.all(),
    )
    return owner, worker, tenant, community, owner_group, owner_membership, actor, cleaner_role


@pytest.mark.anyio
async def test_group_leave_and_transfer_success() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for group gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                (
                    owner,
                    worker,
                    tenant,
                    community,
                    owner_group,
                    owner_membership,
                    actor,
                    cleaner_role,
                ) = await _seed_group_actor(session)
                gateway = PostgresGroupGateway(
                    session,
                    InvitationCodeManager(secret_key=TEST_INVITATION_KEY),
                )
                empty_group = await gateway.create(
                    actor=actor,
                    payload=CreateGroupRequest(
                        name=f"空群退出{uuid4().hex[:6]}", reason="验证空群自动删除"
                    ),
                    idempotency_key=uuid4(),
                    request_id="leave-empty-create",
                    now=now,
                )
                left = await gateway.leave(
                    actor=actor,
                    group_id=empty_group.group_id,
                    payload=GroupLeaveRequest(reason="最后一个成员退出"),
                    idempotency_key=uuid4(),
                    request_id="leave-empty",
                    now=now,
                )
                assert left.group_deleted is True
                assert left.successor_user_id is None
                assert await session.get(Group, empty_group.group_id) is None

                transfer_group = await gateway.create(
                    actor=actor,
                    payload=CreateGroupRequest(
                        name=f"移交测试群{uuid4().hex[:6]}", reason="验证建群人可移交"
                    ),
                    idempotency_key=uuid4(),
                    request_id="transfer-owner-create",
                    now=now,
                )
                worker_membership = GroupMember(
                    tenant_id=tenant.id,
                    group_id=transfer_group.group_id,
                    user_id=worker.id,
                    role_id=cleaner_role.id,
                    data_scope_type="TEAM_SET",
                    data_scope_json={},
                    status="active",
                )
                worker_session = Session(
                    user_id=worker.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    access_token_hash=uuid4().hex * 2,
                    refresh_token_hash=uuid4().hex * 2,
                    status="active",
                    issued_at=now,
                    expires_at=now + timedelta(minutes=15),
                    refresh_expires_at=now + timedelta(days=7),
                )
                session.add_all([worker_membership, worker_session])
                await session.flush()
                transferred = await gateway.transfer_owner(
                    actor=actor,
                    group_id=transfer_group.group_id,
                    payload=GroupTransferOwnerRequest(
                        successor_user_id=worker.id, reason="验证建群人可移交"
                    ),
                    idempotency_key=uuid4(),
                    request_id="transfer-owner",
                    now=now,
                )
                assert transferred.owner_user_id == worker.id
                assert transferred.granted_member_manage is True
                assert (await session.get(Session, worker_session.id)).status == "revoked"  # type: ignore[union-attr]
                override = await session.scalar(
                    select(GroupMemberPermissionOverride).where(
                        GroupMemberPermissionOverride.membership_id == worker_membership.id,
                        GroupMemberPermissionOverride.permission_code == "member.manage",
                    )
                )
                assert override is not None and override.allowed is True
                worker_grant = await ScopeAccessRepository(session).resolve(
                    user_id=worker.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                )
                assert worker_grant is not None
                assert "member.manage" in worker_grant.permissions
                await session.close()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_group_transfer_requires_creator() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for group gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                (
                    owner,
                    worker,
                    tenant,
                    community,
                    owner_group,
                    owner_membership,
                    actor,
                    cleaner_role,
                ) = await _seed_group_actor(session)
                gateway = PostgresGroupGateway(
                    session,
                    InvitationCodeManager(secret_key=TEST_INVITATION_KEY),
                )
                non_creator_group = Group(
                    tenant_id=tenant.id,
                    primary_community_id=community.id,
                    name="非创建人群",
                    status="active",
                )
                session.add(non_creator_group)
                await session.flush()
                session.add(
                    GroupMember(
                        tenant_id=tenant.id,
                        group_id=non_creator_group.id,
                        user_id=worker.id,
                        role_id=cleaner_role.id,
                        data_scope_type="TEAM_SET",
                        data_scope_json={},
                        status="active",
                    )
                )
                await session.flush()
                with pytest.raises(GroupPermissionDeniedError):
                    await gateway.transfer_owner(
                        actor=actor,
                        group_id=non_creator_group.id,
                        payload=GroupTransferOwnerRequest(
                            successor_user_id=worker.id, reason="物业负责人但不是群主"
                        ),
                        idempotency_key=uuid4(),
                        request_id="transfer-non-creator",
                        now=now,
                    )
                await session.close()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_group_leave_rejects_suspended_members() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for group gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                (
                    owner,
                    worker,
                    tenant,
                    community,
                    owner_group,
                    owner_membership,
                    actor,
                    cleaner_role,
                ) = await _seed_group_actor(session)
                gateway = PostgresGroupGateway(
                    session,
                    InvitationCodeManager(secret_key=TEST_INVITATION_KEY),
                )
                suspended_group = await gateway.create(
                    actor=actor,
                    payload=CreateGroupRequest(
                        name=f"停用成员群{uuid4().hex[:6]}", reason="验证停用成员阻止退出"
                    ),
                    idempotency_key=uuid4(),
                    request_id="leave-suspended-create",
                    now=now,
                )
                session.add(
                    GroupMember(
                        tenant_id=tenant.id,
                        group_id=suspended_group.group_id,
                        user_id=worker.id,
                        role_id=cleaner_role.id,
                        data_scope_type="TEAM_SET",
                        data_scope_json={},
                        status="suspended",
                    )
                )
                await session.flush()
                with pytest.raises(GroupLeaveBlockedError):
                    await gateway.leave(
                        actor=actor,
                        group_id=suspended_group.group_id,
                        payload=GroupLeaveRequest(reason="验证停用成员阻止退出"),
                        idempotency_key=uuid4(),
                        request_id="leave-suspended",
                        now=now,
                    )
                await session.close()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_owner_group_transfer_is_protected() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for group gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                (
                    owner,
                    worker,
                    tenant,
                    community,
                    owner_group,
                    owner_membership,
                    actor,
                    cleaner_role,
                ) = await _seed_group_actor(session)
                owner_group.created_by_user_id = owner.id
                session.add(
                    GroupMember(
                        tenant_id=tenant.id,
                        group_id=owner_group.id,
                        user_id=worker.id,
                        role_id=cleaner_role.id,
                        data_scope_type="TEAM_SET",
                        data_scope_json={},
                        status="active",
                    )
                )
                await session.flush()
                gateway = PostgresGroupGateway(
                    session,
                    InvitationCodeManager(secret_key=TEST_INVITATION_KEY),
                )
                with pytest.raises(GroupProtectedError):
                    await gateway.transfer_owner(
                        actor=actor,
                        group_id=owner_group.id,
                        payload=GroupTransferOwnerRequest(
                            successor_user_id=worker.id, reason="负责人组不允许移交"
                        ),
                        idempotency_key=uuid4(),
                        request_id="transfer-owner-group",
                        now=now,
                    )
                await session.close()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_group_leave_auto_transfer_grants_management() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for group gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                (
                    owner,
                    worker,
                    tenant,
                    community,
                    owner_group,
                    owner_membership,
                    actor,
                    cleaner_role,
                ) = await _seed_group_actor(session)
                gateway = PostgresGroupGateway(
                    session,
                    InvitationCodeManager(secret_key=TEST_INVITATION_KEY),
                )
                group = await gateway.create(
                    actor=actor,
                    payload=CreateGroupRequest(
                        name=f"自动移交{uuid4().hex[:6]}", reason="验证自动移交补权限"
                    ),
                    idempotency_key=uuid4(),
                    request_id="leave-auto-create",
                    now=now,
                )
                worker_membership = GroupMember(
                    tenant_id=tenant.id,
                    group_id=group.group_id,
                    user_id=worker.id,
                    role_id=cleaner_role.id,
                    data_scope_type="TEAM_SET",
                    data_scope_json={},
                    status="active",
                )
                worker_session = Session(
                    user_id=worker.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    access_token_hash=uuid4().hex * 2,
                    refresh_token_hash=uuid4().hex * 2,
                    status="active",
                    issued_at=now,
                    expires_at=now + timedelta(minutes=15),
                    refresh_expires_at=now + timedelta(days=7),
                )
                session.add_all([worker_membership, worker_session])
                await session.flush()
                left = await gateway.leave(
                    actor=actor,
                    group_id=group.group_id,
                    payload=GroupLeaveRequest(reason="自动移交给最早成员"),
                    idempotency_key=uuid4(),
                    request_id="leave-auto",
                    now=now,
                )
                assert left.successor_user_id == worker.id
                assert left.granted_member_manage is True
                assert (await session.get(Session, worker_session.id)).status == "revoked"  # type: ignore[union-attr]
                override = await session.scalar(
                    select(GroupMemberPermissionOverride).where(
                        GroupMemberPermissionOverride.membership_id == worker_membership.id,
                        GroupMemberPermissionOverride.permission_code == "member.manage",
                    )
                )
                assert override is not None and override.allowed is True
                await session.close()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_owner_group_without_primary_community_is_visible_to_member() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for group gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                (
                    owner,
                    worker,
                    tenant,
                    community,
                    owner_group,
                    owner_membership,
                    actor,
                    cleaner_role,
                ) = await _seed_group_actor(session)
                # 初始化或历史数据里的负责人组可能没有 primary_community_id。
                owner_group.primary_community_id = None
                await session.flush()
                gateway = PostgresGroupGateway(
                    session,
                    InvitationCodeManager(secret_key=TEST_INVITATION_KEY),
                )
                overview = await gateway.overview(actor=actor)
                owner_item = next(
                    (item for item in overview.groups if item.group_id == owner_group.id),
                    None,
                )
                assert owner_item is not None
                assert owner_item.is_owner_group is True
                # 统计条仍只说“本小区共”，无小区归属的负责人组不计入。
                assert overview.total_groups == 0
                # 管理操作也必须能通过本人成员关系找到这个负责人组。
                generated = await gateway.regenerate_invite_code(
                    actor=actor,
                    group_id=owner_group.id,
                    idempotency_key=uuid4(),
                    request_id="owner-group-regenerate",
                )
                assert generated.group_id == owner_group.id
                assert len(generated.code) == 6
                await session.close()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_group_asset_scope_limits_assets_and_revokes_only_current_tenant_sessions() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for group gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                cleaner_role = await setup.scalar(
                    select(Role).where(Role.code == "SECURITY_CLEANER", Role.is_system.is_(True))
                )
                assert cleaner_role is not None

                tenant_owner = UserProfile(
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"asset-scope-tenant-owner",
                    nickname="虚构资产范围负责人",
                    status="active",
                )
                manager = UserProfile(
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"asset-scope-manager",
                    nickname="虚构资产范围管理员",
                    status="active",
                )
                leader = UserProfile(
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"asset-scope-leader",
                    nickname="虚构资产范围负责人",
                    status="active",
                )
                setup.add_all([tenant_owner, manager, leader])
                await setup.flush()
                tenant = Tenant(
                    name="虚构资产范围物业",
                    owner_user_id=tenant_owner.id,
                    status="active",
                )
                other_tenant = Tenant(
                    name="虚构跨租户资产物业",
                    owner_user_id=tenant_owner.id,
                    status="active",
                )
                setup.add_all([tenant, other_tenant])
                await setup.flush()
                community = Community(
                    tenant_id=tenant.id,
                    name="虚构资产范围小区",
                    status="active",
                )
                other_community = Community(
                    tenant_id=other_tenant.id,
                    name="虚构跨租户资产小区",
                    status="active",
                )
                setup.add_all([community, other_community])
                await setup.flush()
                allowed_building = Building(
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="范围内楼栋",
                    unit_count=1,
                    start_floor=1,
                    highest_floor=1,
                    rooms_per_floor=1,
                    status="active",
                )
                denied_building = Building(
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="范围外楼栋",
                    unit_count=1,
                    start_floor=1,
                    highest_floor=1,
                    rooms_per_floor=1,
                    status="active",
                )
                setup.add_all([allowed_building, denied_building])
                await setup.flush()
                group = Group(
                    tenant_id=tenant.id,
                    primary_community_id=community.id,
                    name="虚构资产范围协作组",
                    default_role_id=cleaner_role.id,
                    created_by_user_id=manager.id,
                    status="active",
                )
                leader_group = Group(
                    tenant_id=tenant.id,
                    primary_community_id=community.id,
                    name="虚构资产范围负责人组",
                    default_role_id=cleaner_role.id,
                    created_by_user_id=leader.id,
                    status="active",
                )
                setup.add_all([group, leader_group])
                await setup.flush()
                scoped_member = GroupMember(
                    tenant_id=tenant.id,
                    group_id=group.id,
                    user_id=manager.id,
                    role_id=cleaner_role.id,
                    data_scope_type="BUILDING_SET",
                    data_scope_json={"building_ids": [str(allowed_building.id)]},
                    status="active",
                )
                tenant_all_member = GroupMember(
                    tenant_id=tenant.id,
                    group_id=leader_group.id,
                    user_id=leader.id,
                    role_id=cleaner_role.id,
                    data_scope_type="TENANT_ALL",
                    data_scope_json={},
                    status="active",
                )
                manager_session = Session(
                    user_id=manager.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    access_token_hash=uuid4().hex * 2,
                    refresh_token_hash=uuid4().hex * 2,
                    status="active",
                    issued_at=now,
                    expires_at=now + timedelta(minutes=15),
                    refresh_expires_at=now + timedelta(days=7),
                )
                cross_tenant_session = Session(
                    user_id=manager.id,
                    tenant_id=other_tenant.id,
                    community_id=other_community.id,
                    access_token_hash=uuid4().hex * 2,
                    refresh_token_hash=uuid4().hex * 2,
                    status="active",
                    issued_at=now,
                    expires_at=now + timedelta(minutes=15),
                    refresh_expires_at=now + timedelta(days=7),
                )
                setup.add_all(
                    [
                        scoped_member,
                        tenant_all_member,
                        manager_session,
                        cross_tenant_session,
                    ]
                )
                await setup.commit()
                await setup.close()

                actor = GroupActorScope(
                    user_id=manager.id,
                    member_id=scoped_member.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    resource_scope=ResourceScope(building_ids=frozenset({allowed_building.id})),
                )
                leader_actor = GroupActorScope(
                    user_id=leader.id,
                    member_id=tenant_all_member.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    resource_scope=ResourceScope.all(),
                )

                def operation_session() -> AsyncSession:
                    return AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    )

                async def current_group_version(group_id: UUID) -> int:
                    async with operation_session() as probe:
                        stored = await probe.get(Group, group_id)
                        assert stored is not None
                        return stored.version

                async with operation_session() as operation:
                    gateway = PostgresGroupGateway(
                        operation,
                        InvitationCodeManager(secret_key=TEST_INVITATION_KEY),
                    )
                    buildings = await gateway.list_assets(
                        actor=actor,
                        group_id=group.id,
                        asset_type="building",
                        cursor=None,
                        page_size=20,
                        query=None,
                        selected_only=False,
                    )
                    shops = await gateway.list_assets(
                        actor=actor,
                        group_id=group.id,
                        asset_type="shop",
                        cursor=None,
                        page_size=20,
                        query=None,
                        selected_only=False,
                    )
                assert [item.id for item in buildings.items] == [allowed_building.id]
                assert shops.items == []

                async with operation_session() as operation:
                    updated = await PostgresGroupGateway(operation).update(
                        actor=actor,
                        group_id=group.id,
                        payload=UpdateGroupRequest(
                            expected_version=await current_group_version(group.id),
                            name=group.name,
                            default_role_code="SECURITY_CLEANER",
                            invite_expires_in_hours=12,
                            invite_max_uses=5,
                            building_ids=[allowed_building.id],
                            reason="配置范围内楼栋",
                        ),
                        idempotency_key=uuid4(),
                        request_id="group-asset-scope-allowed",
                        now=now,
                    )
                assert updated.resources.building_ids == [allowed_building.id]

                async with operation_session() as operation:
                    all_community = await PostgresGroupGateway(operation).update(
                        actor=leader_actor,
                        group_id=leader_group.id,
                        payload=UpdateGroupRequest(
                            expected_version=await current_group_version(leader_group.id),
                            name=leader_group.name,
                            default_role_code="SECURITY_CLEANER",
                            invite_expires_in_hours=12,
                            invite_max_uses=5,
                            all_community=True,
                            reason="TENANT_ALL 成员配置全小区资产",
                        ),
                        idempotency_key=uuid4(),
                        request_id="group-asset-scope-all-community-allowed",
                        now=now,
                    )
                assert all_community.resources.all_community is True

                async with operation_session() as probe:
                    assert (await probe.get(Session, manager_session.id)).status == "revoked"  # type: ignore[union-attr]
                    assert (await probe.get(Session, cross_tenant_session.id)).status == "active"  # type: ignore[union-attr]

                async with operation_session() as operation:
                    with pytest.raises(GroupScopeInvalidError):
                        await PostgresGroupGateway(operation).update(
                            actor=actor,
                            group_id=group.id,
                            payload=UpdateGroupRequest(
                                expected_version=await current_group_version(group.id),
                                name=group.name,
                                default_role_code="SECURITY_CLEANER",
                                invite_expires_in_hours=12,
                                invite_max_uses=5,
                                building_ids=[denied_building.id],
                                reason="尝试配置范围外楼栋",
                            ),
                            idempotency_key=uuid4(),
                            request_id="group-asset-scope-denied",
                            now=now,
                        )

                async with operation_session() as operation:
                    with pytest.raises(GroupScopeInvalidError):
                        await PostgresGroupGateway(operation).update(
                            actor=actor,
                            group_id=group.id,
                            payload=UpdateGroupRequest(
                                expected_version=await current_group_version(group.id),
                                name=group.name,
                                default_role_code="SECURITY_CLEANER",
                                invite_expires_in_hours=12,
                                invite_max_uses=5,
                                all_community=True,
                                reason="尝试配置全小区资产",
                            ),
                            idempotency_key=uuid4(),
                            request_id="group-asset-scope-all-community-denied",
                            now=now,
                        )
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_invitation_accept_supports_group_without_primary_community() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for group gateway checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    code_manager = InvitationCodeManager(secret_key=TEST_INVITATION_KEY)

    async def _seed_no_community_group(
        *,
        session: AsyncSession,
        label: str,
        community_id: UUID | None,
    ) -> tuple[UserProfile, UserProfile, Tenant, Community | None, Group, Session, Invitation]:
        cleaner_role = await session.scalar(
            select(Role).where(Role.code == "SECURITY_CLEANER", Role.is_system.is_(True))
        )
        assert cleaner_role is not None
        manager = UserProfile(
            wechat_openid_hash=uuid4().hex * 2,
            wechat_openid_ciphertext=f"{label}-manager".encode(),
            nickname=f"{label}负责人",
            status="active",
        )
        accepter = UserProfile(
            wechat_openid_hash=uuid4().hex * 2,
            wechat_openid_ciphertext=f"{label}-accepter".encode(),
            nickname=f"{label}受邀成员",
            status="active",
        )
        session.add_all([manager, accepter])
        await session.flush()
        tenant = Tenant(name=f"{label}物业", owner_user_id=manager.id, status="active")
        session.add(tenant)
        await session.flush()
        community = None
        if community_id is not None:
            community = Community(
                id=community_id,
                tenant_id=tenant.id,
                name=f"{label}小区",
                status="active",
            )
            session.add(community)
            await session.flush()
        group = Group(
            tenant_id=tenant.id,
            primary_community_id=None,
            name=f"{label}负责人组",
            default_role_id=cleaner_role.id,
            status="active",
        )
        session.add(group)
        await session.flush()
        accepter_session = Session(
            user_id=accepter.id,
            tenant_id=tenant.id if community is not None else None,
            community_id=community.id if community is not None else None,
            access_token_hash=uuid4().hex * 2,
            refresh_token_hash=uuid4().hex * 2,
            status="active",
            issued_at=now,
            expires_at=now + timedelta(minutes=15),
            refresh_expires_at=now + timedelta(days=7),
        )
        session.add(accepter_session)
        protected = code_manager.issue()
        invitation = Invitation(
            tenant_id=tenant.id,
            group_id=group.id,
            code_hash=protected.code_hash,
            code_ciphertext=protected.code_ciphertext,
            default_role_id=cleaner_role.id,
            created_by_user_id=manager.id,
            expires_at=now + timedelta(hours=1),
            max_uses=5,
            used_count=0,
            status="active",
        )
        session.add(invitation)
        await session.flush()
        return manager, accepter, tenant, community, group, accepter_session, invitation

    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                community_id = uuid4()
                (
                    _manager,
                    accepter,
                    tenant,
                    community,
                    group,
                    accepter_session,
                    invitation,
                ) = await _seed_no_community_group(
                    session=session,
                    label="无小区邀请",
                    community_id=community_id,
                )
                protected = code_manager.issue()
                # 用新邀请码覆盖种子记录，保证接受码与存储哈希一致。
                invitation.code_hash = protected.code_hash
                invitation.code_ciphertext = protected.code_ciphertext
                await session.flush()
                gateway = PostgresInvitationGateway(session, code_manager)
                result = await gateway.accept_atomic_invitation(
                    command=AcceptInvitationCommand(
                        user_id=accepter.id,
                        session_id=accepter_session.id,
                        idempotency_key=uuid4(),
                        code=protected.code,
                        request_id="invitation-accept-no-community",
                    ),
                    code_hash=code_manager.hash_code(protected.code),
                    request_fingerprint="a" * 64,
                    now=now,
                )
                assert result.community_id == community_id
                membership = await session.scalar(
                    select(GroupMember).where(
                        GroupMember.group_id == group.id,
                        GroupMember.user_id == accepter.id,
                    )
                )
                assert membership is not None
                assert membership.status == "active"
                assert membership.data_scope_type == "COMMUNITY_SET"
                assert membership.data_scope_json == {"community_ids": [str(community_id)]}
                stored_invitation = await session.get(Invitation, invitation.id)
                assert stored_invitation is not None and stored_invitation.used_count == 1
                stored_session = await session.get(Session, accepter_session.id)
                assert stored_session is not None
                assert stored_session.tenant_id == tenant.id
                assert stored_session.community_id == community_id
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(AuditLog)
                        .where(
                            AuditLog.tenant_id == tenant.id,
                            AuditLog.action == "invitation.accept",
                        )
                    )
                    == 1
                )
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(OutboxEvent)
                        .where(
                            OutboxEvent.tenant_id == tenant.id,
                            OutboxEvent.event_type == "invitation.accepted",
                        )
                    )
                    == 1
                )
                await session.close()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()

    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                (
                    _manager,
                    accepter,
                    _tenant,
                    _community,
                    _group,
                    accepter_session,
                    invitation,
                ) = await _seed_no_community_group(
                    session=session,
                    label="无小区未绑定邀请",
                    community_id=None,
                )
                gateway = PostgresInvitationGateway(session, code_manager)
                with pytest.raises(InvitationCommunityUnavailableError):
                    await gateway.accept_atomic_invitation(
                        command=AcceptInvitationCommand(
                            user_id=accepter.id,
                            session_id=accepter_session.id,
                            idempotency_key=uuid4(),
                            code=code_manager.decrypt(invitation.code_ciphertext),
                            request_id="invitation-accept-no-community-unscoped",
                        ),
                        code_hash=invitation.code_hash,
                        request_fingerprint="b" * 64,
                        now=now,
                    )
                await session.close()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
