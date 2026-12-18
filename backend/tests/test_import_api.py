import os
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from openpyxl import load_workbook
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.api.v1.imports import get_import_workbook_storage
from app.api.v1.people import get_subject_data_protector
from app.api.v1.vehicles import get_vehicle_data_protector
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.domains.imports.workbook import (
    BUILDING_SHEET,
    PERSON_SHEET,
    VEHICLE_SHEET,
    build_import_template,
)
from app.domains.people.security import SubjectDataProtector
from app.domains.vehicles.security import VehicleDataProtector
from app.infrastructure.database import get_session
from app.infrastructure.import_workbooks import ImportWorkbookStorage
from app.infrastructure.rate_limit import NoopRateLimiter, get_rate_limiter
from app.infrastructure.wechat import get_wechat_auth_provider
from app.main import create_app
from tests.api_evidence import ApiEvidenceRecorder

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EVIDENCE_PATH = (
    Path(__file__).resolve().parents[2]
    / "harness/evidence/runs/PRODUCTION-READINESS-IMPORT/api/API验收记录.md"
)
PHONE_NUMBER = "13800001234"
PLATE_NUMBER = "粤B12345"
SENSITIVE_NOTE = "虚构且不得进入审计或错误报告的导入备注"


class ImportWechatProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"import-openid-{code}",
            unionid=None,
            session_key=SecretStr("import-provider-session-key"),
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


def import_workbook(*, duplicate_primary_owner: bool = False) -> bytes:
    workbook = load_workbook(BytesIO(build_import_template()))
    workbook[BUILDING_SHEET].append(["导入验收楼", 1, 1, 2, 2, "", ""])
    workbook[PERSON_SHEET].append(
        [
            "P001",
            "导入验收楼",
            1,
            1,
            "01",
            "虚构导入业主",
            PHONE_NUMBER,
            "主业主",
            SENSITIVE_NOTE,
        ]
    )
    if duplicate_primary_owner:
        workbook[PERSON_SHEET].append(
            [
                "P002",
                "导入验收楼",
                1,
                1,
                "01",
                "虚构冲突业主",
                "13900005678",
                "主业主",
                "",
            ]
        )
    workbook[VEHICLE_SHEET].append(
        [
            "导入验收楼",
            1,
            1,
            "02",
            PLATE_NUMBER,
            "蓝牌",
            "小型汽车",
            "虚构品牌",
            "住户车辆",
        ]
    )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


async def login(
    recorder: ApiEvidenceRecorder,
    client: AsyncClient,
    *,
    code: str,
    title: str,
) -> dict[str, str]:
    response = await recorder.request(
        client,
        title=title,
        method="POST",
        path="/api/v1/auth/wechat/login",
        json_body=login_payload(code),
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['data']['access_token']}"}


async def create_workspace(
    recorder: ApiEvidenceRecorder,
    client: AsyncClient,
    *,
    auth: dict[str, str],
    tenant_name: str,
    community_name: str,
) -> dict[str, object]:
    response = await recorder.request(
        client,
        title=f"创建{tenant_name}导入作用域",
        method="POST",
        path="/api/v1/tenants",
        headers={**auth, "Idempotency-Key": str(uuid4())},
        json_body={"tenant_name": tenant_name, "community_name": community_name},
    )
    assert response.status_code == 201
    return response.json()["data"]


@pytest.mark.anyio
async def test_excel_import_preflight_confirm_atomicity_and_scope(tmp_path) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for import API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    storage = ImportWorkbookStorage(tmp_path / "import-workbooks")
    identity_protector = IdentityProtector(
        hash_key=SecretStr("import-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("import-identity-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("import-session-token-key-at-least-32-bytes")
    )
    subject_protector = SubjectDataProtector(
        secret_key=SecretStr("import-person-data-key-at-least-32-bytes")
    )
    vehicle_protector = VehicleDataProtector(
        secret_key=SecretStr("import-vehicle-data-key-at-least-32-bytes")
    )
    recorder = ApiEvidenceRecorder(
        heading="生产化 Excel 基础数据导入 API 自动化验收记录",
        test_file="tests/test_import_api.py",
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
                app.dependency_overrides[get_wechat_auth_provider] = ImportWechatProvider
                app.dependency_overrides[get_identity_protector] = lambda: identity_protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager
                app.dependency_overrides[get_subject_data_protector] = lambda: subject_protector
                app.dependency_overrides[get_vehicle_data_protector] = lambda: vehicle_protector
                app.dependency_overrides[get_import_workbook_storage] = lambda: storage
                app.dependency_overrides[get_rate_limiter] = NoopRateLimiter

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    first_auth = await login(
                        recorder,
                        client,
                        code="owner-one",
                        title="第一物业负责人登录",
                    )
                    first_workspace = await create_workspace(
                        recorder,
                        client,
                        auth=first_auth,
                        tenant_name="虚构导入物业甲",
                        community_name="虚构导入小区甲",
                    )
                    tenant_id = str(first_workspace["tenant_id"])
                    community_id = str(first_workspace["community_id"])

                    template = await recorder.request(
                        client,
                        title="下载官方 Excel 导入模板",
                        method="GET",
                        path="/api/v1/imports/template",
                        headers=first_auth,
                    )
                    assert template.status_code == 200
                    assert set(load_workbook(BytesIO(template.content)).sheetnames) == {
                        "填写说明",
                        BUILDING_SHEET,
                        PERSON_SHEET,
                        VEHICLE_SHEET,
                    }

                    invalid = await recorder.request(
                        client,
                        title="上传存在重复主业主的工作簿并逐行预检",
                        method="POST",
                        path="/api/v1/imports/preflight",
                        headers=first_auth,
                        files={
                            "file": (
                                "错误基础数据.xlsx",
                                import_workbook(duplicate_primary_owner=True),
                                XLSX_CONTENT_TYPE,
                            )
                        },
                    )
                    assert invalid.status_code == 200
                    invalid_data = invalid.json()["data"]
                    assert invalid_data["status"] == "invalid"
                    assert invalid_data["can_confirm"] is False
                    assert invalid_data["summary"]["error_count"] == 1
                    invalid_import_id = invalid_data["import_id"]

                    error_report = await recorder.request(
                        client,
                        title="下载不回显敏感原值的 Excel 错误报告",
                        method="GET",
                        path=f"/api/v1/imports/{invalid_import_id}/errors",
                        headers=first_auth,
                    )
                    assert error_report.status_code == 200
                    error_book = load_workbook(BytesIO(error_report.content), data_only=True)
                    error_text = "\n".join(
                        str(cell.value or "")
                        for row in error_book.active.iter_rows()
                        for cell in row
                    )
                    assert PHONE_NUMBER not in error_text
                    assert PLATE_NUMBER not in error_text
                    assert SENSITIVE_NOTE not in error_text

                    rejected = await recorder.request(
                        client,
                        title="无效预检禁止确认且不产生业务数据",
                        method="POST",
                        path=(f"/api/v1/imports/{invalid_import_id}/actions/confirm"),
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                    )
                    assert rejected.status_code == 409

                    valid = await recorder.request(
                        client,
                        title="上传有效楼栋人员车辆工作簿并完成预检",
                        method="POST",
                        path="/api/v1/imports/preflight",
                        headers=first_auth,
                        files={
                            "file": (
                                "有效基础数据.xlsx",
                                import_workbook(),
                                XLSX_CONTENT_TYPE,
                            )
                        },
                    )
                    assert valid.status_code == 200
                    valid_data = valid.json()["data"]
                    assert valid_data["status"] == "preflight_ready"
                    assert valid_data["can_confirm"] is True
                    assert valid_data["summary"] == {
                        "building_count": 1,
                        "room_count": 4,
                        "person_count": 1,
                        "person_binding_count": 1,
                        "vehicle_count": 1,
                        "vehicle_binding_count": 1,
                        "error_count": 0,
                    }
                    valid_import_id = valid_data["import_id"]
                    confirm_key = str(uuid4())

                    confirmed = await recorder.request(
                        client,
                        title="幂等确认并在单事务中导入全部基础数据",
                        method="POST",
                        path=f"/api/v1/imports/{valid_import_id}/actions/confirm",
                        headers={**first_auth, "Idempotency-Key": confirm_key},
                    )
                    assert confirmed.status_code == 200
                    assert confirmed.json()["data"]["status"] == "completed"
                    assert confirmed.json()["data"]["idempotency_replayed"] is False

                    replayed = await recorder.request(
                        client,
                        title="相同幂等键重放不重复导入",
                        method="POST",
                        path=f"/api/v1/imports/{valid_import_id}/actions/confirm",
                        headers={**first_auth, "Idempotency-Key": confirm_key},
                    )
                    assert replayed.status_code == 200
                    assert replayed.json()["data"]["idempotency_replayed"] is True

                    expiring = await recorder.request(
                        client,
                        title="上传用于过期边界验收的有效工作簿",
                        method="POST",
                        path="/api/v1/imports/preflight",
                        headers=first_auth,
                        files={
                            "file": (
                                "过期边界基础数据.xlsx",
                                import_workbook(),
                                XLSX_CONTENT_TYPE,
                            )
                        },
                    )
                    assert expiring.status_code == 200
                    expiring_id = expiring.json()["data"]["import_id"]
                    await connection.execute(
                        text(
                            "UPDATE data_import_jobs "
                            "SET created_at = now() - interval '2 days', "
                            "expires_at = now() - interval '1 day' "
                            "WHERE id = :import_id"
                        ),
                        {"import_id": expiring_id},
                    )
                    expired = await recorder.request(
                        client,
                        title="过期预检禁止确认",
                        method="POST",
                        path=f"/api/v1/imports/{expiring_id}/actions/confirm",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                    )
                    assert expired.status_code == 409
                    assert expired.json()["error"]["code"] == "STATE_CONFLICT"
                    assert expired.json()["error"]["message"] == "import preflight has expired"

                    second_auth = await login(
                        recorder,
                        client,
                        code="owner-two",
                        title="第二物业负责人登录",
                    )
                    await create_workspace(
                        recorder,
                        client,
                        auth=second_auth,
                        tenant_name="虚构导入物业乙",
                        community_name="虚构导入小区乙",
                    )
                    cross_scope = await recorder.request(
                        client,
                        title="其他租户不能读取第一物业导入错误报告",
                        method="GET",
                        path=f"/api/v1/imports/{invalid_import_id}/errors",
                        headers=second_auth,
                    )
                    assert cross_scope.status_code == 404

                counts = (
                    await connection.execute(
                        text(
                            """
                            SELECT
                              (SELECT count(*) FROM buildings
                                WHERE tenant_id = :tenant_id
                                  AND community_id = :community_id
                                  AND name = '导入验收楼') AS buildings,
                              (SELECT count(*) FROM rooms
                                WHERE tenant_id = :tenant_id
                                  AND community_id = :community_id) AS rooms,
                              (SELECT count(*) FROM subjects
                                WHERE tenant_id = :tenant_id) AS subjects,
                              (SELECT count(*) FROM subject_contacts
                                WHERE tenant_id = :tenant_id) AS phones,
                              (SELECT count(*) FROM vehicles
                                WHERE tenant_id = :tenant_id) AS vehicles,
                              (SELECT count(*) FROM room_subject_bindings
                                WHERE tenant_id = :tenant_id
                                  AND community_id = :community_id
                                  AND source = 'import') AS person_bindings,
                              (SELECT count(*) FROM room_vehicle_bindings
                                WHERE tenant_id = :tenant_id
                                  AND community_id = :community_id
                                  AND source = 'import') AS vehicle_bindings
                            """
                        ),
                        {"tenant_id": tenant_id, "community_id": community_id},
                    )
                ).one()
                assert tuple(counts) == (1, 4, 1, 1, 1, 1, 1)

                audit_payload = (
                    await connection.execute(
                        text(
                            """
                            SELECT after_json::text
                            FROM audit_logs
                            WHERE tenant_id = :tenant_id
                              AND action = 'data_import.confirm'
                            """
                        ),
                        {"tenant_id": tenant_id},
                    )
                ).scalar_one()
                outbox_payload = (
                    await connection.execute(
                        text(
                            """
                            SELECT payload_json::text
                            FROM outbox_events
                            WHERE tenant_id = :tenant_id
                              AND event_type = 'data_import.completed'
                            """
                        ),
                        {"tenant_id": tenant_id},
                    )
                ).scalar_one()
                for payload in (audit_payload, outbox_payload):
                    assert PHONE_NUMBER not in payload
                    assert PLATE_NUMBER not in payload
                    assert SENSITIVE_NOTE not in payload

                rendered = recorder.write_markdown(EVIDENCE_PATH)
                assert PHONE_NUMBER not in rendered
                assert PLATE_NUMBER not in rendered
                assert SENSITIVE_NOTE not in rendered
            finally:
                if outer_transaction.is_active:
                    await outer_transaction.rollback()
    finally:
        await engine.dispose()
