import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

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


class SubscriptionFakeProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"subscription-api-{code}",
            unionid=None,
            session_key=SecretStr("subscription-api-provider-session-key"),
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


async def login(client: AsyncClient, code: str) -> tuple[UUID, dict[str, str]]:
    response = await client.post("/api/v1/auth/wechat/login", json=login_payload(code))
    assert response.status_code == 200
    data = response.json()["data"]
    return UUID(data["user"]["id"]), {"Authorization": f"Bearer {data['access_token']}"}


def entitlement(data: dict[str, object], code: str) -> dict[str, object]:
    return next(item for item in data["entitlements"] if item["code"] == code)


@pytest.mark.anyio
async def test_subscription_catalog_current_snapshot_and_status_boundaries() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for subscription API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("subscription-api-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("subscription-api-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("subscription-api-session-hash-key-at-least-32-bytes")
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
                app.dependency_overrides[get_wechat_auth_provider] = SubscriptionFakeProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    assert (await client.get("/api/v1/plans")).status_code == 401
                    pro_user_id, pro_headers = await login(client, "professional")
                    basic_user_id, basic_headers = await login(client, "basic")

                    catalog = await client.get("/api/v1/plans", headers=pro_headers)
                    assert catalog.status_code == 200
                    catalog_data = catalog.json()["data"]
                    assert [plan["code"] for plan in catalog_data] == [
                        "TRIAL",
                        "VIP_MONTHLY",
                        "VIP_QUARTERLY",
                        "VIP_YEARLY",
                    ]
                    assert catalog_data[1]["price"]["monthly_cents"] == 990
                    assert catalog_data[2]["price"]["quarterly_cents"] == 2490
                    assert catalog_data[3]["price"]["annual_cents"] == 8990
                    assert entitlement(catalog_data[1], "shop.enabled")["value"] is True
                    assert entitlement(catalog_data[3], "shop.enabled")["value"] is True

                    unscoped = await client.get("/api/v1/subscription/current", headers=pro_headers)
                    assert unscoped.status_code == 403
                    assert unscoped.json()["error"]["code"] == "PERMISSION_DENIED"

                    owner_role_id = await connection.scalar(
                        text("SELECT id FROM roles WHERE code = 'OWNER' AND is_system")
                    )
                    pro_plan = (
                        await connection.execute(
                            text(
                                "SELECT id, entitlements_json FROM plans "
                                "WHERE code = 'PROFESSIONAL'"
                            )
                        )
                    ).one()
                    basic_plan = (
                        await connection.execute(
                            text("SELECT id, entitlements_json FROM plans WHERE code = 'BASIC'")
                        )
                    ).one()
                    assert owner_role_id is not None

                    now = datetime.now(UTC)
                    tenant_data = []
                    for label, user_id, plan in (
                        ("专业版", pro_user_id, pro_plan),
                        ("基础版", basic_user_id, basic_plan),
                    ):
                        tenant_id = uuid4()
                        community_id = uuid4()
                        group_id = uuid4()
                        await connection.execute(
                            text(
                                "INSERT INTO tenants (id, name, owner_user_id, status) "
                                "VALUES (:tenant_id, :name, :user_id, 'active')"
                            ),
                            {
                                "tenant_id": tenant_id,
                                "name": f"订阅测试{label}物业",
                                "user_id": user_id,
                            },
                        )
                        await connection.execute(
                            text(
                                "INSERT INTO communities (id, tenant_id, name, status) "
                                "VALUES (:community_id, :tenant_id, :name, 'active')"
                            ),
                            {
                                "community_id": community_id,
                                "tenant_id": tenant_id,
                                "name": f"订阅测试{label}小区",
                            },
                        )
                        await connection.execute(
                            text(
                                "INSERT INTO groups "
                                "(id, tenant_id, primary_community_id, name, status) "
                                "VALUES (:group_id, :tenant_id, :community_id, :name, 'active')"
                            ),
                            {
                                "group_id": group_id,
                                "tenant_id": tenant_id,
                                "community_id": community_id,
                                "name": f"订阅测试{label}负责人组",
                            },
                        )
                        await connection.execute(
                            text(
                                "INSERT INTO group_members "
                                "(id, tenant_id, group_id, user_id, role_id, "
                                "data_scope_type, status) "
                                "VALUES (:id, :tenant_id, :group_id, :user_id, :role_id, "
                                "'TENANT_ALL', 'active')"
                            ),
                            {
                                "id": uuid4(),
                                "tenant_id": tenant_id,
                                "group_id": group_id,
                                "user_id": user_id,
                                "role_id": owner_role_id,
                            },
                        )
                        subscription_id = uuid4()
                        await connection.execute(
                            text(
                                "INSERT INTO subscriptions "
                                "(id, tenant_id, plan_id, status, source, starts_at, ends_at, "
                                "entitlement_snapshot_json) "
                                "VALUES (:id, :tenant_id, :plan_id, 'active', 'admin', "
                                ":starts_at, :ends_at, CAST(:entitlements AS jsonb))"
                            ),
                            {
                                "id": subscription_id,
                                "tenant_id": tenant_id,
                                "plan_id": plan.id,
                                "starts_at": now - timedelta(days=30),
                                "ends_at": now + timedelta(days=30),
                                "entitlements": __import__("json").dumps(plan.entitlements_json),
                            },
                        )
                        tenant_data.append((tenant_id, community_id, subscription_id))

                    pro_tenant, pro_community, pro_subscription = tenant_data[0]
                    basic_tenant, basic_community, basic_subscription = tenant_data[1]
                    for headers, tenant_id, community_id in (
                        (pro_headers, pro_tenant, pro_community),
                        (basic_headers, basic_tenant, basic_community),
                    ):
                        bound = await client.post(
                            "/api/v1/auth/session/scope",
                            headers=headers,
                            json={
                                "tenant_id": str(tenant_id),
                                "community_id": str(community_id),
                            },
                        )
                        assert bound.status_code == 200

                    pro_current = await client.get(
                        "/api/v1/subscription/current", headers=pro_headers
                    )
                    basic_current = await client.get(
                        "/api/v1/subscription/current", headers=basic_headers
                    )
                    assert pro_current.status_code == 200
                    assert basic_current.status_code == 200
                    assert pro_current.json()["data"]["tenant_id"] == str(pro_tenant)
                    assert pro_current.json()["data"]["plan"]["code"] == "PROFESSIONAL"
                    assert basic_current.json()["data"]["tenant_id"] == str(basic_tenant)
                    assert basic_current.json()["data"]["plan"]["code"] == "BASIC"

                    await connection.execute(
                        text(
                            "UPDATE plans SET price_config_json = "
                            "jsonb_set(price_config_json, '{monthly_cents}', '77700'), "
                            "entitlements_json = jsonb_set("
                            "entitlements_json, '{shop.enabled}', 'false') "
                            "WHERE code = 'VIP_MONTHLY'"
                        )
                    )
                    changed_catalog = await client.get("/api/v1/plans", headers=pro_headers)
                    changed_vip = next(
                        item
                        for item in changed_catalog.json()["data"]
                        if item["code"] == "VIP_MONTHLY"
                    )
                    assert changed_vip["price"]["monthly_cents"] == 77700
                    assert entitlement(changed_vip, "shop.enabled")["value"] is False

                    pro_entitlements = await client.get(
                        "/api/v1/entitlements/current", headers=pro_headers
                    )
                    assert pro_entitlements.status_code == 200
                    assert entitlement(pro_entitlements.json()["data"], "shop.enabled") == {
                        "code": "shop.enabled",
                        "name": "商铺管理",
                        "description": "维护商铺资产、经营主体与商铺费用。",
                        "kind": "boolean",
                        "value": True,
                        "available": True,
                        "write_allowed": True,
                    }

                    await connection.execute(
                        text(
                            "UPDATE subscriptions SET ends_at = :ends_at, "
                            "grace_ends_at = :grace_ends_at, status = 'active' WHERE id = :id"
                        ),
                        {
                            "id": basic_subscription,
                            "ends_at": now - timedelta(days=1),
                            "grace_ends_at": now + timedelta(days=1),
                        },
                    )
                    grace = await client.get("/api/v1/subscription/current", headers=basic_headers)
                    assert grace.json()["data"]["status"] == "grace"
                    assert grace.json()["data"]["access_mode"] == "full"

                    await connection.execute(
                        text(
                            "UPDATE subscriptions SET grace_ends_at = :grace_ends_at WHERE id = :id"
                        ),
                        {
                            "id": basic_subscription,
                            "grace_ends_at": now - timedelta(hours=1),
                        },
                    )
                    expired = await client.get(
                        "/api/v1/entitlements/current", headers=basic_headers
                    )
                    assert expired.json()["data"]["subscription_status"] == "expired"
                    assert expired.json()["data"]["access_mode"] == "read_only"
                    building = entitlement(expired.json()["data"], "building.enabled")
                    assert building["available"] is True
                    assert building["write_allowed"] is False

                    cancelled_end = now + timedelta(days=2)
                    await connection.execute(
                        text(
                            "UPDATE subscriptions SET status = 'cancelled', ends_at = :ends_at, "
                            "grace_ends_at = :grace_ends_at WHERE id = :id"
                        ),
                        {
                            "id": pro_subscription,
                            "ends_at": cancelled_end,
                            "grace_ends_at": now + timedelta(days=9),
                        },
                    )
                    cancelled = await client.get(
                        "/api/v1/subscription/current", headers=pro_headers
                    )
                    cancelled_data = cancelled.json()["data"]
                    assert cancelled_data["status"] == "cancelled"
                    assert cancelled_data["access_mode"] == "full"
                    assert datetime.fromisoformat(cancelled_data["access_ends_at"]) == cancelled_end
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()


def test_phase1_unrestricted_entitlements_enable_every_feature() -> None:
    from app.domains.subscriptions.service import (
        ENTITLEMENT_DEFINITIONS,
        unrestricted_entitlements,
    )

    tenant_id = uuid4()
    data = unrestricted_entitlements(tenant_id=tenant_id)

    assert data.tenant_id == tenant_id
    assert data.subscription_status == "active"
    assert data.access_mode == "full"
    assert {item.code for item in data.entitlements} == {
        definition.code for definition in ENTITLEMENT_DEFINITIONS
    }
    assert all(item.available for item in data.entitlements)
    assert all(item.write_allowed for item in data.entitlements)
