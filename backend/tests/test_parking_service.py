import pytest
from pydantic import ValidationError

from app.domains.parking.schemas import BindParkingSubjectRequest, PreviewParkingLedgerRequest
from app.domains.parking.service import preview_parking_ledger


def test_parking_contact_relationship_cannot_be_primary() -> None:
    with pytest.raises(ValidationError, match="contact relationship cannot be primary"):
        BindParkingSubjectRequest(
            subject_id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            relation_type="contact",
            is_primary=True,
        )


def _rules_payload() -> dict[str, object]:
    return {
        "ledger_name": "地下车库一期",
        "generation_mode": "rules",
        "rules": {
            "defaults": {
                "space_type": "normal",
                "charging_enabled": False,
            },
            "segments": [
                {
                    "floor_label": "B1",
                    "zone_name": "A区",
                    "count": 2,
                    "number_prefix": "A-",
                    "start_number": 1,
                    "number_width": 3,
                },
                {
                    "floor_label": "B2",
                    "zone_name": "A区",
                    "count": 1,
                    "number_prefix": "B-",
                    "start_number": 1,
                    "number_width": 3,
                },
            ],
            "floor_overrides": [
                {
                    "floor_label": "B1",
                    "charging_enabled": True,
                }
            ],
            "zone_overrides": [
                {
                    "zone_name": "A区",
                    "space_type": "accessible",
                }
            ],
            "intersection_overrides": [
                {
                    "floor_label": "B1",
                    "zone_name": "A区",
                    "space_type": "mechanical",
                    "mechanical_level": "upper",
                }
            ],
        },
    }


def test_rules_preview_uses_fixed_precedence_and_stable_fingerprint() -> None:
    payload = PreviewParkingLedgerRequest.model_validate(_rules_payload())
    first = preview_parking_ledger(payload)
    second = preview_parking_ledger(payload)

    assert first.valid is True
    assert first.total_spaces == 3
    assert first.fingerprint == second.fingerprint
    assert first.fingerprint is not None and len(first.fingerprint) == 64
    b1 = first.groups[0].spaces
    assert [space.space_no for space in b1] == ["A-001", "A-002"]
    assert all(space.space_type == "mechanical" for space in b1)
    assert all(space.mechanical_level == "upper" for space in b1)
    assert all(space.charging_enabled for space in b1)
    b2 = first.groups[1].spaces
    assert b2[0].space_type == "accessible"
    assert b2[0].mechanical_level is None
    assert b2[0].charging_enabled is False


def test_explicit_preview_reports_duplicate_relationship_and_cycle_conflicts() -> None:
    payload = PreviewParkingLedgerRequest.model_validate(
        {
            "ledger_name": "显式问题台账",
            "generation_mode": "explicit",
            "explicit_spaces": [
                {
                    "space_no": "M-001",
                    "floor_label": "B1",
                    "zone_name": "A区",
                    "position_order": 1,
                    "space_type": "mechanical",
                    "mechanical_level": "upper",
                    "parent_space_no": "M-002",
                },
                {
                    "space_no": "M-002",
                    "floor_label": "B1",
                    "zone_name": "A区",
                    "position_order": 2,
                    "space_type": "mechanical",
                    "mechanical_level": "lower",
                    "parent_space_no": "M-001",
                },
                {
                    "space_no": "M-002",
                    "floor_label": "B2",
                    "zone_name": "B区",
                    "position_order": 2,
                    "space_type": "mechanical",
                    "mechanical_level": "lower",
                    "parent_space_no": "M-001",
                },
            ],
        }
    )
    preview = preview_parking_ledger(payload)
    codes = {issue.code for issue in preview.conflicts}

    assert preview.valid is False
    assert preview.fingerprint is None
    assert "DUPLICATE_SPACE_NUMBER" in codes
    assert "PARENT_SCOPE_MISMATCH" in codes
    assert "PARENT_RELATION_CYCLE" in codes


def test_rules_preview_enforces_one_thousand_space_boundary() -> None:
    valid = PreviewParkingLedgerRequest.model_validate(
        {
            "ledger_name": "千车位台账",
            "generation_mode": "rules",
            "rules": {
                "segments": [
                    {
                        "floor_label": "B1",
                        "zone_name": "A区",
                        "count": 1000,
                        "number_prefix": "P",
                        "start_number": 1,
                        "number_width": 4,
                    }
                ]
            },
        }
    )
    valid_preview = preview_parking_ledger(valid)
    assert valid_preview.valid is True
    assert valid_preview.total_spaces == 1000
    assert {item.code for item in valid_preview.warnings} == {"LARGE_LEDGER"}

    oversized = PreviewParkingLedgerRequest.model_validate(
        {
            "ledger_name": "超限台账",
            "generation_mode": "rules",
            "rules": {
                "segments": [
                    {
                        "floor_label": "B1",
                        "zone_name": "A区",
                        "count": 1000,
                        "number_prefix": "A",
                    },
                    {
                        "floor_label": "B2",
                        "zone_name": "A区",
                        "count": 1,
                        "number_prefix": "B",
                    },
                ]
            },
        }
    )
    oversized_preview = preview_parking_ledger(oversized)
    assert oversized_preview.valid is False
    assert {item.code for item in oversized_preview.conflicts} == {"SPACE_LIMIT_EXCEEDED"}


def test_override_must_change_an_attribute() -> None:
    payload = _rules_payload()
    rules = payload["rules"]
    assert isinstance(rules, dict)
    rules["floor_overrides"] = [{"floor_label": "B1"}]
    with pytest.raises(ValidationError, match="parking override must change"):
        PreviewParkingLedgerRequest.model_validate(payload)
