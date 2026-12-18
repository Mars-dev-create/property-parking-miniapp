from __future__ import annotations

import re
from dataclasses import dataclass
from io import BytesIO
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from pydantic import ValidationError

from app.domains.buildings.floors import normalize_floor_no
from app.domains.buildings.schemas import BuildingPlanInput, FloorOverrideInput
from app.domains.buildings.service import generate_units_and_rooms
from app.domains.imports.schemas import ImportErrorData, ImportSummaryData
from app.domains.people.schemas import NewSubjectInput
from app.domains.vehicles.schemas import NewVehicleInput

BUILDING_SHEET = "楼栋户号"
ROOM_DETAIL_SHEET = "逐户明细"
PERSON_SHEET = "人员"
VEHICLE_SHEET = "车辆"
INSTRUCTION_SHEET = "填写说明"
MAX_IMPORT_ROWS = 10_000

BUILDING_HEADERS = (
    "楼栋名称",
    "单元数",
    "起始楼层",
    "最高楼层",
    "默认每层户数",
    "跳过楼层",
    "特殊楼层规则",
)
PERSON_HEADERS = (
    "人员编号",
    "楼栋名称",
    "单元号",
    "楼层",
    "户号",
    "姓名",
    "手机号",
    "户号关系",
    "内部备注",
)
VEHICLE_HEADERS = (
    "楼栋名称",
    "单元号",
    "楼层",
    "户号",
    "车牌号",
    "车牌颜色",
    "车辆类型",
    "品牌车型",
    "户号关系",
)
ROOM_DETAIL_HEADERS = (
    "楼栋名称",
    "单元号",
    "单元名称",
    "楼层",
    "楼层用途",
    "户号",
    "显示名称",
)

PERSON_RELATIONS = {
    "主业主": "primary_owner",
    "共同业主": "co_owner",
    "租户": "tenant",
    "联系人": "contact",
    "primary_owner": "primary_owner",
    "co_owner": "co_owner",
    "tenant": "tenant",
    "contact": "contact",
}
PLATE_COLORS = {
    "蓝牌": "blue",
    "黄牌": "yellow",
    "绿牌": "green",
    "白牌": "white",
    "黑牌": "black",
    "其他": "other",
    "blue": "blue",
    "yellow": "yellow",
    "green": "green",
    "white": "white",
    "black": "black",
    "other": "other",
}
VEHICLE_TYPES = {
    "小型汽车": "small_car",
    "大型汽车": "large_car",
    "摩托车": "motorcycle",
    "其他车辆": "other",
    "small_car": "small_car",
    "large_car": "large_car",
    "motorcycle": "motorcycle",
    "other": "other",
}
VEHICLE_RELATIONS = {
    "住户车辆": "resident",
    "租户车辆": "tenant",
    "访客车辆": "visitor",
    "其他关系": "other",
    "resident": "resident",
    "tenant": "tenant",
    "visitor": "visitor",
    "other": "other",
}


@dataclass(frozen=True)
class ParsedBuilding:
    row: int
    payload: BuildingPlanInput


@dataclass(frozen=True)
class ParsedExplicitRoom:
    row: int
    building_name: str
    unit_no: int
    unit_name: str
    floor_no: str
    usage: str
    room_no: str
    display_name: str


@dataclass(frozen=True)
class ParsedPersonBinding:
    row: int
    person_key: str
    building_name: str
    unit_no: int
    floor_no: str
    room_no: str
    person: NewSubjectInput
    relation_type: str


@dataclass(frozen=True)
class ParsedVehicleBinding:
    row: int
    building_name: str
    unit_no: int
    floor_no: str
    room_no: str
    vehicle: NewVehicleInput
    relation_type: str


@dataclass(frozen=True)
class ParsedImportWorkbook:
    buildings: tuple[ParsedBuilding, ...]
    explicit_rooms: tuple[ParsedExplicitRoom, ...]
    people: tuple[ParsedPersonBinding, ...]
    vehicles: tuple[ParsedVehicleBinding, ...]
    summary: ImportSummaryData
    errors: tuple[ImportErrorData, ...]


def build_import_template() -> bytes:
    workbook = Workbook()
    instruction = workbook.active
    instruction.title = INSTRUCTION_SHEET
    instruction.append(["物业基础数据导入说明"])
    instruction.append(["1. 不要修改三个业务工作表名称和表头。"])
    instruction.append(["2. 楼栋户号每行描述一个默认结构，特殊楼层规则用于覆盖差异。"])
    instruction.append(
        ["3. 跳过楼层用逗号分隔；特殊规则格式为 作用范围@楼层范围@用途@户数或房号。"]
    )
    instruction.append(["   示例：全部@10@避难层@0；2单元@18@住宅@A|B；全部@1-2@商业@2。"])
    instruction.append(["4. 同一人员绑定多个户号时，请复用同一个人员编号。"])
    instruction.append(["5. 手机号和车牌仅用于导入匹配，预检错误报告不会回显原文。"])

    for title, headers in (
        (BUILDING_SHEET, BUILDING_HEADERS),
        (PERSON_SHEET, PERSON_HEADERS),
        (VEHICLE_SHEET, VEHICLE_HEADERS),
    ):
        sheet = workbook.create_sheet(title)
        sheet.append(list(headers))
        _style_header(sheet)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:{_column_letter(len(headers))}1"
        for column in sheet.columns:
            column_letter = column[0].column_letter
            sheet.column_dimensions[column_letter].width = 18
        if title in {PERSON_SHEET, VEHICLE_SHEET}:
            for row in range(2, 502):
                sheet.cell(row=row, column=5).number_format = "@"

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_explicit_import_template() -> bytes:
    workbook = Workbook()
    instruction = workbook.active
    instruction.title = INSTRUCTION_SHEET
    instruction.append(["物业逐户明细导入说明"])
    instruction.append(["1. 每行填写一个实际房屋或空间，适合完全不规则楼栋。"])
    instruction.append(["2. 同楼栋、单元、楼层和户号不能重复；地下层可填写 B1。"])
    instruction.append(["3. 人员与车辆工作表引用这里已填写的楼栋、单元、楼层和户号。"])
    for title, headers in (
        (ROOM_DETAIL_SHEET, ROOM_DETAIL_HEADERS),
        (PERSON_SHEET, PERSON_HEADERS),
        (VEHICLE_SHEET, VEHICLE_HEADERS),
    ):
        sheet = workbook.create_sheet(title)
        sheet.append(list(headers))
        _style_header(sheet)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:{_column_letter(len(headers))}1"
        for column in sheet.columns:
            sheet.column_dimensions[column[0].column_letter].width = 18
        if title in {ROOM_DETAIL_SHEET, PERSON_SHEET, VEHICLE_SHEET}:
            room_column = 6 if title == ROOM_DETAIL_SHEET else 5
            for row in range(2, 502):
                sheet.cell(row=row, column=room_column).number_format = "@"
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_error_report(errors: list[ImportErrorData]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "错误报告"
    sheet.append(["工作表", "行号", "列名", "问题"])
    _style_header(sheet)
    for error in errors:
        sheet.append([error.sheet, error.row, error.column, error.message])
    sheet.column_dimensions["A"].width = 18
    sheet.column_dimensions["B"].width = 10
    sheet.column_dimensions["C"].width = 20
    sheet.column_dimensions["D"].width = 60
    sheet.freeze_panes = "A2"
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def parse_import_workbook(content: bytes) -> ParsedImportWorkbook:
    errors: list[ImportErrorData] = []
    buildings: list[ParsedBuilding] = []
    explicit_rooms: list[ParsedExplicitRoom] = []
    people: list[ParsedPersonBinding] = []
    vehicles: list[ParsedVehicleBinding] = []
    try:
        workbook = load_workbook(
            BytesIO(content),
            read_only=True,
            data_only=True,
            keep_links=False,
        )
    except Exception:
        return ParsedImportWorkbook(
            buildings=(),
            explicit_rooms=(),
            people=(),
            vehicles=(),
            summary=ImportSummaryData(error_count=1),
            errors=(
                ImportErrorData(
                    sheet="工作簿",
                    row=0,
                    column="文件",
                    message="工作簿无法读取或已损坏",
                ),
            ),
        )

    try:
        structure_sheets = [
            sheet for sheet in (BUILDING_SHEET, ROOM_DETAIL_SHEET) if sheet in workbook.sheetnames
        ]
        if len(structure_sheets) != 1:
            errors.append(
                ImportErrorData(
                    sheet="工作簿",
                    row=1,
                    column="工作表",
                    message="必须且只能包含 楼栋户号 或 逐户明细 工作表",
                )
            )
        required = {
            PERSON_SHEET: PERSON_HEADERS,
            VEHICLE_SHEET: VEHICLE_HEADERS,
        }
        if structure_sheets == [BUILDING_SHEET]:
            required[BUILDING_SHEET] = BUILDING_HEADERS
        if structure_sheets == [ROOM_DETAIL_SHEET]:
            required[ROOM_DETAIL_SHEET] = ROOM_DETAIL_HEADERS
        for sheet_name, headers in required.items():
            if sheet_name not in workbook.sheetnames:
                errors.append(
                    ImportErrorData(
                        sheet=sheet_name,
                        row=1,
                        column="工作表",
                        message=f"缺少工作表“{sheet_name}”",
                    )
                )
                continue
            _validate_headers(workbook[sheet_name], headers, errors)

        if errors:
            return _parsed_result(buildings, explicit_rooms, people, vehicles, errors)

        building_names: set[str] = set()
        if BUILDING_SHEET in workbook.sheetnames:
            for row_number, values in _data_rows(workbook[BUILDING_SHEET], errors):
                try:
                    payload = BuildingPlanInput(
                        name=_required_text(values[0]),
                        start_floor=_required_floor(values[2]),
                        highest_floor=_required_floor(values[3]),
                        default_rooms_per_floor=_required_int(values[4]),
                        numbering_style="floor_dash_sequence",
                        skipped_floors=_integer_list(values[5]),
                        units=[
                            {"unit_no": unit_no, "name": f"{unit_no}单元"}
                            for unit_no in range(1, _required_int(values[1]) + 1)
                        ],
                        floor_overrides=_floor_overrides(values[6]),
                    )
                    if payload.name in building_names:
                        raise ValueError("同一工作簿中楼栋名称不能重复")
                    building_names.add(payload.name)
                    buildings.append(ParsedBuilding(row=row_number, payload=payload))
                except (ValueError, ValidationError) as error:
                    errors.append(
                        ImportErrorData(
                            sheet=BUILDING_SHEET,
                            row=row_number,
                            column="整行",
                            message=_friendly_validation_message(error),
                        )
                    )

        explicit_keys: set[tuple[str, int, int, str]] = set()
        unit_names: dict[tuple[str, int], str] = {}
        explicit_building_names: set[str] = set()
        floor_room_counts: dict[tuple[str, int, int], int] = {}
        if ROOM_DETAIL_SHEET in workbook.sheetnames:
            for row_number, values in _data_rows(workbook[ROOM_DETAIL_SHEET], errors):
                try:
                    building_name = _required_text(values[0])
                    if len(building_name) > 50:
                        raise ValueError("楼栋名称不能超过 50 个字符")
                    if (
                        building_name in building_names
                        and building_name not in explicit_building_names
                    ):
                        raise ValueError("同一工作簿中楼栋名称不能重复")
                    unit_no = _required_int(values[1])
                    if not 1 <= unit_no <= 99:
                        raise ValueError("单元号必须在 1 到 99 之间")
                    unit_name = _required_text(values[2])
                    if len(unit_name) > 50:
                        raise ValueError("单元名称不能超过 50 个字符")
                    floor_no = _required_floor_no(values[3])
                    usage = USAGE_MAP.get(_required_text(values[4]), _required_text(values[4]))
                    if usage not in set(USAGE_MAP.values()):
                        raise ValueError("楼层用途必须使用模板提供的中文名称或标准代码")
                    room_no = _normalize_room_no(values[5], width=2)
                    if not 1 <= len(room_no) <= 16:
                        raise ValueError("房号长度必须在 1 到 16 个字符之间")
                    display_name = _optional_text(values[6]) or f"{floor_no}-{room_no}"
                    if len(display_name) > 50:
                        raise ValueError("显示名称不能超过 50 个字符")
                    key = (building_name, unit_no, floor_no, room_no)
                    if key in explicit_keys:
                        raise ValueError("同一楼栋、单元、楼层和户号不能重复")
                    explicit_keys.add(key)
                    floor_key = (building_name, unit_no, floor_no)
                    if floor_room_counts.get(floor_key, 0) >= 50:
                        raise ValueError("同一单元每层户数不能超过 50")
                    unit_key = (building_name, unit_no)
                    if unit_key in unit_names and unit_names[unit_key] != unit_name:
                        raise ValueError("同一单元号的单元名称必须一致")
                    unit_names[unit_key] = unit_name
                    same_floor_usages = {
                        item.usage
                        for item in explicit_rooms
                        if item.building_name == building_name
                        and item.unit_no == unit_no
                        and item.floor_no == floor_no
                    }
                    if same_floor_usages and usage not in same_floor_usages:
                        raise ValueError("同一单元楼层的楼层用途必须一致")
                    building_names.add(building_name)
                    explicit_building_names.add(building_name)
                    floor_room_counts[floor_key] = floor_room_counts.get(floor_key, 0) + 1
                    explicit_rooms.append(
                        ParsedExplicitRoom(
                            row=row_number,
                            building_name=building_name,
                            unit_no=unit_no,
                            unit_name=unit_name,
                            floor_no=floor_no,
                            usage=usage,
                            room_no=room_no,
                            display_name=display_name,
                        )
                    )
                except (ValueError, ValidationError) as error:
                    errors.append(
                        ImportErrorData(
                            sheet=ROOM_DETAIL_SHEET,
                            row=row_number,
                            column="整行",
                            message=_friendly_validation_message(error),
                        )
                    )

        room_keys: set[tuple[str, int, int, str]] = set()
        room_widths: dict[str, int] = {}
        room_count = 0
        for building in buildings:
            room_widths[building.payload.name] = max(
                2,
                len(str(building.payload.default_rooms_per_floor)),
            )
            generated_rooms_valid = True
            for unit in generate_units_and_rooms(building.payload):
                for room in unit.rooms:
                    if not 1 <= len(room.room_no) <= 16:
                        errors.append(
                            ImportErrorData(
                                sheet=BUILDING_SHEET,
                                row=building.row,
                                column="特殊楼层规则",
                                message="房号长度必须在 1 到 16 个字符之间",
                            )
                        )
                        generated_rooms_valid = False
                        break
                    room_keys.add(
                        (
                            building.payload.name,
                            unit.unit_no,
                            room.floor_no,
                            room.room_no,
                        )
                    )
                    room_count += 1
                if not generated_rooms_valid:
                    break
        for item in explicit_rooms:
            room_keys.add((item.building_name, item.unit_no, item.floor_no, item.room_no))
            room_widths[item.building_name] = 2
            room_count += 1

        person_signatures: dict[str, tuple[Any, ...]] = {}
        person_room_keys: set[tuple[str, tuple[str, int, int, str]]] = set()
        primary_rooms: set[tuple[str, int, int, str]] = set()
        for row_number, values in _data_rows(workbook[PERSON_SHEET], errors):
            try:
                person_key = _required_text(values[0])
                building_name = _required_text(values[1])
                unit_no = _required_int(values[2])
                floor_no = _required_floor_no(values[3])
                room_no = _normalize_room_no(
                    values[4],
                    width=room_widths.get(building_name, 2),
                )
                room_key = (building_name, unit_no, floor_no, room_no)
                if room_key not in room_keys:
                    raise ValueError("引用的楼栋、单元、楼层或户号不在楼栋户号表中")
                phone = _optional_text(values[6])
                person = NewSubjectInput(
                    subject_type="individual",
                    individual_name=_required_text(values[5]),
                    contacts=(
                        [
                            {
                                "value": phone,
                                "contact_type": "phone",
                                "label": "mobile",
                                "is_primary": True,
                            }
                        ]
                        if phone
                        else []
                    ),
                    note=_optional_text(values[8]),
                )
                relation = PERSON_RELATIONS.get(_required_text(values[7]))
                if relation is None:
                    raise ValueError("户号关系必须使用模板提供的中文名称或标准代码")
                signature = (
                    person.individual_name,
                    tuple(contact.value.get_secret_value() for contact in person.contacts),
                    (person.note.get_secret_value() if person.note is not None else None),
                )
                existing_signature = person_signatures.get(person_key)
                if existing_signature is not None and existing_signature != signature:
                    raise ValueError("同一人员编号的姓名、电话或备注必须保持一致")
                person_signatures[person_key] = signature
                binding_key = (person_key, room_key)
                if binding_key in person_room_keys:
                    raise ValueError("同一人员不能重复绑定同一户号")
                person_room_keys.add(binding_key)
                if relation == "primary_owner":
                    if room_key in primary_rooms:
                        raise ValueError("同一户号只能有一位主业主")
                    primary_rooms.add(room_key)
                people.append(
                    ParsedPersonBinding(
                        row=row_number,
                        person_key=person_key,
                        building_name=building_name,
                        unit_no=unit_no,
                        floor_no=floor_no,
                        room_no=room_no,
                        person=person,
                        relation_type=relation,
                    )
                )
            except (ValueError, ValidationError) as error:
                errors.append(
                    ImportErrorData(
                        sheet=PERSON_SHEET,
                        row=row_number,
                        column="整行",
                        message=_friendly_validation_message(error),
                    )
                )

        vehicle_room_keys: set[tuple[str, tuple[str, int, int, str]]] = set()
        vehicle_signatures: dict[str, tuple[Any, ...]] = {}
        for row_number, values in _data_rows(workbook[VEHICLE_SHEET], errors):
            try:
                building_name = _required_text(values[0])
                unit_no = _required_int(values[1])
                floor_no = _required_floor_no(values[2])
                room_no = _normalize_room_no(
                    values[3],
                    width=room_widths.get(building_name, 2),
                )
                room_key = (building_name, unit_no, floor_no, room_no)
                if room_key not in room_keys:
                    raise ValueError("引用的楼栋、单元、楼层或户号不在楼栋户号表中")
                color = PLATE_COLORS.get(_required_text(values[5]))
                vehicle_type = VEHICLE_TYPES.get(_required_text(values[6]))
                relation = VEHICLE_RELATIONS.get(_required_text(values[8]))
                if color is None:
                    raise ValueError("车牌颜色必须使用模板提供的中文名称或标准代码")
                if vehicle_type is None:
                    raise ValueError("车辆类型必须使用模板提供的中文名称或标准代码")
                if relation is None:
                    raise ValueError("户号关系必须使用模板提供的中文名称或标准代码")
                vehicle = NewVehicleInput(
                    plate_number=_required_text(values[4]),
                    plate_color=color,
                    vehicle_type=vehicle_type,
                    brand=_optional_text(values[7]),
                )
                plate = vehicle.plate_number.get_secret_value()
                signature = (
                    vehicle.plate_color,
                    vehicle.vehicle_type,
                    vehicle.brand,
                )
                existing_signature = vehicle_signatures.get(plate)
                if existing_signature is not None and existing_signature != signature:
                    raise ValueError("同一车牌的颜色、类型和品牌必须保持一致")
                vehicle_signatures[plate] = signature
                binding_key = (plate, room_key)
                if binding_key in vehicle_room_keys:
                    raise ValueError("同一车辆不能重复绑定同一户号")
                vehicle_room_keys.add(binding_key)
                vehicles.append(
                    ParsedVehicleBinding(
                        row=row_number,
                        building_name=building_name,
                        unit_no=unit_no,
                        floor_no=floor_no,
                        room_no=room_no,
                        vehicle=vehicle,
                        relation_type=relation,
                    )
                )
            except (ValueError, ValidationError) as error:
                errors.append(
                    ImportErrorData(
                        sheet=VEHICLE_SHEET,
                        row=row_number,
                        column="整行",
                        message=_friendly_validation_message(error),
                    )
                )

        result = _parsed_result(buildings, explicit_rooms, people, vehicles, errors)
        return ParsedImportWorkbook(
            buildings=result.buildings,
            explicit_rooms=result.explicit_rooms,
            people=result.people,
            vehicles=result.vehicles,
            summary=result.summary.model_copy(update={"room_count": room_count}),
            errors=result.errors,
        )
    finally:
        workbook.close()


def _parsed_result(
    buildings: list[ParsedBuilding],
    explicit_rooms: list[ParsedExplicitRoom],
    people: list[ParsedPersonBinding],
    vehicles: list[ParsedVehicleBinding],
    errors: list[ImportErrorData],
) -> ParsedImportWorkbook:
    return ParsedImportWorkbook(
        buildings=tuple(buildings),
        explicit_rooms=tuple(explicit_rooms),
        people=tuple(people),
        vehicles=tuple(vehicles),
        summary=ImportSummaryData(
            building_count=len(buildings) + len({item.building_name for item in explicit_rooms}),
            person_count=len({item.person_key for item in people}),
            person_binding_count=len(people),
            vehicle_count=len({item.vehicle.plate_number.get_secret_value() for item in vehicles}),
            vehicle_binding_count=len(vehicles),
            error_count=len(errors),
        ),
        errors=tuple(errors),
    )


def _validate_headers(sheet: Any, expected: tuple[str, ...], errors: list[ImportErrorData]) -> None:
    actual = tuple(_optional_text(cell.value) or "" for cell in next(sheet.iter_rows(max_row=1)))
    if actual[: len(expected)] != expected:
        errors.append(
            ImportErrorData(
                sheet=sheet.title,
                row=1,
                column="表头",
                message="表头与官方模板不一致，请重新下载模板填写",
            )
        )


def _data_rows(sheet: Any, errors: list[ImportErrorData]):
    business_row_count = 0
    for row_number, row in enumerate(
        sheet.iter_rows(min_row=2, max_col=sheet.max_column, values_only=True),
        start=2,
    ):
        if _is_blank_row(row):
            continue
        business_row_count += 1
        if business_row_count > MAX_IMPORT_ROWS:
            errors.append(
                ImportErrorData(
                    sheet=sheet.title,
                    row=row_number,
                    column="工作表",
                    message=f"单个工作表最多允许 {MAX_IMPORT_ROWS} 行业务数据",
                )
            )
            break
        yield row_number, row


def _is_blank_row(values: tuple[Any, ...]) -> bool:
    return all(value is None or str(value).strip() == "" for value in values)


def _required_text(value: Any) -> str:
    text = _optional_text(value)
    if not text:
        raise ValueError("存在必填单元格为空")
    return text


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _required_int(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("整数列格式不正确")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    text = _required_text(value)
    if not text.isdigit():
        raise ValueError("整数列格式不正确")
    return int(text)


def _required_floor_no(value: Any) -> str:
    """导入模板的楼层列：纯数字校验范围，J/3A/夹层等原样保留。"""
    if isinstance(value, bool):
        raise ValueError("楼层格式不正确")
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, float) and value.is_integer():
        text = str(int(value))
    else:
        text = _required_text(value)
    try:
        return normalize_floor_no(text)
    except ValueError as error:
        raise ValueError("楼层必须在 -20 到 200 之间且不能为 0") from error


def _required_floor(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("楼层格式不正确")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return _signed_int(_required_text(value))


def _integer_list(value: Any) -> list[int]:
    text = _optional_text(value)
    if not text:
        return []
    result = []
    for part in text.replace("，", ",").split(","):
        stripped = part.strip()
        result.append(_signed_int(stripped))
    return result


USAGE_MAP = {
    "住宅": "residential",
    "商业": "commercial",
    "避难层": "refuge",
    "设备层": "equipment",
    "大堂": "lobby",
    "其他": "other",
}


def _floor_overrides(value: Any) -> list[FloorOverrideInput]:
    text = _optional_text(value)
    if not text:
        return []
    result: list[FloorOverrideInput] = []
    for part in text.replace("；", ";").split(";"):
        segments = [item.strip() for item in part.split("@")]
        if len(segments) != 4:
            raise ValueError("特殊楼层规则格式应为 作用范围@楼层范围@用途@户数或房号")
        scope, floor_range, usage_label, rooms = segments
        unit_no = None
        if scope not in {"全部", "all"}:
            matched = re.fullmatch(r"(\d+)单元", scope)
            if matched is None:
                raise ValueError("特殊楼层作用范围应为 全部 或 2单元")
            unit_no = int(matched.group(1))
        floor_parts = floor_range.split("-")
        if len(floor_parts) == 1:
            start_floor = end_floor = _signed_int(floor_parts[0])
        elif len(floor_parts) == 2:
            start_floor = _signed_int(floor_parts[0])
            end_floor = _signed_int(floor_parts[1])
        else:
            raise ValueError("特殊楼层范围应为单层或 1-2")
        usage = USAGE_MAP.get(usage_label, usage_label)
        if rooms.isdigit():
            result.append(
                FloorOverrideInput(
                    unit_no=unit_no,
                    start_floor=start_floor,
                    end_floor=end_floor,
                    usage=usage,
                    rooms_per_floor=int(rooms),
                )
            )
        else:
            room_numbers = [item.strip() for item in rooms.replace("｜", "|").split("|")]
            result.append(
                FloorOverrideInput(
                    unit_no=unit_no,
                    start_floor=start_floor,
                    end_floor=end_floor,
                    usage=usage,
                    room_numbers=room_numbers,
                )
            )
    return result


def _signed_int(value: str) -> int:
    normalized = value.strip().upper()
    if normalized.startswith("B") and normalized[1:].isdigit():
        return -int(normalized[1:])
    if normalized.startswith("-") and normalized[1:].isdigit():
        return -int(normalized[1:])
    if normalized.isdigit():
        return int(normalized)
    raise ValueError("楼层必须使用整数或 B1 格式")


def _normalize_room_no(value: Any, *, width: int) -> str:
    if isinstance(value, int):
        return f"{value:0{width}d}"
    if isinstance(value, float) and value.is_integer():
        return f"{int(value):0{width}d}"
    text = _required_text(value)
    if text.isdigit():
        return f"{int(text):0{width}d}"
    return text.upper()


def _friendly_validation_message(error: ValueError | ValidationError) -> str:
    if isinstance(error, ValidationError):
        first = error.errors()[0]
        message = str(first.get("msg", "字段格式不正确"))
        return message.removeprefix("Value error, ")
    return str(error)


def _style_header(sheet: Any) -> None:
    fill = PatternFill("solid", fgColor="14213D")
    font = Font(color="FFFFFF", bold=True)
    for cell in sheet[1]:
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center")


def _column_letter(index: int) -> str:
    result = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        result = chr(65 + remainder) + result
    return result
