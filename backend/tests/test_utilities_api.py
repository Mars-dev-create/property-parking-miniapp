import os
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.api.v1.utilities import get_utility_file_storage
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.infrastructure.database import get_session
from app.infrastructure.file_storage import FileStorage
from app.infrastructure.wechat import get_wechat_auth_provider
from app.main import create_app
from tests.api_evidence import ApiEvidenceRecorder
from tests.building_api_helpers import building_plan, preview_and_create_building

OWNER_ROLE_ID = UUID("e25d4021-8299-54ca-840a-1d65f1394be6")
UTILITY_WORKER_ROLE_ID = UUID("cb269979-a3e9-5d05-99ff-4a8fd709c8ee")
SECURITY_CLEANER_ROLE_ID = UUID("ef439689-460c-5374-afe9-9e1fecba8ba2")
EVIDENCE_PATH = (
    Path(__file__).resolve().parents[2] / "harness/evidence/runs/PHASE-1O/api/API验收记录.md"
)


class UtilityApiWechatProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"utilities-api-openid-{code}",
            unionid=None,
            session_key=SecretStr("utilities-api-provider-session-key"),
        )


def login_payload(code: str) -> dict[str, object]:
    return {
        "code": code,
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-12T09:00:00+08:00",
        },
    }


@pytest.mark.anyio
async def test_room_utilities_meter_reading_issue_correction_and_scope(tmp_path: Path) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for utilities API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("utilities-api-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("utilities-api-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("utilities-api-session-hash-key-at-least-32-bytes")
    )
    recorder = ApiEvidenceRecorder(
        heading="Phase 1O 户号水电费 API 自动化验收记录",
        test_file="tests/test_utilities_api.py",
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
                app.dependency_overrides[get_wechat_auth_provider] = UtilityApiWechatProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager
                app.dependency_overrides[get_utility_file_storage] = lambda: FileStorage(
                    tmp_path / "files"
                )

                async with AsyncClient(
                    transport=ASGITransport(app=app), base_url="http://testserver"
                ) as client:
                    unauthorized = await recorder.request(
                        client,
                        title="未登录登记水表被拒绝",
                        method="POST",
                        path=f"/api/v1/rooms/{uuid4()}/utility-meters",
                        headers={"Idempotency-Key": str(uuid4())},
                        json_body={
                            "utility_type": "water",
                            "meter_kind": "fixed",
                            "meter_number": "W-001",
                            "installed_on": "2026-01-01",
                            "initial_reading": "100.000",
                        },
                    )
                    assert unauthorized.status_code == 401

                    login = await recorder.request(
                        client,
                        title="负责人登录水电验收作用域",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload("owner"),
                    )
                    token = login.json()["data"]["access_token"]
                    auth = {"Authorization": f"Bearer {token}"}

                    workspace = await recorder.request(
                        client,
                        title="创建虚构水电验收物业",
                        method="POST",
                        path="/api/v1/tenants",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "tenant_name": "虚构水电验收物业",
                            "community_name": "虚构水电验收小区",
                        },
                    )
                    membership_id = UUID(workspace.json()["data"]["membership_id"])

                    first_building = await preview_and_create_building(
                        recorder,
                        client,
                        auth=auth,
                        title="创建首栋水电验收楼",
                        plan=building_plan("水电验收一号楼", room_count=1),
                    )
                    first_building_id = first_building.json()["data"]["building_id"]
                    await recorder.request(
                        client,
                        title="启用首栋水电验收楼",
                        method="POST",
                        path=f"/api/v1/buildings/{first_building_id}/actions/activate",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1},
                    )
                    first_detail = await client.get(
                        f"/api/v1/buildings/{first_building_id}", headers=auth
                    )
                    first_unit_id = first_detail.json()["data"]["units"][0]["unit_id"]
                    first_grid = await client.get(
                        f"/api/v1/units/{first_unit_id}/rooms", headers=auth
                    )
                    room_id = first_grid.json()["data"]["items"][0]["room_id"]

                    second_building = await preview_and_create_building(
                        recorder,
                        client,
                        auth=auth,
                        title="创建第二栋用于范围拒绝",
                        plan=building_plan("水电验收二号楼", room_count=1),
                    )
                    second_building_id = second_building.json()["data"]["building_id"]
                    await recorder.request(
                        client,
                        title="启用第二栋用于范围拒绝",
                        method="POST",
                        path=f"/api/v1/buildings/{second_building_id}/actions/activate",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1},
                    )
                    second_detail = await client.get(
                        f"/api/v1/buildings/{second_building_id}", headers=auth
                    )
                    second_unit_id = second_detail.json()["data"]["units"][0]["unit_id"]
                    second_grid = await client.get(
                        f"/api/v1/units/{second_unit_id}/rooms", headers=auth
                    )
                    second_room_id = second_grid.json()["data"]["items"][0]["room_id"]

                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": SECURITY_CLEANER_ROLE_ID, "member_id": membership_id},
                    )
                    denied = await recorder.request(
                        client,
                        title="保洁保安没有水电写权限",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/utility-meters",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "utility_type": "water",
                            "meter_kind": "fixed",
                            "meter_number": "W-001",
                            "installed_on": "2026-01-01",
                            "initial_reading": "100.000",
                        },
                    )
                    assert denied.status_code == 403
                    denied_meter_batch_preview = await recorder.request(
                        client,
                        title="保洁保安不能预检单元批量登记表计",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-meters/actions/batch-preview"
                        ),
                        headers=auth,
                        json_body={
                            "utility_type": "electricity",
                            "installed_on": "2026-01-01",
                        },
                    )
                    assert denied_meter_batch_preview.status_code == 403
                    denied_batch_preview = await recorder.request(
                        client,
                        title="保洁保安不能预检单元批量抄表",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-records/actions/batch-preview"
                        ),
                        headers=auth,
                        json_body={
                            "utility_type": "electricity",
                            "billing_year": 2026,
                            "billing_month": 8,
                            "unit_price": "0.8000",
                            "due_date": "2026-08-31",
                        },
                    )
                    assert denied_batch_preview.status_code == 403
                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": OWNER_ROLE_ID, "member_id": membership_id},
                    )

                    meter_key = str(uuid4())
                    meter_payload = {
                        "utility_type": "water",
                        "meter_kind": "fixed",
                        "meter_number": "W-001",
                        "installed_on": "2026-01-01",
                        "initial_reading": "100.000",
                    }
                    meter = await recorder.request(
                        client,
                        title="为户号登记当前水表",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/utility-meters",
                        headers={**auth, "Idempotency-Key": meter_key},
                        json_body=meter_payload,
                    )
                    assert meter.status_code == 201
                    assert meter.json()["data"]["meter_kind"] == "fixed"
                    meter_id = meter.json()["data"]["meter_id"]
                    replay = await recorder.request(
                        client,
                        title="相同幂等键重放不重复创建水表",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/utility-meters",
                        headers={**auth, "Idempotency-Key": meter_key},
                        json_body=meter_payload,
                    )
                    assert replay.json()["data"]["idempotency_replayed"] is True
                    duplicate_meter = await recorder.request(
                        client,
                        title="同户号重复有效水表被拒绝",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/utility-meters",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={**meter_payload, "meter_number": "W-002"},
                    )
                    assert duplicate_meter.status_code == 409

                    meter_batch_scope = {
                        "utility_type": "electricity",
                        "installed_on": "2026-01-01",
                    }
                    meter_batch_preview = await recorder.request(
                        client,
                        title="预检单元电表批量初始化范围",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-meters/actions/batch-preview"
                        ),
                        headers=auth,
                        json_body=meter_batch_scope,
                    )
                    assert meter_batch_preview.status_code == 200
                    assert meter_batch_preview.json()["data"]["ready_count"] == 1
                    assert meter_batch_preview.json()["data"]["existing_meter_count"] == 0

                    await connection.execute(
                        text("UPDATE rooms SET version = version + 1 WHERE id = :room_id"),
                        {"room_id": UUID(room_id)},
                    )
                    stale_meter_batch = await recorder.request(
                        client,
                        title="户号版本变化使表计批量预检令牌失效",
                        method="POST",
                        path=(f"/api/v1/units/{first_unit_id}/utility-meters/actions/batch-create"),
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            **meter_batch_scope,
                            "preview_token": meter_batch_preview.json()["data"]["preview_token"],
                            "entries": [
                                {
                                    "room_id": room_id,
                                    "meter_number": "E-STALE",
                                    "initial_reading": "50.000",
                                }
                            ],
                        },
                    )
                    assert stale_meter_batch.status_code == 409
                    assert stale_meter_batch.json()["error"]["code"] == "VERSION_CONFLICT"

                    fresh_meter_batch_preview = await recorder.request(
                        client,
                        title="重新预检单元电表批量初始化范围",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-meters/actions/batch-preview"
                        ),
                        headers=auth,
                        json_body=meter_batch_scope,
                    )
                    meter_batch_key = str(uuid4())
                    meter_batch_payload = {
                        **meter_batch_scope,
                        "preview_token": fresh_meter_batch_preview.json()["data"]["preview_token"],
                        "entries": [
                            {
                                "room_id": room_id,
                                "meter_number": " E-001 ",
                                "initial_reading": "50.000",
                            }
                        ],
                    }
                    electricity_meter_batch = await recorder.request(
                        client,
                        title="原子批量初始化单元电表",
                        method="POST",
                        path=(f"/api/v1/units/{first_unit_id}/utility-meters/actions/batch-create"),
                        headers={**auth, "Idempotency-Key": meter_batch_key},
                        json_body=meter_batch_payload,
                    )
                    assert electricity_meter_batch.status_code == 201
                    assert electricity_meter_batch.json()["data"]["created_count"] == 1
                    assert electricity_meter_batch.json()["data"]["items"][0]["meter_number"] == (
                        "E-001"
                    )
                    meter_batch_replay = await recorder.request(
                        client,
                        title="相同幂等键重放不重复批量初始化表计",
                        method="POST",
                        path=(f"/api/v1/units/{first_unit_id}/utility-meters/actions/batch-create"),
                        headers={**auth, "Idempotency-Key": meter_batch_key},
                        json_body=meter_batch_payload,
                    )
                    assert meter_batch_replay.json()["data"]["idempotency_replayed"] is True
                    meter_batch_after = await recorder.request(
                        client,
                        title="批量初始化后预检明确显示已有表计",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-meters/actions/batch-preview"
                        ),
                        headers=auth,
                        json_body=meter_batch_scope,
                    )
                    assert meter_batch_after.json()["data"]["ready_count"] == 0
                    assert meter_batch_after.json()["data"]["existing_meter_count"] == 1
                    batch_preview_payload = {
                        "utility_type": "electricity",
                        "billing_year": 2026,
                        "billing_month": 8,
                        "unit_price": "0.8000",
                        "due_date": "2026-08-31",
                    }
                    batch_preview = await recorder.request(
                        client,
                        title="预检单元八月批量电表读数",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-records/actions/batch-preview"
                        ),
                        headers=auth,
                        json_body=batch_preview_payload,
                    )
                    assert batch_preview.status_code == 200
                    batch_preview_data = batch_preview.json()["data"]
                    assert batch_preview_data["target_room_count"] == 1
                    assert batch_preview_data["ready_count"] == 1
                    assert batch_preview_data["items"][0]["previous_reading"] == "50.000"

                    invalid_batch = await recorder.request(
                        client,
                        title="批量抄表任一读数倒退时整批拒绝",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-records/actions/batch-create"
                        ),
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            **batch_preview_payload,
                            "preview_token": batch_preview_data["preview_token"],
                            "entries": [{"room_id": room_id, "current_reading": "49.999"}],
                        },
                    )
                    assert invalid_batch.status_code == 422
                    invalid_batch_count = await connection.scalar(
                        text(
                            "SELECT count(*) FROM utility_records "
                            "WHERE room_id = :room_id AND utility_type = 'electricity'"
                        ),
                        {"room_id": UUID(room_id)},
                    )
                    assert invalid_batch_count == 0

                    batch_key = str(uuid4())
                    batch_create_payload = {
                        **batch_preview_payload,
                        "preview_token": batch_preview_data["preview_token"],
                        "entries": [{"room_id": room_id, "current_reading": "55.000"}],
                    }
                    batch_created = await recorder.request(
                        client,
                        title="原子批量录入单元电表读数并立即生效",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-records/actions/batch-create"
                        ),
                        headers={**auth, "Idempotency-Key": batch_key},
                        json_body=batch_create_payload,
                    )
                    assert batch_created.status_code == 201
                    assert batch_created.json()["data"]["created_count"] == 1
                    assert batch_created.json()["data"]["items"][0]["reading_status"] == "issued"
                    assert batch_created.json()["data"]["items"][0]["amount_payable"] == "4.00"
                    electricity_record_id = batch_created.json()["data"]["items"][0]["record_id"]
                    batch_replay = await recorder.request(
                        client,
                        title="相同幂等键重放不重复批量创建读数",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-records/actions/batch-create"
                        ),
                        headers={**auth, "Idempotency-Key": batch_key},
                        json_body=batch_create_payload,
                    )
                    assert batch_replay.json()["data"]["idempotency_replayed"] is True

                    september_batch_payload = {
                        **batch_preview_payload,
                        "billing_month": 9,
                        "due_date": "2026-09-30",
                    }
                    september_batch_preview = await recorder.request(
                        client,
                        title="预检九月批量电表读数并冻结读数基线",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-records/actions/batch-preview"
                        ),
                        headers=auth,
                        json_body=september_batch_payload,
                    )
                    assert (
                        september_batch_preview.json()["data"]["items"][0]["previous_reading"]
                        == "55.000"
                    )
                    await connection.execute(
                        text("UPDATE utility_records SET version = version + 1 WHERE id = :id"),
                        {"id": UUID(electricity_record_id)},
                    )
                    stale_batch = await recorder.request(
                        client,
                        title="过期批量抄表令牌被版本冲突拒绝",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-records/actions/batch-create"
                        ),
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            **september_batch_payload,
                            "preview_token": september_batch_preview.json()["data"][
                                "preview_token"
                            ],
                            "entries": [{"room_id": room_id, "current_reading": "60.000"}],
                        },
                    )
                    assert stale_batch.status_code == 409
                    assert stale_batch.json()["error"]["code"] == "VERSION_CONFLICT"

                    finalize_preview_gone = await recorder.request(
                        client,
                        title="批量结算预检路由已下线返回 404",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-records/actions/"
                            "batch-finalize-preview"
                        ),
                        headers=auth,
                        json_body={
                            "utility_type": "electricity",
                            "billing_year": 2026,
                            "billing_month": 8,
                        },
                    )
                    assert finalize_preview_gone.status_code == 404
                    finalize_gone = await recorder.request(
                        client,
                        title="批量结算路由已下线返回 404",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-records/actions/batch-finalize"
                        ),
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "utility_type": "electricity",
                            "billing_year": 2026,
                            "billing_month": 8,
                            "preview_token": "0" * 64,
                        },
                    )
                    assert finalize_gone.status_code == 404
                    issued_state = await connection.scalar(
                        text("SELECT reading_status FROM utility_records WHERE id = :record_id"),
                        {"record_id": UUID(electricity_record_id)},
                    )
                    assert issued_state == "issued"
                    created_event_count = await connection.scalar(
                        text(
                            "SELECT count(*) FROM outbox_events "
                            "WHERE event_type = 'utility_records.batch_created'"
                        ),
                    )
                    assert created_event_count >= 1

                    record_payload = {
                        "utility_type": "water",
                        "billing_year": 2026,
                        "billing_month": 8,
                        "current_reading": "112.345",
                        "unit_price": "3.5000",
                        "due_date": "2026-08-31",
                    }
                    record = await recorder.request(
                        client,
                        title="录入八月水表读数并立即生效",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/utility-records",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body=record_payload,
                    )
                    assert record.status_code == 201
                    assert record.json()["data"]["previous_reading"] == "100.000"
                    assert record.json()["data"]["reading_status"] == "issued"
                    assert record.json()["data"]["usage_amount"] == "12.345"
                    assert record.json()["data"]["amount_payable"] == "43.21"
                    record_id = record.json()["data"]["record_id"]

                    duplicate_record = await recorder.request(
                        client,
                        title="同户号同类型同月份重复记录被拒绝",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/utility-records",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body=record_payload,
                    )
                    assert duplicate_record.status_code == 409

                    removed_upload_route = await client.post(
                        "/api/v1/utilities/payment-proofs",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        files={"file": ("legacy.png", b"not-a-png", "image/png")},
                    )
                    assert removed_upload_route.status_code == 404

                    invalid_proof = await recorder.request(
                        client,
                        title="伪造 PNG 的水电缴费凭证被拒绝",
                        method="POST",
                        path=f"/api/v1/utility-records/{record_id}/payment-proofs",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        files={"file": ("invalid.png", b"not-a-png", "image/png")},
                    )
                    assert invalid_proof.status_code == 422
                    assert invalid_proof.json()["error"]["code"] == ("BUSINESS_RULE_VIOLATION")
                    proof_content = bytes.fromhex(
                        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                        "0000000d4944415408d763f8cfc0f01f00050001ff89993d1d0000000049454e44"
                        "ae426082"
                    )
                    uploaded_proof = await recorder.request(
                        client,
                        title="按住宅水电记录上传真实缴费凭证",
                        method="POST",
                        path=f"/api/v1/utility-records/{record_id}/payment-proofs",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        files={"file": ("utility-receipt.png", proof_content, "image/png")},
                    )
                    assert uploaded_proof.status_code == 201
                    proof_file_id = uploaded_proof.json()["data"]["proof_file_id"]

                    partial_payment = await recorder.request(
                        client,
                        title="登记八月水费部分缴费",
                        method="POST",
                        path=f"/api/v1/utility-records/{record_id}/actions/record-payment",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "version": 1,
                            "amount": "10.00",
                            "method": "cash",
                            "paid_at": "2026-08-12T12:30:00+08:00",
                            "proof_file_id": proof_file_id,
                        },
                    )
                    assert partial_payment.status_code == 201
                    assert partial_payment.json()["data"]["record"]["amount_paid"] == "10.00"
                    assert partial_payment.json()["data"]["record"]["payment_status"] == (
                        "partially_paid"
                    )
                    payment_id = partial_payment.json()["data"]["payment"]["payment_id"]

                    utility_proof = await recorder.request(
                        client,
                        title="按住宅水电权限读取已绑定缴费凭证",
                        method="GET",
                        path=f"/api/v1/utility-payment-proofs/{proof_file_id}/content",
                        headers=auth,
                    )
                    assert utility_proof.status_code == 200
                    assert utility_proof.headers["content-type"] == "image/png"
                    assert utility_proof.content == proof_content

                    paid_correction = await recorder.request(
                        client,
                        title="存在实缴的水电记录不能直接更正",
                        method="POST",
                        path=f"/api/v1/utility-records/{record_id}/actions/correct",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "version": 2,
                            "current_reading": "113.000",
                            "unit_price": "3.5000",
                            "due_date": "2026-08-31",
                            "reason": "缴费后尝试覆盖",
                        },
                    )
                    assert paid_correction.status_code == 409

                    payment_history = await recorder.request(
                        client,
                        title="查询水电缴费流水",
                        method="GET",
                        path=f"/api/v1/utility-records/{record_id}/payments",
                        headers=auth,
                    )
                    assert payment_history.status_code == 200
                    assert payment_history.json()["data"]["total"] == 1

                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": SECURITY_CLEANER_ROLE_ID, "member_id": membership_id},
                    )
                    readonly_history = await recorder.request(
                        client,
                        title="只读角色可查看住宅水电缴费流水",
                        method="GET",
                        path=f"/api/v1/utility-records/{record_id}/payments",
                        headers=auth,
                    )
                    assert readonly_history.status_code == 200
                    readonly_reverse = await client.post(
                        f"/api/v1/utility-payments/{payment_id}/actions/reverse",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json={"bill_version": 2, "reason": "只读角色不可冲正"},
                    )
                    assert readonly_reverse.status_code == 403
                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": OWNER_ROLE_ID, "member_id": membership_id},
                    )

                    reversed_payment = await recorder.request(
                        client,
                        title="冲正八月水费部分缴费",
                        method="POST",
                        path=f"/api/v1/utility-payments/{payment_id}/actions/reverse",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={"bill_version": 2, "reason": "现金登记金额有误"},
                    )
                    assert reversed_payment.status_code == 201
                    assert reversed_payment.json()["data"]["record"]["amount_paid"] == "0.00"

                    direct_edit = await recorder.request(
                        client,
                        title="读数就地编辑路由已下线返回 404",
                        method="PATCH",
                        path=f"/api/v1/utility-records/{record_id}",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 3, "current_reading": "113.000"},
                    )
                    assert direct_edit.status_code == 404

                    correction = await recorder.request(
                        client,
                        title="已生效读数创建更正版本并保留原记录",
                        method="POST",
                        path=f"/api/v1/utility-records/{record_id}/actions/correct",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "version": 3,
                            "current_reading": "113.000",
                            "unit_price": "3.5000",
                            "due_date": "2026-08-31",
                            "reason": "抄表数字录入错误",
                        },
                    )
                    assert correction.status_code == 201
                    assert correction.json()["data"]["supersedes_id"] == record_id
                    assert correction.json()["data"]["reading_status"] == "issued"
                    assert correction.json()["data"]["usage_amount"] == "13.000"
                    original_state = await connection.scalar(
                        text("SELECT reading_status FROM utility_records WHERE id = :record_id"),
                        {"record_id": UUID(record_id)},
                    )
                    assert original_state == "corrected"

                    replacement = await recorder.request(
                        client,
                        title="换表保留旧表终止和新表初始读数",
                        method="POST",
                        path=f"/api/v1/utility-meters/{meter_id}/actions/replace",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "version": 1,
                            "new_meter_number": "W-NEW-001",
                            "replaced_at": "2026-08-12T12:00:00+08:00",
                            "old_final_reading": "113.000",
                            "new_initial_reading": "0.000",
                            "reason": "旧表损坏更换",
                        },
                    )
                    assert replacement.status_code == 200
                    assert replacement.json()["data"]["old_meter"]["status"] == "inactive"
                    assert replacement.json()["data"]["new_meter"]["status"] == "active"
                    assert replacement.json()["data"]["new_meter"]["meter_kind"] == "fixed"
                    new_meter_id = replacement.json()["data"]["new_meter"]["meter_id"]
                    kind_change = await recorder.request(
                        client,
                        title="把换表后的在用水表改为业主表",
                        method="POST",
                        path=f"/api/v1/utility-meters/{new_meter_id}/actions/set-kind",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1, "meter_kind": "manual"},
                    )
                    assert kind_change.status_code == 200
                    assert kind_change.json()["data"]["meter_kind"] == "manual"
                    assert kind_change.json()["data"]["status"] == "active"
                    assert kind_change.json()["data"]["version"] == 2

                    september = await recorder.request(
                        client,
                        title="换表后九月读数使用新表初始读数",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/utility-records",
                        headers={**auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "utility_type": "water",
                            "billing_year": 2026,
                            "billing_month": 9,
                            "current_reading": "5.500",
                            "unit_price": "3.6000",
                            "due_date": "2026-09-30",
                        },
                    )
                    assert september.json()["data"]["previous_reading"] == "0.000"

                    await connection.execute(
                        text(
                            "UPDATE group_members SET role_id = :role_id, "
                            "data_scope_type = 'BUILDING_SET', "
                            "data_scope_json = CAST(:scope AS jsonb) WHERE id = :member_id"
                        ),
                        {
                            "role_id": UTILITY_WORKER_ROLE_ID,
                            "member_id": membership_id,
                            "scope": f'{{"building_ids":["{first_building_id}"]}}',
                        },
                    )
                    scoped_allowed = await recorder.request(
                        client,
                        title="水电工可查看已分配楼栋户号水电记录",
                        method="GET",
                        path=f"/api/v1/rooms/{room_id}/utility-records",
                        headers=auth,
                    )
                    assert scoped_allowed.status_code == 200
                    scoped_denied = await recorder.request(
                        client,
                        title="水电工越权到未分配楼栋按资源不可见拒绝",
                        method="GET",
                        path=f"/api/v1/rooms/{second_room_id}/utility-records",
                        headers=auth,
                    )
                    assert scoped_denied.status_code == 404
                    scoped_batch_allowed = await recorder.request(
                        client,
                        title="水电工可预检已分配楼栋单元批量抄表",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-records/actions/batch-preview"
                        ),
                        headers=auth,
                        json_body={
                            "utility_type": "electricity",
                            "billing_year": 2026,
                            "billing_month": 10,
                            "unit_price": "0.8000",
                            "due_date": "2026-10-31",
                        },
                    )
                    assert scoped_batch_allowed.status_code == 200
                    scoped_batch_denied = await recorder.request(
                        client,
                        title="水电工越权到未分配楼栋单元批量预检返回不可见",
                        method="POST",
                        path=(
                            f"/api/v1/units/{second_unit_id}/utility-records/actions/batch-preview"
                        ),
                        headers=auth,
                        json_body={
                            "utility_type": "water",
                            "billing_year": 2026,
                            "billing_month": 10,
                            "unit_price": "3.5000",
                            "due_date": "2026-10-31",
                        },
                    )
                    assert scoped_batch_denied.status_code == 404
                    scoped_meter_batch_allowed = await recorder.request(
                        client,
                        title="水电工可预检已分配楼栋单元批量登记表计",
                        method="POST",
                        path=(
                            f"/api/v1/units/{first_unit_id}/utility-meters/actions/batch-preview"
                        ),
                        headers=auth,
                        json_body={
                            "utility_type": "water",
                            "installed_on": "2026-10-01",
                        },
                    )
                    assert scoped_meter_batch_allowed.status_code == 200
                    scoped_meter_batch_denied = await recorder.request(
                        client,
                        title="水电工越权单元批量登记表计预检返回不可见",
                        method="POST",
                        path=(
                            f"/api/v1/units/{second_unit_id}/utility-meters/actions/batch-preview"
                        ),
                        headers=auth,
                        json_body={
                            "utility_type": "water",
                            "installed_on": "2026-10-01",
                        },
                    )
                    assert scoped_meter_batch_denied.status_code == 404
                    audit_count = await connection.scalar(
                        text("SELECT count(*) FROM audit_logs WHERE action LIKE 'utility_%'")
                    )
                    outbox_count = await connection.scalar(
                        text("SELECT count(*) FROM outbox_events WHERE event_type LIKE 'utility_%'")
                    )
                    assert audit_count >= 6
                    assert outbox_count >= 6
                    recorder.write_markdown(EVIDENCE_PATH)
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
