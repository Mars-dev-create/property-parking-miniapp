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

OWNER_ROLE_ID = UUID("e25d4021-8299-54ca-840a-1d65f1394be6")
SECURITY_CLEANER_ROLE_ID = UUID("ef439689-460c-5374-afe9-9e1fecba8ba2")
EVIDENCE_PATH = (
    Path(__file__).resolve().parents[2] / "harness/evidence/runs/PHASE-1L-A/api/API验收记录.md"
)


class BuildingApiWechatProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"building-api-openid-{code}",
            unionid=None,
            session_key=SecretStr("building-api-provider-session-key"),
        )


def login_payload(code: str) -> dict[str, object]:
    return {
        "code": code,
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-10T09:00:00+08:00",
        },
    }


async def preview_payload(
    recorder: ApiEvidenceRecorder,
    client: AsyncClient,
    *,
    auth: dict[str, str],
    title: str,
    plan: dict[str, object],
) -> dict[str, object]:
    response = await recorder.request(
        client,
        title=title,
        method="POST",
        path="/api/v1/buildings/actions/preview",
        headers=auth,
        json_body=plan,
    )
    assert response.status_code == 200
    return {
        **plan,
        "preview_fingerprint": response.json()["data"]["preview_fingerprint"],
    }


@pytest.mark.anyio
async def test_building_api_atomic_generation_permissions_idempotency_and_scope() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for building API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("building-api-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("building-api-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("building-api-session-hash-key-at-least-32-bytes")
    )
    recorder = ApiEvidenceRecorder(
        heading="Phase 1L-A 楼栋单元户号 API 自动化验收记录",
        test_file="tests/test_buildings_api.py",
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
                app.dependency_overrides[get_wechat_auth_provider] = BuildingApiWechatProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    unauthorized = await recorder.request(
                        client,
                        title="未登录查询楼栋被拒绝",
                        method="GET",
                        path="/api/v1/buildings",
                    )
                    assert unauthorized.status_code == 401

                    first_login = await recorder.request(
                        client,
                        title="负责人登录",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload("owner-one"),
                    )
                    assert first_login.status_code == 200
                    first_token = first_login.json()["data"]["access_token"]
                    first_auth = {"Authorization": f"Bearer {first_token}"}

                    workspace = await recorder.request(
                        client,
                        title="创建楼栋验收用物业作用域",
                        method="POST",
                        path="/api/v1/tenants",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "tenant_name": "虚构楼栋验收物业",
                            "community_name": "虚构楼栋验收小区",
                        },
                    )
                    assert workspace.status_code == 201
                    membership_id = workspace.json()["data"]["membership_id"]

                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {
                            "role_id": SECURITY_CLEANER_ROLE_ID,
                            "member_id": UUID(membership_id),
                        },
                    )
                    denied = await recorder.request(
                        client,
                        title="只有查看权限的成员不能创建楼栋",
                        method="POST",
                        path="/api/v1/buildings",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "name": "不应创建的楼栋",
                            "start_floor": 1,
                            "highest_floor": 1,
                            "default_rooms_per_floor": 1,
                            "numbering_style": "floor_dash_sequence",
                            "skipped_floors": [],
                            "units": [{"unit_no": 1, "name": "1单元"}],
                            "floor_overrides": [],
                            "preview_fingerprint": "0" * 64,
                        },
                    )
                    assert denied.status_code == 403
                    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"

                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": OWNER_ROLE_ID, "member_id": UUID(membership_id)},
                    )
                    create_key = str(uuid4())
                    create_plan = {
                        "name": "  1号   楼  ",
                        "start_floor": 1,
                        "highest_floor": 10,
                        "default_rooms_per_floor": 4,
                        "numbering_style": "floor_dash_sequence",
                        "skipped_floors": [],
                        "units": [
                            {"unit_no": 1, "name": "1单元"},
                            {"unit_no": 2, "name": "2单元"},
                        ],
                        "floor_overrides": [
                            {
                                "unit_no": 1,
                                "start_floor": 4,
                                "end_floor": 4,
                                "usage": "residential",
                                "rooms_per_floor": 3,
                            }
                        ],
                    }
                    create_payload = await preview_payload(
                        recorder,
                        client,
                        auth=first_auth,
                        title="预览两个单元和特殊楼层最终房号",
                        plan=create_plan,
                    )
                    created = await recorder.request(
                        client,
                        title="原子创建楼栋并生成 2 个单元和 79 个户号",
                        method="POST",
                        path="/api/v1/buildings",
                        headers={**first_auth, "Idempotency-Key": create_key},
                        json_body=create_payload,
                    )
                    assert created.status_code == 201
                    created_data = created.json()["data"]
                    assert created_data["name"] == "1号 楼"
                    assert created_data["unit_count"] == 2
                    assert created_data["room_count"] == 79
                    assert created_data["special_floor_count"] == 1
                    assert created_data["idempotency_replayed"] is False

                    replay = await recorder.request(
                        client,
                        title="相同幂等键重放且不重复生成户号",
                        method="POST",
                        path="/api/v1/buildings",
                        headers={**first_auth, "Idempotency-Key": create_key},
                        json_body=create_payload,
                    )
                    assert replay.status_code == 201
                    assert replay.json()["data"]["building_id"] == created_data["building_id"]
                    assert replay.json()["data"]["idempotency_replayed"] is True

                    changed = await recorder.request(
                        client,
                        title="相同幂等键更换请求体被拒绝",
                        method="POST",
                        path="/api/v1/buildings",
                        headers={**first_auth, "Idempotency-Key": create_key},
                        json_body={**create_payload, "name": "2号楼"},
                    )
                    assert changed.status_code == 409
                    assert changed.json()["error"]["code"] == "STATE_CONFLICT"

                    duplicate = await recorder.request(
                        client,
                        title="不同幂等键创建同名楼栋返回冲突明细",
                        method="POST",
                        path="/api/v1/buildings",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body=create_payload,
                    )
                    assert duplicate.status_code == 409
                    assert duplicate.json()["error"]["code"] == "DUPLICATE_RESOURCE"
                    assert duplicate.json()["error"]["details"] == {"conflicts": ["name"]}

                    listing = await recorder.request(
                        client,
                        title="楼栋列表返回服务端生成数量",
                        method="GET",
                        path="/api/v1/buildings",
                        headers=first_auth,
                    )
                    assert listing.status_code == 200
                    listing_data = listing.json()["data"]
                    assert listing_data["has_more"] is False
                    assert listing_data["next_cursor"] is None
                    assert listing_data["items"][0]["room_count"] == 79

                    detail = await recorder.request(
                        client,
                        title="楼栋详情返回两个单元和生成配置",
                        method="GET",
                        path=f"/api/v1/buildings/{created_data['building_id']}",
                        headers=first_auth,
                    )
                    assert detail.status_code == 200
                    detail_data = detail.json()["data"]
                    assert [unit["room_count"] for unit in detail_data["units"]] == [39, 40]
                    assert detail_data["generation"]["floor_overrides"] == [
                        {
                            "unit_no": 1,
                            "start_floor": 4,
                            "end_floor": 4,
                            "usage": "residential",
                            "rooms_per_floor": 3,
                            "room_numbers": [],
                            "numbering_style": None,
                        }
                    ]

                    second_login = await recorder.request(
                        client,
                        title="另一个物业负责人登录",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload("owner-two"),
                    )
                    assert second_login.status_code == 200
                    second_token = second_login.json()["data"]["access_token"]
                    second_auth = {"Authorization": f"Bearer {second_token}"}
                    second_workspace = await recorder.request(
                        client,
                        title="创建第二个独立物业作用域",
                        method="POST",
                        path="/api/v1/tenants",
                        headers={**second_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "tenant_name": "虚构跨租户物业",
                            "community_name": "虚构跨租户小区",
                        },
                    )
                    assert second_workspace.status_code == 201

                    cross_tenant = await recorder.request(
                        client,
                        title="跨租户读取楼栋按不存在处理",
                        method="GET",
                        path=f"/api/v1/buildings/{created_data['building_id']}",
                        headers=second_auth,
                    )
                    assert cross_tenant.status_code == 404
                    assert cross_tenant.json()["error"]["code"] == "RESOURCE_NOT_FOUND"

                    assert await connection.scalar(text("SELECT count(*) FROM buildings")) == 1
                    assert await connection.scalar(text("SELECT count(*) FROM building_units")) == 2
                    assert await connection.scalar(text("SELECT count(*) FROM rooms")) == 79
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM audit_logs WHERE action = 'building.create'")
                        )
                        == 1
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM outbox_events "
                                "WHERE event_type = 'building.created'"
                            )
                        )
                        == 1
                    )

                rendered = recorder.write_markdown(EVIDENCE_PATH)
                assert "请求方法：`POST`" in rendered
                assert "接口地址：`http://testserver/api/v1/buildings`" in rendered
                assert "响应状态码：`201`" in rendered
                assert first_token not in rendered
                assert second_token not in rendered
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
