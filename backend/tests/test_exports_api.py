import hashlib
import os
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from openpyxl import load_workbook
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.v1.auth import get_session_token_manager
from app.api.v1.exports import get_download_token_manager, get_export_storage
from app.core.operational_metrics import (
    operational_metrics_snapshot,
    reset_operational_metrics,
)
from app.domains.exports.generator import (
    ExportLimitExceededError,
    GeneratedExport,
    PostgresExportGenerator,
)
from app.domains.exports.security import ExportDownloadTokenManager
from app.domains.exports.worker import ExportWorkerPolicy, PostgresExportWorker
from app.domains.identity.security import SessionTokenManager
from app.domains.people.security import SubjectDataProtector
from app.domains.vehicles.security import VehicleDataProtector
from app.infrastructure.database import get_session
from app.infrastructure.export_storage import ExportStorage
from app.main import create_app
from app.models.buildings import Building, BuildingUnit, Room
from app.models.exports import ExportJob
from app.models.identity_organization import GroupMember, Session
from app.models.people import RoomSubjectBinding, Subject, SubjectContact

from .test_parking_api import _create_actor


async def _session_and_member(
    session: AsyncSession,
    *,
    headers: dict[str, str],
    manager: SessionTokenManager,
) -> tuple[Session, GroupMember]:
    raw_token = SecretStr(headers["Authorization"].removeprefix("Bearer "))
    session_record = await session.scalar(
        select(Session).where(Session.access_token_hash == manager.hash_token(raw_token))
    )
    assert session_record is not None
    member = await session.scalar(
        select(GroupMember).where(
            GroupMember.user_id == session_record.user_id,
            GroupMember.tenant_id == session_record.tenant_id,
        )
    )
    assert member is not None
    return session_record, member


async def _seed_owner_subject(
    session: AsyncSession,
    *,
    session_record: Session,
    member: GroupMember,
    protector: SubjectDataProtector,
    building_name: str,
) -> None:
    assert session_record.tenant_id is not None
    assert session_record.community_id is not None
    building = Building(
        id=uuid4(),
        tenant_id=session_record.tenant_id,
        community_id=session_record.community_id,
        name=building_name,
        unit_count=1,
        start_floor=1,
        highest_floor=1,
        rooms_per_floor=1,
        generation_config={},
        status="active",
    )
    session.add(building)
    await session.flush()
    unit = BuildingUnit(
        id=uuid4(),
        tenant_id=session_record.tenant_id,
        community_id=session_record.community_id,
        building_id=building.id,
        unit_no=1,
        name="1单元",
        sort_order=1,
        status="active",
    )
    session.add(unit)
    await session.flush()
    room = Room(
        id=uuid4(),
        tenant_id=session_record.tenant_id,
        community_id=session_record.community_id,
        building_id=building.id,
        unit_id=unit.id,
        floor_no=1,
        room_no="101",
        display_name="1-101",
        position_order=1,
        living_status="long_stay",
        status="active",
    )
    session.add(room)
    protected_code = protector.protect_credit_code(SecretStr("91350211M000100Y43"))
    subject = Subject(
        id=uuid4(),
        tenant_id=session_record.tenant_id,
        subject_type="organization",
        individual_name=None,
        organization_name="+公式企业",
        credit_code_hash=protected_code.credit_code_hash,
        credit_code_ciphertext=protected_code.credit_code_ciphertext,
        status="active",
    )
    session.add(subject)
    await session.flush()
    protected_phone = protector.protect_phone(SecretStr("+8613812345678"))
    session.add_all(
        [
            SubjectContact(
                id=uuid4(),
                tenant_id=session_record.tenant_id,
                subject_id=subject.id,
                contact_type="phone",
                value_hash=protected_phone.phone_hash,
                value_ciphertext=protected_phone.phone_ciphertext,
                contact_label="work",
                is_primary=True,
                status="active",
            ),
            RoomSubjectBinding(
                id=uuid4(),
                tenant_id=session_record.tenant_id,
                community_id=session_record.community_id,
                room_id=room.id,
                subject_id=subject.id,
                relation_type="primary_owner",
                source="manual",
                reviewed_by_member_id=member.id,
                status="active",
            ),
        ]
    )


def _worker(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    worker_id: str,
    storage: ExportStorage,
    subject_protector: SubjectDataProtector,
    vehicle_protector: VehicleDataProtector,
) -> PostgresExportWorker:
    return PostgresExportWorker(
        session_factory,
        worker_id=worker_id,
        policy=ExportWorkerPolicy(
            batch_size=10,
            max_attempts=2,
            retry_base_seconds=1,
            retry_max_seconds=2,
            lock_timeout_seconds=30,
        ),
        storage=storage,
        subject_protector=subject_protector,
        vehicle_protector=vehicle_protector,
    )


@pytest.mark.anyio
async def test_exports_api_worker_masking_download_and_reauthorization(tmp_path: Path) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for export API checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(hash_key=SecretStr("exports-api-session-key-at-least-32-bytes"))
    token_manager = ExportDownloadTokenManager(
        secret_key=SecretStr("exports-download-key-at-least-32-bytes")
    )
    subject_protector = SubjectDataProtector(
        secret_key=SecretStr("exports-subject-key-at-least-32-bytes")
    )
    vehicle_protector = VehicleDataProtector(
        secret_key=SecretStr("exports-vehicle-key-at-least-32-bytes")
    )
    storage = ExportStorage(tmp_path / "exports")
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            session_factory = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                async with session_factory() as setup:
                    owner_headers = await _create_actor(
                        setup,
                        manager=manager,
                        role_code="OWNER",
                        plan_code="PROFESSIONAL",
                        label="导出专业负责人",
                    )
                    accountant_headers = await _create_actor(
                        setup,
                        manager=manager,
                        role_code="ACCOUNTANT",
                        plan_code="PROFESSIONAL",
                        label="导出会计",
                    )
                    basic_headers = await _create_actor(
                        setup,
                        manager=manager,
                        role_code="OWNER",
                        plan_code="BASIC",
                        label="导出基础负责人",
                    )
                    owner_session, owner_member = await _session_and_member(
                        setup,
                        headers=owner_headers,
                        manager=manager,
                    )
                    accountant_session, accountant_member = await _session_and_member(
                        setup,
                        headers=accountant_headers,
                        manager=manager,
                    )
                    await _seed_owner_subject(
                        setup,
                        session_record=owner_session,
                        member=owner_member,
                        protector=subject_protector,
                        building_name="=危险楼栋",
                    )
                    await _seed_owner_subject(
                        setup,
                        session_record=accountant_session,
                        member=accountant_member,
                        protector=subject_protector,
                        building_name="普通楼栋",
                    )
                    await setup.commit()

                app = create_app()

                async def session_override():
                    async with session_factory() as session:
                        yield session

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_session_token_manager] = lambda: manager
                app.dependency_overrides[get_export_storage] = lambda: storage
                app.dependency_overrides[get_download_token_manager] = lambda: token_manager
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    catalog = await client.get("/api/v1/exports/catalog", headers=owner_headers)
                    assert catalog.status_code == 200
                    assert len(catalog.json()["data"]["types"]) == 14
                    assert catalog.json()["data"]["masking_policy"] == "full"
                    accountant_catalog = await client.get(
                        "/api/v1/exports/catalog",
                        headers=accountant_headers,
                    )
                    assert accountant_catalog.status_code == 200
                    assert accountant_catalog.json()["data"]["masking_policy"] == "masked"
                    basic_denied = await client.post(
                        "/api/v1/exports",
                        headers={**basic_headers, "Idempotency-Key": str(uuid4())},
                        json={"export_type": "owners", "output_format": "csv"},
                    )
                    assert basic_denied.status_code == 403
                    assert basic_denied.json()["error"]["code"] == "ENTITLEMENT_REQUIRED"

                    started_at = perf_counter()
                    created = await client.post(
                        "/api/v1/exports",
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={"export_type": "owners", "output_format": "csv"},
                    )
                    assert perf_counter() - started_at < 1
                    assert created.status_code == 202
                    owner_job = created.json()["data"]["job"]
                    assert owner_job["status"] == "queued"
                    assert owner_job["output_format"] == "csv"

                    accountant_created = await client.post(
                        "/api/v1/exports",
                        headers={**accountant_headers, "Idempotency-Key": str(uuid4())},
                        json={"export_type": "owners"},
                    )
                    assert accountant_created.status_code == 202
                    accountant_job = accountant_created.json()["data"]["job"]
                    assert accountant_job["output_format"] == "xlsx"

                    worker = _worker(
                        session_factory,
                        worker_id="export-worker-success",
                        storage=storage,
                        subject_protector=subject_protector,
                        vehicle_protector=vehicle_protector,
                    )
                    processed = await worker.run_once(now=datetime.now(UTC))
                    assert {item.status for item in processed} == {"succeeded"}
                    assert {str(item.export_id) for item in processed} == {
                        owner_job["export_id"],
                        accountant_job["export_id"],
                    }

                    owner_grant = await client.post(
                        f"/api/v1/exports/{owner_job['export_id']}/download-grant",
                        headers=owner_headers,
                    )
                    assert owner_grant.status_code == 200
                    owner_token = owner_grant.json()["data"]["token"]
                    owner_content = await client.get(
                        f"/api/v1/exports/{owner_job['export_id']}/content",
                        headers={
                            **owner_headers,
                            "X-Export-Download-Token": owner_token,
                        },
                    )
                    assert owner_content.status_code == 200
                    assert owner_content.headers["content-type"] == "text/csv; charset=utf-8"
                    assert "property-export.csv" in owner_content.headers["content-disposition"]
                    decoded_owner = owner_content.content.decode("utf-8-sig")
                    assert "'=危险楼栋" in decoded_owner
                    assert "'+公式企业" in decoded_owner
                    assert "+8613812345678" in decoded_owner
                    assert "91350211M000100Y43" in decoded_owner

                    token_reuse = await client.get(
                        f"/api/v1/exports/{owner_job['export_id']}/content",
                        headers={
                            **owner_headers,
                            "X-Export-Download-Token": owner_token,
                        },
                    )
                    assert token_reuse.status_code == 409

                    accountant_grant = await client.post(
                        f"/api/v1/exports/{accountant_job['export_id']}/download-grant",
                        headers=accountant_headers,
                    )
                    assert accountant_grant.status_code == 200
                    accountant_content = await client.get(
                        f"/api/v1/exports/{accountant_job['export_id']}/content",
                        headers={
                            **accountant_headers,
                            "X-Export-Download-Token": accountant_grant.json()["data"]["token"],
                        },
                    )
                    assert accountant_content.status_code == 200
                    assert accountant_content.headers["content-type"] == (
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    )
                    assert (
                        "property-export.xlsx" in accountant_content.headers["content-disposition"]
                    )
                    workbook = load_workbook(
                        BytesIO(accountant_content.content),
                        read_only=True,
                        data_only=False,
                    )
                    assert workbook.sheetnames == ["导出说明", "业主名册"]
                    data_values = [
                        value
                        for row in workbook["业主名册"].iter_rows(values_only=True)
                        for value in row
                        if value is not None
                    ]
                    workbook.close()
                    assert "'+8613****5678" in data_values
                    assert "9135**********0Y43" in data_values
                    assert "+8613812345678" not in data_values
                    assert "'+公式企业" in data_values

                    workbook_created = await client.post(
                        "/api/v1/exports",
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={
                            "export_type": "statistics_workbook",
                            "export_types": ["rooms", "owners"],
                            "output_format": "xlsx",
                            "year": 2026,
                            "month": 8,
                        },
                    )
                    assert workbook_created.status_code == 202
                    workbook_job = workbook_created.json()["data"]["job"]
                    assert workbook_job["export_type"] == "statistics_workbook"
                    assert workbook_job["filters"]["export_types"] == ["rooms", "owners"]
                    workbook_processed = await worker.run_once(
                        now=datetime.now(UTC) + timedelta(seconds=1)
                    )
                    assert len(workbook_processed) == 1
                    assert workbook_processed[0].status == "succeeded"

                    workbook_grant = await client.post(
                        f"/api/v1/exports/{workbook_job['export_id']}/download-grant",
                        headers=owner_headers,
                    )
                    assert workbook_grant.status_code == 200
                    workbook_content = await client.get(
                        f"/api/v1/exports/{workbook_job['export_id']}/content",
                        headers={
                            **owner_headers,
                            "X-Export-Download-Token": workbook_grant.json()["data"]["token"],
                        },
                    )
                    combined_workbook = load_workbook(
                        BytesIO(workbook_content.content),
                        read_only=True,
                        data_only=False,
                    )
                    assert combined_workbook.sheetnames == [
                        "导出说明",
                        "户号台账",
                        "业主名册",
                    ]
                    combined_workbook.close()

                    async with session_factory() as mutate:
                        member = await mutate.get(GroupMember, owner_member.id)
                        assert member is not None
                        member.data_scope_type = "BUILDING_SET"
                        member.data_scope_json = {"building_ids": []}
                        member.version += 1
                        await mutate.commit()
                    narrowed = await client.post(
                        f"/api/v1/exports/{owner_job['export_id']}/download-grant",
                        headers=owner_headers,
                    )
                    assert narrowed.status_code == 409

                    other_job = await client.get(
                        f"/api/v1/exports/{owner_job['export_id']}",
                        headers=accountant_headers,
                    )
                    assert other_job.status_code == 404
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_export_cancel_failure_retry_and_expiration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for export worker checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("exports-worker-session-key-at-least-32-bytes")
    )
    subject_protector = SubjectDataProtector(
        secret_key=SecretStr("exports-worker-subject-key-at-least-32-bytes")
    )
    vehicle_protector = VehicleDataProtector(
        secret_key=SecretStr("exports-worker-vehicle-key-at-least-32-bytes")
    )
    storage = ExportStorage(tmp_path / "exports")
    reset_operational_metrics()
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            session_factory = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                async with session_factory() as setup:
                    owner_headers = await _create_actor(
                        setup,
                        manager=manager,
                        role_code="OWNER",
                        plan_code="PROFESSIONAL",
                        label="导出状态机负责人",
                    )
                    await setup.commit()

                app = create_app()

                async def session_override():
                    async with session_factory() as session:
                        yield session

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_session_token_manager] = lambda: manager
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    queued = await client.post(
                        "/api/v1/exports",
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={"export_type": "owners"},
                    )
                    queued_job = queued.json()["data"]["job"]
                    cancelled = await client.post(
                        f"/api/v1/exports/{queued_job['export_id']}/cancel",
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={"version": queued_job["version"], "reason": "用户取消排队任务"},
                    )
                    assert cancelled.status_code == 200
                    assert cancelled.json()["data"]["job"]["status"] == "cancelled"

                    failing = await client.post(
                        "/api/v1/exports",
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={"export_type": "owners"},
                    )
                    failing_job = failing.json()["data"]["job"]
                    worker = _worker(
                        session_factory,
                        worker_id="export-worker-failure",
                        storage=storage,
                        subject_protector=subject_protector,
                        vehicle_protector=vehicle_protector,
                    )

                    async def fail_generate(*args, **kwargs):
                        del args, kwargs
                        raise RuntimeError("raw-sensitive-error-must-not-persist")

                    monkeypatch.setattr(PostgresExportGenerator, "generate", fail_generate)
                    failed = await worker.run_once(now=datetime.now(UTC))
                    assert len(failed) == 1 and failed[0].status == "failed"
                    failed_detail = await client.get(
                        f"/api/v1/exports/{failing_job['export_id']}",
                        headers=owner_headers,
                    )
                    failed_data = failed_detail.json()["data"]
                    assert failed_data["failure_code"] == "EXPORT_GENERATION_FAILED"
                    assert "raw-sensitive-error" not in failed_data["failure_summary"]
                    assert any(
                        item.name == "export_generation"
                        and item.outcome == "failed"
                        and item.reason == "retry_scheduled"
                        for item in operational_metrics_snapshot()
                    )

                    retried = await client.post(
                        f"/api/v1/exports/{failing_job['export_id']}/retry",
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={"version": failed_data["version"], "reason": "人工确认后重试"},
                    )
                    assert retried.status_code == 200
                    assert retried.json()["data"]["job"]["attempt_count"] == 0

                    async def generate_empty(*args, **kwargs):
                        del args
                        target = kwargs["target"]
                        content = b"\xef\xbb\xbfheader\n"
                        target.write(content)
                        return GeneratedExport(
                            row_count=0,
                            size_bytes=len(content),
                            sha256=hashlib.sha256(content).hexdigest(),
                        )

                    monkeypatch.setattr(PostgresExportGenerator, "generate", generate_empty)
                    succeeded = await worker.run_once(now=datetime.now(UTC) + timedelta(seconds=2))
                    assert len(succeeded) == 1 and succeeded[0].status == "succeeded"

                    async with session_factory() as mutate:
                        job = await mutate.get(ExportJob, failing_job["export_id"])
                        assert job is not None and job.object_key is not None
                        object_key = job.object_key
                        job.expires_at = datetime.now(UTC) - timedelta(seconds=1)
                        await mutate.commit()
                    assert storage.read(object_key)
                    expired_count = await worker.expire(now=datetime.now(UTC))
                    assert expired_count == 1
                    with pytest.raises(FileNotFoundError):
                        storage.read(object_key)

                    limited = await client.post(
                        "/api/v1/exports",
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={"export_type": "owners"},
                    )
                    limited_job = limited.json()["data"]["job"]

                    async def exceed_limit(*args, **kwargs):
                        del args, kwargs
                        raise ExportLimitExceededError(code="EXPORT_ROW_LIMIT_EXCEEDED")

                    monkeypatch.setattr(PostgresExportGenerator, "generate", exceed_limit)
                    limited_result = await worker.run_once(
                        now=datetime.now(UTC) + timedelta(seconds=4)
                    )
                    assert len(limited_result) == 1
                    limited_detail = await client.get(
                        f"/api/v1/exports/{limited_job['export_id']}",
                        headers=owner_headers,
                    )
                    limited_data = limited_detail.json()["data"]
                    assert limited_data["failure_code"] == "EXPORT_ROW_LIMIT_EXCEEDED"
                    assert limited_data["attempt_count"] == 1
                    assert limited_data["retryable"] is False
                    assert await worker.claim(now=datetime.now(UTC) + timedelta(seconds=5)) == []
                    rejected_retry = await client.post(
                        f"/api/v1/exports/{limited_job['export_id']}/retry",
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={"version": limited_data["version"], "reason": "不应允许重试"},
                    )
                    assert rejected_retry.status_code == 409
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_export_queue_limit_and_fair_claim_across_tenants(tmp_path: Path) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for export fairness checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(hash_key=SecretStr("exports-fair-session-key-at-least-32-bytes"))
    subject_protector = SubjectDataProtector(
        secret_key=SecretStr("exports-fair-subject-key-at-least-32-bytes")
    )
    vehicle_protector = VehicleDataProtector(
        secret_key=SecretStr("exports-fair-vehicle-key-at-least-32-bytes")
    )
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            session_factory = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                async with session_factory() as setup:
                    first_headers = await _create_actor(
                        setup,
                        manager=manager,
                        role_code="OWNER",
                        plan_code="PROFESSIONAL",
                        label="导出公平租户甲",
                    )
                    second_headers = await _create_actor(
                        setup,
                        manager=manager,
                        role_code="OWNER",
                        plan_code="PROFESSIONAL",
                        label="导出公平租户乙",
                    )
                    await setup.commit()

                app = create_app()

                async def session_override():
                    async with session_factory() as session:
                        yield session

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_session_token_manager] = lambda: manager
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    first_jobs = []
                    for _ in range(10):
                        response = await client.post(
                            "/api/v1/exports",
                            headers={**first_headers, "Idempotency-Key": str(uuid4())},
                            json={"export_type": "owners"},
                        )
                        assert response.status_code == 202
                        first_jobs.append(response.json()["data"]["job"]["export_id"])
                    limited = await client.post(
                        "/api/v1/exports",
                        headers={**first_headers, "Idempotency-Key": str(uuid4())},
                        json={"export_type": "owners"},
                    )
                    assert limited.status_code == 429
                    assert limited.json()["error"]["code"] == "RATE_LIMITED"

                    second = await client.post(
                        "/api/v1/exports",
                        headers={**second_headers, "Idempotency-Key": str(uuid4())},
                        json={"export_type": "owners"},
                    )
                    assert second.status_code == 202
                    second_job = second.json()["data"]["job"]["export_id"]

                worker = _worker(
                    session_factory,
                    worker_id="export-worker-fairness",
                    storage=ExportStorage(tmp_path / "exports"),
                    subject_protector=subject_protector,
                    vehicle_protector=vehicle_protector,
                )
                claimed = await worker.claim(now=datetime.now(UTC) + timedelta(seconds=1))
                assert len(claimed) == 2
                claimed_ids = {str(item.export_id) for item in claimed}
                assert first_jobs[0] in claimed_ids
                assert second_job in claimed_ids
                assert await worker.claim(now=datetime.now(UTC) + timedelta(seconds=1)) == []
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_export_expiration_is_bounded_to_one_hundred_rows(tmp_path: Path) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for export expiration checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("exports-expire-session-key-at-least-32-bytes")
    )
    subject_protector = SubjectDataProtector(
        secret_key=SecretStr("exports-expire-subject-key-at-least-32-bytes")
    )
    vehicle_protector = VehicleDataProtector(
        secret_key=SecretStr("exports-expire-vehicle-key-at-least-32-bytes")
    )
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            session_factory = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                now = datetime.now(UTC)
                async with session_factory() as setup:
                    headers = await _create_actor(
                        setup,
                        manager=manager,
                        role_code="OWNER",
                        plan_code="PROFESSIONAL",
                        label="导出过期上限租户",
                    )
                    session_record, member = await _session_and_member(
                        setup,
                        headers=headers,
                        manager=manager,
                    )
                    assert session_record.tenant_id is not None
                    assert session_record.community_id is not None
                    setup.add_all(
                        [
                            ExportJob(
                                id=uuid4(),
                                tenant_id=session_record.tenant_id,
                                community_id=session_record.community_id,
                                requested_by_user_id=session_record.user_id,
                                requested_by_member_id=member.id,
                                export_type="owners",
                                output_format="csv",
                                filters_json={},
                                scope_snapshot_json={"all_resources": True},
                                field_codes_json=[],
                                masking_policy="full",
                                status="queued",
                                progress_percent=0,
                                attempt_count=0,
                                available_at=now - timedelta(minutes=2),
                                cancel_requested=False,
                                expires_at=now - timedelta(minutes=1),
                            )
                            for _ in range(101)
                        ]
                    )
                    await setup.commit()

                worker = _worker(
                    session_factory,
                    worker_id="export-worker-expiration-limit",
                    storage=ExportStorage(tmp_path / "exports"),
                    subject_protector=subject_protector,
                    vehicle_protector=vehicle_protector,
                )
                assert await worker.expire(now=now) == 100
                assert await worker.expire(now=now) == 1
                assert await worker.expire(now=now) == 0
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
