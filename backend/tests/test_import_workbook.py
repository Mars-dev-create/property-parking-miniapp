import zipfile
from io import BytesIO
from uuid import uuid4

import pytest
from openpyxl import load_workbook

from app.domains.imports import workbook as workbook_module
from app.domains.imports.workbook import (
    BUILDING_SHEET,
    MAX_IMPORT_ROWS,
    PERSON_SHEET,
    ROOM_DETAIL_SHEET,
    VEHICLE_SHEET,
    build_error_report,
    build_explicit_import_template,
    build_import_template,
    parse_import_workbook,
)
from app.infrastructure.import_workbooks import (
    MAX_IMPORT_ARCHIVE_FILES,
    MAX_IMPORT_UNCOMPRESSED_BYTES,
    ImportWorkbookStorage,
    ImportWorkbookValidationError,
    normalize_import_workbook_name,
    validate_import_workbook,
)

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def valid_workbook() -> bytes:
    workbook = load_workbook(BytesIO(build_import_template()))
    workbook[BUILDING_SHEET].append(["1号楼", 1, 1, 2, 2, "", ""])
    workbook[PERSON_SHEET].append(
        [
            "P001",
            "1号楼",
            1,
            1,
            "01",
            "虚构业主甲",
            "13800001234",
            "主业主",
            "虚构内部备注",
        ]
    )
    workbook[VEHICLE_SHEET].append(
        [
            "1号楼",
            1,
            1,
            "02",
            "粤B12345",
            "蓝牌",
            "小型汽车",
            "虚构品牌",
            "住户车辆",
        ]
    )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def test_template_parses_valid_business_rows_without_leaking_values() -> None:
    parsed = parse_import_workbook(valid_workbook())

    assert parsed.errors == ()
    assert parsed.summary.model_dump() == {
        "building_count": 1,
        "room_count": 4,
        "person_count": 1,
        "person_binding_count": 1,
        "vehicle_count": 1,
        "vehicle_binding_count": 1,
        "error_count": 0,
    }
    assert parsed.people[0].person.contacts[0].value.get_secret_value() == "+8613800001234"
    assert parsed.vehicles[0].vehicle.plate_number.get_secret_value() == "粤B12345"


def test_rule_template_supports_special_floor_counts_explicit_rooms_and_basements() -> None:
    workbook = load_workbook(BytesIO(build_import_template()))
    workbook[BUILDING_SHEET].append(
        [
            "复杂楼",
            2,
            "B1",
            10,
            4,
            "4",
            "全部@1-2@商业@2;全部@10@避难层@0;2单元@5@住宅@A|B|C",
        ]
    )
    output = BytesIO()
    workbook.save(output)

    parsed = parse_import_workbook(output.getvalue())

    assert parsed.errors == ()
    assert parsed.summary.room_count == 63
    payload = parsed.buildings[0].payload
    assert payload.start_floor == -1
    assert payload.skipped_floors == [4]
    assert payload.floor_overrides[-1].room_numbers == ["A", "B", "C"]


def test_explicit_template_parses_irregular_rooms_as_facts() -> None:
    workbook = load_workbook(BytesIO(build_explicit_import_template()))
    workbook[ROOM_DETAIL_SHEET].append(["异形楼", 1, "东塔", "B1", "商业", "S01", "B1商铺01"])
    workbook[ROOM_DETAIL_SHEET].append(["异形楼", 1, "东塔", 1, "住宅", "1A", "1层1A"])
    output = BytesIO()
    workbook.save(output)

    parsed = parse_import_workbook(output.getvalue())

    assert parsed.errors == ()
    assert parsed.summary.building_count == 1
    assert parsed.summary.room_count == 2
    assert [(room.floor_no, room.room_no) for room in parsed.explicit_rooms] == [
        ("B1", "S01"),
        ("1", "1A"),
    ]


def test_preflight_reports_row_errors_without_echoing_sensitive_cells() -> None:
    workbook = load_workbook(BytesIO(valid_workbook()))
    workbook[PERSON_SHEET].append(
        [
            "P002",
            "1号楼",
            1,
            1,
            "01",
            "虚构业主乙",
            "13900005678",
            "主业主",
            "",
        ]
    )
    output = BytesIO()
    workbook.save(output)

    parsed = parse_import_workbook(output.getvalue())

    assert parsed.summary.error_count == 1
    rendered = build_error_report(list(parsed.errors))
    assert b"13900005678" not in rendered
    assert all("13900005678" not in error.message for error in parsed.errors)


def test_import_storage_checks_signature_scope_and_size(tmp_path) -> None:
    storage = ImportWorkbookStorage(tmp_path)
    content = valid_workbook()
    stored = storage.save(
        tenant_id=uuid4(),
        community_id=uuid4(),
        original_name="物业基础数据.xlsx",
        content_type=XLSX_CONTENT_TYPE,
        content=content,
    )
    assert storage.load(stored.object_key) == content
    assert len(stored.sha256) == 64
    storage.delete(stored.object_key)

    with pytest.raises(ImportWorkbookValidationError):
        storage.save(
            tenant_id=uuid4(),
            community_id=uuid4(),
            original_name="伪造文件.xlsx",
            content_type=XLSX_CONTENT_TYPE,
            content=b"not-an-xlsx",
        )
    with pytest.raises(ImportWorkbookValidationError):
        storage.save(
            tenant_id=uuid4(),
            community_id=uuid4(),
            original_name="旧格式.xls",
            content_type=XLSX_CONTENT_TYPE,
            content=content,
        )


def build_xlsx_archive(entries: dict[str, bytes]) -> bytes:
    output = BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, value in entries.items():
            archive.writestr(name.replace("\\", "/"), value)
    content = output.getvalue()
    for name in entries:
        normalized_name = name.replace("\\", "/")
        if normalized_name != name:
            content = content.replace(normalized_name.encode(), name.encode())
    return content


@pytest.mark.parametrize(
    "unsafe_name",
    (
        "../物业基础数据.xlsx",
        "..\\物业基础数据.xlsx",
        "物业\r\n注入.xlsx",
        ".xlsx",
    ),
)
def test_import_filename_rejects_traversal_and_control_characters(unsafe_name) -> None:
    with pytest.raises(ImportWorkbookValidationError, match="文件名"):
        normalize_import_workbook_name(unsafe_name)


@pytest.mark.parametrize(
    "entry_name, message",
    (
        ("../escape.xml", "不安全路径"),
        ("xl\\worksheets\\sheet1.xml", "不安全路径"),
        ("xl/vbaProject.bin", "宏或外部链接"),
        ("xl/externalLinks/externalLink1.xml", "宏或外部链接"),
    ),
)
def test_import_workbook_rejects_unsafe_archive_entries(entry_name, message) -> None:
    content = build_xlsx_archive({entry_name: b"payload"})
    if "\\" in entry_name:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            assert archive.infolist()[0].orig_filename == entry_name

    with pytest.raises(ImportWorkbookValidationError, match=message):
        validate_import_workbook(
            original_name="物业基础数据.xlsx",
            content_type=XLSX_CONTENT_TYPE,
            content=content,
        )


def test_import_workbook_rejects_archive_file_count_and_uncompressed_bomb() -> None:
    too_many = build_xlsx_archive(
        {f"xl/worksheets/sheet{index}.xml": b"x" for index in range(MAX_IMPORT_ARCHIVE_FILES + 1)}
    )
    with pytest.raises(ImportWorkbookValidationError, match="过多内部文件"):
        validate_import_workbook(
            original_name="物业基础数据.xlsx",
            content_type=XLSX_CONTENT_TYPE,
            content=too_many,
        )

    bomb = build_xlsx_archive({"xl/sharedStrings.xml": b"x" * (MAX_IMPORT_UNCOMPRESSED_BYTES + 1)})
    with pytest.raises(ImportWorkbookValidationError, match="解压后体积过大"):
        validate_import_workbook(
            original_name="物业基础数据.xlsx",
            content_type=XLSX_CONTENT_TYPE,
            content=bomb,
        )


def test_workbook_row_limit_is_reported_as_preflight_error(monkeypatch) -> None:
    assert MAX_IMPORT_ROWS == 10_000
    workbook = load_workbook(BytesIO(build_import_template()))
    workbook[BUILDING_SHEET].append(["1号楼", 1, 1, 1, 1, "", ""])
    workbook[BUILDING_SHEET].append(["2号楼", 1, 1, 1, 1, "", ""])
    output = BytesIO()
    workbook.save(output)
    monkeypatch.setattr(workbook_module, "MAX_IMPORT_ROWS", 1)

    parsed = parse_import_workbook(output.getvalue())

    assert parsed.summary.error_count == 1
    assert parsed.errors[0].sheet == BUILDING_SHEET
    assert "最多允许 1 行" in parsed.errors[0].message


def explicit_workbook(*rows: list[object]) -> bytes:
    workbook = load_workbook(BytesIO(build_explicit_import_template()))
    for row in rows:
        workbook[ROOM_DETAIL_SHEET].append(row)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


@pytest.mark.parametrize(
    ("row", "message"),
    [
        (["越界楼", 0, "东塔", 1, "住宅", "01", ""], "单元号"),
        (["越界楼", 100, "东塔", 1, "住宅", "01", ""], "单元号"),
        (["越界楼", 1, "东塔", 0, "住宅", "01", ""], "楼层"),
        (["越界楼", 1, "东塔", 201, "住宅", "01", ""], "楼层"),
        (["越界楼", 1, "东塔", 1, "住宅", "A" * 17, ""], "房号长度"),
        (["楼" * 51, 1, "东塔", 1, "住宅", "01", ""], "楼栋名称"),
        (["越界楼", 1, "东" * 51, 1, "住宅", "01", ""], "单元名称"),
        (["越界楼", 1, "东塔", 1, "住宅", "01", "名" * 51], "显示名称"),
    ],
)
def test_explicit_preflight_rejects_database_constraint_violations(
    row: list[object], message: str
) -> None:
    parsed = parse_import_workbook(explicit_workbook(row))

    assert parsed.summary.error_count == 1
    assert message in parsed.errors[0].message
    assert parsed.explicit_rooms == ()


def test_explicit_preflight_rejects_more_than_fifty_rooms_on_one_unit_floor() -> None:
    rows = [["超密楼", 1, "东塔", 1, "住宅", f"{index:02d}", ""] for index in range(1, 52)]

    parsed = parse_import_workbook(explicit_workbook(*rows))

    assert parsed.summary.error_count == 1
    assert "每层户数不能超过 50" in parsed.errors[0].message
    assert len(parsed.explicit_rooms) == 50


def test_explicit_preflight_rejects_duplicate_room_within_unit() -> None:
    parsed = parse_import_workbook(
        explicit_workbook(
            ["重复楼", 1, "东塔", 1, "住宅", "01", ""],
            ["重复楼", 1, "东塔", 1, "住宅", "1", ""],
        )
    )

    assert parsed.summary.error_count == 1
    assert "不能重复" in parsed.errors[0].message
    assert len(parsed.explicit_rooms) == 1


def test_rule_template_rejects_generated_room_number_longer_than_database_limit() -> None:
    workbook = load_workbook(BytesIO(build_import_template()))
    workbook[BUILDING_SHEET].append(["长房号楼", 1, 1, 1, 1, "", "全部@1@住宅@" + "A" * 17])
    output = BytesIO()
    workbook.save(output)

    parsed = parse_import_workbook(output.getvalue())

    assert parsed.summary.error_count == 1
    assert parsed.errors[0].sheet == BUILDING_SHEET
    assert "房号长度" in parsed.errors[0].message
