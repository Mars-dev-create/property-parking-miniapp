from uuid import uuid4

import pytest
from pydantic import SecretStr, ValidationError

from app.domains.people.security import SubjectDataProtector
from app.domains.room_features.catalog import (
    QUANTITY_FEATURE_CODES,
    ROOM_FEATURE_CATALOG,
    ROOM_FEATURE_CODES,
)
from app.domains.room_features.postgres_repository import PostgresRoomFeaturesRepository
from app.domains.room_features.schemas import (
    UpdateRoomFeatureItem,
    UpdateRoomFeaturesRequest,
)
from app.domains.room_features.service import build_room_feature_fingerprint
from app.models.room_features import RoomFeatureRecord


def _protector() -> SubjectDataProtector:
    return SubjectDataProtector(
        secret_key=SecretStr("room-feature-domain-test-key-at-least-32-bytes")
    )


def test_room_feature_catalog_is_fixed_and_separates_quantity_from_flag() -> None:
    assert [item.code for item in ROOM_FEATURE_CATALOG] == [
        "elderly",
        "child",
        "disabled",
        "party_member",
        "pet",
        "pet_dog",
        "pet_cat",
        "pet_other",
        "low_income_household",
        "for_sale",
        "vehicle",
    ]
    assert len(ROOM_FEATURE_CODES) == 11
    assert "low_income_household" not in QUANTITY_FEATURE_CODES
    assert "pet" not in QUANTITY_FEATURE_CODES
    assert "for_sale" not in QUANTITY_FEATURE_CODES
    assert "vehicle" not in QUANTITY_FEATURE_CODES
    assert all(item.definition for item in ROOM_FEATURE_CATALOG)


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (
            {
                "code": "elderly",
                "version": 0,
                "presence": "unregistered",
                "quantity": 0,
            },
            "unregistered feature cannot contain value or note",
        ),
        (
            {
                "code": "elderly",
                "version": 0,
                "presence": "none",
                "quantity": 1,
            },
            "confirmed-none quantity feature must contain quantity 0",
        ),
        (
            {
                "code": "elderly",
                "version": 0,
                "presence": "present",
                "quantity": 0,
            },
            "present quantity feature must contain quantity 1 to 99",
        ),
        (
            {
                "code": "low_income_household",
                "version": 0,
                "presence": "present",
                "flag_value": False,
            },
            "present flag feature must contain true",
        ),
    ],
)
def test_room_feature_schema_rejects_invalid_three_state_values(
    payload: dict[str, object],
    message: str,
) -> None:
    with pytest.raises(ValidationError, match=message):
        UpdateRoomFeatureItem.model_validate(payload)


def test_room_feature_schema_preserves_confirmed_zero_and_trims_note() -> None:
    item = UpdateRoomFeatureItem.model_validate(
        {
            "code": "pet_dog",
            "version": 2,
            "presence": "none",
            "quantity": 0,
            "note": "  已上门核实  ",
        }
    )
    assert item.quantity == 0
    assert item.note is not None
    assert item.note.get_secret_value() == "已上门核实"


def test_room_feature_batch_requires_unique_codes() -> None:
    with pytest.raises(ValidationError, match="codes must be unique"):
        UpdateRoomFeaturesRequest.model_validate(
            {
                "items": [
                    {
                        "code": "elderly",
                        "version": 0,
                        "presence": "none",
                        "quantity": 0,
                    },
                    {
                        "code": "elderly",
                        "version": 0,
                        "presence": "present",
                        "quantity": 1,
                    },
                ]
            }
        )


def test_room_feature_notes_are_encrypted_and_audit_snapshot_is_redacted() -> None:
    protector = _protector()
    plaintext = "虚构敏感备注：两位老人行动不便"
    ciphertext = protector.encrypt_note(SecretStr(plaintext))
    assert plaintext.encode("utf-8") not in ciphertext
    assert protector.decrypt_note(ciphertext).get_secret_value() == plaintext

    record = RoomFeatureRecord(
        tenant_id=uuid4(),
        community_id=uuid4(),
        room_id=uuid4(),
        feature_code="elderly",
        presence_state="present",
        quantity=2,
        note_ciphertext=ciphertext,
        verified_at=None,
        verified_by_member_id=None,
        version=3,
    )
    snapshot = PostgresRoomFeaturesRepository._audit_item("elderly", record)
    assert snapshot["has_note"] is True
    assert "note" not in snapshot
    assert "note_ciphertext" not in snapshot
    assert plaintext not in str(snapshot)


def test_room_feature_request_fingerprint_changes_with_note_without_exposing_it() -> None:
    protector = _protector()
    room_id = uuid4()

    def fingerprint(note: str) -> str:
        return build_room_feature_fingerprint(
            room_id=room_id,
            payload=UpdateRoomFeaturesRequest(
                items=[
                    UpdateRoomFeatureItem(
                        code="elderly",
                        version=1,
                        presence="present",
                        quantity=2,
                        note=SecretStr(note),
                    )
                ]
            ),
            protector=protector,
        )

    first = fingerprint("第一条虚构备注")
    second = fingerprint("第二条虚构备注")
    assert first != second
    assert len(first) == 64
    assert "第一条虚构备注" not in first
