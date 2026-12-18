from collections.abc import Sequence
from io import BytesIO

from openpyxl import Workbook

from app.domains.statistics.schemas import (
    AnnualParkingFeeExportRow,
    OwnerExportRow,
    ParkingSpaceExportRow,
    PropertyFeeArrearsRow,
    PropertyFeePaidRow,
    ResidentExportRow,
    RoomExportRow,
    RoomUtilityExportRow,
    ShopExportRow,
    ShopFeeArrearsRow,
    ShopFeePaidRow,
    ShopUtilityExportRow,
    UnassignedParkingUtilityExportRow,
    VehicleExportRow,
)

MAX_EXPORT_ROWS = 10_000


class ExportTooLargeError(ValueError):
    pass


def _excel_safe_text(value: str) -> str:
    if value.startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


def build_property_fee_arrears_workbook(
    rows: Sequence[PropertyFeeArrearsRow],
) -> bytes:
    return _build_property_fee_workbook(
        rows,
        sheet_title="物业费欠费",
        status_label="逾期",
    )


def build_property_fee_paid_workbook(
    rows: Sequence[PropertyFeePaidRow],
) -> bytes:
    return _build_property_fee_workbook(
        rows,
        sheet_title="物业费已缴",
        status_label="已缴",
    )


def build_rooms_workbook(rows: Sequence[RoomExportRow]) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        raise ExportTooLargeError(f"rooms export exceeds {MAX_EXPORT_ROWS} rows")

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("户号")
    sheet.append(
        [
            "楼栋",
            "单元",
            "楼层",
            "户号",
            "展示名称",
            "建筑面积",
            "房屋状态",
            "居住状态",
            "客户性质",
            "客户类型",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.building_name),
                _excel_safe_text(row.unit_name),
                row.floor_no,
                _excel_safe_text(row.room_no),
                _excel_safe_text(row.display_name),
                f"{row.area_sqm:.2f}" if row.area_sqm is not None else "",
                _excel_safe_text(row.status),
                _excel_safe_text(row.living_status),
                _excel_safe_text(row.customer_nature),
                _excel_safe_text(row.customer_type),
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_room_utilities_workbook(rows: Sequence[RoomUtilityExportRow]) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        raise ExportTooLargeError(f"room utilities export exceeds {MAX_EXPORT_ROWS} rows")

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("户号水电")
    sheet.append(
        [
            "楼栋",
            "单元",
            "楼层",
            "户号",
            "计费年度",
            "计费月份",
            "费用类型",
            "上期读数",
            "本期读数",
            "用量",
            "单价",
            "应缴金额",
            "已缴金额",
            "欠费金额",
            "到期日",
            "读数状态",
            "支付状态",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.building_name),
                _excel_safe_text(row.unit_name),
                row.floor_no,
                _excel_safe_text(row.room_no),
                row.billing_year,
                row.billing_month,
                _excel_safe_text(row.utility_type),
                f"{row.previous_reading:.3f}",
                f"{row.current_reading:.3f}",
                f"{row.usage_amount:.3f}",
                f"{row.unit_price:.4f}",
                f"{row.amount_payable:.2f}",
                f"{row.amount_paid:.2f}",
                f"{row.outstanding_amount:.2f}",
                row.due_date.isoformat(),
                _excel_safe_text(row.reading_status),
                _excel_safe_text(row.payment_status),
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_residents_workbook(rows: Sequence[ResidentExportRow]) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        raise ExportTooLargeError(f"residents export exceeds {MAX_EXPORT_ROWS} rows")

    relation_labels = {
        "primary_owner": "主业主",
        "co_owner": "共同业主",
        "tenant": "租户",
    }
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("住户")
    sheet.append(
        [
            "楼栋",
            "单元",
            "楼层",
            "户号",
            "展示名称",
            "人员姓名",
            "关系",
            "联系电话",
            "人员状态",
            "关系来源",
            "关系开始日期",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.building_name),
                _excel_safe_text(row.unit_name),
                row.floor_no,
                _excel_safe_text(row.room_no),
                _excel_safe_text(row.display_name),
                _excel_safe_text(row.resident_name),
                _excel_safe_text(relation_labels.get(row.relation_type, row.relation_type)),
                _excel_safe_text(row.phone_number),
                _excel_safe_text(row.person_status),
                _excel_safe_text(row.source),
                row.started_at.date().isoformat(),
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_owners_workbook(rows: Sequence[OwnerExportRow]) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        raise ExportTooLargeError(f"owners export exceeds {MAX_EXPORT_ROWS} rows")

    relation_labels = {
        "primary_owner": "主业主",
        "co_owner": "共同业主",
    }
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("业主")
    sheet.append(
        [
            "楼栋",
            "单元",
            "楼层",
            "户号",
            "展示名称",
            "人员姓名",
            "关系",
            "联系电话",
            "人员状态",
            "关系来源",
            "关系开始日期",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.building_name),
                _excel_safe_text(row.unit_name),
                row.floor_no,
                _excel_safe_text(row.room_no),
                _excel_safe_text(row.display_name),
                _excel_safe_text(row.resident_name),
                _excel_safe_text(relation_labels[row.relation_type]),
                _excel_safe_text(row.phone_number),
                _excel_safe_text(row.person_status),
                _excel_safe_text(row.source),
                row.started_at.date().isoformat(),
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_shops_workbook(rows: Sequence[ShopExportRow]) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        raise ExportTooLargeError(f"shops export exceeds {MAX_EXPORT_ROWS} rows")

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("商铺")
    sheet.append(
        [
            "楼栋",
            "商铺编号",
            "楼层",
            "建筑面积",
            "经营类型",
            "经营状态",
            "资料状态",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.building_name),
                _excel_safe_text(row.shop_no),
                row.floor_no if row.floor_no is not None else "",
                f"{row.area_sqm:.2f}" if row.area_sqm is not None else "",
                _excel_safe_text(row.business_type),
                _excel_safe_text(row.operation_status),
                _excel_safe_text(row.status),
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_shop_fee_arrears_workbook(rows: Sequence[ShopFeeArrearsRow]) -> bytes:
    return _build_shop_fee_workbook(rows, sheet_title="商铺费欠费", status_label="逾期")


def build_shop_fee_paid_workbook(rows: Sequence[ShopFeePaidRow]) -> bytes:
    return _build_shop_fee_workbook(rows, sheet_title="商铺费已缴", status_label="已缴")


def build_shop_utilities_workbook(rows: Sequence[ShopUtilityExportRow]) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        raise ExportTooLargeError(f"shop utilities export exceeds {MAX_EXPORT_ROWS} rows")

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("商铺水电")
    sheet.append(
        [
            "楼栋",
            "商铺编号",
            "楼层",
            "计费年度",
            "计费月份",
            "费用类型",
            "上期读数",
            "本期读数",
            "用量",
            "单价",
            "应缴金额",
            "已缴金额",
            "欠费金额",
            "到期日",
            "读数状态",
            "支付状态",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.building_name),
                _excel_safe_text(row.shop_no),
                row.floor_no if row.floor_no is not None else "",
                row.billing_year,
                row.billing_month,
                _excel_safe_text(row.utility_type),
                f"{row.previous_reading:.3f}",
                f"{row.current_reading:.3f}",
                f"{row.usage_amount:.3f}",
                f"{row.unit_price:.4f}",
                f"{row.amount_payable:.2f}",
                f"{row.amount_paid:.2f}",
                f"{row.outstanding_amount:.2f}",
                row.due_date.isoformat(),
                _excel_safe_text(row.reading_status),
                _excel_safe_text(row.payment_status),
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_parking_spaces_workbook(rows: Sequence[ParkingSpaceExportRow]) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        raise ExportTooLargeError(f"parking spaces export exceeds {MAX_EXPORT_ROWS} rows")

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("车位")
    sheet.append(
        [
            "车位台账",
            "位置类型",
            "车位编号",
            "楼层",
            "分区",
            "车位类型",
            "充电能力",
            "占用状态",
            "资料状态",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.ledger_name),
                _excel_safe_text(row.location_type),
                _excel_safe_text(row.space_no),
                row.floor_no,
                _excel_safe_text(row.zone_code or ""),
                _excel_safe_text(row.space_type),
                _excel_safe_text(row.charging_capability),
                _excel_safe_text(row.occupancy_status),
                _excel_safe_text(row.status),
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_vehicles_workbook(rows: Sequence[VehicleExportRow]) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        raise ExportTooLargeError(f"vehicles export exceeds {MAX_EXPORT_ROWS} rows")

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("车辆")
    sheet.append(
        [
            "楼栋",
            "单元",
            "楼层",
            "户号",
            "展示名称",
            "车牌号",
            "车牌颜色",
            "车辆类型",
            "品牌",
            "关系",
            "关系来源",
            "关系开始日期",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.building_name),
                _excel_safe_text(row.unit_name),
                row.floor_no,
                _excel_safe_text(row.room_no),
                _excel_safe_text(row.display_name),
                _excel_safe_text(row.plate_number),
                _excel_safe_text(row.plate_color),
                _excel_safe_text(row.vehicle_type),
                _excel_safe_text(row.brand or ""),
                _excel_safe_text(row.relation_type),
                _excel_safe_text(row.source),
                row.started_at.date().isoformat(),
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_annual_parking_fees_workbook(rows: Sequence[AnnualParkingFeeExportRow]) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        raise ExportTooLargeError(f"annual parking fees export exceeds {MAX_EXPORT_ROWS} rows")

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("年度车位费")
    sheet.append(
        [
            "车位台账",
            "车位编号",
            "楼层",
            "分区",
            "计费年度",
            "应缴金额",
            "已缴金额",
            "欠费金额",
            "到期日",
            "状态",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.ledger_name),
                _excel_safe_text(row.space_no),
                row.floor_no,
                _excel_safe_text(row.zone_code or ""),
                row.billing_year,
                f"{row.amount_payable:.2f}",
                f"{row.amount_paid:.2f}",
                f"{row.arrears_amount:.2f}",
                row.due_date.isoformat(),
                _excel_safe_text(row.status),
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_unassigned_parking_utilities_workbook(
    rows: Sequence[UnassignedParkingUtilityExportRow],
) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        raise ExportTooLargeError(
            f"unassigned parking utilities export exceeds {MAX_EXPORT_ROWS} rows"
        )

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("未归属车位水电")
    sheet.append(
        [
            "车位台账",
            "车位编号",
            "楼层",
            "分区",
            "计费年度",
            "计费月份",
            "费用类型",
            "上期读数",
            "本期读数",
            "用量",
            "单价",
            "应缴金额",
            "已缴金额",
            "欠费金额",
            "到期日",
            "读数状态",
            "支付状态",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.ledger_name),
                _excel_safe_text(row.space_no),
                row.floor_no,
                _excel_safe_text(row.zone_code or ""),
                row.billing_year,
                row.billing_month,
                _excel_safe_text(row.utility_type),
                f"{row.previous_reading:.3f}",
                f"{row.current_reading:.3f}",
                f"{row.usage_amount:.3f}",
                f"{row.unit_price:.4f}",
                f"{row.amount_payable:.2f}",
                f"{row.amount_paid:.2f}",
                f"{row.outstanding_amount:.2f}",
                row.due_date.isoformat(),
                _excel_safe_text(row.reading_status),
                _excel_safe_text(row.payment_status),
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _build_shop_fee_workbook(
    rows: Sequence[ShopFeeArrearsRow | ShopFeePaidRow],
    *,
    sheet_title: str,
    status_label: str,
) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        export_kind = "shop fee arrears" if status_label == "逾期" else "shop fee paid"
        raise ExportTooLargeError(f"{export_kind} export exceeds {MAX_EXPORT_ROWS} rows")

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(sheet_title)
    sheet.append(
        [
            "楼栋",
            "商铺编号",
            "楼层",
            "计费年度",
            "应缴金额",
            "已缴金额",
            "欠费金额",
            "到期日",
            "状态",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.building_name),
                _excel_safe_text(row.shop_no),
                row.floor_no if row.floor_no is not None else "",
                row.billing_year,
                f"{row.amount_payable:.2f}",
                f"{row.amount_paid:.2f}",
                f"{row.arrears_amount:.2f}",
                row.due_date.isoformat(),
                status_label,
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _build_property_fee_workbook(
    rows: Sequence[PropertyFeeArrearsRow | PropertyFeePaidRow],
    *,
    sheet_title: str,
    status_label: str,
) -> bytes:
    if len(rows) > MAX_EXPORT_ROWS:
        export_kind = "property fee arrears" if status_label == "逾期" else "property fee paid"
        raise ExportTooLargeError(f"{export_kind} export exceeds {MAX_EXPORT_ROWS} rows")

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(sheet_title)
    sheet.append(
        [
            "楼栋",
            "单元",
            "户号",
            "计费年度",
            "应缴金额",
            "已缴金额",
            "欠费金额",
            "到期日",
            "状态",
        ]
    )
    for row in rows:
        sheet.append(
            [
                _excel_safe_text(row.building_name),
                _excel_safe_text(row.unit_name),
                _excel_safe_text(row.room_name),
                row.billing_year,
                f"{row.amount_payable:.2f}",
                f"{row.amount_paid:.2f}",
                f"{row.arrears_amount:.2f}",
                row.due_date.isoformat(),
                status_label,
            ]
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()
