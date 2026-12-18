from __future__ import annotations

import base64
import hashlib
import hmac

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from app.core.config import Settings
from app.domains.identity.security import SecurityConfigurationError, require_key


class ShopCiphertextError(ValueError):
    """Raised when protected Shop data cannot be authenticated or decrypted."""


class ShopDataProtector:
    def __init__(self, *, secret_key: SecretStr) -> None:
        key = require_key(secret_key, "SUBJECT_DATA_KEY")
        encryption_key = hmac.new(
            key,
            b"shop-remark-encryption-v1",
            hashlib.sha256,
        ).digest()
        self._phone_key = hmac.new(
            key,
            b"shop-phone-encryption-v1",
            hashlib.sha256,
        ).digest()
        self._fingerprint_key = hmac.new(
            key,
            b"shop-request-fingerprint-v1",
            hashlib.sha256,
        ).digest()
        self._fernet = Fernet(base64.urlsafe_b64encode(encryption_key))
        self._phone_fernet = Fernet(base64.urlsafe_b64encode(self._phone_key))

    def encrypt_remark(self, remark: SecretStr) -> bytes:
        return self._fernet.encrypt(remark.get_secret_value().encode("utf-8"))

    def decrypt_remark(self, ciphertext: bytes) -> SecretStr:
        try:
            plaintext = self._fernet.decrypt(ciphertext).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError) as error:
            raise ShopCiphertextError("shop remark ciphertext authentication failed") from error
        return SecretStr(plaintext)

    def encrypt_phone(self, phone: SecretStr) -> bytes:
        return self._phone_fernet.encrypt(phone.get_secret_value().encode("utf-8"))

    def decrypt_phone(self, ciphertext: bytes) -> SecretStr:
        try:
            plaintext = self._phone_fernet.decrypt(ciphertext).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError) as error:
            raise ShopCiphertextError(
                "shop contact phone ciphertext authentication failed"
            ) from error
        return SecretStr(plaintext)

    def fingerprint_phone(self, phone: SecretStr) -> str:
        return hmac.new(
            self._fingerprint_key,
            phone.get_secret_value().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def fingerprint_remark(self, remark: SecretStr) -> str:
        return hmac.new(
            self._fingerprint_key,
            remark.get_secret_value().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()


def build_shop_data_protector(settings: Settings) -> ShopDataProtector:
    if settings.subject_data_key is None:
        raise SecurityConfigurationError("SUBJECT_DATA_KEY is required")
    return ShopDataProtector(secret_key=settings.subject_data_key)
