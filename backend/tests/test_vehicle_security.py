from pydantic import SecretStr
from pytest import raises

from app.domains.vehicles.security import VehicleDataProtector


def build_protector(
    key: str = "phase-1m-vehicle-data-key-at-least-32-bytes",
) -> VehicleDataProtector:
    return VehicleDataProtector(secret_key=SecretStr(key))


def test_plate_normalization_protection_and_masking_are_stable() -> None:
    protector = build_protector()

    first = protector.protect_plate_number(SecretStr("粤b·12 345"))
    second = protector.protect_plate_number(SecretStr("粤B-12345"))

    assert first.plate_number_hash == second.plate_number_hash
    assert first.plate_number_ciphertext != second.plate_number_ciphertext
    assert (
        protector.decrypt_plate_number(first.plate_number_ciphertext).get_secret_value()
        == "粤B12345"
    )
    assert protector.mask_plate_number(first.normalized) == "粤B***45"


def test_plate_hash_is_key_scoped() -> None:
    first = build_protector()
    second = build_protector("phase-1m-second-vehicle-key-at-least-32-bytes")
    plate = SecretStr("粤B12345")

    assert (
        first.protect_plate_number(plate).plate_number_hash
        != second.protect_plate_number(plate).plate_number_hash
    )


def test_invalid_plate_number_is_rejected() -> None:
    protector = build_protector()

    with raises(ValueError, match="5 to 16"):
        protector.protect_plate_number(SecretStr("A-1"))
    with raises(ValueError, match="5 to 16"):
        protector.protect_plate_number(SecretStr("粤B12@45"))
