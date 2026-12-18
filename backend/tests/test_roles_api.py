import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_session_token_manager
from app.domains.identity.security import SessionTokenManager
from app.infrastructure.database import get_session
from app.main import create_app
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Permission,
    Role,
    RolePermission,
    Session,
    Tenant,
    UserProfile,
)
from app.models.workspace_persistence import Plan, Subscription


async def _user(session: AsyncSession, nickname: str) -> UserProfile:
    user = UserProfile(
        id=uuid4(),
        wechat_openid_hash=uuid4().hex * 2,
        wechat_openid_ciphertext=f"roles-api-{nickname}".encode(),
        nickname=nickname,
        status="active",
    )
    session.add(user)
    await session.flush()
    return user


async def _tenant_scope(
    session: AsyncSession,
    *,
    owner: UserProfile,
    plan: Plan,
    now: datetime,
    label: str,
) -> tuple[Tenant, Community, Group, GroupMember]:
    owner_role = await session.scalar(
        select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
    )
    assert owner_role is not None
    tenant = Tenant(
        id=uuid4(),
        name=f"{label}物业",
        owner_user_id=owner.id,
        status="active",
    )
    session.add(tenant)
    await session.flush()
    community = Community(
        id=uuid4(),
        tenant_id=tenant.id,
        name=f"{label}小区",
        status="active",
    )
    session.add(community)
    await session.flush()
    group = Group(
        id=uuid4(),
        tenant_id=tenant.id,
        primary_community_id=community.id,
        name=f"{label}协作组",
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


async def _auth_headers(
    session: AsyncSession,
    *,
    manager: SessionTokenManager,
    user_id,
    tenant_id,
    community_id,
    now: datetime,
) -> dict[str, str]:
    tokens = manager.issue(now)
    session.add(
        Session(
            id=uuid4(),
            user_id=user_id,
            tenant_id=tenant_id,
            community_id=community_id,
            access_token_hash=manager.hash_token(tokens.access_token),
            refresh_token_hash=manager.hash_token(tokens.refresh_token),
            status="active",
            issued_at=tokens.issued_at,
            expires_at=tokens.expires_at,
            refresh_expires_at=tokens.refresh_expires_at,
        )
    )
    await session.flush()
    return {"Authorization": f"Bearer {tokens.access_token.get_secret_value()}"}


@pytest.mark.anyio
async def test_roles_api_enforces_entitlement_owner_and_tenant_boundaries() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for roles API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("roles-api-session-hash-key-at-least-32-bytes")
    )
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
                professional = await setup.scalar(select(Plan).where(Plan.code == "PROFESSIONAL"))
                basic = await setup.scalar(select(Plan).where(Plan.code == "BASIC"))
                owner_role = await setup.scalar(
                    select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
                )
                assert professional is not None and basic is not None and owner_role is not None

                owner = await _user(setup, "周聿安")
                basic_owner = await _user(setup, "宋知遥")
                delegate = await _user(setup, "季明澈")
                other_owner = await _user(setup, "温予川")
                pro_tenant, pro_community, pro_group, _ = await _tenant_scope(
                    setup,
                    owner=owner,
                    plan=professional,
                    now=now,
                    label="专业版",
                )
                basic_tenant, basic_community, _, _ = await _tenant_scope(
                    setup,
                    owner=basic_owner,
                    plan=basic,
                    now=now,
                    label="基础版",
                )
                other_tenant, other_community, _, _ = await _tenant_scope(
                    setup,
                    owner=other_owner,
                    plan=professional,
                    now=now,
                    label="其他租户",
                )
                delegate_role = Role(
                    id=uuid4(),
                    tenant_id=pro_tenant.id,
                    code=f"CUSTOM_{uuid4().hex[:16].upper()}",
                    name="授权管理员",
                    is_system=False,
                )
                other_role = Role(
                    id=uuid4(),
                    tenant_id=other_tenant.id,
                    code=f"CUSTOM_{uuid4().hex[:16].upper()}",
                    name="其他物业角色",
                    is_system=False,
                )
                setup.add_all([delegate_role, other_role])
                await setup.flush()
                setup.add(
                    RolePermission(
                        role_id=delegate_role.id,
                        permission_code="member.manage",
                        allowed=True,
                    )
                )
                setup.add(
                    GroupMember(
                        id=uuid4(),
                        tenant_id=pro_tenant.id,
                        group_id=pro_group.id,
                        user_id=delegate.id,
                        role_id=delegate_role.id,
                        data_scope_type="TENANT_ALL",
                        data_scope_json={},
                        status="active",
                    )
                )
                owner_headers = await _auth_headers(
                    setup,
                    manager=manager,
                    user_id=owner.id,
                    tenant_id=pro_tenant.id,
                    community_id=pro_community.id,
                    now=now,
                )
                basic_headers = await _auth_headers(
                    setup,
                    manager=manager,
                    user_id=basic_owner.id,
                    tenant_id=basic_tenant.id,
                    community_id=basic_community.id,
                    now=now,
                )
                delegate_headers = await _auth_headers(
                    setup,
                    manager=manager,
                    user_id=delegate.id,
                    tenant_id=pro_tenant.id,
                    community_id=pro_community.id,
                    now=now,
                )
                permission_codes = list(
                    await setup.scalars(select(Permission.code).order_by(Permission.code))
                )
                permission_map = {
                    code: code in {"building.read", "building.write"} for code in permission_codes
                }
                owner_role_id = owner_role.id
                other_role_id = other_role.id
                await setup.commit()
                await setup.close()

                app = create_app()

                async def session_override():
                    async with AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    ) as session:
                        yield session

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_session_token_manager] = lambda: manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    listing = await client.get("/api/v1/roles", headers=owner_headers)
                    assert listing.status_code == 200
                    assert len(listing.json()["data"]["permissions"]) == 17

                    basic_listing = await client.get("/api/v1/roles", headers=basic_headers)
                    assert basic_listing.status_code == 403
                    assert basic_listing.json()["error"]["code"] == "ENTITLEMENT_REQUIRED"

                    delegated_listing = await client.get("/api/v1/roles", headers=delegate_headers)
                    assert delegated_listing.status_code == 403
                    assert delegated_listing.json()["error"]["code"] == "PERMISSION_DENIED"

                    create_key = str(uuid4())
                    created = await client.post(
                        "/api/v1/roles",
                        headers={**owner_headers, "Idempotency-Key": create_key},
                        json={
                            "name": "楼栋协管",
                            "permissions": permission_map,
                            "reason": "创建限定岗位",
                        },
                    )
                    replay = await client.post(
                        "/api/v1/roles",
                        headers={**owner_headers, "Idempotency-Key": create_key},
                        json={
                            "name": "楼栋协管",
                            "permissions": permission_map,
                            "reason": "创建限定岗位",
                        },
                    )
                    assert created.status_code == 201
                    assert replay.status_code == 201
                    assert replay.json()["data"]["idempotency_replayed"] is True

                    system_patch = await client.patch(
                        f"/api/v1/roles/{owner_role_id}",
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={
                            "expected_version": 1,
                            "name": "修改负责人",
                            "permissions": permission_map,
                            "reason": "验证系统角色保护",
                        },
                    )
                    assert system_patch.status_code == 403
                    assert system_patch.json()["error"]["code"] == "PERMISSION_DENIED"

                    cross_tenant = await client.patch(
                        f"/api/v1/roles/{other_role_id}",
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={
                            "expected_version": 1,
                            "name": "跨租户修改",
                            "permissions": permission_map,
                            "reason": "验证租户隔离",
                        },
                    )
                    assert cross_tenant.status_code == 404
                    assert cross_tenant.json()["error"]["code"] == "RESOURCE_NOT_FOUND"

                app.dependency_overrides.clear()
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
