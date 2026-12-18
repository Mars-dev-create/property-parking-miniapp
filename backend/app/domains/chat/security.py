"""Short-lived HMAC credentials for chat images and WebSocket tickets."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from pydantic import SecretStr

from app.core.config import Settings
from app.domains.identity.security import SecurityConfigurationError, require_key

IMAGE_TOKEN_MINUTES = 10
MEDIA_TOKEN_MINUTES = 30
WS_TICKET_MINUTES = 5
IMAGE_TOKEN_PURPOSE = "image_fetch"
MEDIA_TOKEN_PURPOSE = "media_fetch"
_TOKEN_CONTEXT = b"chat-token-v1"


class ChatTokenError(ValueError):
    """Raised when a chat credential is malformed, tampered with or expired."""


@dataclass(frozen=True)
class ImageTokenClaims:
    file_id: UUID
    tenant_id: UUID
    community_id: UUID
    group_id: UUID
    expires_at: datetime


@dataclass(frozen=True)
class MediaTokenClaims:
    file_id: UUID
    tenant_id: UUID
    community_id: UUID
    group_id: UUID
    purpose: str
    expires_at: datetime


@dataclass(frozen=True)
class WsTicketClaims:
    user_id: UUID
    tenant_id: UUID
    community_id: UUID
    expires_at: datetime


def _encode_segment(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _decode_segment(value: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (ValueError, TypeError) as error:
        raise ChatTokenError("聊天凭证格式无效") from error


def _parse_expiry(payload: dict[str, object]) -> datetime:
    try:
        epoch = int(payload["exp"])
        expires_at = datetime.fromtimestamp(epoch, tz=UTC)
    except (KeyError, TypeError, ValueError, OverflowError, OSError) as error:
        raise ChatTokenError("聊天凭证格式无效") from error
    return expires_at


def _uuid_payload(payload: dict[str, object], key: str) -> UUID:
    try:
        return UUID(str(payload[key]))
    except (KeyError, TypeError, ValueError) as error:
        raise ChatTokenError("聊天凭证格式无效") from error


class ChatTokenManager:
    def __init__(self, *, secret_key: SecretStr) -> None:
        key = require_key(secret_key, "SESSION_TOKEN_HASH_KEY")
        self._key = hmac.new(key, _TOKEN_CONTEXT, hashlib.sha256).digest()

    def _issue(self, payload: dict[str, object]) -> str:
        encoded = _encode_segment(
            json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode(
                "utf-8"
            )
        )
        signature = _encode_segment(
            hmac.new(self._key, encoded.encode("ascii"), hashlib.sha256).digest()
        )
        return f"{encoded}.{signature}"

    def _verify(self, token: str, *, now: datetime) -> dict[str, object]:
        if not token or len(token) > 2048 or token.count(".") != 1:
            raise ChatTokenError("聊天凭证格式无效")
        encoded, signature = token.split(".", maxsplit=1)
        try:
            signed_payload = encoded.encode("ascii")
        except UnicodeEncodeError as error:
            raise ChatTokenError("聊天凭证格式无效") from error
        expected = _encode_segment(hmac.new(self._key, signed_payload, hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ChatTokenError("聊天凭证签名无效")
        try:
            payload = json.loads(_decode_segment(encoded).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ChatTokenError("聊天凭证格式无效") from error
        if not isinstance(payload, dict):
            raise ChatTokenError("聊天凭证格式无效")
        expires_at = _parse_expiry(payload)
        if expires_at <= now:
            raise ChatTokenError("聊天凭证已过期")
        return payload

    def issue_image_token(
        self,
        *,
        file_id: UUID,
        tenant_id: UUID,
        community_id: UUID,
        group_id: UUID,
        now: datetime | None = None,
    ) -> tuple[str, datetime]:
        issued_at = now or datetime.now(UTC)
        expires_at = issued_at + timedelta(minutes=IMAGE_TOKEN_MINUTES)
        token = self._issue(
            {
                "p": IMAGE_TOKEN_PURPOSE,
                "f": str(file_id),
                "t": str(tenant_id),
                "c": str(community_id),
                "g": str(group_id),
                "exp": int(expires_at.timestamp()),
            }
        )
        return token, expires_at

    def verify_image_token(
        self,
        token: str,
        *,
        now: datetime | None = None,
    ) -> ImageTokenClaims:
        payload = self._verify(token, now=now or datetime.now(UTC))
        if payload.get("p") != IMAGE_TOKEN_PURPOSE:
            raise ChatTokenError("聊天凭证用途不匹配")
        return ImageTokenClaims(
            file_id=_uuid_payload(payload, "f"),
            tenant_id=_uuid_payload(payload, "t"),
            community_id=_uuid_payload(payload, "c"),
            group_id=_uuid_payload(payload, "g"),
            expires_at=_parse_expiry(payload),
        )

    def issue_media_token(
        self,
        *,
        file_id: UUID,
        tenant_id: UUID,
        community_id: UUID,
        group_id: UUID,
        now: datetime | None = None,
    ) -> tuple[str, datetime]:
        """Issue the short-lived credential WeChat uses to fetch an upload."""

        issued_at = now or datetime.now(UTC)
        expires_at = issued_at + timedelta(minutes=MEDIA_TOKEN_MINUTES)
        token = self._issue(
            {
                "p": MEDIA_TOKEN_PURPOSE,
                "f": str(file_id),
                "t": str(tenant_id),
                "c": str(community_id),
                "g": str(group_id),
                "exp": int(expires_at.timestamp()),
            }
        )
        return token, expires_at

    def verify_media_token(
        self,
        token: str,
        *,
        now: datetime | None = None,
    ) -> MediaTokenClaims:
        payload = self._verify(token, now=now or datetime.now(UTC))
        if payload.get("p") != MEDIA_TOKEN_PURPOSE:
            raise ChatTokenError("聊天凭证用途不匹配")
        return MediaTokenClaims(
            file_id=_uuid_payload(payload, "f"),
            tenant_id=_uuid_payload(payload, "t"),
            community_id=_uuid_payload(payload, "c"),
            group_id=_uuid_payload(payload, "g"),
            purpose=MEDIA_TOKEN_PURPOSE,
            expires_at=_parse_expiry(payload),
        )

    def issue_ws_ticket(
        self,
        *,
        user_id: UUID,
        tenant_id: UUID,
        community_id: UUID,
        now: datetime | None = None,
    ) -> tuple[str, datetime]:
        issued_at = now or datetime.now(UTC)
        expires_at = issued_at + timedelta(minutes=WS_TICKET_MINUTES)
        ticket = self._issue(
            {
                "u": str(user_id),
                "t": str(tenant_id),
                "c": str(community_id),
                "exp": int(expires_at.timestamp()),
            }
        )
        return ticket, expires_at

    def verify_ws_ticket(
        self,
        ticket: str,
        *,
        now: datetime | None = None,
    ) -> WsTicketClaims:
        payload = self._verify(ticket, now=now or datetime.now(UTC))
        return WsTicketClaims(
            user_id=_uuid_payload(payload, "u"),
            tenant_id=_uuid_payload(payload, "t"),
            community_id=_uuid_payload(payload, "c"),
            expires_at=_parse_expiry(payload),
        )


def build_chat_token_manager(settings: Settings) -> ChatTokenManager:
    if settings.session_token_hash_key is None:
        raise SecurityConfigurationError("SESSION_TOKEN_HASH_KEY is required")
    return ChatTokenManager(secret_key=settings.session_token_hash_key)
