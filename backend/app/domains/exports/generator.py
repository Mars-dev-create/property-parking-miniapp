from __future__ import annotations

import csv
import hashlib
from calendar import monthrange
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, BinaryIO
from uuid import UUID

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.exports.catalog import EXPORT_DEFINITION_BY_TYPE, EXPORT_TYPE_ALIASES
from app.domains.exports.schemas import ExportFormat, ExportType, MaskingPolicy
from app.domains.organization.resource_scope import ResourceScope, room_scope_condition
from app.domains.people.security import SubjectDataProtector
from app.domains.vehicles.security import VehicleDataProtector
from app.models.billing import ParkingFeeBill, PropertyFeeBill, ShopFeeBill
from app.models.buildings import Building, BuildingUnit, Room
from app.models.parking import ParkingLedger, ParkingSpace, ParkingVehicleBinding
from app.models.people import RoomSubjectBinding, Subject, SubjectContact
from app.models.shops import Shop
from app.models.utilities import UtilityRecord
from app.models.vehicles import RoomVehicleBinding, Vehicle

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class GeneratedExport:
    row_count: int
    size_bytes: int
    sha256: str


@dataclass(frozen=True)
class ExportGenerationPolicy:
    fetch_batch_size: int = 1_000
    max_rows: int = 1_000_000
    max_size_bytes: int = 512 * 1024 * 1024


class ExportLimitExceededError(RuntimeError):
    def __init__(self, *, code: str) -> None:
        super().__init__(code)
        self.code = code


class ExportGenerationError(RuntimeError):
    pass


class _BoundedUtf8Sink:
    def __init__(self, target: BinaryIO, *, max_size_bytes: int) -> None:
        self.target = target
        self.max_size_bytes = max_size_bytes
        self.size_bytes = 0
        self._sha256 = hashlib.sha256()

    def write(self, value: str) -> int:
        encoded = value.encode("utf-8")
        if self.size_bytes + len(encoded) > self.max_size_bytes:
            raise ExportLimitExceededError(code="EXPORT_FILE_SIZE_LIMIT_EXCEEDED")
        written = self.target.write(encoded)
        if written != len(encoded):
            raise ExportGenerationError("export sink did not accept the complete write")
        self._sha256.update(encoded)
        self.size_bytes += written
        return len(value)

    @property
    def sha256(self) -> str:
        return self._sha256.hexdigest()


class _BoundedBinarySink:
    def __init__(self, target: BinaryIO, *, max_size_bytes: int) -> None:
        self.target = target
        self.max_size_bytes = max_size_bytes
        self.position = target.tell()
        self.size_bytes = self.position
        self.limit_exceeded = False

    def write(self, value: bytes) -> int:
        next_position = self.position + len(value)
        if not self.limit_exceeded and max(self.size_bytes, next_position) <= self.max_size_bytes:
            self.target.seek(self.position)
            written = self.target.write(value)
            if written != len(value):
                raise ExportGenerationError("export sink did not accept the complete write")
        else:
            # ZipFile must finish closing its central directory after the limit is
            # crossed. Keep a virtual file position while discarding overflow so
            # openpyxl can release every archive and XML resource deterministically.
            self.limit_exceeded = True
            written = len(value)
        self.position = next_position
        self.size_bytes = max(self.size_bytes, next_position)
        return written

    def seek(self, offset: int, whence: int = 0) -> int:
        if whence == 0:
            next_position = offset
        elif whence == 1:
            next_position = self.position + offset
        elif whence == 2:
            next_position = self.size_bytes + offset
        else:
            raise ValueError(f"unsupported seek mode: {whence}")
        if next_position < 0:
            raise ValueError("negative seek position")
        self.position = next_position
        if not self.limit_exceeded:
            self.target.seek(next_position)
        return next_position

    def tell(self) -> int:
        return self.position

    def flush(self) -> None:
        self.target.flush()

    def seekable(self) -> bool:
        return True

    def writable(self) -> bool:
        return True


def csv_safe(value: object) -> str:
    if value is None:
        return ""
    text = format(value, "f") if isinstance(value, Decimal) else str(value)
    if text.startswith(FORMULA_PREFIXES):
        return f"'{text}"
    return text


def money(cents: int | None) -> Decimal | None:
    return None if cents is None else Decimal(cents) / Decimal(100)


def excel_safe(value: object) -> object:
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


class PostgresExportGenerator:
    def __init__(
        self,
        session: AsyncSession,
        *,
        subject_protector: SubjectDataProtector,
        vehicle_protector: VehicleDataProtector,
        policy: ExportGenerationPolicy | None = None,
    ) -> None:
        self.session = session
        self.subject_protector = subject_protector
        self.vehicle_protector = vehicle_protector
        self.policy = policy or ExportGenerationPolicy()

    async def generate(
        self,
        *,
        export_type: ExportType,
        tenant_id: UUID,
        community_id: UUID,
        scope: ResourceScope,
        filters: dict[str, object],
        masking_policy: MaskingPolicy,
        target: BinaryIO,
        output_format: ExportFormat = "csv",
        business_date: date | None = None,
    ) -> GeneratedExport:
        if export_type == "statistics_workbook":
            if output_format != "xlsx":
                raise ExportGenerationError("statistics workbook requires xlsx output")
            raw_export_types = filters.get("export_types")
            if not isinstance(raw_export_types, list) or not raw_export_types:
                raise ExportGenerationError("statistics workbook requires export types")
            sheets: list[tuple[Any, AsyncIterator[tuple[object, ...]]]] = []
            for raw_export_type in raw_export_types:
                selected_type = str(raw_export_type)
                if (
                    selected_type == "statistics_workbook"
                    or selected_type not in EXPORT_DEFINITION_BY_TYPE
                ):
                    raise ExportGenerationError("statistics workbook contains an invalid type")
                sheets.append(
                    (
                        EXPORT_DEFINITION_BY_TYPE[selected_type],
                        self._rows(
                            export_type=selected_type,  # type: ignore[arg-type]
                            tenant_id=tenant_id,
                            community_id=community_id,
                            scope=scope,
                            filters=filters,
                            masking_policy=masking_policy,
                            business_date=business_date,
                        ),
                    )
                )
            return await self._generate_xlsx_sheets(sheets=sheets, target=target)
        definition = EXPORT_DEFINITION_BY_TYPE[export_type]
        rows = self._rows(
            export_type=export_type,
            tenant_id=tenant_id,
            community_id=community_id,
            scope=scope,
            filters=filters,
            masking_policy=masking_policy,
            business_date=business_date,
        )
        if output_format == "xlsx":
            return await self._generate_xlsx(
                definition=definition,
                rows=rows,
                target=target,
            )
        return await self._generate_csv(definition=definition, rows=rows, target=target)

    async def _generate_csv(
        self,
        *,
        definition: Any,
        rows: AsyncIterator[tuple[object, ...]],
        target: BinaryIO,
    ) -> GeneratedExport:
        sink = _BoundedUtf8Sink(target, max_size_bytes=self.policy.max_size_bytes)
        writer = csv.writer(sink, lineterminator="\n")
        sink.write("\ufeff")
        writer.writerow([label for _, label, _ in definition.fields])
        row_count = 0
        async for row in rows:
            if row_count >= self.policy.max_rows:
                raise ExportLimitExceededError(code="EXPORT_ROW_LIMIT_EXCEEDED")
            writer.writerow([csv_safe(value) for value in row])
            row_count += 1
        return GeneratedExport(
            row_count=row_count,
            size_bytes=sink.size_bytes,
            sha256=sink.sha256,
        )

    async def _generate_xlsx(
        self,
        *,
        definition: Any,
        rows: AsyncIterator[tuple[object, ...]],
        target: BinaryIO,
    ) -> GeneratedExport:
        return await self._generate_xlsx_sheets(
            sheets=[(definition, rows)],
            target=target,
        )

    async def _generate_xlsx_sheets(
        self,
        *,
        sheets: list[tuple[Any, AsyncIterator[tuple[object, ...]]]],
        target: BinaryIO,
    ) -> GeneratedExport:
        sink = _BoundedBinarySink(
            target,
            max_size_bytes=self.policy.max_size_bytes,
        )
        workbook = Workbook(write_only=True)
        information = workbook.create_sheet("导出说明")
        header_font = Font(name="Arial", bold=True, color="FFFFFF")
        header_fill = PatternFill(fill_type="solid", fgColor="2F6BFF")
        header_alignment = Alignment(horizontal="center", vertical="center")
        header_border = Border(bottom=Side(style="thin", color="D9DCE2"))
        information_header = []
        for label in ("项目", "内容"):
            cell = WriteOnlyCell(information, value=label)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = header_border
            information_header.append(cell)
        information.append(information_header)
        definitions = [definition for definition, _ in sheets]
        information.append(
            ["导出类型", excel_safe("、".join(definition.label for definition in definitions))]
        )
        information.append(
            [
                "导出说明",
                excel_safe(
                    definitions[0].description
                    if len(definitions) == 1
                    else f"已按勾选内容生成 {len(definitions)} 个独立数据工作表。"
                ),
            ]
        )
        information.append(["数据格式", "Excel 工作簿（XLSX）"])
        information.append(["安全说明", "敏感字段按任务脱敏策略生成，文本已阻止公式执行。"])
        information.freeze_panes = "A2"
        information.auto_filter.ref = "A1:B5"
        information.column_dimensions["A"].width = 18
        information.column_dimensions["B"].width = 72
        row_count = 0
        try:
            for definition, rows in sheets:
                data_sheet = workbook.create_sheet(definition.label[:31])
                labels = [label for _, label, _ in definition.fields]
                header_cells = []
                for label in labels:
                    cell = WriteOnlyCell(data_sheet, value=label)
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.alignment = header_alignment
                    cell.border = header_border
                    header_cells.append(cell)
                data_sheet.append(header_cells)
                data_sheet.freeze_panes = "A2"
                for index, (code, label, _) in enumerate(definition.fields, start=1):
                    width = max(12, min(28, len(label) * 2 + 4))
                    if code in {"building", "unit", "display_name", "room_tags"}:
                        width = max(width, 18)
                    data_sheet.column_dimensions[get_column_letter(index)].width = width

                sheet_row_count = 0
                for_codes = [code for code, _, _ in definition.fields]
                async for row in rows:
                    if row_count >= self.policy.max_rows:
                        raise ExportLimitExceededError(code="EXPORT_ROW_LIMIT_EXCEEDED")
                    cells = []
                    for code, value in zip(for_codes, row, strict=True):
                        cell = WriteOnlyCell(data_sheet, value=excel_safe(value))
                        cell.alignment = Alignment(vertical="center")
                        if code in {"payable", "paid", "outstanding"}:
                            cell.number_format = "¥#,##0.00"
                        elif code in {
                            "area",
                            "previous_reading",
                            "current_reading",
                            "usage",
                            "unit_price",
                        }:
                            cell.number_format = "0.000"
                        elif code == "due_date":
                            cell.number_format = "yyyy-mm-dd"
                        cells.append(cell)
                    data_sheet.append(cells)
                    sheet_row_count += 1
                    row_count += 1
                data_sheet.auto_filter.ref = (
                    f"A1:{get_column_letter(len(labels))}{sheet_row_count + 1}"
                )
        except BaseException:
            # openpyxl has no public abort API for write-only worksheets. Saving the
            # partial workbook closes its XML generators deterministically; the
            # storage context removes this pending artifact when the error escapes.
            workbook.save(sink)
            raise
        workbook.save(sink)
        sink.flush()
        size_bytes = sink.size_bytes
        if sink.limit_exceeded:
            raise ExportLimitExceededError(code="EXPORT_FILE_SIZE_LIMIT_EXCEEDED")
        target.seek(0)
        digest = hashlib.sha256()
        while chunk := target.read(1024 * 1024):
            digest.update(chunk)
        target.seek(size_bytes)
        return GeneratedExport(
            row_count=row_count,
            size_bytes=size_bytes,
            sha256=digest.hexdigest(),
        )

    def _rows(
        self,
        *,
        export_type: ExportType,
        tenant_id: UUID,
        community_id: UUID,
        scope: ResourceScope,
        filters: dict[str, object],
        masking_policy: MaskingPolicy,
        business_date: date | None,
    ) -> AsyncIterator[tuple[object, ...]]:
        export_type = EXPORT_TYPE_ALIASES.get(export_type, export_type)
        building_id = UUID(str(filters["building_id"])) if filters.get("building_id") else None
        parking_ledger_id = (
            UUID(str(filters["parking_ledger_id"])) if filters.get("parking_ledger_id") else None
        )
        year = int(filters["year"]) if filters.get("year") is not None else None
        month = int(filters["month"]) if filters.get("month") is not None else None
        if export_type == "rooms":
            return self._rooms(
                tenant_id=tenant_id,
                community_id=community_id,
                scope=scope,
                building_id=building_id,
            )
        if export_type == "room_utilities":
            if business_date is None:
                raise ExportGenerationError("room utility export requires a business date")
            return self._room_utilities(
                tenant_id=tenant_id,
                community_id=community_id,
                scope=scope,
                building_id=building_id,
                year=year,
                month=month,
                business_date=business_date,
            )
        if export_type in {"owners", "residents"}:
            return self._subjects(
                owners=export_type == "owners",
                tenant_id=tenant_id,
                community_id=community_id,
                scope=scope,
                building_id=building_id,
                masking_policy=masking_policy,
            )
        if export_type in {"property_arrears", "property_paid"}:
            return self._property_fees(
                arrears=export_type == "property_arrears",
                tenant_id=tenant_id,
                community_id=community_id,
                scope=scope,
                building_id=building_id,
                year=year,
                month=month,
            )
        if export_type == "shops":
            return self._shops(
                tenant_id=tenant_id,
                community_id=community_id,
                scope=scope,
                building_id=building_id,
            )
        if export_type in {"shop_arrears", "shop_paid"}:
            return self._shop_fees(
                arrears=export_type == "shop_arrears",
                tenant_id=tenant_id,
                community_id=community_id,
                scope=scope,
                building_id=building_id,
                year=year,
                month=month,
            )
        if export_type == "parking_spaces":
            return self._parking_spaces(
                tenant_id=tenant_id,
                community_id=community_id,
                parking_ledger_id=parking_ledger_id,
            )
        if export_type == "vehicles":
            return self._vehicles(
                tenant_id=tenant_id,
                community_id=community_id,
                scope=scope,
                masking_policy=masking_policy,
                parking_ledger_id=parking_ledger_id,
            )
        if export_type == "annual_parking_fees":
            return self._parking_fees(
                tenant_id=tenant_id,
                community_id=community_id,
                year=year,
                parking_ledger_id=parking_ledger_id,
            )
        if export_type == "shop_utilities":
            return self._shop_utilities(
                tenant_id=tenant_id,
                community_id=community_id,
                scope=scope,
                building_id=building_id,
                year=year,
                month=month,
            )
        return self._parking_utilities(
            tenant_id=tenant_id,
            community_id=community_id,
            year=year,
            month=month,
            parking_ledger_id=parking_ledger_id,
        )

    async def _stream(self, statement: Any) -> AsyncIterator[Any]:
        result = await self.session.stream(
            statement.execution_options(
                stream_results=True,
                yield_per=self.policy.fetch_batch_size,
            )
        )
        async for item in result:
            yield item

    async def _rooms(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        scope: ResourceScope,
        building_id: UUID | None,
    ) -> AsyncIterator[tuple[object, ...]]:
        conditions: list[Any] = [
            Room.tenant_id == tenant_id,
            Room.community_id == community_id,
            Room.deleted_at.is_(None),
            room_scope_condition(scope, Room.building_id, Room.id),
        ]
        if building_id is not None:
            conditions.append(Room.building_id == building_id)
        result = self._stream(
            select(Building.name, BuildingUnit.name, Room)
            .select_from(Room)
            .join(Building, Building.id == Room.building_id)
            .join(BuildingUnit, BuildingUnit.id == Room.unit_id)
            .where(*conditions)
            .order_by(
                Building.name,
                BuildingUnit.sort_order,
                Room.floor_no,
                Room.position_order,
            )
        )
        async for building_name, unit_name, room in result:
            yield (
                building_name,
                unit_name,
                room.floor_no,
                room.room_no,
                room.display_name,
                room.area_sqm,
                room.living_status,
                room.usage_purpose,
                "、".join(room.room_tags),
                room.status,
            )

    async def _room_utilities(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        scope: ResourceScope,
        building_id: UUID | None,
        year: int | None,
        month: int | None,
        business_date: date,
    ) -> AsyncIterator[tuple[object, ...]]:
        conditions: list[Any] = [
            UtilityRecord.tenant_id == tenant_id,
            UtilityRecord.community_id == community_id,
            UtilityRecord.billing_year == year,
            UtilityRecord.room_id.is_not(None),
            Room.deleted_at.is_(None),
            room_scope_condition(scope, Room.building_id, Room.id),
        ]
        if building_id is not None:
            conditions.append(Room.building_id == building_id)
        if month is not None:
            conditions.append(UtilityRecord.billing_month == month)
        result = self._stream(
            select(Building.name, BuildingUnit.name, Room, UtilityRecord)
            .select_from(UtilityRecord)
            .join(Room, Room.id == UtilityRecord.room_id)
            .join(Building, Building.id == Room.building_id)
            .join(BuildingUnit, BuildingUnit.id == Room.unit_id)
            .where(*conditions)
            .order_by(
                Building.name,
                BuildingUnit.sort_order,
                Room.floor_no,
                Room.position_order,
                UtilityRecord.billing_month,
                UtilityRecord.utility_type,
            )
        )
        async for building_name, unit_name, room, record in result:
            outstanding_cents = record.amount_payable_cents - record.amount_paid_cents
            if outstanding_cents <= 0:
                payment_status = "已结清"
            elif record.due_date < business_date:
                payment_status = "逾期"
            elif record.amount_paid_cents > 0:
                payment_status = "部分缴"
            else:
                payment_status = "待缴"
            yield (
                building_name,
                unit_name,
                room.floor_no,
                room.display_name,
                f"{record.billing_year}-{record.billing_month:02d}",
                record.utility_type,
                record.previous_reading,
                record.current_reading,
                record.usage_amount,
                record.unit_price,
                money(record.amount_payable_cents),
                money(record.amount_paid_cents),
                money(outstanding_cents),
                record.due_date,
                record.reading_status,
                payment_status,
            )

    async def _subjects(
        self,
        *,
        owners: bool,
        tenant_id: UUID,
        community_id: UUID,
        scope: ResourceScope,
        building_id: UUID | None,
        masking_policy: MaskingPolicy,
    ) -> AsyncIterator[tuple[object, ...]]:
        relations = (
            ("primary_owner", "co_owner") if owners else ("tenant", "operator", "user", "contact")
        )
        conditions: list[Any] = [
            RoomSubjectBinding.tenant_id == tenant_id,
            RoomSubjectBinding.community_id == community_id,
            RoomSubjectBinding.relation_type.in_(relations),
            RoomSubjectBinding.status == "active",
            RoomSubjectBinding.deleted_at.is_(None),
            Room.deleted_at.is_(None),
            room_scope_condition(scope, Room.building_id, Room.id),
        ]
        if building_id is not None:
            conditions.append(Room.building_id == building_id)
        result = self._stream(
            select(
                Building.name,
                Room.display_name,
                Subject.subject_type,
                Subject.individual_name,
                Subject.organization_name,
                RoomSubjectBinding.relation_type,
                SubjectContact.value_ciphertext,
                Subject.credit_code_ciphertext,
            )
            .select_from(RoomSubjectBinding)
            .join(Room, Room.id == RoomSubjectBinding.room_id)
            .join(Building, Building.id == Room.building_id)
            .join(Subject, Subject.id == RoomSubjectBinding.subject_id)
            .outerjoin(
                SubjectContact,
                (SubjectContact.subject_id == Subject.id)
                & SubjectContact.is_primary.is_(True)
                & (SubjectContact.status == "active")
                & SubjectContact.deleted_at.is_(None),
            )
            .where(*conditions)
            .order_by(Building.name, Room.display_name, Subject.individual_name)
        )
        async for item in result:
            name = item.individual_name or item.organization_name or ""
            phone = ""
            if item.value_ciphertext:
                value = self.subject_protector.decrypt_phone(item.value_ciphertext)
                phone = (
                    value.get_secret_value()
                    if masking_policy == "full"
                    else self.subject_protector.mask_phone(value)
                )
            credit_code = ""
            if item.credit_code_ciphertext:
                code = self.subject_protector.decrypt_credit_code(item.credit_code_ciphertext)
                credit_code = (
                    code.get_secret_value()
                    if masking_policy == "full"
                    else self.subject_protector.mask_credit_code(code)
                )
            values: tuple[object, ...] = (
                item.name,
                item.display_name,
                name,
                item.relation_type,
                phone,
                credit_code,
            )
            yield values if owners else values[:-1]

    async def _property_fees(
        self,
        *,
        arrears: bool,
        tenant_id: UUID,
        community_id: UUID,
        scope: ResourceScope,
        building_id: UUID | None,
        year: int | None,
        month: int | None,
    ) -> AsyncIterator[tuple[object, ...]]:
        conditions: list[Any] = [
            PropertyFeeBill.tenant_id == tenant_id,
            PropertyFeeBill.community_id == community_id,
            PropertyFeeBill.billing_year == year,
            PropertyFeeBill.status != "void",
            Room.deleted_at.is_(None),
            room_scope_condition(scope, Room.building_id, Room.id),
        ]
        conditions.append(
            PropertyFeeBill.amount_paid_cents < PropertyFeeBill.amount_payable_cents
            if arrears
            else PropertyFeeBill.amount_paid_cents > 0
        )
        if month is not None and year is not None:
            month_start = date(year, month, 1)
            month_end = date(year, month, monthrange(year, month)[1])
            conditions.extend(
                [
                    PropertyFeeBill.billing_period_start <= month_end,
                    PropertyFeeBill.billing_period_end >= month_start,
                ]
            )
        if building_id is not None:
            conditions.append(Room.building_id == building_id)
        result = self._stream(
            select(Building.name, Room.display_name, PropertyFeeBill)
            .select_from(PropertyFeeBill)
            .join(Room, Room.id == PropertyFeeBill.room_id)
            .join(Building, Building.id == Room.building_id)
            .where(*conditions)
            .order_by(Building.name, Room.display_name)
        )
        async for building_name, room_name, bill in result:
            yield (
                building_name,
                room_name,
                bill.billing_year,
                money(bill.amount_payable_cents),
                money(bill.amount_paid_cents),
                money(bill.amount_payable_cents - bill.amount_paid_cents),
                *([bill.due_date, bill.status] if arrears else [bill.status]),
            )

    def _shop_conditions(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        scope: ResourceScope,
        building_id: UUID | None,
    ) -> list[Any]:
        conditions: list[Any] = [
            Shop.tenant_id == tenant_id,
            Shop.community_id == community_id,
            Shop.deleted_at.is_(None),
            Shop.status != "archived",
        ]
        if building_id is not None:
            conditions.append(Shop.building_id == building_id)
        if not scope.all_resources:
            conditions.append(Shop.building_id.in_(scope.building_ids))
        return conditions

    async def _shops(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        scope: ResourceScope,
        building_id: UUID | None,
    ) -> AsyncIterator[tuple[object, ...]]:
        result = self._stream(
            select(Building.name, Shop)
            .select_from(Shop)
            .outerjoin(Building, Building.id == Shop.building_id)
            .where(
                *self._shop_conditions(
                    tenant_id=tenant_id,
                    community_id=community_id,
                    scope=scope,
                    building_id=building_id,
                )
            )
            .order_by(Building.name, Shop.shop_no)
        )
        async for building_name, shop in result:
            yield (
                building_name or "独立商铺",
                shop.shop_no,
                shop.floor_no,
                shop.area_sqm,
                shop.business_type,
                shop.operation_status,
                shop.status,
            )

    async def _shop_fees(
        self,
        *,
        arrears: bool,
        tenant_id: UUID,
        community_id: UUID,
        scope: ResourceScope,
        building_id: UUID | None,
        year: int | None,
        month: int | None,
    ) -> AsyncIterator[tuple[object, ...]]:
        conditions = self._shop_conditions(
            tenant_id=tenant_id,
            community_id=community_id,
            scope=scope,
            building_id=building_id,
        )
        conditions.extend(
            [
                ShopFeeBill.billing_year == year,
                ShopFeeBill.status != "void",
                (
                    ShopFeeBill.amount_paid_cents < ShopFeeBill.amount_payable_cents
                    if arrears
                    else ShopFeeBill.amount_paid_cents > 0
                ),
            ]
        )
        if month is not None and year is not None:
            month_start = date(year, month, 1)
            month_end = date(year, month, monthrange(year, month)[1])
            conditions.extend(
                [
                    ShopFeeBill.billing_period_start <= month_end,
                    ShopFeeBill.billing_period_end >= month_start,
                ]
            )
        result = self._stream(
            select(Building.name, Shop.shop_no, ShopFeeBill)
            .select_from(ShopFeeBill)
            .join(Shop, Shop.id == ShopFeeBill.shop_id)
            .outerjoin(Building, Building.id == Shop.building_id)
            .where(*conditions)
            .order_by(Building.name, Shop.shop_no)
        )
        async for building_name, shop_no, bill in result:
            yield (
                building_name or "独立商铺",
                shop_no,
                bill.billing_year,
                money(bill.amount_payable_cents),
                money(bill.amount_paid_cents),
                money(bill.amount_payable_cents - bill.amount_paid_cents),
                "车位管理费" if bill.bill_type == "management_fee" else "租金",
                bill.status,
            )

    async def _parking_spaces(
        self, *, tenant_id: UUID, community_id: UUID, parking_ledger_id: UUID | None
    ) -> AsyncIterator[tuple[object, ...]]:
        result = self._stream(
            select(ParkingLedger.name, ParkingSpace)
            .select_from(ParkingSpace)
            .join(ParkingLedger, ParkingLedger.id == ParkingSpace.ledger_id)
            .where(
                ParkingSpace.tenant_id == tenant_id,
                ParkingSpace.community_id == community_id,
                ParkingSpace.deleted_at.is_(None),
                *([ParkingSpace.ledger_id == parking_ledger_id] if parking_ledger_id else []),
            )
            .order_by(ParkingLedger.name, ParkingSpace.position_order)
        )
        async for ledger_name, space in result:
            yield (
                ledger_name,
                space.space_no,
                space.floor_label,
                space.zone_name,
                space.space_type,
                "是" if space.charging_enabled else "否",
                space.status,
            )

    async def _vehicles(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        scope: ResourceScope,
        masking_policy: MaskingPolicy,
        parking_ledger_id: UUID | None,
    ) -> AsyncIterator[tuple[object, ...]]:
        room_statement = (
            select(
                (Building.name + literal(" ") + Room.display_name).label("asset"),
                Vehicle.id.label("vehicle_id"),
            )
            .select_from(RoomVehicleBinding)
            .join(Room, Room.id == RoomVehicleBinding.room_id)
            .join(Building, Building.id == Room.building_id)
            .join(Vehicle, Vehicle.id == RoomVehicleBinding.vehicle_id)
            .where(
                RoomVehicleBinding.tenant_id == tenant_id,
                RoomVehicleBinding.community_id == community_id,
                RoomVehicleBinding.status == "active",
                RoomVehicleBinding.deleted_at.is_(None),
                room_scope_condition(scope, Room.building_id, Room.id),
            )
        )
        parking_statement = (
            select(
                (ParkingLedger.name + literal(" ") + ParkingSpace.space_no).label("asset"),
                Vehicle.id.label("vehicle_id"),
            )
            .select_from(ParkingVehicleBinding)
            .join(ParkingSpace, ParkingSpace.id == ParkingVehicleBinding.space_id)
            .join(ParkingLedger, ParkingLedger.id == ParkingSpace.ledger_id)
            .join(Vehicle, Vehicle.id == ParkingVehicleBinding.vehicle_id)
            .where(
                ParkingVehicleBinding.tenant_id == tenant_id,
                ParkingVehicleBinding.community_id == community_id,
                ParkingVehicleBinding.status == "active",
                ParkingVehicleBinding.deleted_at.is_(None),
                scope.all_resources,
                *([ParkingLedger.id == parking_ledger_id] if parking_ledger_id else []),
            )
        )
        assets = union_all(room_statement, parking_statement).subquery()
        result = self._stream(
            select(assets.c.asset, Vehicle)
            .join(Vehicle, Vehicle.id == assets.c.vehicle_id)
            .where(Vehicle.status == "active", Vehicle.deleted_at.is_(None))
            .order_by(assets.c.asset)
        )
        async for asset, vehicle in result:
            plate = self.vehicle_protector.decrypt_plate_number(vehicle.plate_number_ciphertext)
            plate_value = (
                plate.get_secret_value()
                if masking_policy == "full"
                else self.vehicle_protector.mask_plate_number(plate)
            )
            yield (
                asset,
                plate_value,
                vehicle.plate_color,
                vehicle.vehicle_type,
                vehicle.brand or "",
                vehicle.status,
            )

    async def _parking_fees(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        year: int | None,
        parking_ledger_id: UUID | None,
    ) -> AsyncIterator[tuple[object, ...]]:
        result = self._stream(
            select(ParkingLedger.name, ParkingSpace.space_no, ParkingFeeBill)
            .select_from(ParkingFeeBill)
            .join(ParkingSpace, ParkingSpace.id == ParkingFeeBill.space_id)
            .join(ParkingLedger, ParkingLedger.id == ParkingFeeBill.ledger_id)
            .where(
                ParkingFeeBill.tenant_id == tenant_id,
                ParkingFeeBill.community_id == community_id,
                ParkingFeeBill.billing_year == year,
                ParkingFeeBill.status != "void",
                *([ParkingFeeBill.ledger_id == parking_ledger_id] if parking_ledger_id else []),
            )
            .order_by(ParkingLedger.name, ParkingSpace.space_no)
        )
        async for ledger_name, space_no, bill in result:
            yield (
                ledger_name,
                space_no,
                bill.billing_year,
                money(bill.amount_payable_cents),
                money(bill.amount_paid_cents),
                money(bill.amount_payable_cents - bill.amount_paid_cents),
                bill.status,
            )

    async def _shop_utilities(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        scope: ResourceScope,
        building_id: UUID | None,
        year: int | None,
        month: int | None,
    ) -> AsyncIterator[tuple[object, ...]]:
        conditions: list[Any] = [
            UtilityRecord.tenant_id == tenant_id,
            UtilityRecord.community_id == community_id,
            UtilityRecord.billing_year == year,
            *self._shop_conditions(
                tenant_id=tenant_id,
                community_id=community_id,
                scope=scope,
                building_id=building_id,
            ),
        ]
        if month is not None:
            conditions.append(UtilityRecord.billing_month == month)
        result = self._stream(
            select(Building.name, Shop.shop_no, UtilityRecord)
            .select_from(UtilityRecord)
            .join(Shop, Shop.id == UtilityRecord.shop_id)
            .outerjoin(Building, Building.id == Shop.building_id)
            .where(*conditions)
            .order_by(Building.name, Shop.shop_no, UtilityRecord.billing_month)
        )
        async for building_name, shop_no, record in result:
            yield (
                building_name or "独立商铺",
                shop_no,
                f"{record.billing_year}-{record.billing_month:02d}",
                record.utility_type,
                record.usage_amount,
                money(record.amount_payable_cents),
                money(record.amount_paid_cents),
                record.reading_status,
            )

    async def _parking_utilities(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        year: int | None,
        month: int | None,
        parking_ledger_id: UUID | None,
    ) -> AsyncIterator[tuple[object, ...]]:
        conditions: list[Any] = [
            UtilityRecord.tenant_id == tenant_id,
            UtilityRecord.community_id == community_id,
            UtilityRecord.billing_year == year,
            *([ParkingSpace.ledger_id == parking_ledger_id] if parking_ledger_id else []),
        ]
        if month is not None:
            conditions.append(UtilityRecord.billing_month == month)
        result = self._stream(
            select(ParkingLedger.name, ParkingSpace.space_no, UtilityRecord)
            .select_from(UtilityRecord)
            .join(ParkingSpace, ParkingSpace.id == UtilityRecord.parking_space_id)
            .join(ParkingLedger, ParkingLedger.id == ParkingSpace.ledger_id)
            .where(*conditions)
            .order_by(ParkingLedger.name, ParkingSpace.space_no, UtilityRecord.billing_month)
        )
        async for ledger_name, space_no, record in result:
            yield (
                ledger_name,
                space_no,
                f"{record.billing_year}-{record.billing_month:02d}",
                record.utility_type,
                record.usage_amount,
                money(record.amount_payable_cents),
                money(record.amount_paid_cents),
                record.reading_status,
            )
