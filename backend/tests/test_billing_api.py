import os
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.api.v1.billing import get_file_storage
from app.api.v1.people import get_subject_data_protector
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.domains.people.security import SubjectDataProtector
from app.infrastructure.database import get_session
from app.infrastructure.file_storage import FileStorage
from app.infrastructure.wechat import get_wechat_auth_provider
from app.main import create_app
from tests.api_evidence import ApiEvidenceRecorder
from tests.building_api_helpers import building_plan, preview_and_create_building

OWNER_ROLE_ID = UUID("e25d4021-8299-54ca-840a-1d65f1394be6")
ACCOUNTANT_ROLE_ID = UUID("64d99d3c-5011-5225-bee5-13c87a29ac09")
SECURITY_CLEANER_ROLE_ID = UUID("ef439689-460c-5374-afe9-9e1fecba8ba2")
EVIDENCE_PATH = (
    Path(__file__).resolve().parents[2] / "harness/evidence/runs/PHASE-1N/api/API验收记录.md"
)


class BillingApiWechatProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"billing-api-openid-{code}",
            unionid=None,
            session_key=SecretStr("billing-api-provider-session-key"),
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


@pytest.mark.anyio
async def test_property_billing_generation_payment_reversal_scope_and_evidence(
    tmp_path: Path,
) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for property billing API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("billing-api-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("billing-api-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("billing-api-session-hash-key-at-least-32-bytes")
    )
    subject_protector = SubjectDataProtector(
        secret_key=SecretStr("billing-api-person-protection-key-at-least-32-bytes")
    )
    recorder = ApiEvidenceRecorder(
        heading="Phase 1N 物业费账单与人工缴费 API 自动化验收记录",
        test_file="tests/test_billing_api.py",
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
                app.dependency_overrides[get_wechat_auth_provider] = BillingApiWechatProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager
                app.dependency_overrides[get_subject_data_protector] = lambda: subject_protector
                proof_storage = FileStorage(tmp_path / "files")
                app.dependency_overrides[get_file_storage] = lambda: proof_storage

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    unauthorized = await recorder.request(
                        client,
                        title="未登录生成物业费账单被拒绝",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/generate",
                        headers={"Idempotency-Key": str(uuid4())},
                        json_body={
                            "billing_period_start": "2026-01-01",
                            "billing_period_end": "2026-01-01",
                            "pricing_method": "fixed",
                            "fixed_amount": "1200.00",
                        },
                    )
                    assert unauthorized.status_code == 401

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

                    workspace = await recorder.request(
                        client,
                        title="创建物业费验收作用域",
                        method="POST",
                        path="/api/v1/tenants",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "tenant_name": "虚构物业费验收物业",
                            "community_name": "虚构物业费验收小区",
                        },
                    )
                    assert workspace.status_code == 201
                    membership_id = UUID(workspace.json()["data"]["membership_id"])

                    building = await preview_and_create_building(
                        recorder,
                        client,
                        auth=first_auth,
                        title="创建两个户号用于物业费验收",
                        plan=building_plan("物业费验收楼", room_count=2),
                    )
                    assert building.status_code == 201
                    building_id = building.json()["data"]["building_id"]

                    detail = await recorder.request(
                        client,
                        title="读取楼栋真实单元",
                        method="GET",
                        path=f"/api/v1/buildings/{building_id}",
                        headers=first_auth,
                    )
                    assert detail.status_code == 200
                    unit_id = detail.json()["data"]["units"][0]["unit_id"]
                    grid = await recorder.request(
                        client,
                        title="读取两个真实户号",
                        method="GET",
                        path=f"/api/v1/units/{unit_id}/rooms",
                        headers=first_auth,
                    )
                    assert grid.status_code == 200
                    rooms = grid.json()["data"]["items"]
                    first_room_id = rooms[0]["room_id"]
                    second_room_id = rooms[1]["room_id"]

                    first_room_detail = await recorder.request(
                        client,
                        title="读取首个户号版本",
                        method="GET",
                        path=f"/api/v1/rooms/{first_room_id}",
                        headers=first_auth,
                    )
                    first_room_version = first_room_detail.json()["data"]["version"]
                    room_area = await recorder.request(
                        client,
                        title="为首个户号登记计费面积",
                        method="PATCH",
                        path=f"/api/v1/rooms/{first_room_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": first_room_version, "area_sqm": "98.50"},
                    )
                    assert room_area.status_code == 200

                    rule = await recorder.request(
                        client,
                        title="新增按面积单价的物业费公式",
                        method="POST",
                        path="/api/v1/billing/property-fee-rules",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "name": "面积乘单价",
                            "scope_type": "community",
                            "expression": "area * unit_price",
                            "effective_from": "2026-01-01",
                        },
                    )
                    assert rule.status_code == 201
                    rule_id = rule.json()["data"]["rule_id"]
                    rule_version = rule.json()["data"]["version"]

                    listed_rules = await recorder.request(
                        client,
                        title="查询当前小区计费公式",
                        method="GET",
                        path="/api/v1/billing/property-fee-rules",
                        headers=first_auth,
                    )
                    assert listed_rules.status_code == 200
                    assert [item["rule_id"] for item in listed_rules.json()["data"]["items"]] == [
                        rule_id
                    ]

                    preview = await recorder.request(
                        client,
                        title="按公式试算物业费",
                        method="POST",
                        path="/api/v1/billing/property-fee-rules/preview",
                        headers=first_auth,
                        json_body={
                            "expression": "area * unit_price",
                            "room_ids": [first_room_id, second_room_id],
                            "unit_price": "2.30",
                        },
                    )
                    assert preview.status_code == 200
                    preview_data = preview.json()["data"]
                    assert preview_data["total_amount_due"] == "226.55"
                    by_room = {line["room_id"]: line for line in preview_data["lines"]}
                    assert by_room[first_room_id]["amount_due"] == "226.55"
                    assert by_room[second_room_id]["issue"] == "missing_area"

                    invalid_rule = await recorder.request(
                        client,
                        title="非法公式返回校验错误",
                        method="POST",
                        path="/api/v1/billing/property-fee-rules",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "name": "非法公式",
                            "scope_type": "community",
                            "expression": "area ^ 2",
                            "effective_from": "2026-01-01",
                        },
                    )
                    assert invalid_rule.status_code == 400

                    updated_rule = await recorder.request(
                        client,
                        title="修改计费公式并递增版本",
                        method="PATCH",
                        path=f"/api/v1/billing/property-fee-rules/{rule_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "version": rule_version,
                            "expression": "area * unit_price + fixed",
                            "status": "inactive",
                        },
                    )
                    assert updated_rule.status_code == 200
                    assert updated_rule.json()["data"]["version"] == rule_version + 1
                    assert updated_rule.json()["data"]["status"] == "inactive"

                    deleted_rule = await recorder.request(
                        client,
                        title="删除计费公式",
                        method="DELETE",
                        path=f"/api/v1/billing/property-fee-rules/{rule_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": rule_version + 1},
                    )
                    assert deleted_rule.status_code == 204

                    for index, room_id in enumerate((first_room_id, second_room_id), start=1):
                        owner = await recorder.request(
                            client,
                            title=f"为第 {index} 个户号登记有效主业主",
                            method="POST",
                            path=f"/api/v1/rooms/{room_id}/subjects",
                            headers={**first_auth, "Idempotency-Key": str(uuid4())},
                            json_body={
                                "subject": {
                                    "subject_type": "individual",
                                    "individual_name": f"虚构账单业主{index}",
                                    "contacts": [
                                        {
                                            "value": f"1380000100{index}",
                                            "label": "mobile",
                                            "is_primary": True,
                                        }
                                    ],
                                },
                                "relation_type": "primary_owner",
                                "source": "manual",
                            },
                        )
                        assert owner.status_code == 201

                    area_preview = await recorder.request(
                        client,
                        title="按面积批量生成预检聚合缺失面积户号",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/preview",
                        headers=first_auth,
                        json_body={
                            "billing_period_start": "2026-01-01",
                            "billing_period_end": "2026-01-01",
                            "pricing_method": "area",
                            "unit_price": "2.50",
                            "unit_id": unit_id,
                        },
                    )
                    assert area_preview.status_code == 200
                    area_preview_data = area_preview.json()["data"]
                    assert area_preview_data["target_count"] == 2
                    assert area_preview_data["ready_count"] == 1
                    assert area_preview_data["missing_area_count"] == 1
                    assert area_preview_data["can_generate"] is False
                    assert area_preview_data["amount_payable"] is None
                    assert area_preview_data["issues"] == [
                        {
                            "room_id": second_room_id,
                            "display_name": rooms[1]["display_name"],
                            "reasons": ["missing_area"],
                        }
                    ]
                    assert area_preview_data["lines_truncated"] is False
                    missing_line = next(
                        line
                        for line in area_preview_data["lines"]
                        if line["room_id"] == second_room_id
                    )
                    priced_line = next(
                        line
                        for line in area_preview_data["lines"]
                        if line["room_id"] == first_room_id
                    )
                    assert missing_line["reasons"] == ["missing_area"]
                    assert missing_line["amount_due"] is None
                    assert missing_line["amount_payable"] is None
                    assert priced_line["reasons"] == []
                    assert priced_line["amount_due"] == "246.25"
                    assert priced_line["discount_amount"] == "0.00"
                    assert priced_line["amount_payable"] == "246.25"

                    fixed_preview = await recorder.request(
                        client,
                        title="固定金额批量生成预检返回范围与金额聚合",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/preview",
                        headers=first_auth,
                        json_body={
                            "billing_period_start": "2026-01-01",
                            "billing_period_end": "2026-01-01",
                            "pricing_method": "fixed",
                            "fixed_amount": "1200.00",
                            "discount_amount": "100.00",
                            "unit_id": unit_id,
                        },
                    )
                    assert fixed_preview.status_code == 200
                    fixed_preview_data = fixed_preview.json()["data"]
                    assert fixed_preview_data["target_count"] == 2
                    assert fixed_preview_data["ready_count"] == 2
                    assert fixed_preview_data["can_generate"] is True
                    assert fixed_preview_data["amount_due"] == "2400.00"
                    assert fixed_preview_data["discount_amount"] == "200.00"
                    assert fixed_preview_data["amount_payable"] == "2200.00"
                    assert fixed_preview_data["issues"] == []
                    assert fixed_preview_data["lines_truncated"] is False
                    assert len(fixed_preview_data["lines"]) == 2
                    assert {line["amount_due"] for line in fixed_preview_data["lines"]} == {
                        "1200.00"
                    }
                    assert {line["discount_amount"] for line in fixed_preview_data["lines"]} == {
                        "100.00"
                    }
                    assert {line["amount_payable"] for line in fixed_preview_data["lines"]} == {
                        "1100.00"
                    }
                    assert all(line["reasons"] == [] for line in fixed_preview_data["lines"])

                    area_failure = await recorder.request(
                        client,
                        title="按面积批量生成遇到缺失面积时整批回滚",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/generate",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "billing_period_start": "2026-01-01",
                            "billing_period_end": "2026-01-01",
                            "pricing_method": "area",
                            "unit_price": "2.50",
                            "unit_id": unit_id,
                        },
                    )
                    assert area_failure.status_code == 422
                    assert area_failure.json()["error"]["code"] == "BUSINESS_RULE_VIOLATION"
                    assert (
                        await connection.scalar(text("SELECT count(*) FROM property_fee_bills"))
                        == 0
                    )

                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": SECURITY_CLEANER_ROLE_ID, "member_id": membership_id},
                    )
                    denied = await recorder.request(
                        client,
                        title="只有楼栋查看权限的成员不能生成账单",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/generate",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "billing_period_start": "2026-01-01",
                            "billing_period_end": "2026-01-01",
                            "pricing_method": "fixed",
                            "fixed_amount": "1200.00",
                            "room_id": first_room_id,
                        },
                    )
                    assert denied.status_code == 403
                    preview_denied = await recorder.request(
                        client,
                        title="只有楼栋查看权限的成员不能预检批量账单",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/preview",
                        headers=first_auth,
                        json_body={
                            "billing_period_start": "2026-01-01",
                            "billing_period_end": "2026-01-01",
                            "pricing_method": "fixed",
                            "fixed_amount": "1200.00",
                            "room_id": first_room_id,
                        },
                    )
                    assert preview_denied.status_code == 403
                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": ACCOUNTANT_ROLE_ID, "member_id": membership_id},
                    )

                    building_denied = await recorder.request(
                        client,
                        title="会计可登记费用但不能编辑楼栋",
                        method="PATCH",
                        path=f"/api/v1/buildings/{building_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 2, "name": "会计不应改名"},
                    )
                    assert building_denied.status_code == 403

                    generate_key = str(uuid4())
                    generate_payload = {
                        "billing_period_start": "2026-01-01",
                        "billing_period_end": "2026-01-01",
                        "pricing_method": "fixed",
                        "fixed_amount": "1200.00",
                        "room_id": first_room_id,
                    }
                    generated = await recorder.request(
                        client,
                        title="为单个户号生成单月物业费账单",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/generate",
                        headers={**first_auth, "Idempotency-Key": generate_key},
                        json_body=generate_payload,
                    )
                    assert generated.status_code == 201
                    generated_data = generated.json()["data"]
                    assert generated_data["created_count"] == 1
                    assert generated_data["items"][0]["status"] == "issued"
                    assert generated_data["items"][0]["is_overdue"] is True
                    assert generated_data["items"][0]["issued_at"] is not None
                    bill_id = generated_data["items"][0]["bill_id"]

                    draft_grid = await recorder.request(
                        client,
                        title="户号网格分别展示已登记业主与账单草稿",
                        method="GET",
                        path=f"/api/v1/units/{unit_id}/rooms",
                        headers=first_auth,
                    )
                    draft_rooms = {
                        item["room_id"]: item for item in draft_grid.json()["data"]["items"]
                    }
                    assert draft_rooms[first_room_id]["owner_registration_status"] == ("registered")
                    assert draft_rooms[first_room_id]["billing_year"] == 2026
                    assert draft_rooms[first_room_id]["billing_status"] == "unpaid"
                    assert draft_rooms[second_room_id]["owner_registration_status"] == (
                        "registered"
                    )
                    assert draft_rooms[second_room_id]["billing_status"] == "not_created"

                    replay = await recorder.request(
                        client,
                        title="账单生成相同幂等键重放不重复创建",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/generate",
                        headers={**first_auth, "Idempotency-Key": generate_key},
                        json_body=generate_payload,
                    )
                    assert replay.status_code == 201
                    assert replay.json()["data"]["idempotency_replayed"] is True
                    assert replay.json()["data"]["items"][0]["bill_id"] == bill_id

                    duplicate = await recorder.request(
                        client,
                        title="同户号同账期重复账单被唯一业务规则拒绝",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/generate",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body=generate_payload,
                    )
                    assert duplicate.status_code == 409
                    assert duplicate.json()["error"]["code"] == "DUPLICATE_RESOURCE"

                    duplicate_preview = await recorder.request(
                        client,
                        title="批量预检聚合已有账期账单冲突",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/preview",
                        headers=first_auth,
                        json_body={
                            "billing_period_start": "2026-01-01",
                            "billing_period_end": "2026-01-01",
                            "pricing_method": "fixed",
                            "fixed_amount": "1200.00",
                            "unit_id": unit_id,
                        },
                    )
                    assert duplicate_preview.status_code == 200
                    duplicate_preview_data = duplicate_preview.json()["data"]
                    assert duplicate_preview_data["target_count"] == 2
                    assert duplicate_preview_data["ready_count"] == 1
                    assert duplicate_preview_data["existing_bill_count"] == 1
                    assert duplicate_preview_data["can_generate"] is False
                    assert duplicate_preview_data["issues"][0]["room_id"] == first_room_id
                    assert duplicate_preview_data["issues"][0]["reasons"] == ["existing_bill"]

                    for gone_path in ("/api/v1/billing/property-bills/actions/issue-preview",):
                        gone = await recorder.request(
                            client,
                            title="草稿发布预检路由已下线返回 404",
                            method="POST",
                            path=gone_path,
                            headers=first_auth,
                            json_body={
                                "billing_period_start": "2026-01-01",
                                "billing_period_end": "2026-01-01",
                                "unit_id": unit_id,
                            },
                        )
                        assert gone.status_code == 404
                    draft_patch_gone = await recorder.request(
                        client,
                        title="草稿编辑路由已下线返回 404",
                        method="PATCH",
                        path=f"/api/v1/bills/{bill_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1, "amount_due": "1300.00"},
                    )
                    assert draft_patch_gone.status_code == 405
                    issue_gone = await recorder.request(
                        client,
                        title="单账单发布路由已下线返回 404",
                        method="POST",
                        path=f"/api/v1/bills/{bill_id}/actions/issue",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1},
                    )
                    assert issue_gone.status_code == 404

                    invalid_proof = await recorder.request(
                        client,
                        title="伪造 PNG 文件签名的缴费凭证被拒绝",
                        method="POST",
                        path="/api/v1/billing/payment-proofs",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        files={"file": ("invalid.png", b"not-a-png", "image/png")},
                    )
                    assert invalid_proof.status_code == 422
                    assert invalid_proof.json()["error"]["code"] == "BUSINESS_RULE_VIOLATION"

                    proof_content = bytes.fromhex(
                        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                        "0000000d4944415408d763f8cfc0f01f00050001ff89993d1d0000000049454e44"
                        "ae426082"
                    )
                    uploaded_proof = await recorder.request(
                        client,
                        title="上传真实 PNG 人工缴费凭证",
                        method="POST",
                        path="/api/v1/billing/payment-proofs",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        files={"file": ("bank-receipt.png", proof_content, "image/png")},
                    )
                    assert uploaded_proof.status_code == 201
                    proof_file_id = uploaded_proof.json()["data"]["proof_file_id"]
                    assert uploaded_proof.json()["data"]["size_bytes"] == len(proof_content)

                    proof_metadata = await recorder.request(
                        client,
                        title="查询缴费凭证元数据",
                        method="GET",
                        path=f"/api/v1/billing/payment-proofs/{proof_file_id}",
                        headers=first_auth,
                    )
                    assert proof_metadata.status_code == 200
                    assert proof_metadata.json()["data"]["content_type"] == "image/png"

                    partial_key = str(uuid4())
                    partial = await recorder.request(
                        client,
                        title="人工登记部分缴费",
                        method="POST",
                        path=f"/api/v1/bills/{bill_id}/actions/record-payment",
                        headers={**first_auth, "Idempotency-Key": partial_key},
                        json_body={
                            "version": 1,
                            "amount": "400.00",
                            "method": "bank_transfer",
                            "paid_at": "2026-08-11T10:00:00+08:00",
                        },
                    )
                    assert partial.status_code == 201
                    assert partial.json()["data"]["bill"]["status"] == "partially_paid"
                    assert partial.json()["data"]["bill"]["is_overdue"] is True
                    assert partial.json()["data"]["bill"]["outstanding_amount"] == "800.00"
                    first_payment_id = partial.json()["data"]["payment"]["payment_id"]

                    partial_replay = await recorder.request(
                        client,
                        title="人工缴费相同幂等键重放不创建第二条流水",
                        method="POST",
                        path=f"/api/v1/bills/{bill_id}/actions/record-payment",
                        headers={**first_auth, "Idempotency-Key": partial_key},
                        json_body={
                            "version": 1,
                            "amount": "400.00",
                            "method": "bank_transfer",
                            "paid_at": "2026-08-11T10:00:00+08:00",
                        },
                    )
                    assert partial_replay.status_code == 201
                    assert partial_replay.json()["data"]["idempotency_replayed"] is True

                    paid = await recorder.request(
                        client,
                        title="补齐剩余金额后账单结清",
                        method="POST",
                        path=f"/api/v1/bills/{bill_id}/actions/record-payment",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "version": 2,
                            "amount": "800.00",
                            "method": "cash",
                            "paid_at": "2026-08-11T11:00:00+08:00",
                            "proof_file_id": proof_file_id,
                        },
                    )
                    assert paid.status_code == 201
                    assert paid.json()["data"]["bill"]["status"] == "paid"
                    assert paid.json()["data"]["bill"]["is_overdue"] is False
                    assert paid.json()["data"]["bill"]["outstanding_amount"] == "0.00"
                    assert paid.json()["data"]["payment"]["proof_file_id"] == proof_file_id

                    downloaded_proof = await recorder.request(
                        client,
                        title="授权下载已绑定的缴费凭证内容",
                        method="GET",
                        path=f"/api/v1/billing/payment-proofs/{proof_file_id}/content",
                        headers=first_auth,
                    )
                    assert downloaded_proof.status_code == 200
                    assert downloaded_proof.headers["content-type"] == "image/png"
                    assert downloaded_proof.content == proof_content
                    paid_grid = await recorder.request(
                        client,
                        title="户号网格聚合显示已缴费",
                        method="GET",
                        path=f"/api/v1/units/{unit_id}/rooms",
                        headers=first_auth,
                    )
                    paid_room = next(
                        item
                        for item in paid_grid.json()["data"]["items"]
                        if item["room_id"] == first_room_id
                    )
                    assert paid_room["billing_status"] == "paid"

                    reversal_key = str(uuid4())
                    reversed_payment = await recorder.request(
                        client,
                        title="带原因撤销人工缴费并创建负数冲正流水",
                        method="POST",
                        path=f"/api/v1/payments/{first_payment_id}/actions/reverse",
                        headers={**first_auth, "Idempotency-Key": reversal_key},
                        json_body={"bill_version": 3, "reason": "银行流水登记错误"},
                    )
                    assert reversed_payment.status_code == 201
                    assert reversed_payment.json()["data"]["payment"]["amount"] == "-400.00"
                    assert reversed_payment.json()["data"]["bill"]["status"] == "partially_paid"
                    assert reversed_payment.json()["data"]["bill"]["is_overdue"] is True
                    assert reversed_payment.json()["data"]["bill"]["amount_paid"] == "800.00"
                    unpaid_grid = await recorder.request(
                        client,
                        title="冲正后户号网格显示部分缴",
                        method="GET",
                        path=f"/api/v1/units/{unit_id}/rooms",
                        headers=first_auth,
                    )
                    unpaid_room = next(
                        item
                        for item in unpaid_grid.json()["data"]["items"]
                        if item["room_id"] == first_room_id
                    )
                    assert unpaid_room["billing_status"] == "partially_paid"

                    reversal_replay = await recorder.request(
                        client,
                        title="撤销相同幂等键重放不重复冲正",
                        method="POST",
                        path=f"/api/v1/payments/{first_payment_id}/actions/reverse",
                        headers={**first_auth, "Idempotency-Key": reversal_key},
                        json_body={"bill_version": 3, "reason": "银行流水登记错误"},
                    )
                    assert reversal_replay.status_code == 201
                    assert reversal_replay.json()["data"]["idempotency_replayed"] is True

                    repeated_reversal = await recorder.request(
                        client,
                        title="已撤销缴费不能再次冲正",
                        method="POST",
                        path=f"/api/v1/payments/{first_payment_id}/actions/reverse",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"bill_version": 4, "reason": "重复撤销不应成功"},
                    )
                    assert repeated_reversal.status_code == 409
                    assert repeated_reversal.json()["error"]["code"] == "STATE_CONFLICT"

                    payments = await recorder.request(
                        client,
                        title="查询不可删除的缴费与冲正流水",
                        method="GET",
                        path=f"/api/v1/bills/{bill_id}/payments",
                        headers=first_auth,
                    )
                    assert payments.status_code == 200
                    assert payments.json()["data"]["total"] == 3
                    assert {item["source"] for item in payments.json()["data"]["items"]} == {
                        "manual",
                        "reversal",
                    }

                    overdue_generated = await recorder.request(
                        client,
                        title="生成已过到期日的第二户账单",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/generate",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "billing_period_start": "2026-01-01",
                            "billing_period_end": "2026-01-01",
                            "pricing_method": "fixed",
                            "fixed_amount": "900.00",
                            "room_id": second_room_id,
                        },
                    )
                    overdue_bill = overdue_generated.json()["data"]["items"][0]
                    assert overdue_bill["status"] == "issued"
                    assert overdue_bill["is_overdue"] is True
                    overdue_grid = await recorder.request(
                        client,
                        title="户号网格和楼栋列表使用同一欠费口径",
                        method="GET",
                        path=f"/api/v1/units/{unit_id}/rooms",
                        headers=first_auth,
                    )
                    overdue_room = next(
                        item
                        for item in overdue_grid.json()["data"]["items"]
                        if item["room_id"] == second_room_id
                    )
                    assert overdue_room["billing_status"] == "unpaid"
                    assert overdue_room["is_overdue"] is True
                    await connection.execute(
                        text(
                            "UPDATE room_subject_bindings "
                            "SET status = 'inactive', ended_at = now(), version = version + 1 "
                            "WHERE room_id = :room_id AND relation_type = 'primary_owner' "
                            "AND status = 'active'"
                        ),
                        {"room_id": second_room_id},
                    )
                    detached_grid = await recorder.request(
                        client,
                        title="解除业主后账单事实仍保持逾期",
                        method="GET",
                        path=f"/api/v1/units/{unit_id}/rooms",
                        headers=first_auth,
                    )
                    detached_room = next(
                        item
                        for item in detached_grid.json()["data"]["items"]
                        if item["room_id"] == second_room_id
                    )
                    assert detached_room["owner_registration_status"] == "not_registered"
                    assert detached_room["billing_status"] == "unpaid"
                    assert detached_room["is_overdue"] is True
                    building_list = await recorder.request(
                        client,
                        title="楼栋列表聚合当前年度欠费户数",
                        method="GET",
                        path="/api/v1/buildings",
                        headers=first_auth,
                    )
                    current_building = next(
                        item
                        for item in building_list.json()["data"]["items"]
                        if item["building_id"] == building_id
                    )
                    assert current_building["overdue_count"] == 2

                    voided = await recorder.request(
                        client,
                        title="无缴费账单可带原因作废",
                        method="POST",
                        path=f"/api/v1/bills/{overdue_bill['bill_id']}/actions/void",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1, "reason": "计费年度选择错误"},
                    )
                    assert voided.status_code == 200
                    assert voided.json()["data"]["status"] == "void"
                    assert voided.json()["data"]["is_overdue"] is False

                    regenerated = await recorder.request(
                        client,
                        title="作废后同户号同年度可以重新生成",
                        method="POST",
                        path="/api/v1/billing/property-bills/actions/generate",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "billing_period_start": "2026-01-01",
                            "billing_period_end": "2026-01-01",
                            "pricing_method": "custom",
                            "custom_amounts": [
                                {
                                    "room_id": second_room_id,
                                    "amount_due": "950.00",
                                    "discount_amount": "50.00",
                                }
                            ],
                        },
                    )
                    assert regenerated.status_code == 201
                    assert regenerated.json()["data"]["items"][0]["amount_payable"] == "900.00"

                    second_login = await recorder.request(
                        client,
                        title="另一个物业负责人登录",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload("owner-two"),
                    )
                    second_token = second_login.json()["data"]["access_token"]
                    second_auth = {"Authorization": f"Bearer {second_token}"}
                    second_workspace = await recorder.request(
                        client,
                        title="创建另一个独立物业作用域",
                        method="POST",
                        path="/api/v1/tenants",
                        headers={**second_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "tenant_name": "虚构跨租户账单物业",
                            "community_name": "虚构跨租户账单小区",
                        },
                    )
                    assert second_workspace.status_code == 201
                    cross_tenant = await recorder.request(
                        client,
                        title="跨租户读取账单按不存在处理",
                        method="GET",
                        path=f"/api/v1/bills/{bill_id}",
                        headers=second_auth,
                    )
                    assert cross_tenant.status_code == 404
                    cross_tenant_proof = await recorder.request(
                        client,
                        title="跨租户读取缴费凭证按不存在处理",
                        method="GET",
                        path=f"/api/v1/billing/payment-proofs/{proof_file_id}/content",
                        headers=second_auth,
                    )
                    assert cross_tenant_proof.status_code == 404

                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": OWNER_ROLE_ID, "member_id": membership_id},
                    )
                    protected_delete = await recorder.request(
                        client,
                        title="有账单和缴费的楼栋禁止物理删除",
                        method="DELETE",
                        path=f"/api/v1/buildings/{building_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1, "reason": "整栋资产下线"},
                    )
                    assert protected_delete.status_code == 409
                    assert protected_delete.json()["error"]["code"] == "STATE_CONFLICT"

                    assert (
                        await connection.scalar(text("SELECT count(*) FROM property_fee_bills"))
                        >= 1
                    )
                    assert await connection.scalar(text("SELECT count(*) FROM payments")) >= 3
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM file_bindings WHERE resource_type = 'payment'"
                            )
                        )
                        == 1
                    )
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM files WHERE purpose = 'payment_proof'")
                        )
                        == 1
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM audit_logs "
                                "WHERE action LIKE 'property_bill.%'"
                            )
                        )
                        >= 5
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM outbox_events "
                                "WHERE event_type LIKE 'property_bill%'"
                            )
                        )
                        >= 4
                    )

                rendered = recorder.write_markdown(EVIDENCE_PATH)
                assert "接口地址：`http://testserver/api/v1/bills/" in rendered
                assert "响应状态码：`201`" in rendered
                assert "请求内容" in rendered
                assert first_token not in rendered
                assert second_token not in rendered
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
