import json
import os
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.api.v1.subscriptions import get_huifu_gateway
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.infrastructure.database import get_session
from app.infrastructure.huifu import HuifuPreorderResult
from app.infrastructure.wechat import get_wechat_auth_provider
from app.main import create_app


class PaymentFakeProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"payment-api-{code}",
            unionid=None,
            session_key=SecretStr("payment-api-provider-session-key"),
        )


class FakeHuifuGateway:
    def __init__(self, amount_cents: int) -> None:
        self.amount_cents = amount_cents
        self.created: list[dict[str, object]] = []
        self.queries: list[dict[str, object]] = []
        self.query_result: dict[str, object] = {"trans_stat": "P"}

    async def create_jspay(self, **kwargs):
        self.created.append(kwargs)
        return HuifuPreorderResult(
            pay_params={
                "appId": "wx-test-app",
                "timeStamp": "1700000000",
                "nonceStr": "payment-nonce",
                "package": "prepay_id=test-package",
                "signType": "RSA",
                "paySign": "test-pay-sign",
            },
            provider_order_id="provider-order-1",
            provider_transaction_id="provider-transaction-1",
            raw={},
        )

    def verify_callback(self, resp_data: str, sign: str) -> bool:
        return sign == "test-sign"

    async def query_payment(self, **kwargs):
        self.queries.append(kwargs)
        return self.query_result

    async def refund(self, **kwargs):
        return {"trans_stat": "S", "hf_seq_id": "refund-hf-seq-1"}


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


def callback(resp_data: dict[str, object]) -> dict[str, str]:
    return {
        "sign": "test-sign",
        "resp_data": json.dumps(resp_data, ensure_ascii=False, separators=(",", ":")),
    }


@pytest.mark.anyio
async def test_payment_order_paid_callback_idempotency_and_refund() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for subscription payment API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("payment-api-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("payment-api-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("payment-api-session-hash-key-at-least-32-bytes")
    )
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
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
                app.dependency_overrides[get_wechat_auth_provider] = PaymentFakeProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    owner_id, headers = await login(client, "owner")
                    role_id = await connection.scalar(
                        text("SELECT id FROM roles WHERE code = 'OWNER' AND is_system")
                    )
                    plan = (
                        await connection.execute(
                            text(
                                "SELECT id, code, name, price_config_json, entitlements_json "
                                "FROM plans WHERE code = 'VIP_MONTHLY'"
                            )
                        )
                    ).one()
                    tenant_id, community_id, group_id = uuid4(), uuid4(), uuid4()
                    await connection.execute(
                        text(
                            "INSERT INTO tenants (id, name, owner_user_id, status) "
                            "VALUES (:tenant_id, '支付测试物业', :owner_id, 'active')"
                        ),
                        {"tenant_id": tenant_id, "owner_id": owner_id},
                    )
                    await connection.execute(
                        text(
                            "INSERT INTO communities (id, tenant_id, name, status) "
                            "VALUES (:community_id, :tenant_id, '支付测试小区', 'active')"
                        ),
                        {"community_id": community_id, "tenant_id": tenant_id},
                    )
                    await connection.execute(
                        text(
                            "INSERT INTO groups "
                            "(id, tenant_id, primary_community_id, name, status) "
                            "VALUES (:group_id, :tenant_id, :community_id, "
                            "'支付负责人组', 'active')"
                        ),
                        {
                            "group_id": group_id,
                            "tenant_id": tenant_id,
                            "community_id": community_id,
                        },
                    )
                    await connection.execute(
                        text(
                            "INSERT INTO group_members "
                            "(id, tenant_id, group_id, user_id, role_id, data_scope_type, status) "
                            "VALUES (:id, :tenant_id, :group_id, :owner_id, :role_id, "
                            "'TENANT_ALL', 'active')"
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": tenant_id,
                            "group_id": group_id,
                            "owner_id": owner_id,
                            "role_id": role_id,
                        },
                    )
                    bound = await client.post(
                        "/api/v1/auth/session/scope",
                        headers=headers,
                        json={
                            "tenant_id": str(tenant_id),
                            "community_id": str(community_id),
                        },
                    )
                    assert bound.status_code == 200

                    monthly_cents = int(plan.price_config_json["monthly_cents"])
                    fake_gateway = FakeHuifuGateway(monthly_cents)
                    app.dependency_overrides[get_huifu_gateway] = lambda: fake_gateway
                    idempotency_key = str(uuid4())

                    created = await client.post(
                        "/api/v1/subscriptions/orders",
                        headers={**headers, "Idempotency-Key": idempotency_key},
                        json={"plan_code": "VIP_MONTHLY", "billing_cycle": "monthly"},
                    )
                    assert created.status_code == 201, created.text
                    order = created.json()["data"]
                    assert order["status"] == "pending"
                    assert order["amount_cents"] == monthly_cents
                    assert order["pay_params"]["paySign"] == "test-pay-sign"
                    order_id = order["order_id"]
                    req_seq_id = order["req_seq_id"]

                    replay = await client.post(
                        "/api/v1/subscriptions/orders",
                        headers={**headers, "Idempotency-Key": idempotency_key},
                        json={"plan_code": "VIP_MONTHLY", "billing_cycle": "monthly"},
                    )
                    assert replay.status_code == 201
                    assert replay.json()["data"]["order_id"] == order_id
                    assert replay.json()["data"]["pay_params"]["paySign"] == "test-pay-sign"

                    pending_sync = await client.get(
                        f"/api/v1/subscriptions/orders/{order_id}",
                        headers=headers,
                    )
                    assert pending_sync.status_code == 200
                    assert pending_sync.json()["data"]["status"] == "pending"
                    assert fake_gateway.queries

                    wrong_amount = await client.post(
                        "/api/v1/payments/huifu/notify",
                        data=callback(
                            {
                                "req_seq_id": req_seq_id,
                                "trans_amt": "0.01",
                                "trans_stat": "S",
                                "hf_seq_id": "hf-wrong",
                            }
                        ),
                    )
                    assert wrong_amount.status_code == 400

                    paid = await client.post(
                        "/api/v1/payments/huifu/notify",
                        data=callback(
                            {
                                "req_seq_id": req_seq_id,
                                "trans_amt": f"{monthly_cents // 100}.{monthly_cents % 100:02d}",
                                "trans_stat": "S",
                                "hf_seq_id": "hf-paid-1",
                                "party_order_id": "party-1",
                            }
                        ),
                    )
                    assert paid.status_code == 200
                    assert paid.text == f"RECV_ORD_ID_{req_seq_id}"

                    duplicate = await client.post(
                        "/api/v1/payments/huifu/notify",
                        data=callback(
                            {
                                "req_seq_id": req_seq_id,
                                "trans_amt": f"{monthly_cents // 100}.{monthly_cents % 100:02d}",
                                "trans_stat": "S",
                                "hf_seq_id": "hf-paid-1",
                                "party_order_id": "party-1",
                            }
                        ),
                    )
                    assert duplicate.status_code == 200

                    current = await client.get("/api/v1/subscription/current", headers=headers)
                    assert current.status_code == 200
                    assert current.json()["data"]["plan"]["code"] == "VIP_MONTHLY"
                    assert current.json()["data"]["status"] == "active"

                    refunded = await client.post(
                        f"/api/v1/subscriptions/orders/{order_id}/actions/refund",
                        headers={**headers, "Idempotency-Key": str(uuid4())},
                        json={"reason": "测试退款"},
                    )
                    assert refunded.status_code == 200, refunded.text
                    assert refunded.json()["data"]["status"] == "succeeded"
                    assert refunded.json()["data"]["amount_cents"] == monthly_cents

                    stored = await connection.scalar(
                        text("SELECT status FROM subscription_orders WHERE id = :id"),
                        {"id": order_id},
                    )
                    assert stored == "refunded"

                    fake_gateway.query_result = {
                        "trans_stat": "S",
                        "trans_amt": f"{monthly_cents // 100}.{monthly_cents % 100:02d}",
                        "hf_seq_id": "hf-query-1",
                        "party_order_id": "party-query-1",
                    }
                    second = await client.post(
                        "/api/v1/subscriptions/orders",
                        headers={**headers, "Idempotency-Key": str(uuid4())},
                        json={"plan_code": "VIP_MONTHLY", "billing_cycle": "monthly"},
                    )
                    assert second.status_code == 201, second.text
                    second_order = second.json()["data"]
                    synced = await client.get(
                        f"/api/v1/subscriptions/orders/{second_order['order_id']}",
                        headers=headers,
                    )
                    assert synced.status_code == 200, synced.text
                    assert synced.json()["data"]["status"] == "paid"
                    assert synced.json()["data"]["provider_transaction_id"] == "hf-query-1"
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
