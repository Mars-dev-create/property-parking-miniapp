from __future__ import annotations

import base64
import hashlib
import hmac
import re
import unicodedata
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from app.core.config import Settings
from app.domains.identity.security import SecurityConfigurationError, require_key

PLATE_SEPARATOR_PATTERN = re.compile(r"[\s\-·•]+")
PLATE_PATTERN = re.compile(r"^[A-Z0-9\u3400-\u4dbf\u4e00-\u9fff]{5,16}$")


class VehicleCiphertextError(ValueError):
    """Raised when protected Vehicle data cannot be authenticated or decrypted."""


@dataclass(frozen=True)
class ProtectedPlateNumber:
    normalized: SecretStr
    plate_number_hash: str
    plate_number_ciphertext: bytes


def normalize_plate_number(raw_plate_number: SecretStr) -> SecretStr:
    value = unicodedata.normalize("NFKC", raw_plate_number.get_secret_value()).strip().upper()
    value = PLATE_SEPARATOR_PATTERN.sub("", value)
    if not PLATE_PATTERN.fullmatch(value):
        raise ValueError("plate number must contain 5 to 16 Chinese characters, letters or digits")
    return SecretStr(value)


class VehicleDataProtector:
    def __init__(self, *, secret_key: SecretStr) -> None:
        key = require_key(secret_key, "VEHICLE_DATA_KEY")
        self._plate_hash_key = hmac.new(
            key,
            b"vehicle-plate-hash-v1",
            hashlib.sha256,
        ).digest()
        encryption_key = hmac.new(
            key,
            b"vehicle-data-encryption-v1",
            hashlib.sha256,
        ).digest()
        self._fernet = Fernet(base64.urlsafe_b64encode(encryption_key))

    def normalize_plate_number(self, raw_plate_number: SecretStr) -> SecretStr:
        return normalize_plate_number(raw_plate_number)

    def protect_plate_number(self, raw_plate_number: SecretStr) -> ProtectedPlateNumber:
        normalized = self.normalize_plate_number(raw_plate_number)
        plaintext = normalized.get_secret_value().encode("utf-8")
        return ProtectedPlateNumber(
            normalized=normalized,
            plate_number_hash=hmac.new(
                self._plate_hash_key,
                plaintext,
                hashlib.sha256,
            ).hexdigest(),
            plate_number_ciphertext=self._fernet.encrypt(plaintext),
        )

    def decrypt_plate_number(self, ciphertext: bytes) -> SecretStr:
        try:
            plaintext = self._fernet.decrypt(ciphertext).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError) as error:
            raise VehicleCiphertextError(
                "vehicle plate ciphertext authentication failed"
            ) from error
        return self.normalize_plate_number(SecretStr(plaintext))

    @staticmethod
    def mask_plate_number(normalized: SecretStr) -> str:
        value = normalized.get_secret_value()
        hidden_count = max(1, len(value) - 4)
        return f"{value[:2]}{'*' * hidden_count}{value[-2:]}"


def build_vehicle_data_protector(settings: Settings) -> VehicleDataProtector:
    if settings.vehicle_data_key is None:
        raise SecurityConfigurationError("VEHICLE_DATA_KEY is required")
    return VehicleDataProtector(secret_key=settings.vehicle_data_key)
