from __future__ import annotations

import hashlib
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import AuthenticatedSessionContext, get_authenticated_session
from app.api.v1.chat import (
    get_chat_content_security_provider,
    get_chat_file_storage,
    get_chat_identity_protector,
    get_chat_token_manager,
    get_wechat_callback_verifier,
)
from app.dev.build_h5_e2e_fixtures import VALID_PAYMENT_PROOF_PNG
from app.domains.chat.moderation import (
    ContentSecurityProvider,
    ContentSecurityUnavailableError,
    ContentSecurityVerdict,
    DisabledContentSecurityProvider,
)
from app.domains.chat.security import ChatTokenManager
from app.domains.chat.wechat_callback import WechatCallbackVerifier
from app.domains.identity.repository import ScopeGrant
from app.domains.identity.security import IdentityProtector
from app.infrastructure.database import get_session
from app.infrastructure.file_storage import FileStorage
from app.infrastructure.rate_limit import NoopRateLimiter, get_rate_limiter
from app.main import create_app
from app.models.chat import ChatMediaCheck, ChatMessage, ChatModerationRecord
from app.models.files import StoredFile
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    Session,
    Tenant,
    UserProfile,
)

pytestmark = pytest.mark.anyio

TEST_TOKEN_KEY = SecretStr("chat-moderation-test-token-key-at-least-32-bytes")
TEST_IDENTITY_HASH_KEY = SecretStr("chat-moderation-identity-hash-key-at-least-32")
TEST_IDENTITY_ENCRYPTION_KEY = SecretStr("chat-moderation-encryption-key-at-least-32")
CALLBACK_TOKEN = "chat-callback-test-token"
OPENID = "moderation-test-openid"


class FakeContentSecurityProvider:
    name = "fake"
    enabled = True
    requires_openid = True
    image_mode = "sync"

    def __init__(
        self,
        *,
        text_verdict: ContentSecurityVerdict | None = None,
        image_verdict: ContentSecurityVerdict | None = None,
        error: ContentSecurityUnavailableError | None = None,
    ) -> None:
        self.text_verdict = text_verdict or ContentSecurityVerdict.passed()
        self.image_verdict = image_verdict or ContentSecurityVerdict.passed()
        self.error = error
        self.openids: list[str | None] = []

    async def check_text(self, content: str, openid: str | None) -> ContentSecurityVerdict:
        del content
        self.openids.append(openid)
        if self.error is not None:
            raise self.error
        return self.text_verdict

    async def check_image(
        self,
        content: bytes,
        content_type: str,
        openid: str | None,
    ) -> ContentSecurityVerdict:
        del content, content_type
        self.openids.append(openid)
        if self.error is not None:
            raise self.error
        return self.image_verdict

    async def check_image_async(self, *, media_url: str, openid: str | None) -> str:
        del media_url, openid
        raise ContentSecurityUnavailableError("sync provider cannot submit media checks")


class AsyncFakeContentSecurityProvider(FakeContentSecurityProvider):
    image_mode = "async"

    def __init__(
        self,
        *,
        trace_id: str = "media-trace-1",
        async_error: ContentSecurityUnavailableError | None = None,
    ) -> None:
        super().__init__()
        self.trace_id = trace_id
        self.async_error = async_error
        self.async_calls: list[tuple[str, str | None]] = []

    async def check_image_async(self, *, media_url: str, openid: str | None) -> str:
        self.async_calls.append((media_url, openid))
        if self.async_error is not None:
            raise self.async_error
        return self.trace_id


def _context(*, user_id: UUID, tenant_id: UUID, community_id: UUID) -> AuthenticatedSessionContext:
    issued_at = datetime.now(UTC)
    session_record = Session(
        id=uuid4(),
        user_id=user_id,
        tenant_id=tenant_id,
        community_id=community_id,
        access_token_hash=uuid4().hex + uuid4().hex,
        refresh_token_hash=uuid4().hex + uuid4().hex,
        status="active",
        issued_at=issued_at,
        expires_at=issued_at + timedelta(hours=2),
        refresh_expires_at=issued_at + timedelta(days=7),
    )
    grant = ScopeGrant(
        tenant_id=tenant_id,
        community_id=community_id,
        community_timezone="Asia/Shanghai",
        member_ids=(uuid4(),),
        role_codes=("OWNER",),
        permissions=frozenset(),
        permission_member_ids={},
        permission_resource_scopes={},
    )
    return AuthenticatedSessionContext(session_record=session_record, grant=grant)


async def _seed(session: AsyncSession, *, protector: IdentityProtector) -> dict[str, Any]:
    owner_role = await session.scalar(
        select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
    )
    assert owner_role is not None

    def user(nickname: str, openid: str) -> UserProfile:
        return UserProfile(
            id=uuid4(),
            wechat_openid_hash=uuid4().hex + uuid4().hex,
            wechat_openid_ciphertext=protector.encrypt_identifier(openid),
            nickname=nickname,
            status="active",
        )

    sender = user("张三", OPENID)
    receiver = user("李四", "moderation-test-other-openid")
    session.add_all([sender, receiver])
    await session.flush()

    tenant = Tenant(id=uuid4(), name="测试物业", owner_user_id=sender.id, status="active")
    session.add(tenant)
    await session.flush()
    community = Community(
        id=uuid4(),
        tenant_id=tenant.id,
        name="测试小区",
        status="active",
        timezone="Asia/Shanghai",
    )
    session.add(community)
    await session.flush()
    group = Group(
        id=uuid4(),
        tenant_id=tenant.id,
        primary_community_id=community.id,
        name="内容安全测试群",
        created_by_user_id=sender.id,
        status="active",
        default_role_id=owner_role.id,
    )
    session.add(group)
    await session.flush()

    def member(user_id: UUID) -> GroupMember:
        return GroupMember(
            id=uuid4(),
            tenant_id=tenant.id,
            group_id=group.id,
            user_id=user_id,
            role_id=owner_role.id,
            data_scope_type="COMMUNITY_SET",
            data_scope_json={},
            status="active",
        )

    session.add_all([member(sender.id), member(receiver.id)])
    await session.flush()
    return {
        "tenant": tenant,
        "community": community,
        "group": group,
        "sender": sender,
        "receiver": receiver,
    }


def _headers() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


@asynccontextmanager
async def _api(
    tmp_path,
    *,
    provider: ContentSecurityProvider,
) -> AsyncIterator[
    tuple[
        AsyncClient,
        AsyncSession,
        dict[str, Any],
        ContentSecurityProvider,
        dict[str, AuthenticatedSessionContext],
    ]
]:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for chat moderation integration checks")

    protector = IdentityProtector(
        hash_key=TEST_IDENTITY_HASH_KEY,
        encryption_key=TEST_IDENTITY_ENCRYPTION_KEY,
    )
    engine = create_async_engine(database_url, pool_pre_ping=True)
    connection = await engine.connect()
    outer_transaction = await connection.begin()
    session = AsyncSession(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        data = await _seed(session, protector=protector)
        tenant = data["tenant"]
        community = data["community"]
        sender = data["sender"]
        app = create_app()
        holder = {
            "sender": _context(
                user_id=sender.id,
                tenant_id=tenant.id,
                community_id=community.id,
            ),
            "receiver": _context(
                user_id=data["receiver"].id,
                tenant_id=tenant.id,
                community_id=community.id,
            ),
            "context": _context(
                user_id=sender.id,
                tenant_id=tenant.id,
                community_id=community.id,
            ),
        }

        async def session_override():
            yield session

        def auth_override() -> AuthenticatedSessionContext:
            return holder["context"]

        app.dependency_overrides[get_session] = session_override
        app.dependency_overrides[get_authenticated_session] = auth_override
        app.dependency_overrides[get_chat_token_manager] = lambda: ChatTokenManager(
            secret_key=TEST_TOKEN_KEY
        )
        app.dependency_overrides[get_chat_file_storage] = lambda: FileStorage(tmp_path / "files")
        app.dependency_overrides[get_chat_content_security_provider] = lambda: provider
        app.dependency_overrides[get_chat_identity_protector] = lambda: protector
        app.dependency_overrides[get_rate_limiter] = lambda: NoopRateLimiter()
        app.dependency_overrides[get_wechat_callback_verifier] = lambda: WechatCallbackVerifier(
            token=CALLBACK_TOKEN
        )

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            yield client, session, data, provider, holder
    finally:
        await session.close()
        await outer_transaction.rollback()
        await engine.dispose()


async def _count(session: AsyncSession, model: type, *conditions: Any) -> int:
    return int(
        await session.scalar(select(func.count()).select_from(model).where(*conditions)) or 0
    )


async def test_rejected_text_and_image_return_422_without_persistence(tmp_path) -> None:
    provider = FakeContentSecurityProvider(
        text_verdict=ContentSecurityVerdict(allowed=False, suggest="risky", label=20001),
        image_verdict=ContentSecurityVerdict(allowed=False, suggest="review", label=20002),
    )
    async with _api(tmp_path, provider=provider) as (client, session, data, fake, _holder):
        group_id = data["group"].id
        sender_id = data["sender"].id

        client_message_id = uuid4()
        rejected_text = await client.post(
            f"/api/v1/groups/{group_id}/messages",
            json={
                "client_message_id": str(client_message_id),
                "message_type": "text",
                "text": "违规文本",
            },
            headers=_headers(),
        )
        assert rejected_text.status_code == 422, rejected_text.text
        error = rejected_text.json()["error"]
        assert error["code"] == "CONTENT_REJECTED"
        assert "修改" in error["message"]
        assert await _count(session, ChatMessage, ChatMessage.sender_user_id == sender_id) == 0

        rejected_image = await client.post(
            f"/api/v1/groups/{group_id}/images",
            files={"file": ("moderation.png", VALID_PAYMENT_PROOF_PNG, "image/png")},
            headers=_headers(),
        )
        assert rejected_image.status_code == 422, rejected_image.text
        assert rejected_image.json()["error"]["code"] == "CONTENT_REJECTED"
        assert "更换" in rejected_image.json()["error"]["message"]
        assert await _count(session, StoredFile) == 0

        records = list(
            (
                await session.scalars(
                    select(ChatModerationRecord).order_by(ChatModerationRecord.target_type)
                )
            ).all()
        )
        assert [record.target_type for record in records] == ["image", "message"]
        message_record = next(record for record in records if record.target_type == "message")
        image_record = next(record for record in records if record.target_type == "image")
        assert message_record.verdict == "risky"
        assert message_record.label == 20001
        assert message_record.client_message_id == client_message_id
        assert message_record.file_id is None
        assert message_record.provider == "fake"
        assert image_record.verdict == "review"
        assert image_record.label == 20002
        assert image_record.client_message_id is None
        assert image_record.file_id is None
        assert fake.openids == [OPENID, OPENID]


async def test_unavailable_provider_returns_503_without_persistence(tmp_path) -> None:
    provider = FakeContentSecurityProvider(
        error=ContentSecurityUnavailableError("upstream unavailable")
    )
    async with _api(tmp_path, provider=provider) as (client, session, data, _fake, _holder):
        group_id = data["group"].id
        sender_id = data["sender"].id

        text_response = await client.post(
            f"/api/v1/groups/{group_id}/messages",
            json={
                "client_message_id": str(uuid4()),
                "message_type": "text",
                "text": "待审核文本",
            },
            headers=_headers(),
        )
        assert text_response.status_code == 503, text_response.text
        assert text_response.json()["error"]["code"] == "CONTENT_SECURITY_UNAVAILABLE"
        assert await _count(session, ChatMessage, ChatMessage.sender_user_id == sender_id) == 0

        image_response = await client.post(
            f"/api/v1/groups/{group_id}/images",
            files={"file": ("moderation.png", VALID_PAYMENT_PROOF_PNG, "image/png")},
            headers=_headers(),
        )
        assert image_response.status_code == 503, image_response.text
        assert image_response.json()["error"]["code"] == "CONTENT_SECURITY_UNAVAILABLE"
        assert await _count(session, StoredFile) == 0

        records = list((await session.scalars(select(ChatModerationRecord))).all())
        assert len(records) == 2
        assert {record.verdict for record in records} == {"unavailable"}
        assert all(record.label is None for record in records)


async def test_disabled_provider_sends_text_and_image(tmp_path) -> None:
    async with _api(tmp_path, provider=DisabledContentSecurityProvider()) as (
        client,
        session,
        data,
        _fake,
        _holder,
    ):
        group_id = data["group"].id

        text_response = await client.post(
            f"/api/v1/groups/{group_id}/messages",
            json={
                "client_message_id": str(uuid4()),
                "message_type": "text",
                "text": "开发环境消息",
            },
            headers=_headers(),
        )
        assert text_response.status_code == 201, text_response.text

        upload = await client.post(
            f"/api/v1/groups/{group_id}/images",
            files={"file": ("moderation.png", VALID_PAYMENT_PROOF_PNG, "image/png")},
            headers=_headers(),
        )
        assert upload.status_code == 201, upload.text
        file_id = upload.json()["data"]["file_id"]
        image_message = await client.post(
            f"/api/v1/groups/{group_id}/messages",
            json={
                "client_message_id": str(uuid4()),
                "message_type": "image",
                "image_file_id": file_id,
            },
            headers=_headers(),
        )
        assert image_message.status_code == 201, image_message.text

        assert await _count(session, ChatMessage) == 2
        assert await _count(session, StoredFile) == 1
        assert await _count(session, ChatModerationRecord) == 0


def _callback_signature(
    *,
    timestamp: str = "1700000000",
    nonce: str = "callback-nonce",
) -> str:
    parts = sorted([CALLBACK_TOKEN, timestamp, nonce])
    return hashlib.sha1("".join(parts).encode("utf-8")).hexdigest()


def _media_check_xml(*, trace_id: str, suggest: str, label: int = 100, errcode: int = 0) -> bytes:
    detail = f'{{"strategy":"content_model","errcode":0,"suggest":"{suggest}","label":{label}}}'
    return (
        "<xml>"
        "<ToUserName><![CDATA[gh_test]]></ToUserName>"
        "<FromUserName><![CDATA[openid-not-logged]]></FromUserName>"
        "<CreateTime>1700000000</CreateTime>"
        "<MsgType><![CDATA[event]]></MsgType>"
        "<Event><![CDATA[wxa_media_check]]></Event>"
        f"<trace_id><![CDATA[{trace_id}]]></trace_id>"
        f"<detail><![CDATA[{detail}]]></detail>"
        f"<errcode>{errcode}</errcode>"
        "</xml>"
    ).encode()


async def _post_media_check(client: AsyncClient, **kwargs: Any) -> Any:
    timestamp = "1700000000"
    nonce = "callback-nonce"
    return await client.post(
        "/api/v1/chat/wechat/media-check",
        params={
            "signature": _callback_signature(timestamp=timestamp, nonce=nonce),
            "timestamp": timestamp,
            "nonce": nonce,
        },
        content=_media_check_xml(**kwargs),
        headers={"Content-Type": "application/xml"},
    )


async def _upload_and_send_pending(
    client: AsyncClient,
    *,
    group_id: UUID,
    provider: AsyncFakeContentSecurityProvider,
) -> tuple[dict[str, Any], dict[str, Any]]:
    upload = await client.post(
        f"/api/v1/groups/{group_id}/images",
        files={"file": ("async.png", VALID_PAYMENT_PROOF_PNG, "image/png")},
        headers=_headers(),
    )
    assert upload.status_code == 201, upload.text
    upload_data = upload.json()["data"]
    assert upload_data["moderation_status"] == "pending"
    assert upload_data["trace_id"] == provider.trace_id
    sent = await client.post(
        f"/api/v1/groups/{group_id}/messages",
        json={
            "client_message_id": str(uuid4()),
            "message_type": "image",
            "image_file_id": upload_data["file_id"],
        },
        headers=_headers(),
    )
    assert sent.status_code == 201, sent.text
    assert sent.json()["data"]["moderation_status"] == "pending"
    assert sent.json()["data"]["image_url"] is None
    return upload_data, sent.json()["data"]


async def test_async_image_pending_then_callback_approves(tmp_path) -> None:
    provider = AsyncFakeContentSecurityProvider(trace_id="trace-approved-1")
    async with _api(tmp_path, provider=provider) as (client, session, data, fake, holder):
        async_holder = fake
        assert isinstance(async_holder, AsyncFakeContentSecurityProvider)
        group_id = data["group"].id
        upload_data, message = await _upload_and_send_pending(
            client,
            group_id=group_id,
            provider=async_holder,
        )
        assert async_holder.async_calls[0][1] == OPENID
        media_url = async_holder.async_calls[0][0]
        assert "/api/v1/chat/media/" in media_url and "token=" in media_url

        fetch = await client.get(media_url)
        assert fetch.status_code == 200
        assert fetch.content == VALID_PAYMENT_PROOF_PNG

        holder["context"] = holder["receiver"]
        receiver_list = await client.get(f"/api/v1/groups/{group_id}/messages")
        assert receiver_list.status_code == 200
        assert receiver_list.json()["data"]["items"] == []

        holder["context"] = holder["sender"]
        sender_list = await client.get(f"/api/v1/groups/{group_id}/messages")
        sender_item = sender_list.json()["data"]["items"][0]
        assert sender_item["message_id"] == message["message_id"]
        assert sender_item["moderation_status"] == "pending"
        assert sender_item["image_url"] is None

        callback = await _post_media_check(
            client,
            trace_id="trace-approved-1",
            suggest="pass",
        )
        assert callback.status_code == 200, callback.text
        assert callback.text == "success"
        check = await session.scalar(
            select(ChatMediaCheck).where(ChatMediaCheck.trace_id == "trace-approved-1")
        )
        assert check is not None
        assert check.status == "approved"
        assert check.message_id == UUID(message["message_id"])
        assert check.file_id == UUID(upload_data["file_id"])

        holder["context"] = holder["receiver"]
        approved_list = await client.get(f"/api/v1/groups/{group_id}/messages")
        approved_item = approved_list.json()["data"]["items"][0]
        assert approved_item["moderation_status"] == "approved"
        assert approved_item["image_url"]
        download = await client.get(approved_item["image_url"])
        assert download.status_code == 200

        duplicate = await _post_media_check(
            client,
            trace_id="trace-approved-1",
            suggest="pass",
        )
        assert duplicate.status_code == 200
        assert duplicate.text == "success"
        assert await _count(session, ChatModerationRecord) == 0


async def test_async_image_callback_rejects_visible_only_to_sender(tmp_path) -> None:
    provider = AsyncFakeContentSecurityProvider(trace_id="trace-risky-1")
    async with _api(tmp_path, provider=provider) as (client, session, data, fake, holder):
        group_id = data["group"].id
        upload_data, message = await _upload_and_send_pending(
            client,
            group_id=group_id,
            provider=fake,
        )
        callback = await _post_media_check(
            client,
            trace_id="trace-risky-1",
            suggest="risky",
            label=20002,
        )
        assert callback.status_code == 200
        assert callback.text == "success"

        holder["context"] = holder["receiver"]
        receiver_list = await client.get(f"/api/v1/groups/{group_id}/messages")
        assert receiver_list.json()["data"]["items"] == []

        holder["context"] = holder["sender"]
        sender_list = await client.get(f"/api/v1/groups/{group_id}/messages")
        rejected_item = sender_list.json()["data"]["items"][0]
        assert rejected_item["message_id"] == message["message_id"]
        assert rejected_item["moderation_status"] == "rejected"
        assert rejected_item["image_url"] is None

        retry = await client.post(
            f"/api/v1/groups/{group_id}/messages",
            json={
                "client_message_id": str(uuid4()),
                "message_type": "image",
                "image_file_id": upload_data["file_id"],
            },
            headers=_headers(),
        )
        assert retry.status_code == 422
        assert retry.json()["error"]["code"] == "CONTENT_REJECTED"

        records = list((await session.scalars(select(ChatModerationRecord))).all())
        assert len(records) == 1
        assert records[0].target_type == "image"
        assert records[0].verdict == "risky"
        assert records[0].label == 20002
        assert records[0].provider == "wechat"
        assert records[0].file_id == UUID(upload_data["file_id"])


async def test_async_upload_failure_cleans_up_file_and_check(tmp_path) -> None:
    provider = AsyncFakeContentSecurityProvider(
        async_error=ContentSecurityUnavailableError("wechat unavailable")
    )
    async with _api(tmp_path, provider=provider) as (client, session, data, _fake, _holder):
        upload = await client.post(
            f"/api/v1/groups/{data['group'].id}/images",
            files={"file": ("async.png", VALID_PAYMENT_PROOF_PNG, "image/png")},
            headers=_headers(),
        )
        assert upload.status_code == 503, upload.text
        assert upload.json()["error"]["code"] == "CONTENT_SECURITY_UNAVAILABLE"
        assert await _count(session, StoredFile) == 0
        assert await _count(session, ChatMediaCheck) == 0
        assert [path for path in (tmp_path / "files").rglob("*") if path.is_file()] == []


async def test_send_image_without_media_check_is_rejected(tmp_path) -> None:
    async with _api(tmp_path, provider=DisabledContentSecurityProvider()) as (
        client,
        session,
        data,
        _fake,
        _holder,
    ):
        group_id = data["group"].id
        upload = await client.post(
            f"/api/v1/groups/{group_id}/images",
            files={"file": ("local.png", VALID_PAYMENT_PROOF_PNG, "image/png")},
            headers=_headers(),
        )
        assert upload.status_code == 201, upload.text
        file_id = upload.json()["data"]["file_id"]
        assert upload.json()["data"]["moderation_status"] == "approved"
        await session.execute(delete(ChatMediaCheck).where(ChatMediaCheck.file_id == UUID(file_id)))
        await session.commit()
        response = await client.post(
            f"/api/v1/groups/{group_id}/messages",
            json={
                "client_message_id": str(uuid4()),
                "message_type": "image",
                "image_file_id": file_id,
            },
            headers=_headers(),
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"
        assert "安全上传" in response.json()["error"]["message"]


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    import struct

    return struct.pack(">I", len(data)) + kind + data + b"\x00\x00\x00\x00"


def _large_valid_png(total_size: int) -> bytes:
    header = _png_chunk(
        b"IHDR",
        b"\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00",
    )
    footer = _png_chunk(b"IDAT", b"\x00") + _png_chunk(b"IEND", b"")
    signature = b"\x89PNG\r\n\x1a\n"
    filler_length = total_size - len(signature) - len(header) - len(footer) - 12
    return signature + header + _png_chunk(b"tEXt", b"x" * filler_length) + footer


async def test_sync_upload_accepts_images_above_one_megabyte(tmp_path) -> None:
    content = _large_valid_png(5 * 1024 * 1024 - 8)
    assert 1024 * 1024 < len(content) <= 5 * 1024 * 1024
    async with _api(tmp_path, provider=DisabledContentSecurityProvider()) as (
        client,
        _session,
        data,
        _fake,
        _holder,
    ):
        group_id = data["group"].id
        upload = await client.post(
            f"/api/v1/groups/{group_id}/images",
            files={"file": ("large.png", content, "image/png")},
            headers=_headers(),
        )
        assert upload.status_code == 201, upload.text
        payload = upload.json()["data"]
        assert payload["size_bytes"] == len(content)
        assert payload["moderation_status"] == "approved"
        sent = await client.post(
            f"/api/v1/groups/{group_id}/messages",
            json={
                "client_message_id": str(uuid4()),
                "message_type": "image",
                "image_file_id": payload["file_id"],
            },
            headers=_headers(),
        )
        assert sent.status_code == 201, sent.text
        assert sent.json()["data"]["image_url"]
