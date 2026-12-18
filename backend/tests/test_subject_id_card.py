"""身份证加密、校验位与脱敏的单元测试。

覆盖 GB 11643-1999 校验位算法、规范化和脱敏格式，不依赖数据库。
"""

import pytest
from pydantic import SecretStr

from app.domains.people.security import (
    SubjectCiphertextError,
    SubjectDataProtector,
    normalize_id_card,
    validate_id_card_check_digit,
)

# 合法测试号（校验位按 GB 11643-1999 算出）
VALID_ID = "330102199001011234"


def _protector() -> SubjectDataProtector:
    # 至少 32 字节的测试密钥，仅用于单元测试
    return SubjectDataProtector(secret_key=SecretStr("x" * 40))


def _valid_id() -> str:
    """构造一个校验位正确的 18 位号码，避免硬编码失效。"""

    base = "33010219900101123"
    weights = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    codes = "10X98765432"
    total = sum(int(base[i]) * weights[i] for i in range(17))
    return base + codes[total % 11]


def test_check_digit_accepts_valid_number() -> None:
    assert validate_id_card_check_digit(_valid_id()) is True


def test_check_digit_rejects_wrong_last_char() -> None:
    number = _valid_id()
    wrong = number[:17] + ("0" if number[17] != "0" else "1")
    assert validate_id_card_check_digit(wrong) is False


def test_check_digit_rejects_wrong_length() -> None:
    assert validate_id_card_check_digit("33010219900101123") is False
    assert validate_id_card_check_digit("3301021990010112345") is False


def test_check_digit_rejects_letters_in_body() -> None:
    assert validate_id_card_check_digit("33010219900101123A") is False


def test_normalize_strips_spaces_and_dashes() -> None:
    number = _valid_id()
    spaced = f"{number[:6]} {number[6:14]} {number[14:]}"
    assert normalize_id_card(SecretStr(spaced)).get_secret_value() == number


def test_normalize_lowercase_x_is_uppercased() -> None:
    """校验位可能是 X，用户输入小写 x 也要能通过。"""

    base = "11010519491231002"
    weights = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    codes = "10X98765432"
    total = sum(int(base[i]) * weights[i] for i in range(17))
    number = base + codes[total % 11]
    if number[17] != "X":
        pytest.skip("该测试号校验位不是 X")
    assert normalize_id_card(SecretStr(number.lower())).get_secret_value() == number


def test_normalize_rejects_invalid_check_digit() -> None:
    with pytest.raises(ValueError, match="valid check digit"):
        normalize_id_card(SecretStr("330102199001011230"))


def test_protect_produces_hash_ciphertext_and_mask() -> None:
    protector = _protector()
    number = _valid_id()
    protected = protector.protect_id_card(SecretStr(number))

    assert len(protected.id_card_hash) == 64
    assert protected.id_card_ciphertext
    assert protected.id_card_ciphertext != number.encode("utf-8")
    # 前 4 位与后 4 位保留，中间 10 位打码
    assert protected.id_card_masked == f"{number[:4]}**********{number[-4:]}"


def test_decrypt_round_trip() -> None:
    protector = _protector()
    number = _valid_id()
    protected = protector.protect_id_card(SecretStr(number))
    assert protector.decrypt_id_card(protected.id_card_ciphertext).get_secret_value() == number


def test_decrypt_rejects_tampered_ciphertext() -> None:
    protector = _protector()
    protected = protector.protect_id_card(SecretStr(_valid_id()))
    tampered = protected.id_card_ciphertext[:-4] + b"AAAA"
    with pytest.raises(SubjectCiphertextError):
        protector.decrypt_id_card(tampered)


def test_same_number_yields_same_hash() -> None:
    """同一号码的 hash 稳定，才能用于查重。"""

    protector = _protector()
    number = _valid_id()
    first = protector.protect_id_card(SecretStr(number))
    second = protector.protect_id_card(SecretStr(number))
    assert first.id_card_hash == second.id_card_hash


def test_different_numbers_yield_different_hash() -> None:
    protector = _protector()
    first = protector.protect_id_card(SecretStr(_valid_id()))
    other_base = "11010519491231002"
    weights = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    codes = "10X98765432"
    total = sum(int(other_base[i]) * weights[i] for i in range(17))
    second = protector.protect_id_card(SecretStr(other_base + codes[total % 11]))
    assert first.id_card_hash != second.id_card_hash


def test_id_card_hash_differs_from_credit_code_hash() -> None:
    """两类敏感数据用不同 HMAC 子密钥，避免跨字段撞库。"""

    protector = _protector()
    number = _valid_id()
    protected = protector.protect_id_card(SecretStr(number))
    credit = protector.protect_credit_code(SecretStr("91330100MA27XW8L1K"))
    assert protected.id_card_hash != credit.credit_code_hash
