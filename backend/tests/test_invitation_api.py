import os
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.api.v1.invitations import get_invitation_code_manager
from app.core.errors import AppError, ErrorCode
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.domains.organization.invitation_security import InvitationCodeManager
from app.infrastructure.database import get_session
from app.infrastructure.wechat import get_wechat_auth_provider
from app.main import create_app
from tests.api_evidence import ApiEvidenceRecorder

EVIDENCE_PATH = (
    Path(__file__).resolve().parents[2] / "harness/evidence/runs/PHASE-1J-C/api/API验收记录.md"
)


class InvitationApiWechatProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"invitation-api-openid-{code}",
            unionid=None,
            session_key=SecretStr("invitation-api-provider-session-key"),
        )


def login_payload(code: str) -> dict[str, object]:
    return {
        "code": code,
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-06T00:00:00+08:00",
        },
    }


@pytest.mark.anyio
async def test_invitation_api_and_evidence() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for invitation API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("invitation-api-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("invitation-api-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("invitation-api-session-hash-key-at-least-32-bytes")
    )
    code_manager = InvitationCodeManager(
        secret_key=SecretStr("invitation-api-code-key-at-least-32-bytes")
    )
    recorder = ApiEvidenceRecorder(
        heading="Phase 1J-C 邀请码 API 自动化验收记录",
        test_file="tests/test_invitation_api.py",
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
                app.dependency_overrides[get_wechat_auth_provider] = InvitationApiWechatProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager
                app.dependency_overrides[get_invitation_code_manager] = lambda: code_manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    unauthorized = await recorder.request(
                        client,
                        title="未登录创建群组被拒绝",
                        method="POST",
                        path="/api/v1/groups",
                        headers={"Idempotency-Key": str(uuid4())},
                        json_body={"name": "未登录群组", "reason": ""},
                    )
                    assert unauthorized.status_code == 401

                    owner_login = await recorder.request(
                        client,
                        title="负责人登录取得未绑定会话",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload("invitation-owner-login"),
                    )
                    assert owner_login.status_code == 200
                    owner_token = owner_login.json()["data"]["access_token"]
                    owner_auth = {"Authorization": f"Bearer {owner_token}"}

                    workspace = await recorder.request(
                        client,
                        title="负责人初始化物业工作区",
                        method="POST",
                        path="/api/v1/tenants",
                        headers={
                            **owner_auth,
                            "Idempotency-Key": str(uuid4()),
                        },
                        json_body={
                            "tenant_name": "虚构邀请 API 物业",
                            "community_name": "虚构邀请 API 小区",
                        },
                    )
                    assert workspace.status_code == 201

                    created_group = await recorder.request(
                        client,
                        title="负责人创建群组并获得唯一限时邀请码",
                        method="POST",
                        path="/api/v1/groups",
                        headers={
                            **owner_auth,
                            "Idempotency-Key": str(uuid4()),
                        },
                        json_body={"name": "虚构邀请 API 群组", "reason": "验收"},
                        redact_response_data_code=True,
                    )
                    assert created_group.status_code == 201
                    first_invitation = created_group.json()["data"]
                    group_id = first_invitation["group_id"]
                    first_code = first_invitation["invite_code"]
                    assert len(first_code) == 6
                    assert first_invitation["invite_code_expires_at"] is not None
                    assert first_invitation["invite_code_max_uses"] == 20
                    assert first_invitation["invite_code_used_count"] == 0

                    missing_key = await recorder.request(
                        client,
                        title="缺少幂等键重新生成邀请码被拒绝",
                        method="POST",
                        path=f"/api/v1/groups/{group_id}/invite-code/regenerate",
                        headers=owner_auth,
                    )
                    assert missing_key.status_code == 400

                    def unavailable_invitation_manager():
                        raise AppError(
                            status_code=503,
                            code=ErrorCode.INTERNAL_ERROR,
                            message="邀请码安全配置暂时不可用",
                        )

                    app.dependency_overrides[get_invitation_code_manager] = (
                        unavailable_invitation_manager
                    )
                    unavailable = await recorder.request(
                        client,
                        title="邀请码安全配置不可用时受控失败",
                        method="POST",
                        path=f"/api/v1/groups/{group_id}/invite-code/regenerate",
                        headers={
                            **owner_auth,
                            "Idempotency-Key": str(uuid4()),
                        },
                    )
                    assert unavailable.status_code == 503
                    app.dependency_overrides[get_invitation_code_manager] = lambda: code_manager

                    joiner_login = await recorder.request(
                        client,
                        title="待加入成员登录取得未绑定会话",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload("invitation-joiner-login"),
                    )
                    assert joiner_login.status_code == 200
                    joiner_token = joiner_login.json()["data"]["access_token"]
                    joiner_auth = {"Authorization": f"Bearer {joiner_token}"}

                    invalid_accept = await recorder.request(
                        client,
                        title="不存在的邀请码被拒绝",
                        method="POST",
                        path="/api/v1/invites/actions/accept",
                        headers={
                            **joiner_auth,
                            "Idempotency-Key": str(uuid4()),
                        },
                        json_body={"code": "ZZZZZZ"},
                    )
                    assert invalid_accept.status_code == 404

                    accept_key = str(uuid4())
                    accept_headers = {
                        **joiner_auth,
                        "Idempotency-Key": accept_key,
                    }
                    accepted = await recorder.request(
                        client,
                        title="有效邀请码原子加入最低权限成员",
                        method="POST",
                        path="/api/v1/invites/actions/accept",
                        headers=accept_headers,
                        json_body={"code": first_code},
                    )
                    assert accepted.status_code == 200
                    assert accepted.json()["data"]["role_code"] == "SECURITY_CLEANER"
                    assert accepted.json()["data"]["used_count"] == 1

                    accept_replay = await recorder.request(
                        client,
                        title="接受邀请码幂等重放不重复计数",
                        method="POST",
                        path="/api/v1/invites/actions/accept",
                        headers=accept_headers,
                        json_body={"code": first_code},
                    )
                    assert accept_replay.status_code == 200
                    assert accept_replay.json()["data"]["idempotency_replayed"] is True

                    low_permission = await recorder.request(
                        client,
                        title="最低权限成员不能重新生成邀请码",
                        method="POST",
                        path=f"/api/v1/groups/{group_id}/invite-code/regenerate",
                        headers={
                            **joiner_auth,
                            "Idempotency-Key": str(uuid4()),
                        },
                    )
                    assert low_permission.status_code == 403

                    regenerated = await recorder.request(
                        client,
                        title="负责人重新生成邀请码并撤销旧码",
                        method="POST",
                        path=f"/api/v1/groups/{group_id}/invite-code/regenerate",
                        headers={
                            **owner_auth,
                            "Idempotency-Key": str(uuid4()),
                        },
                        redact_response_data_code=True,
                    )
                    assert regenerated.status_code == 200
                    second_invitation = regenerated.json()["data"]
                    second_code = second_invitation["code"]
                    assert second_code != first_code
                    assert second_invitation["expires_at"] is not None
                    assert second_invitation["max_uses"] == 20
                    assert second_invitation["used_count"] == 0

                    third_login = await recorder.request(
                        client,
                        title="第三名用户登录验证旧邀请码状态",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload("invitation-third-login"),
                    )
                    assert third_login.status_code == 200
                    third_token = third_login.json()["data"]["access_token"]

                    old_code_accept = await recorder.request(
                        client,
                        title="重新生成后旧邀请码不能加入成员",
                        method="POST",
                        path="/api/v1/invites/actions/accept",
                        headers={
                            "Authorization": f"Bearer {third_token}",
                            "Idempotency-Key": str(uuid4()),
                        },
                        json_body={"code": first_code},
                    )
                    assert old_code_accept.status_code == 409

                    revoked = await recorder.request(
                        client,
                        title="负责人停用当前邀请码",
                        method="DELETE",
                        path=f"/api/v1/groups/{group_id}/invite-code",
                        headers={
                            **owner_auth,
                            "Idempotency-Key": str(uuid4()),
                        },
                    )
                    assert revoked.status_code == 200
                    assert revoked.json()["data"]["status"] == "revoked"

                    revoked_accept = await recorder.request(
                        client,
                        title="已停用邀请码不能加入成员",
                        method="POST",
                        path="/api/v1/invites/actions/accept",
                        headers={
                            "Authorization": f"Bearer {third_token}",
                            "Idempotency-Key": str(uuid4()),
                        },
                        json_body={"code": second_code},
                    )
                    assert revoked_accept.status_code == 409

                    scoped_session = await recorder.request(
                        client,
                        title="加入成功会话绑定服务端作用域",
                        method="GET",
                        path="/api/v1/auth/session",
                        headers=joiner_auth,
                    )
                    assert scoped_session.status_code == 200
                    assert (
                        scoped_session.json()["data"]["tenant_id"]
                        == accepted.json()["data"]["tenant_id"]
                    )
                    assert (
                        scoped_session.json()["data"]["community_id"]
                        == accepted.json()["data"]["community_id"]
                    )

                    tenant_id = UUID(workspace.json()["data"]["tenant_id"])
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM invitations WHERE tenant_id = :tenant_id"),
                            {"tenant_id": tenant_id},
                        )
                        == 2
                    )
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM group_members WHERE tenant_id = :tenant_id"),
                            {"tenant_id": tenant_id},
                        )
                        == 3
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM invitations "
                                "WHERE tenant_id = :tenant_id AND status = 'revoked'"
                            ),
                            {"tenant_id": tenant_id},
                        )
                        == 2
                    )

                rendered = recorder.write_markdown(EVIDENCE_PATH)
                assert rendered.count("## API-") == 17
                assert "http://testserver/api/v1/groups" in rendered
                assert "http://testserver/api/v1/invites/actions/accept" in rendered
                assert "响应状态码：`201`" in rendered
                assert "响应状态码：`200`" in rendered
                assert "响应状态码：`400`" in rendered
                assert "响应状态码：`401`" in rendered
                assert "响应状态码：`403`" in rendered
                assert "响应状态码：`404`" in rendered
                assert "响应状态码：`409`" in rendered
                assert "响应状态码：`503`" in rendered
                assert "<redacted:invitation_code>" in rendered
                assert first_code not in rendered
                assert second_code not in rendered
                assert owner_token not in rendered
                assert joiner_token not in rendered
                assert third_token not in rendered
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
