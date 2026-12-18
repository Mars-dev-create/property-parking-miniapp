from __future__ import annotations

import base64
import hashlib
import hmac

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from app.core.config import Settings
from app.domains.identity.security import require_key


class CommunityCiphertextError(ValueError):
    """Raised when a protected community address cannot be authenticated."""


class CommunityDataProtector:
    def __init__(self, *, secret_key: SecretStr) -> None:
        key = require_key(secret_key, "IDENTITY_ENCRYPTION_KEY")
        encryption_key = hmac.new(
            key,
            b"community-address-encryption-v1",
            hashlib.sha256,
        ).digest()
        self._fernet = Fernet(base64.urlsafe_b64encode(encryption_key))

    def encrypt_address(self, address: SecretStr) -> bytes:
        normalized = " ".join(address.get_secret_value().strip().split())
        if not normalized:
            raise ValueError("community address cannot be empty")
        return self._fernet.encrypt(normalized.encode("utf-8"))

    def decrypt_address(self, ciphertext: bytes) -> SecretStr:
        try:
            plaintext = self._fernet.decrypt(ciphertext).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError) as error:
            raise CommunityCiphertextError(
                "community address ciphertext authentication failed"
            ) from error
        return SecretStr(plaintext)


def build_community_data_protector(settings: Settings) -> CommunityDataProtector:
    return CommunityDataProtector(secret_key=settings.identity_encryption_key)
