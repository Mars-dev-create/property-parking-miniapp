import os
from pathlib import Path
from uuid import UUID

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
from tests.api_evidence import ApiEvidenceRecorder

TENANT_ID = UUID("11111111-1111-4111-8111-111111111111")
COMMUNITY_ID = UUID("22222222-2222-4222-8222-222222222222")
GROUP_ID = UUID("33333333-3333-4333-8333-333333333333")
MEMBERSHIP_ID = UUID("44444444-4444-4444-8444-444444444444")
DENIED_COMMUNITY_ID = UUID("55555555-5555-4555-8555-555555555555")
EVIDENCE_PATH = (
    Path(__file__).resolve().parents[2] / "harness/evidence/runs/PHASE-1G-A/api/API验收记录.md"
)


class EvidenceWechatProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"evidence-openid-{code}",
            unionid=None,
            session_key=SecretStr("evidence-provider-session-key"),
        )


def login_payload() -> dict[str, object]:
    return {
        "code": "evidence-wechat-code",
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-04T04:00:00+00:00",
        },
    }


@pytest.mark.anyio
async def test_authentication_scope_refresh_logout_api_evidence() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for API evidence generation")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("evidence-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("evidence-identity-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("evidence-session-hash-key-at-least-32-bytes")
    )
    recorder = ApiEvidenceRecorder(
        known_uuid_labels={
            str(TENANT_ID): "<tenant-id>",
            str(COMMUNITY_ID): "<community-id>",
            str(GROUP_ID): "<group-id>",
            str(MEMBERSHIP_ID): "<membership-id>",
            str(DENIED_COMMUNITY_ID): "<denied-community-id>",
        }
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
                app.dependency_overrides[get_wechat_auth_provider] = EvidenceWechatProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    unauthorized = await recorder.request(
                        client,
                        title="未登录访问当前会话被拒绝",
                        method="GET",
                        path="/api/v1/auth/session",
                    )
                    assert unauthorized.status_code == 401

                    login = await recorder.request(
                        client,
                        title="微信临时 code 登录",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload(),
                    )
                    assert login.status_code == 200
                    login_data = login.json()["data"]
                    user_id = login_data["user"]["id"]
                    access_token = login_data["access_token"]
                    refresh_token = login_data["refresh_token"]
                    auth_headers = {"Authorization": f"Bearer {access_token}"}

                    current = await recorder.request(
                        client,
                        title="读取未绑定作用域的当前会话",
                        method="GET",
                        path="/api/v1/auth/session",
                        headers=auth_headers,
                    )
                    assert current.status_code == 200
                    assert current.json()["data"]["tenant_id"] is None

                    owner_role_id = await connection.scalar(
                        text("SELECT id FROM roles WHERE code = 'OWNER' AND is_system")
                    )
                    assert owner_role_id is not None
                    await connection.execute(
                        text(
                            """
                            INSERT INTO tenants (id, name, owner_user_id, status)
                            VALUES (:tenant_id, '验收物业', :user_id, 'active')
                            """
                        ),
                        {"tenant_id": TENANT_ID, "user_id": user_id},
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO communities (id, tenant_id, name, status)
                            VALUES (:community_id, :tenant_id, '验收小区', 'active')
                            """
                        ),
                        {"community_id": COMMUNITY_ID, "tenant_id": TENANT_ID},
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO groups (
                                id, tenant_id, primary_community_id, name, status
                            ) VALUES (
                                :group_id, :tenant_id, :community_id, '验收负责人组', 'active'
                            )
                            """
                        ),
                        {
                            "group_id": GROUP_ID,
                            "tenant_id": TENANT_ID,
                            "community_id": COMMUNITY_ID,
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
                            "membership_id": MEMBERSHIP_ID,
                            "tenant_id": TENANT_ID,
                            "group_id": GROUP_ID,
                            "user_id": user_id,
                            "role_id": owner_role_id,
                        },
                    )

                    scopes = await recorder.request(
                        client,
                        title="查询服务端计算的可用小区作用域",
                        method="GET",
                        path="/api/v1/auth/session/scopes",
                        headers=auth_headers,
                    )
                    assert scopes.status_code == 200
                    assert scopes.json()["data"][0]["community_name"] == "验收小区"

                    denied = await recorder.request(
                        client,
                        title="绑定无权限小区被拒绝",
                        method="POST",
                        path="/api/v1/auth/session/scope",
                        headers=auth_headers,
                        json_body={
                            "tenant_id": str(TENANT_ID),
                            "community_id": str(DENIED_COMMUNITY_ID),
                        },
                    )
                    assert denied.status_code == 403

                    bound = await recorder.request(
                        client,
                        title="绑定已授权租户与小区作用域",
                        method="POST",
                        path="/api/v1/auth/session/scope",
                        headers=auth_headers,
                        json_body={
                            "tenant_id": str(TENANT_ID),
                            "community_id": str(COMMUNITY_ID),
                        },
                    )
                    assert bound.status_code == 200
                    assert bound.json()["data"]["role_codes"] == ["OWNER"]
                    assert len(bound.json()["data"]["permissions"]) == 20
                    assert "property_fee.record" in bound.json()["data"]["permissions"]

                    refreshed = await recorder.request(
                        client,
                        title="刷新并轮换会话令牌",
                        method="POST",
                        path="/api/v1/auth/refresh",
                        json_body={"refresh_token": refresh_token},
                    )
                    assert refreshed.status_code == 200
                    refreshed_data = refreshed.json()["data"]
                    new_access_token = refreshed_data["access_token"]
                    new_headers = {"Authorization": f"Bearer {new_access_token}"}

                    old_session = await recorder.request(
                        client,
                        title="旧访问令牌在刷新后失效",
                        method="GET",
                        path="/api/v1/auth/session",
                        headers=auth_headers,
                    )
                    assert old_session.status_code == 401

                    logout = await recorder.request(
                        client,
                        title="退出并撤销当前会话",
                        method="POST",
                        path="/api/v1/auth/logout",
                        headers=new_headers,
                    )
                    assert logout.status_code == 200
                    assert logout.json()["data"]["status"] == "logged_out"

                    revoked = await recorder.request(
                        client,
                        title="退出后的访问令牌不可重用",
                        method="GET",
                        path="/api/v1/auth/session",
                        headers=new_headers,
                    )
                    assert revoked.status_code == 401

                    rendered = recorder.render_markdown()
                    for secret in (
                        "evidence-wechat-code",
                        access_token,
                        refresh_token,
                        new_access_token,
                    ):
                        assert secret not in rendered
                    assert "<redacted:authorization>" in rendered
                    assert "<redacted:access_token>" in rendered
                    assert "<redacted:refresh_token>" in rendered
                    recorder.write_markdown(EVIDENCE_PATH)
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
