from __future__ import annotations

from dataclasses import dataclass

from app.domains.exports.schemas import ExportFieldData, ExportType, ExportTypeData


@dataclass(frozen=True)
class ExportDefinition:
    export_type: ExportType
    label: str
    description: str
    module: str
    fields: tuple[tuple[str, str, bool], ...]


EXPORT_DEFINITIONS = (
    ExportDefinition(
        "rooms",
        "户号台账",
        "当前范围内户号的楼栋、单元、楼层、面积与使用状态。",
        "building",
        (
            ("building", "楼栋", False),
            ("unit", "单元", False),
            ("floor", "楼层", False),
            ("room_no", "户号", False),
            ("display_name", "显示名称", False),
            ("area", "面积㎡", False),
            ("living_status", "居住状态", False),
            ("usage_purpose", "用途", False),
            ("room_tags", "户号标签", False),
            ("status", "资产状态", False),
        ),
    ),
    ExportDefinition(
        "room_utilities",
        "户号水电",
        "指定年度户号水电读数、计价、应收实收与缴费状态。",
        "building",
        (
            ("building", "楼栋", False),
            ("unit", "单元", False),
            ("floor", "楼层", False),
            ("room_no", "户号", False),
            ("period", "账期", False),
            ("utility_type", "费用类型", False),
            ("previous_reading", "上期读数", False),
            ("current_reading", "本期读数", False),
            ("usage", "用量", False),
            ("unit_price", "单价", False),
            ("payable", "应收金额", False),
            ("paid", "实收金额", False),
            ("outstanding", "待收金额", False),
            ("due_date", "到期日", False),
            ("reading_status", "读数状态", False),
            ("payment_status", "缴费状态", False),
        ),
    ),
    ExportDefinition(
        "owners",
        "业主名册",
        "当前范围内有效主业主与共同业主关系。",
        "building",
        (
            ("building", "楼栋", False),
            ("room", "户号", False),
            ("name", "姓名/名称", False),
            ("relation", "产权关系", False),
            ("phone", "联系电话", True),
            ("credit_code", "统一社会信用代码", True),
        ),
    ),
    ExportDefinition(
        "residents",
        "住户名册",
        "当前范围内租户、使用人、经营人和联系人。",
        "building",
        (
            ("building", "楼栋", False),
            ("room", "户号", False),
            ("name", "姓名/名称", False),
            ("relation", "居住关系", False),
            ("phone", "联系电话", True),
        ),
    ),
    ExportDefinition(
        "property_arrears",
        "物业费欠费",
        "指定年度已发布、未作废且仍有余额的物业费。",
        "building",
        (
            ("building", "楼栋", False),
            ("room", "户号", False),
            ("year", "年度", False),
            ("payable", "应收金额", False),
            ("paid", "实收金额", False),
            ("outstanding", "待收金额", False),
            ("due_date", "到期日", False),
            ("status", "状态", False),
        ),
    ),
    ExportDefinition(
        "property_paid",
        "物业费已缴",
        "指定年度已有实收金额的物业费账单。",
        "building",
        (
            ("building", "楼栋", False),
            ("room", "户号", False),
            ("year", "年度", False),
            ("payable", "应收金额", False),
            ("paid", "实收金额", False),
            ("outstanding", "待收金额", False),
            ("status", "状态", False),
        ),
    ),
    ExportDefinition(
        "shops",
        "商铺台账",
        "当前范围内商铺资产及经营状态。",
        "shop",
        (
            ("building", "所属楼栋", False),
            ("shop_no", "商铺号", False),
            ("floor", "楼层", False),
            ("area", "面积㎡", False),
            ("business_type", "经营类型", False),
            ("operation_status", "经营状态", False),
            ("asset_status", "资产状态", False),
        ),
    ),
    ExportDefinition(
        "shop_arrears",
        "商铺费欠费",
        "指定年度仍有余额的商铺费账单。",
        "shop",
        (
            ("building", "所属楼栋", False),
            ("shop_no", "商铺号", False),
            ("year", "年度", False),
            ("payable", "应收金额", False),
            ("paid", "实收金额", False),
            ("outstanding", "待收金额", False),
            ("status", "状态", False),
        ),
    ),
    ExportDefinition(
        "shop_paid",
        "商铺费已缴",
        "指定年度已有实收金额的商铺费账单。",
        "shop",
        (
            ("building", "所属楼栋", False),
            ("shop_no", "商铺号", False),
            ("year", "年度", False),
            ("payable", "应收金额", False),
            ("paid", "实收金额", False),
            ("outstanding", "待收金额", False),
            ("status", "状态", False),
        ),
    ),
    ExportDefinition(
        "parking_spaces",
        "车位台账",
        "当前小区车位编号、分区、类型和资产状态。",
        "parking",
        (
            ("ledger", "台账", False),
            ("space_no", "车位号", False),
            ("floor", "楼层", False),
            ("zone", "分区", False),
            ("space_type", "车位类型", False),
            ("charging", "充电能力", False),
            ("status", "资产状态", False),
        ),
    ),
    ExportDefinition(
        "vehicles",
        "车辆名册",
        "当前小区已绑定房屋或车位的车辆。",
        "parking",
        (
            ("asset", "关联资产", False),
            ("plate", "车牌号", True),
            ("plate_color", "车牌颜色", False),
            ("vehicle_type", "车辆类型", False),
            ("brand", "品牌", False),
            ("status", "状态", False),
        ),
    ),
    ExportDefinition(
        "annual_parking_fees",
        "年度车位费",
        "指定年度车位费应收、实收和余额。",
        "parking",
        (
            ("ledger", "台账", False),
            ("space_no", "车位号", False),
            ("year", "年度", False),
            ("payable", "应收金额", False),
            ("paid", "实收金额", False),
            ("outstanding", "待收金额", False),
            ("status", "状态", False),
        ),
    ),
    ExportDefinition(
        "shop_utilities",
        "商铺水电",
        "指定年度商铺水电读数与费用。",
        "shop",
        (
            ("building", "所属楼栋", False),
            ("shop_no", "商铺号", False),
            ("period", "账期", False),
            ("utility_type", "类型", False),
            ("usage", "用量", False),
            ("payable", "应收金额", False),
            ("paid", "实收金额", False),
            ("status", "状态", False),
        ),
    ),
    ExportDefinition(
        "parking_utilities",
        "车位水电",
        "指定年度车位水电读数与费用。",
        "parking",
        (
            ("ledger", "台账", False),
            ("space_no", "车位号", False),
            ("period", "账期", False),
            ("utility_type", "类型", False),
            ("usage", "用量", False),
            ("payable", "应收金额", False),
            ("paid", "实收金额", False),
            ("status", "状态", False),
        ),
    ),
)

STATISTICS_WORKBOOK_DEFINITION = ExportDefinition(
    "statistics_workbook",
    "统计组合工作簿",
    "按已选模块生成一个 Excel 工作簿，每个模块使用独立工作表。",
    "statistics",
    (),
)

EXPORT_DEFINITION_BY_TYPE = {
    **{item.export_type: item for item in EXPORT_DEFINITIONS},
    "statistics_workbook": STATISTICS_WORKBOOK_DEFINITION,
}
EXPORT_TYPE_ALIASES = {
    "property_fee_arrears": "property_arrears",
    "property_fee_paid": "property_paid",
    "shop_fee_arrears": "shop_arrears",
    "shop_fee_paid": "shop_paid",
}
for alias, canonical in EXPORT_TYPE_ALIASES.items():
    EXPORT_DEFINITION_BY_TYPE[alias] = EXPORT_DEFINITION_BY_TYPE[canonical]


def catalog_item(
    definition: ExportDefinition, *, available: bool, unavailable_reason: str | None = None
) -> ExportTypeData:
    return ExportTypeData(
        export_type=definition.export_type,
        label=definition.label,
        description=definition.description,
        fields=[
            ExportFieldData(code=code, label=label, sensitive=sensitive)
            for code, label, sensitive in definition.fields
        ],
        available=available,
        unavailable_reason=unavailable_reason,
    )
