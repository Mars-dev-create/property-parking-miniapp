from pathlib import Path

from app.dev.build_h5_e2e_fixtures import (
    VALID_PAYMENT_PROOF_PNG,
    build_h5_e2e_fixtures,
)
from app.domains.imports.workbook import parse_import_workbook


def test_h5_e2e_fixtures_cover_valid_rule_explicit_and_invalid_workbooks(
    tmp_path: Path,
) -> None:
    fixtures = build_h5_e2e_fixtures(tmp_path)

    rules = parse_import_workbook(Path(fixtures["rules_valid"]).read_bytes())
    assert rules.errors == ()
    assert rules.summary.building_count == 1
    assert rules.summary.room_count == 4
    assert rules.summary.person_count == 1
    assert rules.summary.vehicle_count == 1

    explicit = parse_import_workbook(Path(fixtures["explicit_valid"]).read_bytes())
    assert explicit.errors == ()
    assert explicit.summary.building_count == 1
    assert explicit.summary.room_count == 2

    invalid = parse_import_workbook(Path(fixtures["invalid_duplicate_owner"]).read_bytes())
    assert invalid.summary.error_count == 1
    assert "只能有一位主业主" in invalid.errors[0].message

    valid_proof = Path(fixtures["payment_proof_valid"]).read_bytes()
    assert valid_proof == VALID_PAYMENT_PROOF_PNG
    assert valid_proof.startswith(b"\x89PNG\r\n\x1a\n")
    assert Path(fixtures["payment_proof_invalid"]).read_bytes() == b"not-a-png"
