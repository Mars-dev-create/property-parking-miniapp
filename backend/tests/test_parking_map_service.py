from datetime import UTC, date, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.errors import AppError, ErrorCode
from app.domains.organization.resource_scope import ResourceScope
from app.domains.parking.postgres_repository import ParkingActorScope
from app.domains.parking_map.schemas import ParkingMapSummaryData
from app.domains.parking_map.service import ParkingMapService
from app.schemas.envelope import ResponseMeta, SuccessResponse


class RecordingSession:
    def __init__(self) -> None:
        self.items = []

    def add(self, item) -> None:
        self.items.append(item)


def test_audit_snapshots_use_objects_for_create_actions() -> None:
    session = RecordingSession()
    actor = ParkingActorScope(
        user_id=uuid4(),
        member_id=uuid4(),
        tenant_id=uuid4(),
        community_id=uuid4(),
        resource_scope=object(),
        business_date=date(2026, 8, 29),
    )

    ParkingMapService(session, actor, "req_map_create")._audit(
        "parking-map.create",
        uuid4(),
        None,
        {"floor_no": "B1"},
    )

    audit = session.items[0]
    assert audit.before_json == {}
    assert audit.after_json == {"floor_no": "B1"}


class _ScalarResult:
    def __init__(self, items) -> None:
        self._items = items

    def __iter__(self):
        return iter(self._items)


class _ListSession:
    def __init__(self, items) -> None:
        self._items = items

    async def scalars(self, _query):
        return _ScalarResult(self._items)


def _actor() -> ParkingActorScope:
    return ParkingActorScope(
        user_id=uuid4(),
        member_id=uuid4(),
        tenant_id=uuid4(),
        community_id=uuid4(),
        resource_scope=ResourceScope.all(),
        business_date=date(2026, 8, 29),
    )


def _map_row() -> SimpleNamespace:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=uuid4(),
        tenant_id=uuid4(),
        community_id=uuid4(),
        ledger_id=uuid4(),
        floor_no="B1",
        zone_code="A",
        accuracy="visual",
        current_published_version_id=None,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.anyio
async def test_list_maps_returns_summaries_not_coroutines() -> None:
    parking_map = _map_row()
    service = ParkingMapService(_ListSession([parking_map]), _actor(), "req_map_list")

    async def fake_latest_version_no(map_id, *, for_update: bool = False) -> int:
        assert map_id == parking_map.id
        assert for_update is False
        return 1

    service._latest_version_no = fake_latest_version_no  # type: ignore[method-assign]
    data = await service.list_maps(
        ledger_id=parking_map.ledger_id,
        floor_no="B1",
        zone_code="A",
    )

    assert len(data) == 1
    assert isinstance(data[0], ParkingMapSummaryData)
    SuccessResponse(
        data=data,
        meta=ResponseMeta(request_id="req_map_list"),
    ).model_dump(mode="json")


class _ScalarSession:
    def __init__(self, result) -> None:
        self.result = result
        self.calls = 0

    async def scalar(self, _query):
        self.calls += 1
        return self.result


def _version_row(map_id):
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=uuid4(),
        map_id=map_id,
        version_no=1,
        document={"schemaVersion": 1, "elements": []},
        document_hash="a" * 64,
        published_at=now,
    )


@pytest.mark.anyio
async def test_get_published_uses_latest_version_when_pointer_missing() -> None:
    parking_map = _map_row()
    version = _version_row(parking_map.id)
    service = ParkingMapService(_ScalarSession(version), _actor(), "req_published")

    async def fake_require_map(map_id, *, for_update: bool = False):
        assert map_id == parking_map.id
        assert for_update is False
        return parking_map

    service._require_map = fake_require_map  # type: ignore[method-assign]
    data = await service.get_published(parking_map.id)
    assert data.id == version.id
    assert data.map_id == parking_map.id
    assert data.version_no == 1
    assert data.document == version.document


@pytest.mark.anyio
async def test_require_current_version_falls_back_when_pointer_missing() -> None:
    parking_map = _map_row()
    version = _version_row(parking_map.id)
    session = _ScalarSession(version)
    service = ParkingMapService(session, _actor(), "req_current_version")
    got = await service._require_current_version(parking_map)
    assert got is version
    assert session.calls == 1


@pytest.mark.anyio
async def test_require_current_version_still_404_when_no_versions() -> None:
    parking_map = _map_row()
    service = ParkingMapService(_ScalarSession(None), _actor(), "req_empty")
    with pytest.raises(AppError) as captured:
        await service._require_current_version(parking_map)
    assert captured.value.code == ErrorCode.RESOURCE_NOT_FOUND
    assert captured.value.message == "地图尚未保存任何版本"
