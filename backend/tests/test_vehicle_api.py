import os
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.api.v1.vehicles import get_vehicle_data_protector
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.domains.vehicles.security import VehicleDataProtector
from app.infrastructure.database import get_session
from app.infrastructure.wechat import get_wechat_auth_provider
from app.main import create_app
from tests.api_evidence import ApiEvidenceRecorder
from tests.building_api_helpers import building_plan, preview_and_create_building

OWNER_ROLE_ID = UUID("e25d4021-8299-54ca-840a-1d65f1394be6")
SECURITY_CLEANER_ROLE_ID = UUID("ef439689-460c-5374-afe9-9e1fecba8ba2")
EVIDENCE_PATH = (
    Path(__file__).resolve().parents[2] / "harness/evidence/runs/PHASE-1M-C/api/API验收记录.md"
)


class VehicleWechatProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"vehicle-openid-{code}",
            unionid=None,
            session_key=SecretStr("vehicle-provider-session-key"),
        )


def login_payload(code: str) -> dict[str, object]:
    return {
        "code": code,
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-11T15:00:00+08:00",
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


async def create_building_rooms(
    recorder: ApiEvidenceRecorder,
    client: AsyncClient,
    *,
    auth: dict[str, str],
    building_name: str,
    room_count: int,
) -> tuple[str, list[str]]:
    created = await preview_and_create_building(
        recorder,
        client,
        auth=auth,
        title=f"创建{building_name}与车辆验收户号",
        plan=building_plan(building_name, room_count=room_count),
    )
    assert created.status_code == 201
    building_id = created.json()["data"]["building_id"]
    detail = await recorder.request(
        client,
        title=f"读取{building_name}取得真实单元",
        method="GET",
        path=f"/api/v1/buildings/{building_id}",
        headers=auth,
    )
    assert detail.status_code == 200
    unit_id = detail.json()["data"]["units"][0]["unit_id"]
    rooms = await recorder.request(
        client,
        title=f"读取{building_name}取得真实户号",
        method="GET",
        path=f"/api/v1/units/{unit_id}/rooms",
        headers=auth,
    )
    assert rooms.status_code == 200
    room_ids = [item["room_id"] for item in rooms.json()["data"]["items"]]
    assert len(room_ids) == room_count
    return building_id, room_ids


@pytest.mark.anyio
async def test_vehicle_plate_protection_reuse_history_permissions_and_scope() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for vehicle API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    identity_protector = IdentityProtector(
        hash_key=SecretStr("vehicle-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("vehicle-identity-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("vehicle-session-token-key-at-least-32-bytes")
    )
    vehicle_protector = VehicleDataProtector(
        secret_key=SecretStr("vehicle-data-protection-key-at-least-32-bytes")
    )
    recorder = ApiEvidenceRecorder(
        heading="Phase 1M-C Vehicle、车牌保护与户号车辆关系 API 自动化验收记录",
        test_file="tests/test_vehicle_api.py",
    )
    plate_number = "粤B12345"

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
                app.dependency_overrides[get_wechat_auth_provider] = VehicleWechatProvider
                app.dependency_overrides[get_identity_protector] = lambda: identity_protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager
                app.dependency_overrides[get_vehicle_data_protector] = lambda: vehicle_protector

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
                        title="创建车辆关系验收物业作用域",
                        tenant_name="虚构车辆关系物业",
                        community_name="虚构车辆关系小区",
                    )
                    membership_id = UUID(str(workspace["membership_id"]))
                    building_id, room_ids = await create_building_rooms(
                        recorder,
                        client,
                        auth=first_auth,
                        building_name="车辆关系验收楼",
                        room_count=2,
                    )
                    first_room_id, second_room_id = room_ids

                    first_key = str(uuid4())
                    first_binding = await recorder.request(
                        client,
                        title="创建受保护 Vehicle 并绑定首个户号",
                        method="POST",
                        path=f"/api/v1/rooms/{first_room_id}/vehicles",
                        headers={**first_auth, "Idempotency-Key": first_key},
                        json_body={
                            "vehicle": {
                                "plate_number": plate_number,
                                "plate_color": "blue",
                                "vehicle_type": "small_car",
                                "brand": "虚构品牌",
                            },
                            "relation_type": "resident",
                        },
                    )
                    assert first_binding.status_code == 201
                    first_data = first_binding.json()["data"]
                    first_binding_id = first_data["binding_id"]
                    vehicle_id = first_data["vehicle"]["vehicle_id"]
                    assert first_data["vehicle"]["display_plate_number"] == "粤B***45"
                    assert first_data["vehicle"]["full_plate_number"] is None

                    replay = await recorder.request(
                        client,
                        title="相同幂等键重放不重复创建车辆或关系",
                        method="POST",
                        path=f"/api/v1/rooms/{first_room_id}/vehicles",
                        headers={**first_auth, "Idempotency-Key": first_key},
                        json_body={
                            "vehicle": {
                                "plate_number": plate_number,
                                "plate_color": "blue",
                                "vehicle_type": "small_car",
                                "brand": "虚构品牌",
                            },
                            "relation_type": "resident",
                        },
                    )
                    assert replay.status_code == 201
                    assert replay.json()["data"]["idempotency_replayed"] is True

                    reused = await recorder.request(
                        client,
                        title="规范化重复车牌在同小区复用 Vehicle 绑定第二户号",
                        method="POST",
                        path=f"/api/v1/rooms/{second_room_id}/vehicles",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "vehicle": {
                                "plate_number": "粤b·12 345",
                                "plate_color": "blue",
                                "vehicle_type": "small_car",
                                "brand": "虚构品牌",
                            },
                            "relation_type": "resident",
                        },
                    )
                    assert reused.status_code == 201
                    assert reused.json()["data"]["vehicle"]["vehicle_id"] == vehicle_id

                    brand_search = await recorder.request(
                        client,
                        title="按品牌搜索当前小区车辆并返回脱敏结果",
                        method="POST",
                        path="/api/v1/vehicles/actions/search",
                        headers=first_auth,
                        json_body={"brand": "虚构", "page_size": 10},
                    )
                    assert brand_search.status_code == 200
                    brand_search_data = brand_search.json()["data"]
                    assert len(brand_search_data["items"]) == 1
                    assert brand_search_data["next_cursor"] is None
                    assert brand_search_data["has_more"] is False
                    assert brand_search_data["items"][0]["vehicle"]["full_plate_number"] is None
                    assert len(brand_search_data["items"][0]["room_labels"]) == 2

                    plate_search = await recorder.request(
                        client,
                        title="有写权限时按受保护车牌精确搜索车辆",
                        method="POST",
                        path="/api/v1/vehicles/actions/search",
                        headers=first_auth,
                        json_body={"plate_number": plate_number},
                    )
                    assert plate_search.status_code == 200
                    assert len(plate_search.json()["data"]["items"]) == 1
                    assert (
                        plate_search.json()["data"]["items"][0]["vehicle"]["full_plate_number"]
                        is None
                    )

                    duplicate_binding = await recorder.request(
                        client,
                        title="同一户号不能重复绑定同一 Vehicle",
                        method="POST",
                        path=f"/api/v1/rooms/{first_room_id}/vehicles",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"vehicle_id": vehicle_id, "relation_type": "resident"},
                    )
                    assert duplicate_binding.status_code == 409
                    assert duplicate_binding.json()["error"]["code"] == "DUPLICATE_RESOURCE"

                    metadata_conflict = await recorder.request(
                        client,
                        title="相同车牌但冲突元数据返回稳定冲突",
                        method="POST",
                        path=f"/api/v1/rooms/{second_room_id}/vehicles",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "vehicle": {
                                "plate_number": plate_number,
                                "plate_color": "yellow",
                                "vehicle_type": "small_car",
                                "brand": "虚构品牌",
                            },
                            "relation_type": "resident",
                        },
                    )
                    assert metadata_conflict.status_code == 409
                    assert metadata_conflict.json()["error"]["code"] == "DUPLICATE_RESOURCE"

                    masked = await recorder.request(
                        client,
                        title="默认列表只返回脱敏车牌",
                        method="GET",
                        path=f"/api/v1/rooms/{first_room_id}/vehicles",
                        headers=first_auth,
                    )
                    assert masked.status_code == 200
                    assert masked.json()["data"]["items"][0]["vehicle"]["full_plate_number"] is None

                    sensitive = await recorder.request(
                        client,
                        title="有写权限时显式读取完整车牌",
                        method="GET",
                        path=(f"/api/v1/rooms/{first_room_id}/vehicles?include_sensitive=true"),
                        headers=first_auth,
                    )
                    assert sensitive.status_code == 200
                    assert (
                        sensitive.json()["data"]["items"][0]["vehicle"]["full_plate_number"]
                        == plate_number
                    )

                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": SECURITY_CLEANER_ROLE_ID, "member_id": membership_id},
                    )
                    denied_sensitive = await recorder.request(
                        client,
                        title="只读成员不能读取完整车牌",
                        method="GET",
                        path=(f"/api/v1/rooms/{first_room_id}/vehicles?include_sensitive=true"),
                        headers=first_auth,
                    )
                    assert denied_sensitive.status_code == 403
                    denied_plate_search = await recorder.request(
                        client,
                        title="只读成员不能使用完整车牌精确检索",
                        method="POST",
                        path="/api/v1/vehicles/actions/search",
                        headers=first_auth,
                        json_body={"plate_number": plate_number},
                    )
                    assert denied_plate_search.status_code == 403
                    readonly_brand_search = await recorder.request(
                        client,
                        title="只读成员仍可按品牌检索脱敏车辆",
                        method="POST",
                        path="/api/v1/vehicles/actions/search",
                        headers=first_auth,
                        json_body={"brand": "虚构"},
                    )
                    assert readonly_brand_search.status_code == 200
                    readonly_masked = await recorder.request(
                        client,
                        title="只读成员仍可读取脱敏车辆列表",
                        method="GET",
                        path=f"/api/v1/rooms/{first_room_id}/vehicles",
                        headers=first_auth,
                    )
                    assert readonly_masked.status_code == 200
                    denied_bind = await recorder.request(
                        client,
                        title="只读成员不能绑定车辆",
                        method="POST",
                        path=f"/api/v1/rooms/{first_room_id}/vehicles",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"vehicle_id": vehicle_id, "relation_type": "other"},
                    )
                    assert denied_bind.status_code == 403
                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": OWNER_ROLE_ID, "member_id": membership_id},
                    )

                    stale_unbind = await recorder.request(
                        client,
                        title="旧关系版本返回稳定版本冲突",
                        method="DELETE",
                        path=(f"/api/v1/rooms/{first_room_id}/vehicles/{first_binding_id}"),
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 99, "reason": "虚构错误版本验证"},
                    )
                    assert stale_unbind.status_code == 409
                    assert stale_unbind.json()["error"]["code"] == "VERSION_CONFLICT"

                    unbound = await recorder.request(
                        client,
                        title="填写原因后停用车辆关系并保留历史",
                        method="DELETE",
                        path=(f"/api/v1/rooms/{first_room_id}/vehicles/{first_binding_id}"),
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1, "reason": "住户车辆关系已核验变更"},
                    )
                    assert unbound.status_code == 200
                    assert unbound.json()["data"]["status"] == "inactive"

                    rebound = await recorder.request(
                        client,
                        title="解除后可使用同一 Vehicle 建立新关系",
                        method="POST",
                        path=f"/api/v1/rooms/{first_room_id}/vehicles",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"vehicle_id": vehicle_id, "relation_type": "tenant"},
                    )
                    assert rebound.status_code == 201
                    assert rebound.json()["data"]["binding_id"] != first_binding_id

                    protected_delete = await recorder.request(
                        client,
                        title="已有车辆历史的楼栋草稿禁止物理删除",
                        method="DELETE",
                        path=f"/api/v1/buildings/{building_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1, "reason": "验证车辆依赖删除保护"},
                    )
                    assert protected_delete.status_code == 409
                    assert protected_delete.json()["error"]["code"] == "STATE_CONFLICT"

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
                        title="创建第二个独立车辆作用域",
                        tenant_name="虚构第二车辆物业",
                        community_name="虚构第二车辆小区",
                    )
                    _, second_scope_rooms = await create_building_rooms(
                        recorder,
                        client,
                        auth=second_auth,
                        building_name="第二车辆验收楼",
                        room_count=1,
                    )
                    cross_room = await recorder.request(
                        client,
                        title="跨租户户号车辆列表按不存在处理",
                        method="GET",
                        path=f"/api/v1/rooms/{first_room_id}/vehicles",
                        headers=second_auth,
                    )
                    assert cross_room.status_code == 404
                    cross_vehicle = await recorder.request(
                        client,
                        title="跨租户已知 Vehicle ID 绑定按不存在处理",
                        method="POST",
                        path=f"/api/v1/rooms/{second_scope_rooms[0]}/vehicles",
                        headers={**second_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"vehicle_id": vehicle_id, "relation_type": "resident"},
                    )
                    assert cross_vehicle.status_code == 404

                    protected = vehicle_protector.protect_plate_number(SecretStr(plate_number))
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM vehicles "
                                "WHERE plate_number_hash = :plate_number_hash"
                            ),
                            {"plate_number_hash": protected.plate_number_hash},
                        )
                        == 1
                    )
                    stored_ciphertext = await connection.scalar(
                        text("SELECT plate_number_ciphertext FROM vehicles WHERE id = :vehicle_id"),
                        {"vehicle_id": UUID(vehicle_id)},
                    )
                    assert plate_number.encode() not in bytes(stored_ciphertext)
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM room_vehicle_bindings "
                                "WHERE id = :binding_id AND status = 'inactive' "
                                "AND ended_at IS NOT NULL"
                            ),
                            {"binding_id": UUID(first_binding_id)},
                        )
                        == 1
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM room_vehicle_bindings "
                                "WHERE vehicle_id = :vehicle_id"
                            ),
                            {"vehicle_id": UUID(vehicle_id)},
                        )
                        == 3
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM audit_logs "
                                "WHERE action IN ('room_vehicle.bind', 'room_vehicle.unbind')"
                            )
                        )
                        == 4
                    )

                rendered = recorder.write_markdown(EVIDENCE_PATH)
                assert "请求方法：`POST`" in rendered
                assert "请求方法：`DELETE`" in rendered
                assert "VERSION_CONFLICT" in rendered
                assert "DUPLICATE_RESOURCE" in rendered
                for secret in (first_token, second_token, plate_number, "粤b·12 345"):
                    assert secret not in rendered
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
