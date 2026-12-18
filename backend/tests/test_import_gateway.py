import hashlib
from datetime import UTC, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from openpyxl import load_workbook
from sqlalchemy.exc import IntegrityError

from app.domains.governance.postgres_gateway import PostgresGovernedActionGateway
from app.domains.imports.postgres_gateway import (
    DataImportConflictError,
    ImportActorScope,
    PostgresDataImportGateway,
)
from app.domains.imports.workbook import (
    ROOM_DETAIL_SHEET,
    build_explicit_import_template,
)


class FakeStorage:
    def __init__(self, content: bytes | None = None) -> None:
        # 固定同一份字节：openpyxl 每次保存的 zip 时间戳可能不同，
        # 重新生成会让确认阶段误判 workbook 完整性失败。
        self.content = content if content is not None else explicit_workbook()
        self.deleted: list[str] = []

    def save(self, *, tenant_id, community_id, original_name, content_type, content):
        return SimpleNamespace(
            object_key=f"{tenant_id}/{community_id}/{original_name}",
            sha256=hashlib.sha256(content).hexdigest(),
            size_bytes=len(content),
        )

    def load(self, object_key: str) -> bytes:
        return self.content

    def delete(self, object_key: str) -> None:
        self.deleted.append(object_key)


class FakeScalarResult:
    def __init__(self, values: list[object]) -> None:
        self.values = values

    def all(self) -> list[object]:
        return self.values


class FakePreflightSession:
    def __init__(self, existing_names: set[str]) -> None:
        self.existing_names = existing_names
        self.added: list[object] = []
        self.calls = 0

    async def scalars(self, statement):
        self.calls += 1
        return FakeScalarResult(sorted(self.existing_names) if self.calls == 1 else [])

    def add(self, value: object) -> None:
        self.added.append(value)

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None


class FakeConfirmSession:
    def __init__(self, job: object, *, duplicate_id: object | None = None) -> None:
        self.job = job
        self.duplicate_id = duplicate_id
        self.calls = 0
        self.added: list[object] = []

    async def scalar(self, statement):
        self.calls += 1
        if self.calls <= 2:
            return self.job
        return self.duplicate_id

    def add(self, value: object) -> None:
        self.added.append(value)

    def add_all(self, values: list[object]) -> None:
        self.added.extend(values)

    async def flush(self) -> None:
        return None


def actor() -> ImportActorScope:
    return ImportActorScope(
        user_id=uuid4(),
        member_id=uuid4(),
        tenant_id=uuid4(),
        community_id=uuid4(),
    )


def explicit_workbook() -> bytes:
    workbook = load_workbook(BytesIO(build_explicit_import_template()))
    workbook[ROOM_DETAIL_SHEET].append(["同名楼", 1, "东塔", 1, "住宅", "01", ""])
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


@pytest.mark.anyio
async def test_preflight_reports_existing_building_for_explicit_room_rows() -> None:
    session = FakePreflightSession(existing_names={"同名楼"})
    storage = FakeStorage()
    gateway = PostgresDataImportGateway(
        session=session,
        storage=storage,
        subject_protector=None,
        vehicle_protector=None,
    )

    data = await gateway.preflight(
        actor=actor(),
        original_name="逐户明细.xlsx",
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        content=explicit_workbook(),
        now=datetime.now(UTC),
    )

    assert data.status == "invalid"
    assert data.can_confirm is False
    assert any(
        error.sheet == ROOM_DETAIL_SHEET
        and error.row >= 2
        and error.message == "当前小区已存在同名楼栋"
        for error in data.errors
    )
    assert storage.deleted == []


@pytest.mark.anyio
async def test_confirm_maps_integrity_error_to_business_conflict(monkeypatch) -> None:
    job = SimpleNamespace(id=uuid4(), sha256="a" * 64, object_key="stored/workbook.xlsx")
    gateway = PostgresDataImportGateway(
        session=FakeConfirmSession(job),
        storage=FakeStorage(),
        subject_protector=None,
        vehicle_protector=None,
    )

    async def fail(*args, **kwargs):
        raise IntegrityError("INSERT INTO rooms", {}, Exception("duplicate key value"))

    monkeypatch.setattr(PostgresGovernedActionGateway, "execute", fail)

    with pytest.raises(DataImportConflictError):
        await gateway.confirm(
            actor=actor(),
            import_id=job.id,
            idempotency_key=uuid4(),
            request_id="import-confirm-integrity",
            now=datetime.now(UTC),
        )


@pytest.mark.anyio
async def test_confirm_rejects_explicit_building_name_created_after_preflight(monkeypatch) -> None:
    content = explicit_workbook()
    job = SimpleNamespace(
        id=uuid4(),
        sha256=hashlib.sha256(content).hexdigest(),
        object_key="stored/explicit.xlsx",
        expires_at=datetime.now(UTC) + timedelta(days=1),
        status="preflight_ready",
        version=1,
    )
    session = FakeConfirmSession(job, duplicate_id=uuid4())
    gateway = PostgresDataImportGateway(
        session=session,
        storage=FakeStorage(content),
        subject_protector=None,
        vehicle_protector=None,
    )

    async def run_mutation(self, command, mutation, *, now):
        return await mutation(self.session)

    monkeypatch.setattr(PostgresGovernedActionGateway, "execute", run_mutation)

    with pytest.raises(DataImportConflictError, match="building data changed"):
        await gateway.confirm(
            actor=actor(),
            import_id=job.id,
            idempotency_key=uuid4(),
            request_id="import-confirm-explicit-duplicate",
            now=datetime.now(UTC),
        )
    assert session.added == []
