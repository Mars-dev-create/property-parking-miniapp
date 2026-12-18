from __future__ import annotations

import base64
import hashlib
import hmac
import re
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from app.core.config import Settings
from app.domains.identity.security import SecurityConfigurationError, require_key

PHONE_PATTERN = re.compile(r"^\+[0-9]{8,15}$")
CREDIT_CODE_PATTERN = re.compile(r"^[0-9A-HJ-NPQRTUWXY]{18}$")
# 18 位居民身份证：17 位数字 + 1 位校验位（数字或 X）
ID_CARD_PATTERN = re.compile(r"^[0-9]{17}[0-9X]$")
# GB 11643-1999 校验位权重与映射
_ID_CARD_WEIGHTS = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
_ID_CARD_CHECK_CODES = "10X98765432"


class SubjectCiphertextError(ValueError):
    """Raised when protected Subject data cannot be authenticated or decrypted."""


@dataclass(frozen=True)
class ProtectedPhone:
    normalized: SecretStr
    phone_hash: str
    phone_ciphertext: bytes


@dataclass(frozen=True)
class ProtectedCreditCode:
    normalized: SecretStr
    credit_code_hash: str
    credit_code_ciphertext: bytes


@dataclass(frozen=True)
class ProtectedIdCard:
    """身份证：hash 用于查重，ciphertext 用于授权读取明文，masked 用于列表脱敏展示。"""

    id_card_hash: str
    id_card_ciphertext: bytes
    id_card_masked: str


def normalize_phone(raw_phone: SecretStr) -> SecretStr:
    value = re.sub(r"[\s()\-]", "", raw_phone.get_secret_value())
    if value.startswith("00"):
        value = f"+{value[2:]}"
    elif value.startswith("86") and len(value) == 13:
        value = f"+{value}"
    elif value.startswith("1") and len(value) == 11:
        value = f"+86{value}"
    if not PHONE_PATTERN.fullmatch(value):
        raise ValueError("phone number must contain 8 to 15 digits with a country code")
    return SecretStr(value)


def normalize_credit_code(raw_code: SecretStr) -> SecretStr:
    value = re.sub(r"[\s-]", "", raw_code.get_secret_value()).upper()
    if not CREDIT_CODE_PATTERN.fullmatch(value):
        raise ValueError("credit code must contain 18 valid uppercase characters")
    return SecretStr(value)


def validate_id_card_check_digit(value: str) -> bool:
    """按 GB 11643-1999 校验 18 位身份证最后一位。"""

    if not ID_CARD_PATTERN.fullmatch(value):
        return False
    total = sum(int(value[index]) * _ID_CARD_WEIGHTS[index] for index in range(17))
    return _ID_CARD_CHECK_CODES[total % 11] == value[17]


def normalize_id_card(raw_id_card: SecretStr) -> SecretStr:
    value = re.sub(r"[\s-]", "", raw_id_card.get_secret_value()).upper()
    if not validate_id_card_check_digit(value):
        raise ValueError("id card must be 18 characters with a valid check digit")
    return SecretStr(value)


class SubjectDataProtector:
    def __init__(self, *, secret_key: SecretStr) -> None:
        key = require_key(secret_key, "SUBJECT_DATA_KEY")
        self._phone_hash_key = hmac.new(
            key,
            b"person-phone-hash-v1",
            hashlib.sha256,
        ).digest()
        self._fingerprint_key = hmac.new(
            key,
            b"person-request-fingerprint-v1",
            hashlib.sha256,
        ).digest()
        self._credit_code_hash_key = hmac.new(
            key,
            b"subject-credit-code-hash-v1",
            hashlib.sha256,
        ).digest()
        self._id_card_hash_key = hmac.new(
            key,
            b"subject-id-card-hash-v1",
            hashlib.sha256,
        ).digest()
        encryption_key = hmac.new(
            key,
            b"person-data-encryption-v1",
            hashlib.sha256,
        ).digest()
        self._fernet = Fernet(base64.urlsafe_b64encode(encryption_key))

    def normalize_phone(self, raw_phone: SecretStr) -> SecretStr:
        return normalize_phone(raw_phone)

    def protect_phone(self, raw_phone: SecretStr) -> ProtectedPhone:
        normalized = self.normalize_phone(raw_phone)
        plaintext = normalized.get_secret_value().encode("utf-8")
        return ProtectedPhone(
            normalized=normalized,
            phone_hash=hmac.new(
                self._phone_hash_key,
                plaintext,
                hashlib.sha256,
            ).hexdigest(),
            phone_ciphertext=self._fernet.encrypt(plaintext),
        )

    def decrypt_phone(self, ciphertext: bytes) -> SecretStr:
        try:
            plaintext = self._fernet.decrypt(ciphertext).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError) as error:
            raise SubjectCiphertextError(
                "subject contact ciphertext authentication failed"
            ) from error
        return self.normalize_phone(SecretStr(plaintext))

    def protect_credit_code(self, raw_code: SecretStr) -> ProtectedCreditCode:
        normalized = normalize_credit_code(raw_code)
        plaintext = normalized.get_secret_value().encode("utf-8")
        return ProtectedCreditCode(
            normalized=normalized,
            credit_code_hash=hmac.new(
                self._credit_code_hash_key,
                plaintext,
                hashlib.sha256,
            ).hexdigest(),
            credit_code_ciphertext=self._fernet.encrypt(plaintext),
        )

    def decrypt_credit_code(self, ciphertext: bytes) -> SecretStr:
        try:
            plaintext = self._fernet.decrypt(ciphertext).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError) as error:
            raise SubjectCiphertextError(
                "subject credit code ciphertext authentication failed"
            ) from error
        return normalize_credit_code(SecretStr(plaintext))

    def encrypt_note(self, note: SecretStr) -> bytes:
        return self._fernet.encrypt(note.get_secret_value().encode("utf-8"))

    def protect_id_card(self, raw_id_card: SecretStr) -> ProtectedIdCard:
        normalized = normalize_id_card(raw_id_card)
        plaintext = normalized.get_secret_value().encode("utf-8")
        return ProtectedIdCard(
            id_card_hash=hmac.new(
                self._id_card_hash_key,
                plaintext,
                hashlib.sha256,
            ).hexdigest(),
            id_card_ciphertext=self._fernet.encrypt(plaintext),
            id_card_masked=self.mask_id_card(normalized),
        )

    def decrypt_id_card(self, ciphertext: bytes) -> SecretStr:
        try:
            plaintext = self._fernet.decrypt(ciphertext).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError) as error:
            raise SubjectCiphertextError(
                "subject id card ciphertext authentication failed"
            ) from error
        return normalize_id_card(SecretStr(plaintext))

    def fingerprint_text(self, value: SecretStr) -> str:
        return hmac.new(
            self._fingerprint_key,
            value.get_secret_value().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def decrypt_note(self, ciphertext: bytes) -> SecretStr:
        try:
            plaintext = self._fernet.decrypt(ciphertext).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError) as error:
            raise SubjectCiphertextError("subject note ciphertext authentication failed") from error
        return SecretStr(plaintext)

    @staticmethod
    def mask_phone(normalized: SecretStr) -> str:
        value = normalized.get_secret_value()
        if len(value) <= 8:
            return f"{value[:3]}***{value[-2:]}"
        return f"{value[:5]}****{value[-4:]}"

    @staticmethod
    def mask_credit_code(normalized: SecretStr) -> str:
        value = normalized.get_secret_value()
        return f"{value[:4]}**********{value[-4:]}"

    @staticmethod
    def mask_id_card(normalized: SecretStr) -> str:
        """保留前 4 位与后 4 位，中间 10 位用星号：3301**********1234。"""

        value = normalized.get_secret_value()
        return f"{value[:4]}**********{value[-4:]}"


def build_subject_data_protector(settings: Settings) -> SubjectDataProtector:
    if settings.subject_data_key is None:
        raise SecurityConfigurationError("SUBJECT_DATA_KEY is required")
    return SubjectDataProtector(secret_key=settings.subject_data_key)
