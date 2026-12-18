from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook

from app.domains.imports.workbook import (
    BUILDING_SHEET,
    PERSON_SHEET,
    ROOM_DETAIL_SHEET,
    VEHICLE_SHEET,
    build_explicit_import_template,
    build_import_template,
)

VALID_PAYMENT_PROOF_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d4944415408d763f8cfc0f01f00050001ff89993d1d0000000049454e44"
    "ae426082"
)
VALID_AVATAR_JPEG = bytes.fromhex(
    "ffd8ffdb00430006040506050406060506070706080a100a0a09090a140e0f0c10171418181714"
    "16161a1d251f1a1b231c1616202c20232627292a29191f2d302d283025282928ffdb0043010707"
    "080a130a0a13281a161a2828282828282828282828282828282828282828282828282828282828"
    "2828282828282828282828282828282828282828282828ffc0001108000100010301220002110103"
    "1101ffc4"
    "001500010100000000000000000000000000000008ffc400141001000000000000000000000000"
    "00000000ffc40014010100000000000000000000000000000000ffc40014110100000000000000"
    "000000000000000000ffda000c03010002110311003f00aa4007ffd9"
)


def _save(workbook, target: Path) -> None:
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    target.write_bytes(output.getvalue())


def build_h5_e2e_fixtures(output_dir: Path) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)

    rules_target = output_dir / "rules-valid.xlsx"
    rules = load_workbook(BytesIO(build_import_template()))
    rules[BUILDING_SHEET].append(["H5规则导入楼", 1, 1, 2, 2, "", ""])
    rules[PERSON_SHEET].append(
        [
            "H5-P001",
            "H5规则导入楼",
            1,
            1,
            "01",
            "虚构导入业主",
            "13800008801",
            "主业主",
            "H5 本地真链测试数据",
        ]
    )
    rules[VEHICLE_SHEET].append(
        [
            "H5规则导入楼",
            1,
            1,
            "02",
            "粤B8H5A1",
            "蓝牌",
            "小型汽车",
            "虚构测试车辆",
            "住户车辆",
        ]
    )
    _save(rules, rules_target)

    explicit_target = output_dir / "explicit-valid.xlsx"
    explicit = load_workbook(BytesIO(build_explicit_import_template()))
    explicit[ROOM_DETAIL_SHEET].append(
        ["H5逐户导入楼", 1, "东塔", "B1", "商业", "S01", "地下商服 S01"]
    )
    explicit[ROOM_DETAIL_SHEET].append(["H5逐户导入楼", 1, "东塔", 1, "住宅", "1A", "1层 1A"])
    _save(explicit, explicit_target)

    invalid_target = output_dir / "invalid-duplicate-owner.xlsx"
    invalid = load_workbook(BytesIO(build_import_template()))
    invalid[BUILDING_SHEET].append(["H5错误导入楼", 1, 1, 1, 2, "", ""])
    invalid[PERSON_SHEET].append(
        [
            "H5-E001",
            "H5错误导入楼",
            1,
            1,
            "01",
            "虚构主业主甲",
            "13800008802",
            "主业主",
            "",
        ]
    )
    invalid[PERSON_SHEET].append(
        [
            "H5-E002",
            "H5错误导入楼",
            1,
            1,
            "01",
            "虚构主业主乙",
            "13800008803",
            "主业主",
            "",
        ]
    )
    _save(invalid, invalid_target)

    payment_proof_target = output_dir / "payment-proof-valid.png"
    payment_proof_target.write_bytes(VALID_PAYMENT_PROOF_PNG)

    invalid_payment_proof_target = output_dir / "payment-proof-invalid.png"
    invalid_payment_proof_target.write_bytes(b"not-a-png")

    return {
        "rules_valid": str(rules_target),
        "explicit_valid": str(explicit_target),
        "invalid_duplicate_owner": str(invalid_target),
        "payment_proof_valid": str(payment_proof_target),
        "payment_proof_invalid": str(invalid_payment_proof_target),
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build deterministic local H5 E2E workbooks")
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    fixtures = build_h5_e2e_fixtures(args.output_dir.resolve())
    print(json.dumps({"fixtures": fixtures}, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
