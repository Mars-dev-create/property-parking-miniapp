import os
from datetime import UTC, datetime, timedelta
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


class AuditFakeProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"audit-api-{code}",
            unionid=None,
            session_key=SecretStr("audit-api-provider-session-key"),
        )


def login_payload(code: str) -> dict[str, object]:
    return {
        "code": code,
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-04T03:30:00+00:00",
        },
    }


async def login(client: AsyncClient, code: str) -> tuple[str, str]:
    response = await client.post("/api/v1/auth/wechat/login", json=login_payload(code))
    assert response.status_code == 200
    data = response.json()["data"]
    return data["user"]["id"], data["access_token"]


@pytest.mark.anyio
async def test_audit_logs_are_filterable_scoped_and_sanitized() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for audit API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("audit-api-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("audit-api-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("audit-api-session-hash-key-at-least-32-bytes")
    )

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
                app.dependency_overrides[get_wechat_auth_provider] = AuditFakeProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    owner_user_id, owner_token = await login(client, "owner")
                    clerk_user_id, clerk_token = await login(client, "clerk")
                    owner_role_id = await connection.scalar(
                        text("SELECT id FROM roles WHERE code = 'OWNER' AND is_system")
                    )
                    clerk_role_id = await connection.scalar(
                        text("SELECT id FROM roles WHERE code = 'CLERK' AND is_system")
                    )
                    assert owner_role_id is not None and clerk_role_id is not None

                    tenant_id = uuid4()
                    first_community_id = uuid4()
                    second_community_id = uuid4()
                    first_group_id = uuid4()
                    second_group_id = uuid4()
                    owner_member_id = uuid4()
                    clerk_member_id = uuid4()
                    visible_audit_id = uuid4()
                    second_audit_id = uuid4()
                    visible_resource_id = uuid4()
                    now = datetime.now(UTC)

                    await connection.execute(
                        text(
                            """
                            INSERT INTO tenants (id, name, owner_user_id, status)
                            VALUES (:tenant_id, '审计验收物业', :owner_user_id, 'active')
                            """
                        ),
                        {"tenant_id": tenant_id, "owner_user_id": owner_user_id},
                    )
                    for community_id, name in (
                        (first_community_id, "审计小区甲"),
                        (second_community_id, "审计小区乙"),
                    ):
                        await connection.execute(
                            text(
                                """
                                INSERT INTO communities (id, tenant_id, name, status)
                                VALUES (:community_id, :tenant_id, :name, 'active')
                                """
                            ),
                            {
                                "community_id": community_id,
                                "tenant_id": tenant_id,
                                "name": name,
                            },
                        )
                    for group_id, community_id, name in (
                        (first_group_id, first_community_id, "审计甲组"),
                        (second_group_id, second_community_id, "审计乙组"),
                    ):
                        await connection.execute(
                            text(
                                """
                                INSERT INTO groups (
                                    id, tenant_id, primary_community_id, name, status
                                ) VALUES (
                                    :group_id, :tenant_id, :community_id, :name, 'active'
                                )
                                """
                            ),
                            {
                                "group_id": group_id,
                                "tenant_id": tenant_id,
                                "community_id": community_id,
                                "name": name,
                            },
                        )
                    for member_id, group_id, user_id, role_id in (
                        (owner_member_id, first_group_id, owner_user_id, owner_role_id),
                        (clerk_member_id, first_group_id, clerk_user_id, clerk_role_id),
                    ):
                        await connection.execute(
                            text(
                                """
                                INSERT INTO group_members (
                                    id, tenant_id, group_id, user_id, role_id,
                                    data_scope_type, status
                                ) VALUES (
                                    :member_id, :tenant_id, :group_id, :user_id, :role_id,
                                    'TENANT_ALL', 'active'
                                )
                                """
                            ),
                            {
                                "member_id": member_id,
                                "tenant_id": tenant_id,
                                "group_id": group_id,
                                "user_id": user_id,
                                "role_id": role_id,
                            },
                        )
                    for audit_id, community_id, action, resource_id, created_at in (
                        (
                            visible_audit_id,
                            first_community_id,
                            "room.update",
                            visible_resource_id,
                            now,
                        ),
                        (
                            second_audit_id,
                            second_community_id,
                            "building.update",
                            uuid4(),
                            now - timedelta(minutes=1),
                        ),
                    ):
                        await connection.execute(
                            text(
                                """
                                INSERT INTO audit_logs (
                                    id, tenant_id, community_id, request_id, actor_user_id,
                                    actor_member_id, action, resource_type, resource_id,
                                    before_json, after_json, reason, created_at
                                ) VALUES (
                                    :audit_id, :tenant_id, :community_id, :request_id,
                                    :actor_user_id, :actor_member_id, :action, 'room',
                                    :resource_id, CAST(:before_json AS jsonb),
                                    CAST(:after_json AS jsonb), '验收修改', :created_at
                                )
                                """
                            ),
                            {
                                "audit_id": audit_id,
                                "tenant_id": tenant_id,
                                "community_id": community_id,
                                "request_id": f"req_{audit_id.hex}",
                                "actor_user_id": owner_user_id,
                                "actor_member_id": owner_member_id,
                                "action": action,
                                "resource_id": resource_id,
                                "before_json": '{"phone_number":"13800000000","version":1}',
                                "after_json": '{"name":"已更新","nested":{"secret":"x"}}',
                                "created_at": created_at,
                            },
                        )

                    professional_plan_id = await connection.scalar(
                        text("SELECT id FROM plans WHERE code = 'PROFESSIONAL'")
                    )
                    assert professional_plan_id is not None
                    await connection.execute(
                        text(
                            """
                            INSERT INTO subscriptions (
                                id, tenant_id, plan_id, status, source, starts_at, ends_at,
                                entitlement_snapshot_json
                            ) VALUES (
                                :id, :tenant_id, :plan_id, 'active', 'admin', :starts_at,
                                :ends_at, CAST(:entitlements AS jsonb)
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": tenant_id,
                            "plan_id": professional_plan_id,
                            "starts_at": now - timedelta(days=1),
                            "ends_at": now + timedelta(days=365),
                            "entitlements": '{"building.enabled": true}',
                        },
                    )

                    owner_headers = {"Authorization": f"Bearer {owner_token}"}
                    clerk_headers = {"Authorization": f"Bearer {clerk_token}"}
                    for headers in (owner_headers, clerk_headers):
                        selected = await client.post(
                            "/api/v1/auth/session/scope",
                            headers=headers,
                            json={
                                "tenant_id": str(tenant_id),
                                "community_id": str(first_community_id),
                            },
                        )
                        assert selected.status_code == 200

                    listing = await client.get(
                        "/api/v1/audit-logs",
                        headers=owner_headers,
                        params={
                            "action": "room.update",
                            "resource_type": "room",
                            "page_size": 50,
                        },
                    )
                    assert listing.status_code == 200
                    listing_data = listing.json()["data"]
                    assert len(listing_data["items"]) == 1
                    assert listing_data["next_cursor"] is None
                    assert listing_data["has_more"] is False
                    assert listing_data["items"][0]["audit_id"] == str(visible_audit_id)
                    assert listing_data["items"][0]["result"] == "succeeded"

                    detail = await client.get(
                        f"/api/v1/audit-logs/{visible_audit_id}",
                        headers=owner_headers,
                    )
                    assert detail.status_code == 200
                    detail_data = detail.json()["data"]
                    assert detail_data["before_summary"]["phone_number"] == "[已脱敏]"
                    assert detail_data["after_summary"]["nested"]["secret"] == "[已脱敏]"
                    assert detail_data["after_summary"]["name"] == "已更新"

                    hidden = await client.get(
                        f"/api/v1/audit-logs/{second_audit_id}",
                        headers=owner_headers,
                    )
                    assert hidden.status_code == 404
                    denied = await client.get("/api/v1/audit-logs", headers=clerk_headers)
                    assert denied.status_code == 403
                    invalid_range = await client.get(
                        "/api/v1/audit-logs",
                        headers=owner_headers,
                        params={
                            "from_time": "2026-08-13T12:00:00+08:00",
                            "to_time": "2026-08-12T12:00:00+08:00",
                        },
                    )
                    assert invalid_range.status_code == 400
                    assert invalid_range.json()["error"]["code"] == "VALIDATION_ERROR"
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
