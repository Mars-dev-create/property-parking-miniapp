from pydantic import SecretStr
from pytest import raises

from app.domains.people.security import SubjectDataProtector


def build_protector(
    key: str = "phase-1m-subject-data-key-at-least-32-bytes",
) -> SubjectDataProtector:
    return SubjectDataProtector(secret_key=SecretStr(key))


def test_phone_normalization_protection_and_masking_are_stable() -> None:
    protector = build_protector()

    first = protector.protect_phone(SecretStr("138 0000-1234"))
    second = protector.protect_phone(SecretStr("+86 13800001234"))

    assert first.phone_hash == second.phone_hash
    assert first.phone_ciphertext != second.phone_ciphertext
    assert protector.decrypt_phone(first.phone_ciphertext).get_secret_value() == "+8613800001234"
    assert protector.mask_phone(first.normalized) == "+8613****1234"


def test_credit_code_uses_an_independent_search_domain_and_masks_by_default() -> None:
    protector = build_protector()
    normalized = SecretStr("91110108ma01tewt2x")

    first = protector.protect_credit_code(normalized)
    second = protector.protect_credit_code(SecretStr("91110108MA01TEWT2X"))

    assert first.credit_code_hash == second.credit_code_hash
    assert first.credit_code_ciphertext != second.credit_code_ciphertext
    assert protector.decrypt_credit_code(first.credit_code_ciphertext).get_secret_value() == (
        "91110108MA01TEWT2X"
    )
    assert protector.mask_credit_code(first.normalized) == "9111**********WT2X"
    assert first.credit_code_hash != protector.protect_phone(SecretStr("13800001234")).phone_hash


def test_shared_values_are_key_scoped_and_note_round_trips() -> None:
    first = build_protector()
    second = build_protector("phase-1m-second-subject-key-at-least-32-bytes")
    phone = SecretStr("13800001234")

    assert first.protect_phone(phone).phone_hash != second.protect_phone(phone).phone_hash
    ciphertext = first.encrypt_note(SecretStr("虚构备注"))
    assert first.decrypt_note(ciphertext).get_secret_value() == "虚构备注"
    assert first.fingerprint_text(SecretStr("虚构备注")) == first.fingerprint_text(
        SecretStr("虚构备注")
    )


def test_invalid_sensitive_identifiers_are_rejected() -> None:
    protector = build_protector()

    with raises(ValueError, match="country code"):
        protector.protect_phone(SecretStr("123"))
    with raises(ValueError, match="valid uppercase"):
        protector.protect_credit_code(SecretStr("91110108MA01TEST2X"))
