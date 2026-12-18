"""WeChat message-push verification and wxa_media_check handling.

The callback is the only authority that moves an image from pending to
approved/rejected. Signatures are verified before any payload is trusted, and
the module never logs message bodies, image bytes, openids or tokens.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.chat.hub import ChatHub
from app.domains.chat.schemas import ChatMessageData
from app.domains.chat.security import ChatTokenManager
from app.models.chat import ChatMediaCheck, ChatMessage, ChatModerationRecord
from app.models.identity_organization import GroupMember, UserProfile

logger = logging.getLogger(__name__)

MEDIA_CHECK_EVENT = "wxa_media_check"
AES_KEY_LENGTH = 43
_AES_BLOCK_SIZE = 16


class WechatCallbackError(ValueError):
    """Base error for untrusted or malformed WeChat callback input."""


class WechatCallbackConfigurationError(WechatCallbackError):
    """The callback cannot be verified because required settings are missing."""


class WechatCallbackSignatureError(WechatCallbackError):
    """The SHA1 signature does not match the configured push token."""


class WechatCallbackDecryptError(WechatCallbackError):
    """AES-CBC decryption or appid verification failed."""


class WechatCallbackPayloadError(WechatCallbackError):
    """The callback payload is not a supported XML/JSON document."""


@dataclass(frozen=True)
class MediaCheckEvent:
    trace_id: str
    suggest: str | None
    label: int | None
    errcode: int | None


@dataclass(frozen=True)
class MediaCheckResolution:
    check_id: UUID
    status: Literal["approved", "rejected"]


def _sha1_signature(*parts: str) -> str:
    return hashlib.sha1("".join(sorted(parts)).encode("utf-8")).hexdigest()


def _as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class WechatCallbackVerifier:
    """Verifies WeChat signatures and decrypts safe-mode payloads."""

    def __init__(
        self,
        *,
        token: str,
        encoding_aes_key: str | None = None,
        app_id: str | None = None,
    ) -> None:
        normalized_token = token.strip()
        if not normalized_token:
            raise WechatCallbackConfigurationError("WeChat message push token is required")
        self.token = normalized_token
        self.encoding_aes_key = encoding_aes_key.strip() if encoding_aes_key is not None else None
        self.app_id = app_id.strip() if app_id else None
        if self.encoding_aes_key is not None:
            if len(self.encoding_aes_key) != AES_KEY_LENGTH:
                raise WechatCallbackConfigurationError(
                    "WeChat EncodingAESKey must contain exactly 43 characters"
                )
            if self.app_id is None:
                raise WechatCallbackConfigurationError(
                    "WECHAT_APP_ID is required for AES-encrypted callbacks"
                )
            try:
                self._aes_key = base64.b64decode(self.encoding_aes_key + "=", validate=True)
            except (ValueError, TypeError) as error:
                raise WechatCallbackConfigurationError(
                    "WeChat EncodingAESKey is not valid base64"
                ) from error
            if len(self._aes_key) != 32:
                raise WechatCallbackConfigurationError(
                    "WeChat EncodingAESKey must decode to 32 bytes"
                )
        else:
            self._aes_key = b""

    def verify_plain_signature(self, *, signature: str, timestamp: str, nonce: str) -> None:
        expected = _sha1_signature(self.token, timestamp, nonce)
        if not hmac.compare_digest(signature, expected):
            raise WechatCallbackSignatureError("WeChat callback signature mismatch")

    def verify_encrypted_signature(
        self,
        *,
        msg_signature: str,
        timestamp: str,
        nonce: str,
        encrypted: str,
    ) -> None:
        expected = _sha1_signature(self.token, timestamp, nonce, encrypted)
        if not hmac.compare_digest(msg_signature, expected):
            raise WechatCallbackSignatureError("WeChat callback signature mismatch")

    def decrypt(self, encrypted: str) -> str:
        if not self.encoding_aes_key:
            raise WechatCallbackConfigurationError(
                "WECHAT_MESSAGE_PUSH_ENCODING_AES_KEY is not configured"
            )
        try:
            raw = base64.b64decode(encrypted, validate=True)
            iv = self._aes_key[:16]
            decryptor = Cipher(algorithms.AES(self._aes_key), modes.CBC(iv)).decryptor()
            padded = decryptor.update(raw) + decryptor.finalize()
        except Exception as error:
            raise WechatCallbackDecryptError("WeChat callback AES decryption failed") from error
        if not padded or len(padded) % _AES_BLOCK_SIZE != 0:
            raise WechatCallbackDecryptError("WeChat callback AES block is invalid")
        padding = padded[-1]
        if padding < 1 or padding > _AES_BLOCK_SIZE:
            raise WechatCallbackDecryptError("WeChat callback AES padding is invalid")
        if padded[-padding:] != bytes([padding]) * padding:
            raise WechatCallbackDecryptError("WeChat callback AES padding is invalid")
        payload = padded[:-padding]
        if len(payload) < 20:
            raise WechatCallbackDecryptError("WeChat callback payload is too short")
        message_length = int.from_bytes(payload[16:20], "big")
        end = 20 + message_length
        if message_length <= 0 or end > len(payload):
            raise WechatCallbackDecryptError("WeChat callback length prefix is invalid")
        message = payload[20:end]
        app_id = payload[end:]
        if self.app_id is not None and app_id != self.app_id.encode("utf-8"):
            raise WechatCallbackDecryptError("WeChat callback appid mismatch")
        try:
            return message.decode("utf-8")
        except UnicodeDecodeError as error:
            raise WechatCallbackDecryptError("WeChat callback payload is not UTF-8") from error

    def verify_get(
        self,
        *,
        signature: str | None,
        msg_signature: str | None,
        timestamp: str,
        nonce: str,
        echostr: str,
    ) -> str:
        if self.encoding_aes_key is not None:
            if not msg_signature:
                raise WechatCallbackSignatureError("WeChat msg_signature is required")
            self.verify_encrypted_signature(
                msg_signature=msg_signature,
                timestamp=timestamp,
                nonce=nonce,
                encrypted=echostr,
            )
            return self.decrypt(echostr)
        if not signature:
            raise WechatCallbackSignatureError("WeChat signature is required")
        self.verify_plain_signature(signature=signature, timestamp=timestamp, nonce=nonce)
        return echostr

    def verify_post(
        self,
        *,
        raw_body: bytes,
        signature: str | None,
        msg_signature: str | None,
        timestamp: str,
        nonce: str,
        content_type: str,
    ) -> dict[str, Any]:
        payload = _parse_document(raw_body, content_type=content_type)
        encrypted = _payload_value(payload, "Encrypt")
        if encrypted:
            if not msg_signature:
                raise WechatCallbackSignatureError("WeChat msg_signature is required")
            self.verify_encrypted_signature(
                msg_signature=msg_signature,
                timestamp=timestamp,
                nonce=nonce,
                encrypted=encrypted,
            )
            plaintext = self.decrypt(encrypted)
            return _parse_document(plaintext.encode("utf-8"), content_type=None)
        if not signature:
            raise WechatCallbackSignatureError("WeChat signature is required")
        self.verify_plain_signature(signature=signature, timestamp=timestamp, nonce=nonce)
        return payload


def _reject_xml_entities(body: bytes) -> None:
    lowered = body.lower()
    if b"<!doctype" in lowered or b"<!entity" in lowered:
        raise WechatCallbackPayloadError("WeChat callback XML entities are not allowed")


def _parse_document(body: bytes, *, content_type: str | None) -> dict[str, Any]:
    if not body.strip():
        raise WechatCallbackPayloadError("WeChat callback body is empty")
    looks_json = body.lstrip().startswith(b"{")
    if looks_json or (content_type is not None and "json" in content_type.lower()):
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise WechatCallbackPayloadError("WeChat callback JSON is invalid") from error
        if not isinstance(payload, dict):
            raise WechatCallbackPayloadError("WeChat callback JSON must be an object")
        return payload
    _reject_xml_entities(body)
    try:
        root = ElementTree.fromstring(body)
    except ElementTree.ParseError as error:
        raise WechatCallbackPayloadError("WeChat callback XML is invalid") from error
    if root.tag.lower() != "xml":
        raise WechatCallbackPayloadError("WeChat callback XML root must be <xml>")
    return {child.tag: (child.text or "") for child in root}


def _payload_value(payload: dict[str, Any], key: str) -> str | None:
    for candidate in (key, key.lower(), key.upper()):
        value = payload.get(candidate)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, (int, float)):
            return str(value)
    return None


def parse_media_check_event(payload: dict[str, Any]) -> MediaCheckEvent | None:
    event = (_payload_value(payload, "Event") or "").lower()
    if event and event != MEDIA_CHECK_EVENT:
        return None
    trace_id = _payload_value(payload, "trace_id") or _payload_value(payload, "TraceId")
    if not trace_id:
        return None
    detail = payload.get("detail") or payload.get("Detail")
    if isinstance(detail, str):
        try:
            parsed_detail = json.loads(detail)
        except json.JSONDecodeError as error:
            raise WechatCallbackPayloadError("WeChat media check detail is invalid") from error
        detail = parsed_detail
    if detail is None:
        detail = {}
    if not isinstance(detail, dict):
        raise WechatCallbackPayloadError("WeChat media check detail must be an object")
    return MediaCheckEvent(
        trace_id=trace_id.strip(),
        suggest=str(detail.get("suggest")).strip().lower()
        if detail.get("suggest") is not None
        else None,
        label=_as_int(detail.get("label")),
        errcode=_as_int(_payload_value(payload, "errcode")) or _as_int(detail.get("errcode")),
    )


def _verdict(event: MediaCheckEvent) -> Literal["approved", "rejected"]:
    if event.errcode not in (None, 0):
        # 微信自身返回非 0 时按不通过处理，绝不因为解析成功就放行。
        return "rejected"
    return "approved" if event.suggest == "pass" else "rejected"


class WechatMediaCheckService:
    """Applies a media check callback once and fans out message.updated frames."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        token_manager: ChatTokenManager,
        image_url_prefix: str,
        hub: ChatHub,
        now: datetime | None = None,
    ) -> None:
        self.session = session
        self.token_manager = token_manager
        self.image_url_prefix = image_url_prefix.rstrip("/")
        self.hub = hub
        self.now = now or datetime.now(UTC)

    async def handle(self, payload: dict[str, Any]) -> MediaCheckResolution | None:
        event = parse_media_check_event(payload)
        if event is None:
            return None
        check = await self.session.scalar(
            select(ChatMediaCheck)
            .where(ChatMediaCheck.trace_id == event.trace_id)
            .with_for_update()
        )
        if check is None:
            await self.session.rollback()
            return None
        if check.status != "pending":
            # 重复回调：不重复写记录，也不重复广播。先取出值再回滚，避免过期属性触发懒加载。
            resolution = MediaCheckResolution(check_id=check.id, status=check.status)
            await self.session.rollback()
            return resolution
        status = _verdict(event)
        check.status = status
        check.suggest = event.suggest
        check.label = event.label
        check.resolved_at = self.now
        message: ChatMessage | None = None
        if check.message_id is not None:
            message = await self.session.scalar(
                select(ChatMessage).where(
                    ChatMessage.id == check.message_id,
                    ChatMessage.tenant_id == check.tenant_id,
                    ChatMessage.community_id == check.community_id,
                    ChatMessage.group_id == check.group_id,
                )
            )
            if message is not None:
                message.moderation_status = status
        if status == "rejected":
            self.session.add(
                ChatModerationRecord(
                    id=uuid4(),
                    tenant_id=check.tenant_id,
                    community_id=check.community_id,
                    group_id=check.group_id,
                    user_id=check.user_id,
                    target_type="image",
                    client_message_id=None,
                    file_id=check.file_id,
                    verdict="risky" if event.suggest == "risky" else "review",
                    label=event.label,
                    provider="wechat",
                    created_at=self.now,
                )
            )
        await self.session.commit()
        if message is not None and message.deleted_at is None:
            await self._broadcast(message=message, status=status)
        return MediaCheckResolution(check_id=check.id, status=status)

    async def _broadcast(
        self,
        *,
        message: ChatMessage,
        status: Literal["approved", "rejected"],
    ) -> None:
        try:
            nickname = await self.session.scalar(
                select(UserProfile.nickname).where(UserProfile.id == message.sender_user_id)
            )
            data = self._message_data(message, nickname=nickname)
            frame = {"type": "message.updated", "data": data.model_dump(mode="json")}
            if status == "approved":
                member_user_ids = set(
                    await self.session.scalars(
                        select(GroupMember.user_id).where(
                            GroupMember.tenant_id == message.tenant_id,
                            GroupMember.group_id == message.group_id,
                            GroupMember.status == "active",
                            GroupMember.deleted_at.is_(None),
                        )
                    )
                )
                await self.hub.broadcast_group(
                    tenant_id=message.tenant_id,
                    community_id=message.community_id,
                    member_user_ids=member_user_ids,
                    payload=frame,
                )
            else:
                await self.hub.send_to_user(
                    user_id=message.sender_user_id,
                    tenant_id=message.tenant_id,
                    community_id=message.community_id,
                    payload=frame,
                )
        except Exception:
            # 回调结论已经提交；推送失败不能把微信重试拖进重复状态。
            logger.warning("Chat media check broadcast failed", exc_info=True)

    def _message_data(self, message: ChatMessage, *, nickname: str | None) -> ChatMessageData:
        image_url = None
        if message.image_file_id is not None and message.moderation_status == "approved":
            token, _ = self.token_manager.issue_image_token(
                file_id=message.image_file_id,
                tenant_id=message.tenant_id,
                community_id=message.community_id,
                group_id=message.group_id,
                now=self.now,
            )
            image_url = f"{self.image_url_prefix}/{message.image_file_id}?token={token}"
        normalized_nickname = (nickname or "").strip()
        return ChatMessageData(
            message_id=message.id,
            group_id=message.group_id,
            client_message_id=message.client_message_id,
            sender_user_id=message.sender_user_id,
            sender_name=normalized_nickname or f"成员 {str(message.sender_user_id)[:8]}",
            message_type=message.message_type,
            text=message.text_content,
            image_url=image_url,
            moderation_status=message.moderation_status,
            created_at=message.created_at,
        )
