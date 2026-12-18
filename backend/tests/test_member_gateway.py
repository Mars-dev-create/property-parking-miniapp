import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.domains.organization.member_schemas import (
    UpdateMemberPermissionsRequest,
    UpdateMemberRequest,
)
from app.domains.organization.postgres_member_gateway import (
    MemberActorScope,
    MemberPermissionError,
    MemberScopeInvalidError,
    PostgresMemberGateway,
)
from app.domains.organization.resource_scope import ResourceScope
from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.buildings import Building, BuildingFloor, BuildingUnit, Room
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    RolePermission,
    Session,
    Tenant,
    UserProfile,
    UserSubjectBinding,
)
from app.models.people import RoomSubjectBinding, Subject


@pytest.mark.anyio
async def test_member_overview_update_audit_and_owner_protection() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for member management checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    tenant_id = uuid4()
    community_id = uuid4()
    group_id = uuid4()
    owner_user_id = uuid4()
    owner_member_id = uuid4()
    target_user_id = uuid4()
    target_member_id = uuid4()
    target_session_id = uuid4()

    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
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
                    id=owner_user_id,
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"member-owner-encrypted-openid",
                    nickname="周岚",
                    status="active",
                )
                target = UserProfile(
                    id=target_user_id,
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"member-target-encrypted-openid",
                    nickname="陈启明",
                    status="active",
                )
                session.add_all([owner, target])
                await session.flush()
                tenant = Tenant(
                    id=tenant_id,
                    name="虚构成员管理物业",
                    owner_user_id=owner_user_id,
                    status="active",
                )
                session.add(tenant)
                await session.flush()
                community = Community(
                    id=community_id,
                    tenant_id=tenant_id,
                    name="虚构成员管理小区",
                    status="active",
                )
                session.add(community)
                await session.flush()
                group = Group(
                    id=group_id,
                    tenant_id=tenant_id,
                    primary_community_id=community_id,
                    name="物业协作组",
                    default_role_id=owner_role.id,
                    status="active",
                )
                second_group = Group(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    primary_community_id=community_id,
                    name="夜班协作组",
                    default_role_id=cleaner_role.id,
                    invite_expires_in_hours=12,
                    invite_max_uses=5,
                    status="active",
                )
                session.add_all([group, second_group])
                await session.flush()
                owner_member = GroupMember(
                    id=owner_member_id,
                    tenant_id=tenant_id,
                    group_id=group_id,
                    user_id=owner_user_id,
                    role_id=owner_role.id,
                    data_scope_type="TENANT_ALL",
                    status="active",
                )
                target_member = GroupMember(
                    id=target_member_id,
                    tenant_id=tenant_id,
                    group_id=group_id,
                    user_id=target_user_id,
                    role_id=cleaner_role.id,
                    data_scope_type="COMMUNITY_SET",
                    data_scope_json={"community_ids": [str(community_id)]},
                    status="active",
                )
                target_session = Session(
                    id=target_session_id,
                    user_id=target_user_id,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    access_token_hash=uuid4().hex * 2,
                    refresh_token_hash=uuid4().hex * 2,
                    status="active",
                    issued_at=now,
                    expires_at=now + timedelta(minutes=15),
                    refresh_expires_at=now + timedelta(days=7),
                )
                session.add_all([owner_member, target_member, target_session])
                await session.flush()

                actor = MemberActorScope(
                    user_id=owner_user_id,
                    member_id=owner_member_id,
                    tenant_id=tenant_id,
                    community_id=community_id,
                )
                gateway = PostgresMemberGateway(session)
                first_page = await gateway.list_members(
                    actor=actor,
                    cursor=None,
                    page_size=1,
                    query=None,
                    status=None,
                )
                assert [member.display_name for member in first_page.items] == ["周岚"]
                assert first_page.has_more is True and first_page.next_cursor is not None
                second_page = await gateway.list_members(
                    actor=actor,
                    cursor=first_page.next_cursor,
                    page_size=1,
                    query=None,
                    status=None,
                )
                assert [member.display_name for member in second_page.items] == ["陈启明"]
                metadata = await gateway.metadata(actor=actor)
                assert any(role.code == "MANAGER" and role.assignable for role in metadata.roles)
                assert any(role.code == "OWNER" and not role.assignable for role in metadata.roles)
                first_group_page = await gateway.list_groups(
                    actor=actor,
                    cursor=None,
                    page_size=1,
                    query=None,
                )
                assert first_group_page.has_more is True
                assert first_group_page.next_cursor is not None
                second_group_page = await gateway.list_groups(
                    actor=actor,
                    cursor=first_group_page.next_cursor,
                    page_size=1,
                    query=None,
                )
                assert {
                    first_group_page.items[0].name,
                    second_group_page.items[0].name,
                } == {"物业协作组", "夜班协作组"}
                searched_groups = await gateway.list_groups(
                    actor=actor,
                    cursor=None,
                    page_size=20,
                    query="夜班",
                )
                assert [item.name for item in searched_groups.items] == ["夜班协作组"]
                assert searched_groups.items[0].invite_max_uses == 5

                # 负责人组没有 primary_community_id，只能靠本人成员关系进入当前管理范围。
                owner_group = Group(
                    tenant_id=tenant_id,
                    primary_community_id=None,
                    name="负责人组（无小区）",
                    default_role_id=owner_role.id,
                    status="active",
                )
                session.add(owner_group)
                await session.flush()
                session.add(
                    GroupMember(
                        tenant_id=tenant_id,
                        group_id=owner_group.id,
                        user_id=owner_user_id,
                        role_id=owner_role.id,
                        data_scope_type="TENANT_ALL",
                        data_scope_json={},
                        status="active",
                    )
                )
                await session.flush()
                owner_group_members = await gateway.list_members(
                    actor=actor,
                    cursor=None,
                    page_size=20,
                    query=None,
                    status=None,
                    group_id=owner_group.id,
                )
                assert [member.display_name for member in owner_group_members.items] == ["周岚"]
                owner_group_target = GroupMember(
                    tenant_id=tenant_id,
                    group_id=owner_group.id,
                    user_id=target.id,
                    role_id=cleaner_role.id,
                    data_scope_type="COMMUNITY_SET",
                    data_scope_json={"community_ids": [str(community_id)]},
                    status="active",
                )
                session.add(owner_group_target)
                await session.flush()
                owner_group_permissions = await gateway.get_permissions(
                    actor=actor,
                    membership_id=owner_group_target.id,
                )
                assert owner_group_permissions.role_code == "SECURITY_CLEANER"
                owner_group_buildings = await gateway.list_buildings(
                    actor=actor,
                    membership_id=owner_group_target.id,
                    cursor=None,
                    page_size=20,
                    query=None,
                    selected_only=False,
                )
                assert owner_group_buildings.items == []
                group_options = await gateway.list_groups(
                    actor=actor,
                    cursor=None,
                    page_size=20,
                    query=None,
                )
                assert "负责人组（无小区）" in {item.name for item in group_options.items}

                payload = UpdateMemberRequest(
                    version=target_member.version,
                    role_code="MANAGER",
                    data_scope_type="COMMUNITY_SET",
                    community_ids=[community_id],
                    status="suspended",
                    reason="员工岗位调整并暂停访问",
                )
                idempotency_key = uuid4()
                updated = await gateway.update_member(
                    actor=actor,
                    membership_id=target_member_id,
                    payload=payload,
                    idempotency_key=idempotency_key,
                    request_id="member-gateway-test",
                    now=now,
                )
                replay = await gateway.update_member(
                    actor=actor,
                    membership_id=target_member_id,
                    payload=payload,
                    idempotency_key=idempotency_key,
                    request_id="member-gateway-test-replay",
                    now=now,
                )
                assert updated.role_code == "MANAGER"
                assert updated.status == "suspended"
                assert updated.version == 2
                assert replay.idempotency_replayed is True
                assert (await session.get(Session, target_session_id)).status == "revoked"  # type: ignore[union-attr]
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(AuditLog)
                        .where(
                            AuditLog.tenant_id == tenant_id,
                            AuditLog.action == "member.update",
                        )
                    )
                    == 1
                )
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(OutboxEvent)
                        .where(
                            OutboxEvent.tenant_id == tenant_id,
                            OutboxEvent.event_type == "group_member.updated",
                        )
                    )
                    == 1
                )

                with pytest.raises(MemberPermissionError):
                    await gateway.update_member(
                        actor=actor,
                        membership_id=owner_member_id,
                        payload=UpdateMemberRequest(
                            version=owner_member.version,
                            role_code="MANAGER",
                            data_scope_type="TENANT_ALL",
                            status="active",
                            reason="不允许修改负责人",
                        ),
                        idempotency_key=uuid4(),
                        request_id="member-owner-protection",
                        now=now,
                    )
                await session.close()
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_member_building_and_self_scopes_are_server_validated() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for member scope checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_role = await session.scalar(
                    select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
                )
                clerk_role = await session.scalar(
                    select(Role).where(Role.code == "CLERK", Role.is_system.is_(True))
                )
                resident_role = await session.scalar(
                    select(Role).where(Role.code == "RESIDENT", Role.is_system.is_(True))
                )
                assert owner_role is not None and clerk_role is not None
                assert resident_role is not None

                owner = UserProfile(
                    id=uuid4(),
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"scope-owner",
                    nickname="秦知远",
                    status="active",
                )
                target = UserProfile(
                    id=uuid4(),
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"scope-target",
                    nickname="陆闻溪",
                    status="active",
                )
                session.add_all([owner, target])
                await session.flush()
                tenant = Tenant(
                    id=uuid4(),
                    name="范围校验物业",
                    owner_user_id=owner.id,
                    status="active",
                )
                session.add(tenant)
                await session.flush()
                community = Community(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    name="范围校验小区",
                    status="active",
                )
                other_community = Community(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    name="其他小区",
                    status="active",
                )
                session.add_all([community, other_community])
                await session.flush()
                group = Group(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    primary_community_id=community.id,
                    name="范围协作组",
                    default_role_id=clerk_role.id,
                    status="active",
                )
                session.add(group)
                await session.flush()
                owner_member = GroupMember(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    group_id=group.id,
                    user_id=owner.id,
                    role_id=owner_role.id,
                    data_scope_type="TENANT_ALL",
                    data_scope_json={},
                    status="active",
                )
                target_member = GroupMember(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    group_id=group.id,
                    user_id=target.id,
                    role_id=clerk_role.id,
                    data_scope_type="COMMUNITY_SET",
                    data_scope_json={"community_ids": [str(community.id)]},
                    status="active",
                )
                session.add_all([owner_member, target_member])
                await session.flush()
                building = Building(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="1号楼",
                    unit_count=1,
                    start_floor=1,
                    highest_floor=1,
                    rooms_per_floor=1,
                    status="active",
                )
                other_building = Building(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=other_community.id,
                    name="跨小区楼栋",
                    unit_count=1,
                    start_floor=1,
                    highest_floor=1,
                    rooms_per_floor=1,
                    status="active",
                )
                session.add_all([building, other_building])
                await session.flush()
                actor = MemberActorScope(
                    user_id=owner.id,
                    member_id=owner_member.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                )
                tenant_id = tenant.id
                community_id = community.id
                building_id = building.id
                target_user_id = target.id
                target_member_id = target_member.id
                owner_member_id = owner_member.id
                gateway = PostgresMemberGateway(session)

                building_page = await gateway.list_buildings(
                    actor=actor,
                    membership_id=target_member_id,
                    cursor=None,
                    page_size=20,
                    query=None,
                    selected_only=False,
                )
                assert [item.id for item in building_page.items] == [building.id]
                assert building_page.items[0].selected is False

                updated = await gateway.update_member(
                    actor=actor,
                    membership_id=target_member_id,
                    payload=UpdateMemberRequest(
                        version=target_member.version,
                        role_code="CLERK",
                        data_scope_type="BUILDING_SET",
                        building_ids=[building_id],
                        status="active",
                        reason="限定负责 1号楼",
                    ),
                    idempotency_key=uuid4(),
                    request_id="member-building-scope",
                    now=now,
                )
                assert updated.building_ids == [building_id]
                selected_buildings = await gateway.list_buildings(
                    actor=actor,
                    membership_id=target_member_id,
                    cursor=None,
                    page_size=20,
                    query=None,
                    selected_only=True,
                )
                assert [item.id for item in selected_buildings.items] == [building_id]
                assert selected_buildings.items[0].selected is True

                with pytest.raises(Exception, match="building scope"):
                    await gateway.update_member(
                        actor=actor,
                        membership_id=target_member_id,
                        payload=UpdateMemberRequest(
                            version=updated.version,
                            role_code="CLERK",
                            data_scope_type="BUILDING_SET",
                            building_ids=[other_building.id],
                            status="active",
                            reason="尝试跨小区楼栋",
                        ),
                        idempotency_key=uuid4(),
                        request_id="member-building-cross-community",
                        now=now,
                    )

                subject = Subject(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    subject_type="individual",
                    individual_name="陆闻溪",
                    organization_name=None,
                    status="active",
                )
                session.add(subject)
                await session.flush()
                user_subject = UserSubjectBinding(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    user_id=target_user_id,
                    subject_id=subject.id,
                    source="admin",
                    reviewed_by_member_id=owner_member_id,
                    status="active",
                )
                unit = BuildingUnit(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_id=building_id,
                    unit_no=1,
                    name="1单元",
                    sort_order=1,
                    status="active",
                )
                floor = BuildingFloor(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_id=building_id,
                    unit_id=unit.id,
                    floor_no=1,
                    floor_label="1F",
                    usage="residential",
                    sort_order=1,
                    status="active",
                )
                room = Room(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_id=building_id,
                    unit_id=unit.id,
                    floor_no=1,
                    room_no="101",
                    display_name="1-101",
                    position_order=1,
                    status="active",
                )
                session.add_all([user_subject, unit])
                await session.flush()
                session.add(floor)
                await session.flush()
                session.add(room)
                await session.flush()
                session.add(
                    RoomSubjectBinding(
                        id=uuid4(),
                        tenant_id=tenant_id,
                        community_id=community_id,
                        room_id=room.id,
                        subject_id=subject.id,
                        relation_type="primary_owner",
                        source="manual",
                        reviewed_by_member_id=owner_member_id,
                        started_at=now,
                        status="active",
                    )
                )
                await session.flush()

                refreshed_target = await session.get(GroupMember, target_member_id)
                assert refreshed_target is not None
                self_updated = await gateway.update_member(
                    actor=actor,
                    membership_id=refreshed_target.id,
                    payload=UpdateMemberRequest(
                        version=refreshed_target.version,
                        role_code="RESIDENT",
                        data_scope_type="SELF",
                        status="active",
                        reason="切换为本人资产范围",
                    ),
                    idempotency_key=uuid4(),
                    request_id="member-self-scope",
                    now=now,
                )
                assert self_updated.role_code == "RESIDENT"
                assert self_updated.data_scope_type == "SELF"
                assert self_updated.community_ids == []
                assert self_updated.building_ids == []
                stored_target = await session.get(GroupMember, target_member_id)
                assert stored_target is not None and stored_target.data_scope_json == {}

                await session.close()
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_member_update_rejects_scope_escalation_and_scopes_session_revocation() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for member scope checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_role = await setup.scalar(
                    select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
                )
                cleaner_role = await setup.scalar(
                    select(Role).where(Role.code == "SECURITY_CLEANER", Role.is_system.is_(True))
                )
                assert owner_role is not None and cleaner_role is not None

                tenant_owner = UserProfile(
                    id=uuid4(),
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"scope-escalation-owner",
                    nickname="虚构租户负责人",
                    status="active",
                )
                manager = UserProfile(
                    id=uuid4(),
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"scope-escalation-manager",
                    nickname="虚构授权管理员",
                    status="active",
                )
                target = UserProfile(
                    id=uuid4(),
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"scope-escalation-target",
                    nickname="虚构被调整成员",
                    status="active",
                )
                setup.add_all([tenant_owner, manager, target])
                await setup.flush()

                tenant = Tenant(
                    id=uuid4(),
                    name="虚构越权校验物业",
                    owner_user_id=tenant_owner.id,
                    status="active",
                )
                other_tenant = Tenant(
                    id=uuid4(),
                    name="虚构跨租户物业",
                    owner_user_id=tenant_owner.id,
                    status="active",
                )
                setup.add_all([tenant, other_tenant])
                await setup.flush()
                community = Community(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    name="虚构越权校验小区",
                    status="active",
                )
                other_community = Community(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    name="虚构其他小区",
                    status="active",
                )
                cross_tenant_community = Community(
                    id=uuid4(),
                    tenant_id=other_tenant.id,
                    name="虚构跨租户小区",
                    status="active",
                )
                setup.add_all([community, other_community, cross_tenant_community])
                await setup.flush()

                group = Group(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    primary_community_id=community.id,
                    name="虚构授权协作组",
                    default_role_id=cleaner_role.id,
                    created_by_user_id=manager.id,
                    status="active",
                )
                setup.add(group)
                await setup.flush()

                allowed_building = Building(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="授权1号楼",
                    unit_count=1,
                    start_floor=1,
                    highest_floor=1,
                    rooms_per_floor=1,
                    status="active",
                )
                denied_building = Building(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="越权2号楼",
                    unit_count=1,
                    start_floor=1,
                    highest_floor=1,
                    rooms_per_floor=1,
                    status="active",
                )
                setup.add_all([allowed_building, denied_building])
                await setup.flush()

                manager_member = GroupMember(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    group_id=group.id,
                    user_id=manager.id,
                    role_id=cleaner_role.id,
                    data_scope_type="BUILDING_SET",
                    data_scope_json={"building_ids": [str(allowed_building.id)]},
                    status="active",
                )
                target_member = GroupMember(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    group_id=group.id,
                    user_id=target.id,
                    role_id=cleaner_role.id,
                    data_scope_type="COMMUNITY_SET",
                    data_scope_json={"community_ids": [str(community.id)]},
                    status="active",
                )
                sensitive_role = Role(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    code=f"DELEGATE_{uuid4().hex[:6].upper()}",
                    name=f"虚构敏感角色{uuid4().hex[:4]}",
                    is_system=False,
                )
                setup.add_all([manager_member, target_member, sensitive_role])
                await setup.flush()
                setup.add(
                    RolePermission(
                        role_id=sensitive_role.id,
                        permission_code="member.manage",
                        allowed=True,
                    )
                )
                await setup.flush()

                target_session = Session(
                    id=uuid4(),
                    user_id=target.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    access_token_hash=uuid4().hex * 2,
                    refresh_token_hash=uuid4().hex * 2,
                    status="active",
                    issued_at=now,
                    expires_at=now + timedelta(minutes=15),
                    refresh_expires_at=now + timedelta(days=7),
                )
                target_session_other_community = Session(
                    id=uuid4(),
                    user_id=target.id,
                    tenant_id=tenant.id,
                    community_id=other_community.id,
                    access_token_hash=uuid4().hex * 2,
                    refresh_token_hash=uuid4().hex * 2,
                    status="active",
                    issued_at=now,
                    expires_at=now + timedelta(minutes=15),
                    refresh_expires_at=now + timedelta(days=7),
                )
                cross_tenant_session = Session(
                    id=uuid4(),
                    user_id=target.id,
                    tenant_id=other_tenant.id,
                    community_id=cross_tenant_community.id,
                    access_token_hash=uuid4().hex * 2,
                    refresh_token_hash=uuid4().hex * 2,
                    status="active",
                    issued_at=now,
                    expires_at=now + timedelta(minutes=15),
                    refresh_expires_at=now + timedelta(days=7),
                )
                setup.add_all(
                    [target_session, target_session_other_community, cross_tenant_session]
                )
                await setup.commit()
                await setup.close()

                actor = MemberActorScope(
                    user_id=manager.id,
                    member_id=manager_member.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    permissions=frozenset({"member.manage"}),
                    resource_scope=ResourceScope(building_ids=frozenset({allowed_building.id})),
                )

                def operation_session() -> AsyncSession:
                    return AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    )

                async def current_member_version() -> int:
                    async with operation_session() as probe:
                        stored = await probe.get(GroupMember, target_member.id)
                        assert stored is not None
                        return stored.version

                failed_payloads = (
                    (
                        MemberPermissionError,
                        UpdateMemberRequest(
                            version=1,
                            role_code="SECURITY_CLEANER",
                            data_scope_type="TENANT_ALL",
                            status="active",
                            reason="尝试授予全域范围",
                        ),
                        "member-escalation-tenant-all",
                    ),
                    (
                        MemberPermissionError,
                        UpdateMemberRequest(
                            version=1,
                            role_code="SECURITY_CLEANER",
                            data_scope_type="COMMUNITY_SET",
                            community_ids=[other_community.id],
                            status="active",
                            reason="尝试授予不可见小区",
                        ),
                        "member-escalation-other-community",
                    ),
                    (
                        MemberScopeInvalidError,
                        UpdateMemberRequest(
                            version=1,
                            role_code="SECURITY_CLEANER",
                            data_scope_type="BUILDING_SET",
                            building_ids=[denied_building.id],
                            status="active",
                            reason="尝试授予范围外楼栋",
                        ),
                        "member-escalation-other-building",
                    ),
                    (
                        MemberPermissionError,
                        UpdateMemberRequest(
                            version=1,
                            role_code=sensitive_role.code,
                            data_scope_type="COMMUNITY_SET",
                            community_ids=[community.id],
                            status="active",
                            reason="尝试授予成员管理角色",
                        ),
                        "member-escalation-sensitive-role",
                    ),
                )
                for expected_error, payload, request_id in failed_payloads:
                    payload.version = await current_member_version()
                    async with operation_session() as operation:
                        with pytest.raises(expected_error):
                            await PostgresMemberGateway(operation).update_member(
                                actor=actor,
                                membership_id=target_member.id,
                                payload=payload,
                                idempotency_key=uuid4(),
                                request_id=request_id,
                                now=now,
                            )

                async with operation_session() as operation:
                    updated = await PostgresMemberGateway(operation).update_member(
                        actor=actor,
                        membership_id=target_member.id,
                        payload=UpdateMemberRequest(
                            version=await current_member_version(),
                            role_code="SECURITY_CLEANER",
                            data_scope_type="BUILDING_SET",
                            building_ids=[allowed_building.id],
                            status="active",
                            reason="限定操作者可见楼栋",
                        ),
                        idempotency_key=uuid4(),
                        request_id="member-scoped-update",
                        now=now,
                    )
                assert updated.building_ids == [allowed_building.id]

                async with operation_session() as probe:
                    assert (await probe.get(Session, target_session.id)).status == "revoked"  # type: ignore[union-attr]
                    assert (
                        await probe.get(Session, target_session_other_community.id)
                    ).status == "active"  # type: ignore[union-attr]
                    assert (await probe.get(Session, cross_tenant_session.id)).status == "active"  # type: ignore[union-attr]

                fresh_session = Session(
                    id=uuid4(),
                    user_id=target.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    access_token_hash=uuid4().hex * 2,
                    refresh_token_hash=uuid4().hex * 2,
                    status="active",
                    issued_at=now,
                    expires_at=now + timedelta(minutes=15),
                    refresh_expires_at=now + timedelta(days=7),
                )
                async with operation_session() as operation:
                    operation.add(fresh_session)
                    await operation.flush()
                    permissions = await PostgresMemberGateway(operation).update_permissions(
                        actor=actor,
                        membership_id=target_member.id,
                        payload=UpdateMemberPermissionsRequest(
                            version=updated.version,
                            overrides={"member.manage": True},
                            reason="授予成员管理覆盖",
                        ),
                        idempotency_key=uuid4(),
                        request_id="member-permission-override",
                        now=now,
                    )
                assert permissions.overrides == {"member.manage": True}

                async with operation_session() as probe:
                    assert (await probe.get(Session, fresh_session.id)).status == "revoked"  # type: ignore[union-attr]
                    assert (await probe.get(Session, cross_tenant_session.id)).status == "active"  # type: ignore[union-attr]
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
