import os
from pathlib import Path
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
from tests.api_evidence import ApiEvidenceRecorder

EVIDENCE_PATH = (
    Path(__file__).resolve().parents[2] / "harness/evidence/runs/PHASE-1I-C/api/API验收记录.md"
)


class WorkspaceApiWechatProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"workspace-api-openid-{code}",
            unionid=None,
            session_key=SecretStr("workspace-api-provider-session-key"),
        )


def login_payload() -> dict[str, object]:
    return {
        "code": "workspace-api-wechat-code",
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-06T00:00:00+08:00",
        },
    }


@pytest.mark.anyio
async def test_workspace_initialization_api_and_evidence() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for workspace API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("workspace-api-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("workspace-api-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("workspace-api-session-hash-key-at-least-32-bytes")
    )
    recorder = ApiEvidenceRecorder(
        heading="Phase 1I-C 创建物业 API 自动化验收记录",
        test_file="tests/test_workspace_initialization_api.py",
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
                app.dependency_overrides[get_wechat_auth_provider] = WorkspaceApiWechatProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                idempotency_key = str(uuid4())
                request_body = {
                    "tenant_name": "  虚构   安心物业  ",
                    "community_name": " 虚构安心家园一期 ",
                }
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    unauthorized = await recorder.request(
                        client,
                        title="未登录创建物业被拒绝",
                        method="POST",
                        path="/api/v1/tenants",
                        headers={"Idempotency-Key": idempotency_key},
                        json_body=request_body,
                    )
                    assert unauthorized.status_code == 401

                    login = await recorder.request(
                        client,
                        title="登录并取得未绑定作用域会话",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload(),
                    )
                    assert login.status_code == 200
                    access_token = login.json()["data"]["access_token"]
                    auth_headers = {"Authorization": f"Bearer {access_token}"}

                    missing_key = await recorder.request(
                        client,
                        title="缺少幂等键被拒绝",
                        method="POST",
                        path="/api/v1/tenants",
                        headers=auth_headers,
                        json_body=request_body,
                    )
                    assert missing_key.status_code == 400

                    create_headers = {
                        **auth_headers,
                        "Idempotency-Key": idempotency_key,
                    }
                    created = await recorder.request(
                        client,
                        title="原子创建物业工作区",
                        method="POST",
                        path="/api/v1/tenants",
                        headers=create_headers,
                        json_body=request_body,
                    )
                    assert created.status_code == 201
                    created_data = created.json()["data"]
                    assert created_data["trial_plan_code"] == "TRIAL"
                    assert created_data["idempotency_replayed"] is False

                    replay = await recorder.request(
                        client,
                        title="相同幂等键重放首次结果",
                        method="POST",
                        path="/api/v1/tenants",
                        headers=create_headers,
                        json_body=request_body,
                    )
                    assert replay.status_code == 201
                    assert replay.json()["data"]["tenant_id"] == created_data["tenant_id"]
                    assert replay.json()["data"]["idempotency_replayed"] is True

                    changed = await recorder.request(
                        client,
                        title="相同幂等键不同请求被拒绝",
                        method="POST",
                        path="/api/v1/tenants",
                        headers=create_headers,
                        json_body={
                            "tenant_name": "另一家虚构物业",
                            "community_name": "另一个虚构小区",
                        },
                    )
                    assert changed.status_code == 409
                    assert changed.json()["error"]["code"] == "STATE_CONFLICT"

                    second = await recorder.request(
                        client,
                        title="已初始化用户不能创建第二套工作区",
                        method="POST",
                        path="/api/v1/tenants",
                        headers={
                            **auth_headers,
                            "Idempotency-Key": str(uuid4()),
                        },
                        json_body={
                            "tenant_name": "第二家虚构物业",
                            "community_name": "第二个虚构小区",
                        },
                    )
                    assert second.status_code == 409

                    current = await recorder.request(
                        client,
                        title="当前会话已绑定新工作区作用域",
                        method="GET",
                        path="/api/v1/auth/session",
                        headers=auth_headers,
                    )
                    assert current.status_code == 200
                    assert current.json()["data"]["tenant_id"] == created_data["tenant_id"]
                    assert current.json()["data"]["community_id"] == created_data["community_id"]

                    tenant_id = UUID(created_data["tenant_id"])
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM tenants WHERE id = :tenant_id"),
                            {"tenant_id": tenant_id},
                        )
                        == 1
                    )
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM communities WHERE tenant_id = :tenant_id"),
                            {"tenant_id": tenant_id},
                        )
                        == 1
                    )
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM subscriptions WHERE tenant_id = :tenant_id"),
                            {"tenant_id": tenant_id},
                        )
                        == 1
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM idempotency_records "
                                "WHERE tenant_id = :tenant_id"
                            ),
                            {"tenant_id": tenant_id},
                        )
                        == 1
                    )

                rendered = recorder.write_markdown(EVIDENCE_PATH)
                assert "请求方法：`POST`" in rendered
                assert "接口地址：`http://testserver/api/v1/tenants`" in rendered
                assert "响应状态码：`201`" in rendered
                assert "workspace-api-wechat-code" not in rendered
                assert access_token not in rendered
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
