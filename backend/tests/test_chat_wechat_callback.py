from __future__ import annotations

import base64
import hashlib
import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.chat import (
    get_chat_token_manager,
    get_wechat_callback_verifier,
)
from app.domains.chat.security import ChatTokenManager
from app.domains.chat.wechat_callback import (
    WechatCallbackConfigurationError,
    WechatCallbackDecryptError,
    WechatCallbackPayloadError,
    WechatCallbackSignatureError,
    WechatCallbackVerifier,
    parse_media_check_event,
)
from app.infrastructure.database import get_session
from app.main import create_app
from app.models.chat import ChatMediaCheck, ChatMessage, ChatModerationRecord
from app.models.files import StoredFile
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    Tenant,
    UserProfile,
)

pytestmark = pytest.mark.anyio

PUSH_TOKEN = "wechat-callback-token"
APP_ID = "wxcallbacktestappid"
TIMESTAMP = "1700000000"
NONCE = "callback-nonce"
TEST_TOKEN_KEY = SecretStr("chat-callback-test-token-key-at-least-32-bytes")


def _encoding_key() -> str:
    return base64.b64encode(os.urandom(32)).decode("ascii").rstrip("=")


def _signature(*, token: str = PUSH_TOKEN, encrypted: str | None = None) -> str:
    parts = [token, TIMESTAMP, NONCE]
    if encrypted is not None:
        parts.append(encrypted)
    return hashlib.sha1("".join(sorted(parts)).encode()).hexdigest()


def _aes_encrypt(*, plaintext: str, encoding_key: str, app_id: str) -> str:
    key = base64.b64decode(encoding_key + "=")
    payload = (
        os.urandom(16)
        + len(plaintext.encode()).to_bytes(4, "big")
        + plaintext.encode()
        + app_id.encode()
    )
    padding = 16 - len(payload) % 16
    padded = payload + bytes([padding]) * padding
    encryptor = Cipher(algorithms.AES(key), modes.CBC(key[:16])).encryptor()
    return base64.b64encode(encryptor.update(padded) + encryptor.finalize()).decode("ascii")


def _event_xml(*, trace_id: str, suggest: str, label: int = 100, errcode: int = 0) -> str:
    detail = f'{{"errcode":0,"suggest":"{suggest}","label":{label},"prob":90}}'
    return (
        "<xml>"
        "<ToUserName><![CDATA[gh_callback]]></ToUserName>"
        "<FromUserName><![CDATA[user-not-logged]]></FromUserName>"
        "<CreateTime>1700000000</CreateTime>"
        "<MsgType><![CDATA[event]]></MsgType>"
        "<Event><![CDATA[wxa_media_check]]></Event>"
        f"<trace_id><![CDATA[{trace_id}]]></trace_id>"
        f"<detail><![CDATA[{detail}]]></detail>"
        f"<errcode>{errcode}</errcode>"
        "</xml>"
    )


def test_plain_get_verification_returns_echostr() -> None:
    verifier = WechatCallbackVerifier(token=PUSH_TOKEN)
    assert (
        verifier.verify_get(
            signature=_signature(),
            msg_signature=None,
            timestamp=TIMESTAMP,
            nonce=NONCE,
            echostr="echo-123",
        )
        == "echo-123"
    )
    with pytest.raises(WechatCallbackSignatureError):
        verifier.verify_get(
            signature="0" * 40,
            msg_signature=None,
            timestamp=TIMESTAMP,
            nonce=NONCE,
            echostr="echo-123",
        )
    with pytest.raises(WechatCallbackSignatureError):
        verifier.verify_get(
            signature=None,
            msg_signature=None,
            timestamp=TIMESTAMP,
            nonce=NONCE,
            echostr="echo-123",
        )


def test_aes_get_verification_decrypts_and_checks_appid() -> None:
    encoding_key = _encoding_key()
    encrypted = _aes_encrypt(plaintext="echo-aes", encoding_key=encoding_key, app_id=APP_ID)
    verifier = WechatCallbackVerifier(
        token=PUSH_TOKEN,
        encoding_aes_key=encoding_key,
        app_id=APP_ID,
    )
    assert (
        verifier.verify_get(
            signature=None,
            msg_signature=_signature(encrypted=encrypted),
            timestamp=TIMESTAMP,
            nonce=NONCE,
            echostr=encrypted,
        )
        == "echo-aes"
    )
    with pytest.raises(WechatCallbackSignatureError):
        verifier.verify_get(
            signature=None,
            msg_signature=_signature(encrypted=encrypted + "x"),
            timestamp=TIMESTAMP,
            nonce=NONCE,
            echostr=encrypted,
        )

    other_app = _aes_encrypt(plaintext="echo-aes", encoding_key=encoding_key, app_id="wxother")
    with pytest.raises(WechatCallbackDecryptError):
        verifier.verify_get(
            signature=None,
            msg_signature=_signature(encrypted=other_app),
            timestamp=TIMESTAMP,
            nonce=NONCE,
            echostr=other_app,
        )


def test_verifier_rejects_incomplete_aes_configuration() -> None:
    with pytest.raises(WechatCallbackConfigurationError):
        WechatCallbackVerifier(token="")
    with pytest.raises(WechatCallbackConfigurationError):
        WechatCallbackVerifier(token=PUSH_TOKEN, encoding_aes_key="short", app_id=APP_ID)
    with pytest.raises(WechatCallbackConfigurationError):
        WechatCallbackVerifier(token=PUSH_TOKEN, encoding_aes_key=_encoding_key())


def test_plain_and_encrypted_post_payloads_parse() -> None:
    verifier = WechatCallbackVerifier(token=PUSH_TOKEN)
    payload = verifier.verify_post(
        raw_body=_event_xml(trace_id="trace-plain", suggest="pass").encode(),
        signature=_signature(),
        msg_signature=None,
        timestamp=TIMESTAMP,
        nonce=NONCE,
        content_type="application/xml",
    )
    event = parse_media_check_event(payload)
    assert event is not None
    assert event.trace_id == "trace-plain"
    assert event.suggest == "pass"
    assert event.label == 100
    assert event.errcode == 0

    with pytest.raises(WechatCallbackSignatureError):
        verifier.verify_post(
            raw_body=_event_xml(trace_id="trace-plain", suggest="pass").encode(),
            signature="bad",
            msg_signature=None,
            timestamp=TIMESTAMP,
            nonce=NONCE,
            content_type="application/xml",
        )

    encoding_key = _encoding_key()
    encrypted_verifier = WechatCallbackVerifier(
        token=PUSH_TOKEN,
        encoding_aes_key=encoding_key,
        app_id=APP_ID,
    )
    inner = _event_xml(trace_id="trace-aes", suggest="risky", label=20002)
    encrypted = _aes_encrypt(plaintext=inner, encoding_key=encoding_key, app_id=APP_ID)
    outer = f"<xml><ToUserName>gh</ToUserName><Encrypt><![CDATA[{encrypted}]]></Encrypt></xml>"
    decrypted = encrypted_verifier.verify_post(
        raw_body=outer.encode(),
        signature=None,
        msg_signature=_signature(encrypted=encrypted),
        timestamp=TIMESTAMP,
        nonce=NONCE,
        content_type="text/xml",
    )
    decrypted_event = parse_media_check_event(decrypted)
    assert decrypted_event is not None
    assert decrypted_event.trace_id == "trace-aes"
    assert decrypted_event.suggest == "risky"
    assert decrypted_event.label == 20002

    with pytest.raises(WechatCallbackDecryptError):
        encrypted_verifier.verify_post(
            raw_body=f"<xml><Encrypt>{encrypted[:-4]}AAAA</Encrypt></xml>".encode(),
            signature=None,
            msg_signature=_signature(encrypted=f"{encrypted[:-4]}AAAA"),
            timestamp=TIMESTAMP,
            nonce=NONCE,
            content_type="text/xml",
        )


def test_json_payload_and_event_filtering() -> None:
    verifier = WechatCallbackVerifier(token=PUSH_TOKEN)
    body = json.dumps(
        {
            "Event": "wxa_media_check",
            "trace_id": "trace-json",
            "detail": {"suggest": "review", "label": 20001},
            "errcode": 0,
        }
    ).encode()
    payload = verifier.verify_post(
        raw_body=body,
        signature=_signature(),
        msg_signature=None,
        timestamp=TIMESTAMP,
        nonce=NONCE,
        content_type="application/json",
    )
    event = parse_media_check_event(payload)
    assert event is not None
    assert event.suggest == "review"
    assert parse_media_check_event({"Event": "other_event", "trace_id": "x"}) is None
    assert parse_media_check_event({"Event": "wxa_media_check"}) is None
    with pytest.raises(WechatCallbackPayloadError):
        parse_media_check_event({"Event": "wxa_media_check", "trace_id": "x", "detail": "{"})


def test_xml_entities_are_rejected() -> None:
    verifier = WechatCallbackVerifier(token=PUSH_TOKEN)
    body = b'<!DOCTYPE xml [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><xml><a>&xxe;</a></xml>'
    with pytest.raises(WechatCallbackPayloadError):
        verifier.verify_post(
            raw_body=body,
            signature=_signature(),
            msg_signature=None,
            timestamp=TIMESTAMP,
            nonce=NONCE,
            content_type="application/xml",
        )


async def _seed(session: AsyncSession) -> dict[str, Any]:
    owner_role = await session.scalar(
        select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
    )
    assert owner_role is not None
    sender = UserProfile(
        id=uuid4(),
        wechat_openid_hash=uuid4().hex + uuid4().hex,
        wechat_openid_ciphertext=b"callback-openid",
        nickname="张三",
        status="active",
    )
    receiver = UserProfile(
        id=uuid4(),
        wechat_openid_hash=uuid4().hex + uuid4().hex,
        wechat_openid_ciphertext=b"callback-openid-2",
        nickname="李四",
        status="active",
    )
    session.add_all([sender, receiver])
    await session.flush()
    tenant = Tenant(id=uuid4(), name="回调测试物业", owner_user_id=sender.id, status="active")
    session.add(tenant)
    await session.flush()
    community = Community(
        id=uuid4(),
        tenant_id=tenant.id,
        name="回调测试小区",
        status="active",
        timezone="Asia/Shanghai",
    )
    session.add(community)
    await session.flush()
    group = Group(
        id=uuid4(),
        tenant_id=tenant.id,
        primary_community_id=community.id,
        name="回调测试群",
        created_by_user_id=sender.id,
        status="active",
        default_role_id=owner_role.id,
    )
    session.add(group)
    await session.flush()
    members = []
    for user in (sender, receiver):
        member = GroupMember(
            id=uuid4(),
            tenant_id=tenant.id,
            group_id=group.id,
            user_id=user.id,
            role_id=owner_role.id,
            data_scope_type="COMMUNITY_SET",
            data_scope_json={},
            status="active",
        )
        session.add(member)
        members.append(member)
    await session.flush()
    file = StoredFile(
        id=uuid4(),
        tenant_id=tenant.id,
        community_id=community.id,
        object_key=f"{tenant.id}/{community.id}/chat_image/{uuid4()}.png",
        original_name="callback.png",
        purpose="chat_image",
        content_type="image/png",
        size_bytes=68,
        sha256=hashlib.sha256(b"callback-image").hexdigest(),
        scan_status="clean",
        uploaded_by_member_id=members[0].id,
        status="active",
    )
    session.add(file)
    await session.flush()
    message = ChatMessage(
        id=uuid4(),
        tenant_id=tenant.id,
        community_id=community.id,
        group_id=group.id,
        sender_user_id=sender.id,
        client_message_id=uuid4(),
        message_type="image",
        image_file_id=file.id,
        moderation_status="pending",
        created_at=datetime.now(UTC),
    )
    session.add(message)
    await session.flush()
    return {
        "tenant": tenant,
        "community": community,
        "group": group,
        "sender": sender,
        "receiver": receiver,
        "file": file,
        "message": message,
    }


@asynccontextmanager
async def _api(
    *,
    verifier: WechatCallbackVerifier,
    trace_id: str,
) -> AsyncIterator[tuple[AsyncClient, AsyncSession, dict[str, Any], ChatMediaCheck]]:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for WeChat callback integration checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    connection = await engine.connect()
    outer_transaction = await connection.begin()
    session = AsyncSession(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        data = await _seed(session)
        check = ChatMediaCheck(
            id=uuid4(),
            tenant_id=data["tenant"].id,
            community_id=data["community"].id,
            group_id=data["group"].id,
            user_id=data["sender"].id,
            file_id=data["file"].id,
            trace_id=trace_id,
            status="pending",
            message_id=data["message"].id,
            created_at=datetime.now(UTC),
        )
        session.add(check)
        await session.commit()

        app = create_app()

        async def session_override():
            yield session

        app.dependency_overrides[get_session] = session_override
        app.dependency_overrides[get_wechat_callback_verifier] = lambda: verifier
        app.dependency_overrides[get_chat_token_manager] = lambda: ChatTokenManager(
            secret_key=TEST_TOKEN_KEY
        )
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            yield client, session, data, check
    finally:
        await session.close()
        await outer_transaction.rollback()
        await engine.dispose()


async def _post(
    client: AsyncClient,
    *,
    trace_id: str,
    suggest: str,
    label: int = 100,
    signature: str | None = None,
) -> Any:
    return await client.post(
        "/api/v1/chat/wechat/media-check",
        params={
            "signature": signature if signature is not None else _signature(),
            "timestamp": TIMESTAMP,
            "nonce": NONCE,
        },
        content=_event_xml(trace_id=trace_id, suggest=suggest, label=label).encode(),
        headers={"Content-Type": "application/xml"},
    )


async def test_callback_approves_and_is_idempotent() -> None:
    async with _api(
        verifier=WechatCallbackVerifier(token=PUSH_TOKEN),
        trace_id="trace-db-pass",
    ) as (client, session, data, check):
        first = await _post(client, trace_id="trace-db-pass", suggest="pass")
        assert first.status_code == 200, first.text
        assert first.text == "success"
        await session.refresh(check)
        assert check.status == "approved"
        assert check.resolved_at is not None
        message = await session.get(ChatMessage, data["message"].id)
        assert message is not None
        assert message.moderation_status == "approved"

        second = await _post(client, trace_id="trace-db-pass", suggest="pass")
        assert second.status_code == 200
        assert second.text == "success"
        assert await session.scalar(select(func.count()).select_from(ChatMediaCheck)) == 1


async def test_callback_rejects_and_records_single_moderation_row() -> None:
    async with _api(
        verifier=WechatCallbackVerifier(token=PUSH_TOKEN),
        trace_id="trace-db-risky",
    ) as (client, session, data, check):
        response = await _post(
            client,
            trace_id="trace-db-risky",
            suggest="risky",
            label=20002,
        )
        assert response.status_code == 200
        await session.refresh(check)
        assert check.status == "rejected"
        assert check.suggest == "risky"
        assert check.label == 20002
        message = await session.get(ChatMessage, data["message"].id)
        assert message is not None
        assert message.moderation_status == "rejected"

        records = list((await session.scalars(select(ChatModerationRecord))).all())
        assert len(records) == 1
        assert records[0].verdict == "risky"
        assert records[0].label == 20002
        assert records[0].target_type == "image"

        duplicate = await _post(
            client,
            trace_id="trace-db-risky",
            suggest="risky",
            label=20002,
        )
        assert duplicate.status_code == 200
        assert await session.scalar(select(func.count()).select_from(ChatModerationRecord)) == 1


async def test_callback_encrypted_payload_is_applied() -> None:
    encoding_key = _encoding_key()
    verifier = WechatCallbackVerifier(
        token=PUSH_TOKEN,
        encoding_aes_key=encoding_key,
        app_id=APP_ID,
    )
    async with _api(verifier=verifier, trace_id="trace-db-aes") as (client, session, _, check):
        inner = _event_xml(trace_id="trace-db-aes", suggest="review", label=20001)
        encrypted = _aes_encrypt(plaintext=inner, encoding_key=encoding_key, app_id=APP_ID)
        outer = f"<xml><Encrypt><![CDATA[{encrypted}]]></Encrypt></xml>".encode()
        response = await client.post(
            "/api/v1/chat/wechat/media-check",
            params={
                "msg_signature": _signature(encrypted=encrypted),
                "timestamp": TIMESTAMP,
                "nonce": NONCE,
            },
            content=outer,
            headers={"Content-Type": "text/xml"},
        )
        assert response.status_code == 200, response.text
        assert response.text == "success"
        await session.refresh(check)
        assert check.status == "rejected"
        assert check.suggest == "review"


async def test_callback_rejects_bad_signature_and_aes_failures() -> None:
    encoding_key = _encoding_key()
    verifier = WechatCallbackVerifier(
        token=PUSH_TOKEN,
        encoding_aes_key=encoding_key,
        app_id=APP_ID,
    )
    async with _api(verifier=verifier, trace_id="trace-db-bad") as (client, session, _, check):
        bad_signature = await client.post(
            "/api/v1/chat/wechat/media-check",
            params={"signature": "bad", "timestamp": TIMESTAMP, "nonce": NONCE},
            content=_event_xml(trace_id="trace-db-bad", suggest="pass").encode(),
            headers={"Content-Type": "application/xml"},
        )
        assert bad_signature.status_code == 403
        assert bad_signature.json()["error"]["code"] == "PERMISSION_DENIED"

        encrypted = base64.b64encode(os.urandom(48)).decode()
        bad_aes = await client.post(
            "/api/v1/chat/wechat/media-check",
            params={
                "msg_signature": _signature(encrypted=encrypted),
                "timestamp": TIMESTAMP,
                "nonce": NONCE,
            },
            content=f"<xml><Encrypt>{encrypted}</Encrypt></xml>".encode(),
            headers={"Content-Type": "text/xml"},
        )
        assert bad_aes.status_code == 403
        assert bad_aes.json()["error"]["code"] == "PERMISSION_DENIED"
        await session.refresh(check)
        assert check.status == "pending"


async def test_unknown_trace_and_unsigned_callback() -> None:
    async with _api(
        verifier=WechatCallbackVerifier(token=PUSH_TOKEN),
        trace_id="trace-known",
    ) as (client, session, _, check):
        unknown = await _post(client, trace_id="trace-unknown", suggest="pass")
        assert unknown.status_code == 200
        assert unknown.text == "success"
        await session.refresh(check)
        assert check.status == "pending"

        no_signature = await client.post(
            "/api/v1/chat/wechat/media-check",
            params={"timestamp": TIMESTAMP, "nonce": NONCE},
            content=_event_xml(trace_id="trace-known", suggest="pass").encode(),
            headers={"Content-Type": "application/xml"},
        )
        assert no_signature.status_code == 403


def test_missing_callback_configuration_returns_503(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.api.v1 import chat as chat_api
    from app.core.config import Settings
    from app.core.errors import AppError

    monkeypatch.setattr(
        chat_api,
        "get_settings",
        lambda: Settings(_env_file=None, app_env="development"),
    )
    with pytest.raises(AppError) as error:
        chat_api.get_wechat_callback_verifier()
    assert error.value.status_code == 503
