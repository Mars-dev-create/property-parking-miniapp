import logging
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
    Role,
    Session,
    Tenant,
    UserProfile,
)
from app.models.workspace_persistence import Plan, Subscription

from .test_parking_api import _create_actor


@pytest.mark.anyio
async def test_expired_subscription_allows_reads_but_denies_writes_before_rbac(caplog) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for authorization entitlement API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("authorization-entitlement-session-key-at-least-32-bytes")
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
                owner_role = await setup.scalar(
                    select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
                )
                professional = await setup.scalar(select(Plan).where(Plan.code == "PROFESSIONAL"))
                assert owner_role is not None and professional is not None

                user = UserProfile(
                    id=uuid4(),
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"authorization-entitlement-user",
                    nickname="到期套餐负责人",
                    status="active",
                )
                setup.add(user)
                await setup.flush()
                tenant = Tenant(
                    id=uuid4(),
                    name="到期套餐验收物业",
                    owner_user_id=user.id,
                    status="active",
                )
                setup.add(tenant)
                await setup.flush()
                community = Community(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    name="到期套餐验收小区",
                    status="active",
                )
                setup.add(community)
                await setup.flush()
                group = Group(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    primary_community_id=community.id,
                    name="到期套餐验收组",
                    status="active",
                )
                setup.add(group)
                await setup.flush()
                setup.add(
                    GroupMember(
                        id=uuid4(),
                        tenant_id=tenant.id,
                        group_id=group.id,
                        user_id=user.id,
                        role_id=owner_role.id,
                        data_scope_type="TENANT_ALL",
                        data_scope_json={},
                        status="active",
                    )
                )
                setup.add(
                    Subscription(
                        id=uuid4(),
                        tenant_id=tenant.id,
                        plan_id=professional.id,
                        status="expired",
                        source="admin",
                        starts_at=now - timedelta(days=365),
                        ends_at=now - timedelta(days=1),
                        entitlement_snapshot_json=dict(professional.entitlements_json),
                    )
                )
                tokens = manager.issue(now)
                setup.add(
                    Session(
                        id=uuid4(),
                        user_id=user.id,
                        tenant_id=tenant.id,
                        community_id=community.id,
                        access_token_hash=manager.hash_token(tokens.access_token),
                        refresh_token_hash=manager.hash_token(tokens.refresh_token),
                        status="active",
                        issued_at=tokens.issued_at,
                        expires_at=tokens.expires_at,
                        refresh_expires_at=tokens.refresh_expires_at,
                    )
                )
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
                headers = {
                    "Authorization": f"Bearer {tokens.access_token.get_secret_value()}",
                    "X-Request-ID": "night12-entitlement-denial",
                }
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    listing = await client.get("/api/v1/buildings", headers=headers)
                    assert listing.status_code == 200

                    with caplog.at_level(logging.WARNING, logger="app.domains.authorization"):
                        preview = await client.post(
                            "/api/v1/buildings/actions/preview",
                            headers=headers,
                            json={
                                "name": "到期后不可创建",
                                "start_floor": 1,
                                "highest_floor": 1,
                                "default_rooms_per_floor": 1,
                                "numbering_style": "floor_dash_sequence",
                                "skipped_floors": [],
                                "units": [{"unit_no": 1, "name": "1单元"}],
                                "floor_overrides": [],
                            },
                        )
                    assert preview.status_code == 403
                    payload = preview.json()["error"]
                    assert payload["code"] == "ENTITLEMENT_REQUIRED"
                    assert payload["details"] == {
                        "authorization_stage": "entitlement",
                        "permission_code": "building.write",
                        "reason": "entitlement_write_required",
                        "entitlement_code": "building.enabled",
                    }
                    assert "request_id=night12-entitlement-denial" in caplog.text
                    assert f"user_id={user.id}" in caplog.text
                    assert "permission_code=building.write" in caplog.text
                    assert "authorization_stage=entitlement" in caplog.text
                    assert "reason_code=entitlement_write_required" in caplog.text
                    assert tokens.access_token.get_secret_value() not in caplog.text
                    assert "到期后不可创建" not in caplog.text

                app.dependency_overrides.clear()
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_groups_api_requires_custom_rbac_entitlement() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for group entitlement API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("group-entitlement-session-key-at-least-32-bytes")
    )
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                basic_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="BASIC",
                    label="基础版群组负责人",
                )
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
                    response = await client.get("/api/v1/groups", headers=basic_auth)
                    assert response.status_code == 403
                    error = response.json()["error"]
                    assert error["code"] == "ENTITLEMENT_REQUIRED"
                    assert error["details"] == {
                        "authorization_stage": "entitlement",
                        "permission_code": "member.manage",
                        "reason": "entitlement_write_required",
                        "entitlement_code": "custom_rbac.enabled",
                    }

                app.dependency_overrides.clear()
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
