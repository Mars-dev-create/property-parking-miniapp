from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from app.core.config import Settings

MINIMUM_SECRET_BYTES = 32


class SecurityConfigurationError(RuntimeError):
    """Raised when an identity or token key is missing or too weak."""


class IdentityCiphertextError(ValueError):
    """Raised when encrypted identity data cannot be authenticated or decrypted."""


def require_key(secret: SecretStr | None, setting_name: str) -> bytes:
    if secret is None:
        raise SecurityConfigurationError(f"{setting_name} is required")
    value = secret.get_secret_value().encode("utf-8")
    if len(value) < MINIMUM_SECRET_BYTES:
        raise SecurityConfigurationError(
            f"{setting_name} must contain at least {MINIMUM_SECRET_BYTES} UTF-8 bytes"
        )
    return value


class IdentityProtector:
    def __init__(self, *, hash_key: SecretStr, encryption_key: SecretStr) -> None:
        self._hash_key = require_key(hash_key, "IDENTITY_HASH_KEY")
        encryption_material = require_key(encryption_key, "IDENTITY_ENCRYPTION_KEY")
        derived_key = base64.urlsafe_b64encode(hashlib.sha256(encryption_material).digest())
        self._fernet = Fernet(derived_key)

    def hash_identifier(self, identifier: str) -> str:
        return hmac.new(
            self._hash_key,
            identifier.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def encrypt_identifier(self, identifier: str) -> bytes:
        return self._fernet.encrypt(identifier.encode("utf-8"))

    def decrypt_identifier(self, ciphertext: bytes) -> str:
        try:
            plaintext = self._fernet.decrypt(ciphertext)
        except InvalidToken as error:
            raise IdentityCiphertextError("identity ciphertext authentication failed") from error
        return plaintext.decode("utf-8")


@dataclass(frozen=True)
class IssuedSessionTokens:
    access_token: SecretStr
    refresh_token: SecretStr
    issued_at: datetime
    expires_at: datetime
    refresh_expires_at: datetime


class SessionTokenManager:
    def __init__(
        self,
        *,
        hash_key: SecretStr,
        access_ttl: timedelta = timedelta(minutes=15),
        refresh_ttl: timedelta = timedelta(days=7),
    ) -> None:
        self._hash_key = require_key(hash_key, "SESSION_TOKEN_HASH_KEY")
        if access_ttl <= timedelta(0):
            raise ValueError("access_ttl must be positive")
        if refresh_ttl <= access_ttl:
            raise ValueError("refresh_ttl must be greater than access_ttl")
        self._access_ttl = access_ttl
        self._refresh_ttl = refresh_ttl

    def issue(self, now: datetime | None = None) -> IssuedSessionTokens:
        issued_at = now or datetime.now(UTC)
        if issued_at.tzinfo is None:
            raise ValueError("session issue time must be timezone-aware")
        return IssuedSessionTokens(
            access_token=SecretStr(secrets.token_urlsafe(32)),
            refresh_token=SecretStr(secrets.token_urlsafe(48)),
            issued_at=issued_at,
            expires_at=issued_at + self._access_ttl,
            refresh_expires_at=issued_at + self._refresh_ttl,
        )

    def hash_token(self, token: SecretStr) -> str:
        return hmac.new(
            self._hash_key,
            token.get_secret_value().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()


def build_identity_protector(settings: Settings) -> IdentityProtector:
    return IdentityProtector(
        hash_key=settings.identity_hash_key,
        encryption_key=settings.identity_encryption_key,
    )


def build_session_token_manager(settings: Settings) -> SessionTokenManager:
    return SessionTokenManager(hash_key=settings.session_token_hash_key)
