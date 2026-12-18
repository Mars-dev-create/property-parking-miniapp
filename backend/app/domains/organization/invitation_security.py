from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from app.core.config import Settings
from app.domains.identity.security import SecurityConfigurationError, require_key

INVITATION_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
INVITATION_CODE_LENGTH = 6
INVITATION_CODE_PATTERN = re.compile(r"^[A-Z0-9]{6}$")


class InvitationCodeCiphertextError(ValueError):
    """Raised when stored invitation ciphertext cannot be authenticated."""


@dataclass(frozen=True)
class ProtectedInvitationCode:
    code: SecretStr
    code_hash: str
    code_ciphertext: str


class InvitationCodeManager:
    def __init__(self, *, secret_key: SecretStr) -> None:
        key = require_key(secret_key, "INVITATION_CODE_KEY")
        self._hash_key = hmac.new(key, b"invitation-code-hash-v1", hashlib.sha256).digest()
        encryption_key = hmac.new(
            key,
            b"invitation-code-encryption-v1",
            hashlib.sha256,
        ).digest()
        self._fernet = Fernet(base64.urlsafe_b64encode(encryption_key))

    def issue(self) -> ProtectedInvitationCode:
        code = "".join(
            secrets.choice(INVITATION_CODE_ALPHABET) for _ in range(INVITATION_CODE_LENGTH)
        )
        return self.protect(SecretStr(code))

    def normalize(self, raw_code: SecretStr) -> SecretStr:
        normalized = raw_code.get_secret_value().strip().upper()
        if not INVITATION_CODE_PATTERN.fullmatch(normalized):
            raise ValueError("invitation code must contain 6 uppercase letters or digits")
        return SecretStr(normalized)

    def hash_code(self, raw_code: SecretStr) -> str:
        normalized = self.normalize(raw_code)
        return hmac.new(
            self._hash_key,
            normalized.get_secret_value().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def protect(self, raw_code: SecretStr) -> ProtectedInvitationCode:
        normalized = self.normalize(raw_code)
        plaintext = normalized.get_secret_value().encode("utf-8")
        return ProtectedInvitationCode(
            code=normalized,
            code_hash=hmac.new(self._hash_key, plaintext, hashlib.sha256).hexdigest(),
            code_ciphertext=self._fernet.encrypt(plaintext).decode("ascii"),
        )

    def decrypt(self, ciphertext: str) -> SecretStr:
        try:
            plaintext = self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError, ValueError) as error:
            raise InvitationCodeCiphertextError(
                "invitation code ciphertext authentication failed"
            ) from error
        return self.normalize(SecretStr(plaintext))


def build_invitation_code_manager(settings: Settings) -> InvitationCodeManager:
    if settings.invitation_code_key is None:
        raise SecurityConfigurationError("INVITATION_CODE_KEY is required")
    return InvitationCodeManager(secret_key=settings.invitation_code_key)
