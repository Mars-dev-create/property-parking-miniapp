import hashlib
from collections.abc import AsyncIterator, Sequence
from datetime import date
from decimal import Decimal
from io import BytesIO
from typing import Any
from uuid import uuid4

import pytest
from openpyxl import load_workbook

from app.domains.exports.catalog import EXPORT_DEFINITIONS
from app.domains.exports.generator import (
    ExportGenerationPolicy,
    ExportLimitExceededError,
    PostgresExportGenerator,
    csv_safe,
)
from app.domains.exports.postgres_repository import (
    ExportActorScope,
    PostgresExportRepository,
    resource_scope_from_snapshot,
    resource_scope_snapshot,
    scope_contains,
)
from app.domains.exports.schemas import CreateExportRequest
from app.domains.organization.resource_scope import ResourceScope


class RowsOnlyExportGenerator(PostgresExportGenerator):
    def __init__(
        self,
        rows: Sequence[tuple[object, ...]],
        *,
        policy: ExportGenerationPolicy,
    ) -> None:
        super().__init__(
            None,  # type: ignore[arg-type]
            subject_protector=None,  # type: ignore[arg-type]
            vehicle_protector=None,  # type: ignore[arg-type]
            policy=policy,
        )
        self.rows = rows

    def _rows(self, **kwargs: Any) -> AsyncIterator[tuple[object, ...]]:
        del kwargs

        async def iterate() -> AsyncIterator[tuple[object, ...]]:
            for row in self.rows:
                yield row

        return iterate()


class WorkbookRowsExportGenerator(PostgresExportGenerator):
    def __init__(self, rows_by_type: dict[str, Sequence[tuple[object, ...]]]) -> None:
        super().__init__(
            None,  # type: ignore[arg-type]
            subject_protector=None,  # type: ignore[arg-type]
            vehicle_protector=None,  # type: ignore[arg-type]
            policy=ExportGenerationPolicy(max_rows=10, max_size_bytes=100_000),
        )
        self.rows_by_type = rows_by_type

    def _rows(self, **kwargs: Any) -> AsyncIterator[tuple[object, ...]]:
        rows = self.rows_by_type[str(kwargs["export_type"])]

        async def iterate() -> AsyncIterator[tuple[object, ...]]:
            for row in rows:
                yield row

        return iterate()


def actor(*, owner: bool, full_scope: bool = True, shop: bool = True, parking: bool = True):
    return ExportActorScope(
        user_id=uuid4(),
        member_id=uuid4(),
        tenant_id=uuid4(),
        community_id=uuid4(),
        resource_scope=(ResourceScope.all() if full_scope else ResourceScope.none()),
        masking_policy="full" if owner else "masked",
        shop_available=shop,
        parking_available=parking,
    )


def test_export_catalog_has_exact_server_owned_fourteen_types_and_availability() -> None:
    assert len(EXPORT_DEFINITIONS) == 14
    assert len({item.export_type for item in EXPORT_DEFINITIONS}) == 14

    available = PostgresExportRepository(None).catalog(actor=actor(owner=True))  # type: ignore[arg-type]
    assert all(item.available for item in available.types)
    assert available.masking_policy == "full"

    limited = PostgresExportRepository(None).catalog(  # type: ignore[arg-type]
        actor=actor(owner=False, full_scope=False, shop=False, parking=False)
    )
    by_type = {item.export_type: item for item in limited.types}
    assert by_type["owners"].available is True
    assert by_type["rooms"].available is True
    assert by_type["shops"].available is False
    assert by_type["parking_spaces"].available is False
    assert limited.masking_policy == "masked"


def test_csv_safe_blocks_spreadsheet_formulas_and_preserves_values() -> None:
    for value in ("=1+1", "+SUM(A1:A2)", "-10", "@cmd", "\tformula", "\rformula"):
        assert csv_safe(value).startswith("'")
    assert csv_safe("ordinary") == "ordinary"
    assert csv_safe(Decimal("12.30")) == "12.30"
    assert csv_safe(None) == ""


def test_scope_snapshots_are_stable_and_download_scope_only_narrows() -> None:
    first = uuid4()
    second = uuid4()
    original = ResourceScope(
        building_ids=frozenset({first}),
        shop_building_ids=frozenset({first}),
    )
    snapshot = resource_scope_snapshot(original)
    restored = resource_scope_from_snapshot(snapshot)
    assert restored == original
    assert scope_contains(ResourceScope.all(), restored) is True
    assert (
        scope_contains(
            ResourceScope(
                building_ids=frozenset({first, second}),
                shop_building_ids=frozenset({first, second}),
            ),
            restored,
        )
        is True
    )
    assert (
        scope_contains(
            ResourceScope(
                building_ids=frozenset({second}),
                shop_building_ids=frozenset({second}),
            ),
            restored,
        )
        is False
    )
    assert scope_contains(restored, ResourceScope.all()) is False


def test_export_request_accepts_only_server_defined_filters() -> None:
    assert set(CreateExportRequest.model_fields) == {
        "export_type",
        "export_types",
        "output_format",
        "year",
        "month",
        "building_id",
        "parking_ledger_id",
    }
    assert CreateExportRequest(export_type="rooms").output_format == "xlsx"
    assert (
        CreateExportRequest(
            export_type="parking_spaces",
            parking_ledger_id=uuid4(),
        ).parking_ledger_id
        is not None
    )
    workbook = CreateExportRequest(
        export_type="statistics_workbook",
        export_types=["rooms", "room_utilities"],
        year=2026,
        month=8,
    )
    assert workbook.output_format == "xlsx"
    assert workbook.export_types == ["rooms", "room_utilities"]
    with pytest.raises(ValueError):
        CreateExportRequest(
            export_type="statistics_workbook",
            export_types=["rooms", "rooms"],
        )
    with pytest.raises(ValueError):
        CreateExportRequest(
            export_type="statistics_workbook",
            export_types=["rooms"],
            output_format="csv",
        )


@pytest.mark.anyio
async def test_export_generator_streams_utf8_csv_and_hashes_incrementally() -> None:
    rows = [
        ("1号楼", "1-101", "张三", "primary_owner", "+8613812345678", "code"),
        ("=危险", "1-102", "李四", "co_owner", "", ""),
    ]
    target = BytesIO()
    generated = await RowsOnlyExportGenerator(
        rows,
        policy=ExportGenerationPolicy(fetch_batch_size=1, max_rows=10, max_size_bytes=10_000),
    ).generate(
        export_type="owners",
        tenant_id=uuid4(),
        community_id=uuid4(),
        scope=ResourceScope.all(),
        filters={},
        masking_policy="full",
        target=target,
    )

    content = target.getvalue()
    assert content.startswith(b"\xef\xbb\xbf")
    assert "'=危险" in content.decode("utf-8-sig")
    assert generated.row_count == 2
    assert generated.size_bytes == len(content)
    assert generated.sha256 == hashlib.sha256(content).hexdigest()


@pytest.mark.anyio
async def test_export_generator_writes_safe_typed_xlsx_with_information_sheet() -> None:
    rows = [
        (
            "=危险楼栋",
            "一单元",
            3,
            "301",
            "2026-08",
            "electricity",
            Decimal("100.125"),
            Decimal("112.625"),
            Decimal("12.500"),
            Decimal("0.6800"),
            Decimal("8.50"),
            Decimal("3.00"),
            Decimal("5.50"),
            date(2026, 8, 31),
            "issued",
            "部分缴",
        )
    ]
    target = BytesIO()
    generated = await RowsOnlyExportGenerator(
        rows,
        policy=ExportGenerationPolicy(max_rows=10, max_size_bytes=100_000),
    ).generate(
        export_type="room_utilities",
        output_format="xlsx",
        tenant_id=uuid4(),
        community_id=uuid4(),
        scope=ResourceScope.all(),
        filters={"year": 2026},
        masking_policy="full",
        business_date=date(2026, 8, 17),
        target=target,
    )

    content = target.getvalue()
    assert generated.size_bytes == len(content)
    assert generated.sha256 == hashlib.sha256(content).hexdigest()
    workbook = load_workbook(BytesIO(content), read_only=True, data_only=False)
    assert workbook.sheetnames == ["导出说明", "户号水电"]
    sheet = workbook["户号水电"]
    values = list(sheet.iter_rows(values_only=True))
    assert values[0][:4] == ("楼栋", "单元", "楼层", "户号")
    assert values[1][0] == "'=危险楼栋"
    assert values[1][6] == pytest.approx(100.125)
    assert values[1][10] == pytest.approx(8.5)
    assert values[1][13].date() == date(2026, 8, 31)
    workbook.close()


@pytest.mark.anyio
async def test_export_generator_writes_selected_types_as_one_workbook() -> None:
    target = BytesIO()
    generated = await WorkbookRowsExportGenerator(
        {
            "rooms": [
                (
                    "1号楼",
                    "1单元",
                    1,
                    "101",
                    "1-101",
                    Decimal("88.00"),
                    "long_stay",
                    "self_use",
                    "",
                    "active",
                )
            ],
            "shops": [
                (
                    "1号楼",
                    "S-01",
                    1,
                    Decimal("42.00"),
                    "retail",
                    "owner_operated",
                    "active",
                )
            ],
        }
    ).generate(
        export_type="statistics_workbook",
        output_format="xlsx",
        tenant_id=uuid4(),
        community_id=uuid4(),
        scope=ResourceScope.all(),
        filters={"export_types": ["rooms", "shops"], "year": 2026, "month": 8},
        masking_policy="full",
        target=target,
    )

    content = target.getvalue()
    assert generated.row_count == 2
    assert generated.sha256 == hashlib.sha256(content).hexdigest()
    workbook = load_workbook(BytesIO(content), read_only=True, data_only=False)
    assert workbook.sheetnames == ["导出说明", "户号台账", "商铺台账"]
    assert list(workbook["户号台账"].iter_rows(values_only=True))[1][4] == "1-101"
    assert list(workbook["商铺台账"].iter_rows(values_only=True))[1][1] == "S-01"
    workbook.close()


@pytest.mark.anyio
async def test_export_generator_stops_at_row_and_file_limits() -> None:
    rows = [
        ("1号楼", "1-101", "张三", "primary_owner", "", ""),
        ("1号楼", "1-102", "李四", "co_owner", "", ""),
    ]
    with pytest.raises(ExportLimitExceededError) as row_error:
        await RowsOnlyExportGenerator(
            rows,
            policy=ExportGenerationPolicy(max_rows=1, max_size_bytes=10_000),
        ).generate(
            export_type="owners",
            tenant_id=uuid4(),
            community_id=uuid4(),
            scope=ResourceScope.all(),
            filters={},
            masking_policy="full",
            target=BytesIO(),
        )
    assert row_error.value.code == "EXPORT_ROW_LIMIT_EXCEEDED"

    with pytest.raises(ExportLimitExceededError) as size_error:
        await RowsOnlyExportGenerator(
            rows,
            policy=ExportGenerationPolicy(max_rows=10, max_size_bytes=4),
        ).generate(
            export_type="owners",
            tenant_id=uuid4(),
            community_id=uuid4(),
            scope=ResourceScope.all(),
            filters={},
            masking_policy="full",
            target=BytesIO(),
        )
    assert size_error.value.code == "EXPORT_FILE_SIZE_LIMIT_EXCEEDED"

    xlsx_target = BytesIO()
    with pytest.raises(ExportLimitExceededError) as xlsx_size_error:
        await RowsOnlyExportGenerator(
            rows,
            policy=ExportGenerationPolicy(max_rows=10, max_size_bytes=100),
        ).generate(
            export_type="owners",
            output_format="xlsx",
            tenant_id=uuid4(),
            community_id=uuid4(),
            scope=ResourceScope.all(),
            filters={},
            masking_policy="full",
            target=xlsx_target,
        )
    assert xlsx_size_error.value.code == "EXPORT_FILE_SIZE_LIMIT_EXCEEDED"
    assert len(xlsx_target.getvalue()) <= 100


@pytest.mark.anyio
async def test_xlsx_row_limit_closes_write_only_streams_without_resource_warnings() -> None:
    rows = [
        ("1号楼", "1-101", "张三", "primary_owner", "", ""),
        ("1号楼", "1-102", "李四", "co_owner", "", ""),
    ]
    with pytest.raises(ExportLimitExceededError) as row_error:
        await RowsOnlyExportGenerator(
            rows,
            policy=ExportGenerationPolicy(max_rows=1, max_size_bytes=100_000),
        ).generate(
            export_type="owners",
            output_format="xlsx",
            tenant_id=uuid4(),
            community_id=uuid4(),
            scope=ResourceScope.all(),
            filters={},
            masking_policy="full",
            target=BytesIO(),
        )
    assert row_error.value.code == "EXPORT_ROW_LIMIT_EXCEEDED"
