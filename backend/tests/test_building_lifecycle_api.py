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
    Path(__file__).resolve().parents[2] / "harness/evidence/runs/PHASE-1L-C-A/api/API验收记录.md"
)


class LifecycleWechatProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"building-lifecycle-openid-{code}",
            unionid=None,
            session_key=SecretStr("building-lifecycle-provider-session-key"),
        )


def login_payload(code: str) -> dict[str, object]:
    return {
        "code": code,
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-11T09:00:00+08:00",
        },
    }


async def create_workspace(
    recorder: ApiEvidenceRecorder,
    client: AsyncClient,
    *,
    auth: dict[str, str],
    title: str,
    tenant_name: str,
    community_name: str,
) -> dict[str, object]:
    response = await recorder.request(
        client,
        title=title,
        method="POST",
        path="/api/v1/tenants",
        headers={**auth, "Idempotency-Key": str(uuid4())},
        json_body={"tenant_name": tenant_name, "community_name": community_name},
    )
    assert response.status_code == 201
    return response.json()["data"]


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
async def test_building_lifecycle_room_details_delete_protection_and_scope() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for building lifecycle API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("building-lifecycle-identity-hash-key-32-bytes"),
        encryption_key=SecretStr("building-lifecycle-encryption-key-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("building-lifecycle-session-hash-key-32-bytes")
    )
    recorder = ApiEvidenceRecorder(
        heading="Phase 1L-C-A 楼栋生命周期与户号业务详情 API 自动化验收记录",
        test_file="tests/test_building_lifecycle_api.py",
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
                app.dependency_overrides[get_wechat_auth_provider] = LifecycleWechatProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    login = await recorder.request(
                        client,
                        title="负责人登录",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload("owner-one"),
                    )
                    assert login.status_code == 200
                    first_token = login.json()["data"]["access_token"]
                    first_auth = {"Authorization": f"Bearer {first_token}"}
                    workspace = await create_workspace(
                        recorder,
                        client,
                        auth=first_auth,
                        title="创建生命周期验收物业作用域",
                        tenant_name="虚构生命周期物业",
                        community_name="虚构生命周期小区",
                    )
                    membership_id = UUID(str(workspace["membership_id"]))

                    create_payload = await preview_payload(
                        recorder,
                        client,
                        auth=first_auth,
                        title="预览待编辑楼栋真实结构",
                        plan={
                            "name": "1号楼",
                            "start_floor": 1,
                            "highest_floor": 2,
                            "default_rooms_per_floor": 2,
                            "numbering_style": "floor_dash_sequence",
                            "skipped_floors": [],
                            "units": [{"unit_no": 1, "name": "1单元"}],
                            "floor_overrides": [],
                        },
                    )
                    created = await recorder.request(
                        client,
                        title="创建待编辑楼栋和结构户号",
                        method="POST",
                        path="/api/v1/buildings",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body=create_payload,
                    )
                    assert created.status_code == 201
                    building_id = created.json()["data"]["building_id"]

                    detail = await recorder.request(
                        client,
                        title="读取楼栋详情取得真实单元标识",
                        method="GET",
                        path=f"/api/v1/buildings/{building_id}",
                        headers=first_auth,
                    )
                    assert detail.status_code == 200
                    unit_id = detail.json()["data"]["units"][0]["unit_id"]
                    room_grid = await recorder.request(
                        client,
                        title="读取单元真实户号网格",
                        method="GET",
                        path=f"/api/v1/units/{unit_id}/rooms",
                        headers=first_auth,
                    )
                    assert room_grid.status_code == 200
                    assert room_grid.json()["data"]["total"] == 4
                    first_room = room_grid.json()["data"]["items"][2]
                    room_id = first_room["room_id"]

                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": SECURITY_CLEANER_ROLE_ID, "member_id": membership_id},
                    )
                    denied = await recorder.request(
                        client,
                        title="只读成员不能编辑楼栋",
                        method="PATCH",
                        path=f"/api/v1/buildings/{building_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"name": "无权修改", "version": 1},
                    )
                    assert denied.status_code == 403
                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": OWNER_ROLE_ID, "member_id": membership_id},
                    )

                    update_key = str(uuid4())
                    renamed = await recorder.request(
                        client,
                        title="编辑楼栋名称并递增乐观锁版本",
                        method="PATCH",
                        path=f"/api/v1/buildings/{building_id}",
                        headers={**first_auth, "Idempotency-Key": update_key},
                        json_body={"name": "  迎宾   1号楼 ", "version": 1},
                    )
                    assert renamed.status_code == 200
                    assert renamed.json()["data"] == {
                        "building_id": building_id,
                        "name": "迎宾 1号楼",
                        "status": "active",
                        "version": 2,
                        "idempotency_replayed": False,
                    }
                    replay = await recorder.request(
                        client,
                        title="楼栋编辑相同幂等键重放",
                        method="PATCH",
                        path=f"/api/v1/buildings/{building_id}",
                        headers={**first_auth, "Idempotency-Key": update_key},
                        json_body={"name": "  迎宾   1号楼 ", "version": 1},
                    )
                    assert replay.status_code == 200
                    assert replay.json()["data"]["version"] == 2
                    assert replay.json()["data"]["idempotency_replayed"] is True

                    stale = await recorder.request(
                        client,
                        title="旧版本编辑返回版本冲突",
                        method="PATCH",
                        path=f"/api/v1/buildings/{building_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"name": "过期修改", "version": 1},
                    )
                    assert stale.status_code == 409
                    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"

                    room_before = await recorder.request(
                        client,
                        title="读取户号默认正式属性",
                        method="GET",
                        path=f"/api/v1/rooms/{room_id}",
                        headers=first_auth,
                    )
                    assert room_before.status_code == 200
                    assert room_before.json()["data"]["living_status"] == "unknown"
                    assert room_before.json()["data"]["room_tags"] == []
                    assert room_before.json()["data"]["customer_nature_score"] is None
                    assert room_before.json()["data"]["customer_type"] is None

                    room_update_key = str(uuid4())
                    room_updated = await recorder.request(
                        client,
                        title="修改户号房号面积和客户属性",
                        method="PATCH",
                        path=f"/api/v1/rooms/{room_id}",
                        headers={**first_auth, "Idempotency-Key": room_update_key},
                        json_body={
                            "version": 1,
                            "room_no": "01A",
                            "area_sqm": "98.50",
                            "living_status": "long_stay",
                            "room_tags": ["老人", "重点关注"],
                            "customer_nature_score": 4,
                            "customer_type": "B",
                            "usage_purpose": "self_use",
                        },
                    )
                    assert room_updated.status_code == 200
                    assert room_updated.json()["data"]["display_name"] == "1-01A"
                    assert room_updated.json()["data"]["area_sqm"] == "98.50"
                    assert room_updated.json()["data"]["version"] == 2
                    assert room_updated.json()["data"]["customer_nature_score"] == 4
                    assert room_updated.json()["data"]["customer_type"] == "B"
                    room_grid_after = await recorder.request(
                        client,
                        title="户号网格返回客户类型供楼栋首页色块展示",
                        method="GET",
                        path=f"/api/v1/units/{unit_id}/rooms",
                        headers=first_auth,
                    )
                    assert room_grid_after.status_code == 200
                    grid_item = next(
                        item
                        for item in room_grid_after.json()["data"]["items"]
                        if item["room_id"] == room_id
                    )
                    assert grid_item["customer_type"] == "B"
                    room_replay = await recorder.request(
                        client,
                        title="户号修改相同幂等键不重复递增版本",
                        method="PATCH",
                        path=f"/api/v1/rooms/{room_id}",
                        headers={**first_auth, "Idempotency-Key": room_update_key},
                        json_body={
                            "version": 1,
                            "room_no": "01A",
                            "area_sqm": "98.50",
                            "living_status": "long_stay",
                            "room_tags": ["老人", "重点关注"],
                            "customer_nature_score": 4,
                            "customer_type": "B",
                            "usage_purpose": "self_use",
                        },
                    )
                    assert room_replay.status_code == 200
                    assert room_replay.json()["data"]["version"] == 2

                    duplicate_room = await recorder.request(
                        client,
                        title="同层重复户号返回字段冲突",
                        method="PATCH",
                        path=f"/api/v1/rooms/{room_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 2, "room_no": "02"},
                    )
                    assert duplicate_room.status_code == 409
                    assert duplicate_room.json()["error"]["code"] == "DUPLICATE_RESOURCE"

                    deleted_room = await recorder.request(
                        client,
                        title="物理删除无业务数据的户号",
                        method="DELETE",
                        path=f"/api/v1/rooms/{room_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 2},
                    )
                    assert deleted_room.status_code == 200
                    assert deleted_room.json()["data"]["deleted"] is True
                    assert deleted_room.json()["data"]["building_version"] == 3
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM rooms WHERE id = :id"),
                            {"id": UUID(room_id)},
                        )
                        == 0
                    )

                    for action in ("activate", "deactivate", "archive", "restore"):
                        lifecycle_gone = await recorder.request(
                            client,
                            title=f"楼栋状态动作 {action} 已下线返回 404",
                            method="POST",
                            path=f"/api/v1/buildings/{building_id}/actions/{action}",
                            headers={**first_auth, "Idempotency-Key": str(uuid4())},
                            json_body={"version": 2},
                        )
                        assert lifecycle_gone.status_code == 404

                    building_scope = (
                        await connection.execute(
                            text(
                                "SELECT tenant_id, community_id FROM buildings "
                                "WHERE id = :building_id"
                            ),
                            {"building_id": UUID(building_id)},
                        )
                    ).one()
                    shop_id = uuid4()
                    await connection.execute(
                        text(
                            "INSERT INTO shops ("
                            "id, tenant_id, community_id, building_id, shop_no, name, "
                            "floor_no, area_sqm, business_type, operation_status, status, version"
                            ") VALUES ("
                            ":id, :tenant_id, :community_id, :building_id, :shop_no, NULL, "
                            "1, 60.00, 'retail', 'self_operated', 'active', 1)"
                        ),
                        {
                            "id": shop_id,
                            "tenant_id": building_scope.tenant_id,
                            "community_id": building_scope.community_id,
                            "building_id": UUID(building_id),
                            "shop_no": "LIFECYCLE-S01",
                        },
                    )
                    blocked_delete = await recorder.request(
                        client,
                        title="存在未删除商铺时拒绝删除楼栋",
                        method="DELETE",
                        path=f"/api/v1/buildings/{building_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 3, "reason": "验证商铺财务数据保护"},
                    )
                    assert blocked_delete.status_code == 409
                    assert blocked_delete.json()["error"]["code"] == "STATE_CONFLICT"
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM shops WHERE id = :id"),
                            {"id": shop_id},
                        )
                        == 1
                    )
                    await connection.execute(
                        text("DELETE FROM shops WHERE id = :id"),
                        {"id": shop_id},
                    )

                    deleted = await recorder.request(
                        client,
                        title="无历史楼栋允许物理删除并级联结构",
                        method="DELETE",
                        path=f"/api/v1/buildings/{building_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 3, "reason": "误建楼栋清理"},
                    )
                    assert deleted.status_code == 200
                    assert deleted.json()["data"]["deleted"] is True

                    missing_building = await recorder.request(
                        client,
                        title="读取已删除楼栋按不存在处理",
                        method="GET",
                        path=f"/api/v1/buildings/{building_id}",
                        headers=first_auth,
                    )
                    assert missing_building.status_code == 404

                    second_login = await recorder.request(
                        client,
                        title="另一物业负责人登录",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload("owner-two"),
                    )
                    assert second_login.status_code == 200
                    second_token = second_login.json()["data"]["access_token"]
                    second_auth = {"Authorization": f"Bearer {second_token}"}
                    await create_workspace(
                        recorder,
                        client,
                        auth=second_auth,
                        title="创建第二个独立物业作用域",
                        tenant_name="虚构第二生命周期物业",
                        community_name="虚构第二生命周期小区",
                    )
                    cross_scope = await recorder.request(
                        client,
                        title="跨租户读取户号按不存在处理",
                        method="GET",
                        path=f"/api/v1/rooms/{room_id}",
                        headers=second_auth,
                    )
                    assert cross_scope.status_code == 404
                    assert cross_scope.json()["error"]["code"] == "RESOURCE_NOT_FOUND"

                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM buildings WHERE id = :id"),
                            {"id": UUID(building_id)},
                        )
                        == 0
                    )
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM rooms WHERE building_id = :id"),
                            {"id": UUID(building_id)},
                        )
                        == 0
                    )
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM audit_logs WHERE action = 'building.delete'")
                        )
                        == 1
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM outbox_events "
                                "WHERE event_type = 'room.updated'"
                            )
                        )
                        >= 1
                    )

                rendered = recorder.write_markdown(EVIDENCE_PATH)
                assert "请求方法：`PATCH`" in rendered
                assert "请求方法：`DELETE`" in rendered
                assert "VERSION_CONFLICT" in rendered
                assert "DUPLICATE_RESOURCE" in rendered
                assert first_token not in rendered
                assert second_token not in rendered
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
