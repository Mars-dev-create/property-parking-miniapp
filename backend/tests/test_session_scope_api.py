import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.infrastructure.database import get_session
from app.infrastructure.wechat import get_wechat_auth_provider
from app.main import create_app


class ScopeFakeProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"scope-openid-{code}",
            unionid=None,
            session_key=SecretStr("scope-provider-session-key"),
        )


def login_payload(code: str) -> dict[str, object]:
    return {
        "code": code,
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-04T02:30:00+00:00",
        },
    }


@pytest.mark.anyio
async def test_session_scope_refresh_membership_and_logout_lifecycle() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for session scope integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("scope-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("scope-identity-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("scope-session-hash-key-at-least-32-bytes")
    )
    tenant_id = uuid4()
    community_id = uuid4()
    group_id = uuid4()
    membership_id = uuid4()

    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                app = create_app()

                async def session_override():
                    async with AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    ) as session:
                        yield session

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_wechat_auth_provider] = ScopeFakeProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    login = await client.post(
                        "/api/v1/auth/wechat/login",
                        json=login_payload("member-one"),
                    )
                    assert login.status_code == 200
                    login_data = login.json()["data"]
                    user_id = login_data["user"]["id"]
                    access_token = login_data["access_token"]
                    refresh_token = login_data["refresh_token"]
                    auth_headers = {"Authorization": f"Bearer {access_token}"}

                    owner_role_id = await connection.scalar(
                        text("SELECT id FROM roles WHERE code = 'OWNER' AND is_system")
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO tenants (id, name, owner_user_id, status)
                            VALUES (:tenant_id, '作用域测试物业', :user_id, 'active')
                            """
                        ),
                        {"tenant_id": tenant_id, "user_id": user_id},
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO communities (id, tenant_id, name, status)
                            VALUES (:community_id, :tenant_id, '作用域测试小区', 'active')
                            """
                        ),
                        {"community_id": community_id, "tenant_id": tenant_id},
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO groups (
                                id, tenant_id, primary_community_id, name, status
                            ) VALUES (
                                :group_id, :tenant_id, :community_id, '负责人组', 'active'
                            )
                            """
                        ),
                        {
                            "group_id": group_id,
                            "tenant_id": tenant_id,
                            "community_id": community_id,
                        },
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO group_members (
                                id, tenant_id, group_id, user_id, role_id,
                                data_scope_type, status
                            ) VALUES (
                                :membership_id, :tenant_id, :group_id, :user_id, :role_id,
                                'TENANT_ALL', 'active'
                            )
                            """
                        ),
                        {
                            "tenant_id": tenant_id,
                            "group_id": group_id,
                            "membership_id": membership_id,
                            "user_id": user_id,
                            "role_id": owner_role_id,
                        },
                    )

                    unscoped = await client.get("/api/v1/auth/session", headers=auth_headers)
                    assert unscoped.status_code == 200
                    assert unscoped.json()["data"]["tenant_id"] is None

                    denied = await client.post(
                        "/api/v1/auth/session/scope",
                        headers=auth_headers,
                        json={"tenant_id": str(uuid4()), "community_id": str(community_id)},
                    )
                    assert denied.status_code == 403

                    bound = await client.post(
                        "/api/v1/auth/session/scope",
                        headers=auth_headers,
                        json={
                            "tenant_id": str(tenant_id),
                            "community_id": str(community_id),
                        },
                    )
                    assert bound.status_code == 200
                    bound_data = bound.json()["data"]
                    assert bound_data["role_codes"] == ["OWNER"]
                    assert bound_data["community_timezone"] == "Asia/Shanghai"
                    assert bound_data["business_date"][:4] == str(bound_data["business_year"])
                    assert len(bound_data["permissions"]) == 20
                    assert "property_fee.record" in bound_data["permissions"]

                    refreshed = await client.post(
                        "/api/v1/auth/refresh",
                        json={"refresh_token": refresh_token},
                    )
                    assert refreshed.status_code == 200
                    refreshed_data = refreshed.json()["data"]
                    assert refreshed_data["session"]["tenant_id"] == str(tenant_id)
                    new_access = refreshed_data["access_token"]
                    new_refresh = refreshed_data["refresh_token"]

                    assert (
                        await client.get("/api/v1/auth/session", headers=auth_headers)
                    ).status_code == 401
                    replay = await client.post(
                        "/api/v1/auth/refresh",
                        json={"refresh_token": refresh_token},
                    )
                    assert replay.status_code == 401

                    new_headers = {"Authorization": f"Bearer {new_access}"}
                    assert (
                        await client.get("/api/v1/auth/session", headers=new_headers)
                    ).status_code == 200

                    await connection.execute(
                        text("UPDATE group_members SET status = 'suspended' WHERE id = :id"),
                        {"id": membership_id},
                    )
                    assert (
                        await client.get("/api/v1/auth/session", headers=new_headers)
                    ).status_code == 401
                    revoked_scope = await client.post(
                        "/api/v1/auth/refresh",
                        json={"refresh_token": new_refresh},
                    )
                    assert revoked_scope.status_code == 401

                    second_login = await client.post(
                        "/api/v1/auth/wechat/login",
                        json=login_payload("member-two"),
                    )
                    second_access = second_login.json()["data"]["access_token"]
                    second_headers = {"Authorization": f"Bearer {second_access}"}
                    logged_out = await client.post(
                        "/api/v1/auth/logout",
                        headers=second_headers,
                    )
                    assert logged_out.status_code == 200
                    assert logged_out.json()["data"]["status"] == "logged_out"
                    assert (
                        await client.get("/api/v1/auth/session", headers=second_headers)
                    ).status_code == 401
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
