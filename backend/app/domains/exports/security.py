from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass

from pydantic import SecretStr

from app.core.config import Settings
from app.domains.identity.security import SecurityConfigurationError, require_key


@dataclass(frozen=True)
class ProtectedDownloadToken:
    token: SecretStr
    token_hash: str


class ExportDownloadTokenManager:
    def __init__(self, *, secret_key: SecretStr) -> None:
        key = require_key(secret_key, "SESSION_TOKEN_HASH_KEY")
        self._hash_key = hmac.new(
            key,
            b"export-download-token-v1",
            hashlib.sha256,
        ).digest()

    def issue(self) -> ProtectedDownloadToken:
        token = SecretStr(secrets.token_urlsafe(32))
        return ProtectedDownloadToken(token=token, token_hash=self.hash(token))

    def hash(self, token: SecretStr) -> str:
        return hmac.new(
            self._hash_key,
            token.get_secret_value().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()


def build_export_download_token_manager(settings: Settings) -> ExportDownloadTokenManager:
    if settings.session_token_hash_key is None:
        raise SecurityConfigurationError("SESSION_TOKEN_HASH_KEY is required")
    return ExportDownloadTokenManager(secret_key=settings.session_token_hash_key)
