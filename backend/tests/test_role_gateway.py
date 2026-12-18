import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.domains.organization.postgres_role_gateway import (
    PostgresRoleGateway,
    RoleActorScope,
    RoleDuplicateNameError,
    RoleEntitlementRequiredError,
    RoleProtectedError,
    RoleReferencedError,
    RoleVersionConflictError,
)
from app.domains.organization.role_schemas import (
    CopyRoleRequest,
    CreateRoleRequest,
    DeactivateRoleRequest,
    UpdateRoleRequest,
)
from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Permission,
    Role,
    Session,
    Tenant,
    UserProfile,
)
from app.models.workspace_persistence import Plan, Subscription


async def _create_user(session: AsyncSession, *, nickname: str) -> UserProfile:
    user = UserProfile(
        id=uuid4(),
        wechat_openid_hash=uuid4().hex * 2,
        wechat_openid_ciphertext=f"encrypted-{nickname}".encode(),
        nickname=nickname,
        status="active",
    )
    session.add(user)
    await session.flush()
    return user


async def _create_tenant_scope(
    session: AsyncSession,
    *,
    owner: UserProfile,
    plan: Plan,
    now: datetime,
    suffix: str,
) -> tuple[Tenant, Community, Group, GroupMember]:
    owner_role = await session.scalar(
        select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
    )
    assert owner_role is not None
    tenant = Tenant(
        id=uuid4(),
        name=f"Night 11 {suffix}物业",
        owner_user_id=owner.id,
        status="active",
    )
    session.add(tenant)
    await session.flush()
    community = Community(
        id=uuid4(),
        tenant_id=tenant.id,
        name=f"{suffix}小区",
        status="active",
    )
    session.add(community)
    await session.flush()
    group = Group(
        id=uuid4(),
        tenant_id=tenant.id,
        primary_community_id=community.id,
        name=f"{suffix}协作组",
        status="active",
    )
    session.add(group)
    await session.flush()
    member = GroupMember(
        id=uuid4(),
        tenant_id=tenant.id,
        group_id=group.id,
        user_id=owner.id,
        role_id=owner_role.id,
        data_scope_type="TENANT_ALL",
        data_scope_json={},
        status="active",
    )
    subscription = Subscription(
        id=uuid4(),
        tenant_id=tenant.id,
        plan_id=plan.id,
        status="active",
        source="admin",
        starts_at=now - timedelta(days=1),
        ends_at=now + timedelta(days=365),
        entitlement_snapshot_json=dict(plan.entitlements_json),
    )
    session.add_all([member, subscription])
    await session.flush()
    return tenant, community, group, member


@pytest.mark.anyio
async def test_role_gateway_crud_governance_entitlement_and_protection() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for role gateway checks")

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
                professional = await session.scalar(select(Plan).where(Plan.code == "PROFESSIONAL"))
                basic = await session.scalar(select(Plan).where(Plan.code == "BASIC"))
                clerk_role = await session.scalar(
                    select(Role).where(Role.code == "CLERK", Role.is_system.is_(True))
                )
                owner_role = await session.scalar(
                    select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
                )
                assert professional is not None and basic is not None
                assert clerk_role is not None and owner_role is not None
                clerk_role_id = clerk_role.id
                owner_role_id = owner_role.id

                owner = await _create_user(session, nickname="顾知衡")
                basic_owner = await _create_user(session, nickname="沈言初")
                target = await _create_user(session, nickname="许闻舟")
                tenant, community, group, owner_member = await _create_tenant_scope(
                    session,
                    owner=owner,
                    plan=professional,
                    now=now,
                    suffix="专业版",
                )
                basic_tenant, basic_community, _, basic_member = await _create_tenant_scope(
                    session,
                    owner=basic_owner,
                    plan=basic,
                    now=now,
                    suffix="基础版",
                )
                actor = RoleActorScope(
                    user_id=owner.id,
                    member_id=owner_member.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                )
                tenant_id = tenant.id
                community_id = community.id
                group_id = group.id
                target_user_id = target.id
                basic_actor = RoleActorScope(
                    user_id=basic_owner.id,
                    member_id=basic_member.id,
                    tenant_id=basic_tenant.id,
                    community_id=basic_community.id,
                )
                permissions = list(
                    await session.scalars(select(Permission).order_by(Permission.code))
                )
                permission_map = {
                    permission.code: permission.code
                    in {"building.read", "building.write", "statistics.read"}
                    for permission in permissions
                }
                gateway = PostgresRoleGateway(session)

                overview = await gateway.overview(actor=actor, now=now)
                assert len(overview.permissions) == 17
                assert any(
                    role.code == "OWNER" and not role.can_copy for role in overview.system_roles
                )

                with pytest.raises(RoleEntitlementRequiredError):
                    await gateway.overview(actor=basic_actor, now=now)

                created_key = uuid4()
                created = await gateway.create(
                    actor=actor,
                    payload=CreateRoleRequest(
                        name="楼栋协管",
                        reason="建立限定楼栋岗位",
                        permissions=permission_map,
                    ),
                    idempotency_key=created_key,
                    request_id="night11-role-create",
                    now=now,
                )
                replay = await gateway.create(
                    actor=actor,
                    payload=CreateRoleRequest(
                        name="楼栋协管",
                        reason="建立限定楼栋岗位",
                        permissions=permission_map,
                    ),
                    idempotency_key=created_key,
                    request_id="night11-role-create-replay",
                    now=now,
                )
                assert created.code.startswith("CUSTOM_")
                assert created.permission_count == 3
                assert replay.role_id == created.role_id
                assert replay.idempotency_replayed is True

                with pytest.raises(RoleDuplicateNameError):
                    await gateway.create(
                        actor=actor,
                        payload=CreateRoleRequest(
                            name="楼栋协管",
                            reason="验证同名冲突",
                            permissions=permission_map,
                        ),
                        idempotency_key=uuid4(),
                        request_id="night11-role-duplicate",
                        now=now,
                    )

                copied = await gateway.copy(
                    actor=actor,
                    source_role_id=clerk_role_id,
                    payload=CopyRoleRequest(name="前台协作", reason="复制文员权限模板"),
                    idempotency_key=uuid4(),
                    request_id="night11-role-copy",
                    now=now,
                )
                assert copied.permission_count > 0

                with pytest.raises(RoleProtectedError):
                    await gateway.copy(
                        actor=actor,
                        source_role_id=owner_role_id,
                        payload=CopyRoleRequest(name="所有权副本", reason="验证负责人保护"),
                        idempotency_key=uuid4(),
                        request_id="night11-role-owner-copy",
                        now=now,
                    )

                target_member = GroupMember(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    group_id=group_id,
                    user_id=target_user_id,
                    role_id=created.role_id,
                    data_scope_type="TENANT_ALL",
                    data_scope_json={},
                    status="active",
                )
                target_session = Session(
                    id=uuid4(),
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
                target_member_id = target_member.id
                target_session_id = target_session.id
                session.add_all([target_member, target_session])
                await session.flush()

                updated_map = dict(permission_map)
                updated_map["export.execute"] = True
                updated = await gateway.update(
                    actor=actor,
                    role_id=created.role_id,
                    payload=UpdateRoleRequest(
                        expected_version=created.version,
                        name="楼栋运营协管",
                        reason="增加受控导出权限",
                        permissions=updated_map,
                    ),
                    idempotency_key=uuid4(),
                    request_id="night11-role-update",
                    now=now,
                )
                assert updated.version == created.version + 1
                assert updated.active_member_count == 1
                assert (await session.get(Session, target_session_id)).status == "revoked"  # type: ignore[union-attr]

                with pytest.raises(RoleVersionConflictError):
                    await gateway.update(
                        actor=actor,
                        role_id=created.role_id,
                        payload=UpdateRoleRequest(
                            expected_version=created.version,
                            name="旧版本写入",
                            reason="验证乐观锁",
                            permissions=updated_map,
                        ),
                        idempotency_key=uuid4(),
                        request_id="night11-role-stale",
                        now=now,
                    )

                with pytest.raises(RoleReferencedError):
                    await gateway.deactivate(
                        actor=actor,
                        role_id=created.role_id,
                        payload=DeactivateRoleRequest(
                            expected_version=updated.version,
                            reason="验证引用保护",
                        ),
                        idempotency_key=uuid4(),
                        request_id="night11-role-referenced",
                        now=now,
                    )

                current_target_member = await session.get(GroupMember, target_member_id)
                assert current_target_member is not None
                current_target_member.status = "removed"
                current_target_member.left_at = now
                await session.flush()
                deactivated = await gateway.deactivate(
                    actor=actor,
                    role_id=created.role_id,
                    payload=DeactivateRoleRequest(
                        expected_version=updated.version,
                        reason="岗位已不再使用",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night11-role-deactivate",
                    now=now,
                )
                assert deactivated.deactivated is True

                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(AuditLog)
                        .where(AuditLog.tenant_id == tenant_id, AuditLog.action.like("role.%"))
                    )
                    == 4
                )
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(OutboxEvent)
                        .where(
                            OutboxEvent.tenant_id == tenant_id,
                            OutboxEvent.event_type.like("role.%"),
                        )
                    )
                    == 4
                )

                await session.close()
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
