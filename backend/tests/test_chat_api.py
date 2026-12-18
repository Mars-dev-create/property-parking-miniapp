from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import (
    AuthenticatedSessionContext,
    get_authenticated_session,
)
from app.api.v1.chat import (
    get_chat_content_security_provider,
    get_chat_file_storage,
    get_chat_token_manager,
)
from app.dev.build_h5_e2e_fixtures import VALID_PAYMENT_PROOF_PNG
from app.domains.chat.moderation import DisabledContentSecurityProvider
from app.domains.chat.security import ChatTokenManager
from app.domains.identity.repository import ScopeGrant
from app.infrastructure.database import get_session
from app.infrastructure.file_storage import FileStorage
from app.infrastructure.rate_limit import NoopRateLimiter, get_rate_limiter
from app.main import create_app
from app.models.chat import ChatMessage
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

TEST_TOKEN_KEY = SecretStr("chat-api-test-token-key-at-least-32-bytes")


def _context(
    *,
    user_id: UUID,
    tenant_id: UUID,
    community_id: UUID,
    member_id: UUID,
) -> AuthenticatedSessionContext:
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
        member_ids=(member_id,),
        role_codes=("OWNER",),
        permissions=frozenset(),
        permission_member_ids={},
        permission_resource_scopes={},
    )
    return AuthenticatedSessionContext(session_record=session_record, grant=grant)


async def _seed(session: AsyncSession) -> dict[str, Any]:
    owner_role = await session.scalar(
        select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
    )
    assert owner_role is not None

    def user(nickname: str) -> UserProfile:
        return UserProfile(
            id=uuid4(),
            wechat_openid_hash=uuid4().hex + uuid4().hex,
            wechat_openid_ciphertext=b"test-openid",
            nickname=nickname,
            status="active",
        )

    user_a = user("张三")
    user_b = user("李四")
    outsider = user("王五")
    other_tenant_user = user("赵六")
    session.add_all([user_a, user_b, outsider, other_tenant_user])
    await session.flush()

    tenant = Tenant(
        id=uuid4(),
        name="测试物业",
        owner_user_id=user_a.id,
        status="active",
    )
    tenant_b = Tenant(
        id=uuid4(),
        name="其他物业",
        owner_user_id=other_tenant_user.id,
        status="active",
    )
    session.add_all([tenant, tenant_b])
    await session.flush()

    community = Community(
        id=uuid4(),
        tenant_id=tenant.id,
        name="测试小区",
        status="active",
        timezone="Asia/Shanghai",
    )
    other_community = Community(
        id=uuid4(),
        tenant_id=tenant.id,
        name="其他小区",
        status="active",
        timezone="Asia/Shanghai",
    )
    foreign_community = Community(
        id=uuid4(),
        tenant_id=tenant_b.id,
        name="外部小区",
        status="active",
        timezone="Asia/Shanghai",
    )
    session.add_all([community, other_community, foreign_community])
    await session.flush()

    def group(name: str, status: str, primary_community_id: UUID) -> Group:
        return Group(
            id=uuid4(),
            tenant_id=tenant.id,
            primary_community_id=primary_community_id,
            name=name,
            created_by_user_id=user_a.id,
            status=status,
            default_role_id=owner_role.id,
        )

    active_group = group("活跃群", "active", community.id)
    inactive_group = group("停用群", "inactive", community.id)
    archived_group = group("归档群", "archived", community.id)
    other_scope_group = group("别的小区群", "active", other_community.id)
    foreign_group = Group(
        id=uuid4(),
        tenant_id=tenant_b.id,
        primary_community_id=foreign_community.id,
        name="外部群",
        created_by_user_id=other_tenant_user.id,
        status="active",
        default_role_id=owner_role.id,
    )
    session.add_all(
        [
            active_group,
            inactive_group,
            archived_group,
            other_scope_group,
            foreign_group,
        ]
    )
    await session.flush()

    def member(user_id: UUID, group_id: UUID) -> GroupMember:
        return GroupMember(
            id=uuid4(),
            tenant_id=tenant.id,
            group_id=group_id,
            user_id=user_id,
            role_id=owner_role.id,
            data_scope_type="COMMUNITY_SET",
            data_scope_json={},
            status="active",
        )

    memberships = [
        member(user_a.id, active_group.id),
        member(user_b.id, active_group.id),
        member(user_a.id, inactive_group.id),
        member(user_a.id, archived_group.id),
        member(user_a.id, other_scope_group.id),
    ]
    session.add_all(memberships)
    session.add(
        GroupMember(
            id=uuid4(),
            tenant_id=tenant_b.id,
            group_id=foreign_group.id,
            user_id=other_tenant_user.id,
            role_id=owner_role.id,
            data_scope_type="COMMUNITY_SET",
            data_scope_json={},
            status="active",
        )
    )
    await session.flush()
    return {
        "tenant": tenant,
        "community": community,
        "active_group": active_group,
        "inactive_group": inactive_group,
        "archived_group": archived_group,
        "other_scope_group": other_scope_group,
        "foreign_group": foreign_group,
        "user_a": user_a,
        "user_b": user_b,
        "outsider": outsider,
        "memberships": {(m.user_id, m.group_id): m for m in memberships},
        "other_tenant_user": other_tenant_user,
    }


def _headers(idempotency_key: UUID | None = None) -> dict[str, str]:
    return {"Idempotency-Key": str(idempotency_key or uuid4())}


async def test_chat_api_closed_loop(tmp_path) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for chat API integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            session = AsyncSession(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                data = await _seed(session)
                tenant = data["tenant"]
                community = data["community"]
                group = data["active_group"]
                user_a = data["user_a"]
                user_b = data["user_b"]
                outsider = data["outsider"]
                memberships = data["memberships"]
                manager = ChatTokenManager(secret_key=TEST_TOKEN_KEY)
                storage = FileStorage(tmp_path / "files")
                holder: dict[str, AuthenticatedSessionContext] = {
                    "context": _context(
                        user_id=user_a.id,
                        tenant_id=tenant.id,
                        community_id=community.id,
                        member_id=memberships[(user_a.id, group.id)].id,
                    )
                }

                app = create_app()

                async def session_override():
                    yield session

                def auth_override() -> AuthenticatedSessionContext:
                    return holder["context"]

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_authenticated_session] = auth_override
                app.dependency_overrides[get_chat_token_manager] = lambda: manager
                app.dependency_overrides[get_chat_file_storage] = lambda: storage
                app.dependency_overrides[get_chat_content_security_provider] = lambda: (
                    DisabledContentSecurityProvider()
                )
                app.dependency_overrides[get_rate_limiter] = lambda: NoopRateLimiter()

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    status_response = await client.get("/api/v1/chat/status")
                    assert status_response.status_code == 200
                    assert status_response.json()["data"] == {
                        "enabled": True,
                        "transport": "local",
                        "max_text_length": 2000,
                        "max_image_bytes": 5 * 1024 * 1024,
                    }

                    client_message_id = uuid4()
                    key = uuid4()
                    body = {
                        "client_message_id": str(client_message_id),
                        "message_type": "text",
                        "text": "hello",
                    }
                    sent = await client.post(
                        f"/api/v1/groups/{group.id}/messages",
                        json=body,
                        headers=_headers(key),
                    )
                    assert sent.status_code == 201, sent.text
                    message = sent.json()["data"]
                    assert message["text"] == "hello"
                    assert message["sender_name"] == "张三"
                    assert message["message_type"] == "text"

                    replayed = await client.post(
                        f"/api/v1/groups/{group.id}/messages",
                        json=body,
                        headers=_headers(key),
                    )
                    assert replayed.status_code == 201
                    assert replayed.json()["data"]["message_id"] == message["message_id"]

                    changed = await client.post(
                        f"/api/v1/groups/{group.id}/messages",
                        json={**body, "text": "changed"},
                        headers=_headers(key),
                    )
                    assert changed.status_code == 409

                    same_client_message = await client.post(
                        f"/api/v1/groups/{group.id}/messages",
                        json=body,
                        headers=_headers(),
                    )
                    assert same_client_message.status_code == 201
                    assert same_client_message.json()["data"]["message_id"] == message["message_id"]

                    too_long = await client.post(
                        f"/api/v1/groups/{group.id}/messages",
                        json={
                            "client_message_id": str(uuid4()),
                            "message_type": "text",
                            "text": "a" * 2001,
                        },
                        headers=_headers(),
                    )
                    assert too_long.status_code == 422
                    assert too_long.json()["error"]["code"] == "VALIDATION_ERROR"

                    # Pagination: newest first, two per page, next cursor continues.
                    for index in range(3):
                        page_message = await client.post(
                            f"/api/v1/groups/{group.id}/messages",
                            json={
                                "client_message_id": str(uuid4()),
                                "message_type": "text",
                                "text": f"page-{index}",
                            },
                            headers=_headers(),
                        )
                        assert page_message.status_code == 201
                    first_page = await client.get(
                        f"/api/v1/groups/{group.id}/messages",
                        params={"page_size": 2},
                    )
                    assert first_page.status_code == 200
                    first_data = first_page.json()["data"]
                    assert len(first_data["items"]) == 2
                    assert first_data["has_more"] is True
                    assert first_data["next_cursor"]
                    second_page = await client.get(
                        f"/api/v1/groups/{group.id}/messages",
                        params={"page_size": 2, "cursor": first_data["next_cursor"]},
                    )
                    assert second_page.status_code == 200
                    second_data = second_page.json()["data"]
                    first_ids = {item["message_id"] for item in first_data["items"]}
                    second_ids = {item["message_id"] for item in second_data["items"]}
                    assert first_ids.isdisjoint(second_ids)

                    # Unread: B sees A's messages, marks the latest one read, count drops.
                    holder["context"] = _context(
                        user_id=user_b.id,
                        tenant_id=tenant.id,
                        community_id=community.id,
                        member_id=memberships[(user_b.id, group.id)].id,
                    )
                    room_before = await client.get(f"/api/v1/groups/{group.id}/chat")
                    assert room_before.status_code == 200
                    assert room_before.json()["data"]["unread_count"] >= 1
                    latest_id = first_data["items"][0]["message_id"]
                    marked = await client.post(
                        f"/api/v1/groups/{group.id}/read",
                        json={"last_message_id": latest_id},
                    )
                    assert marked.status_code == 200, marked.text
                    assert marked.json()["data"]["unread_count"] == 0
                    room_after = await client.get(f"/api/v1/groups/{group.id}/chat")
                    assert room_after.json()["data"]["unread_count"] == 0

                    conversations = await client.get("/api/v1/chat/conversations")
                    assert conversations.status_code == 200
                    conversation = next(
                        item
                        for item in conversations.json()["data"]["items"]
                        if item["group_id"] == str(group.id)
                    )
                    assert conversation["can_send"] is True
                    assert conversation["last_message"]["message_type"] == "text"
                    assert all(
                        item["group_id"] != str(data["archived_group"].id)
                        for item in conversations.json()["data"]["items"]
                    )

                    # Non-member, cross-community and foreign tenant all look like 404.
                    holder["context"] = _context(
                        user_id=outsider.id,
                        tenant_id=tenant.id,
                        community_id=community.id,
                        member_id=uuid4(),
                    )
                    outsider_room = await client.get(f"/api/v1/groups/{group.id}/chat")
                    assert outsider_room.status_code == 404
                    outsider_send = await client.post(
                        f"/api/v1/groups/{group.id}/messages",
                        json={
                            "client_message_id": str(uuid4()),
                            "message_type": "text",
                            "text": "nope",
                        },
                        headers=_headers(),
                    )
                    assert outsider_send.status_code == 404

                    holder["context"] = _context(
                        user_id=user_a.id,
                        tenant_id=tenant.id,
                        community_id=community.id,
                        member_id=memberships[(user_a.id, group.id)].id,
                    )
                    wrong_community = await client.get(
                        f"/api/v1/groups/{data['other_scope_group'].id}/chat"
                    )
                    assert wrong_community.status_code == 404
                    archived = await client.get(f"/api/v1/groups/{data['archived_group'].id}/chat")
                    assert archived.status_code == 404
                    archived_send = await client.post(
                        f"/api/v1/groups/{data['archived_group'].id}/messages",
                        json={
                            "client_message_id": str(uuid4()),
                            "message_type": "text",
                            "text": "archived",
                        },
                        headers=_headers(),
                    )
                    assert archived_send.status_code == 404
                    foreign = await client.get(f"/api/v1/groups/{data['foreign_group'].id}/chat")
                    assert foreign.status_code == 404

                    inactive = await client.get(f"/api/v1/groups/{data['inactive_group'].id}/chat")
                    assert inactive.status_code == 200
                    inactive_data = inactive.json()["data"]
                    assert inactive_data["can_send"] is False
                    assert inactive_data["read_only"] is True
                    inactive_send = await client.post(
                        f"/api/v1/groups/{data['inactive_group'].id}/messages",
                        json={
                            "client_message_id": str(uuid4()),
                            "message_type": "text",
                            "text": "read only",
                        },
                        headers=_headers(),
                    )
                    assert inactive_send.status_code == 403
                    assert inactive_send.json()["error"]["code"] == "CHAT_READ_ONLY"

                    # Image upload, signed download and cross-user misuse.
                    upload = await client.post(
                        f"/api/v1/groups/{group.id}/images",
                        files={"file": ("chat.png", VALID_PAYMENT_PROOF_PNG, "image/png")},
                        headers=_headers(),
                    )
                    assert upload.status_code == 201, upload.text
                    upload_data = upload.json()["data"]
                    assert upload_data["content_type"] == "image/png"
                    upload_replay = await client.post(
                        f"/api/v1/groups/{group.id}/images",
                        files={"file": ("chat.png", VALID_PAYMENT_PROOF_PNG, "image/png")},
                        headers={"Idempotency-Key": upload.request.headers["Idempotency-Key"]},
                    )
                    assert upload_replay.json()["data"]["file_id"] == upload_data["file_id"]

                    oversize_upload = await client.post(
                        f"/api/v1/groups/{group.id}/images",
                        files={
                            "file": (
                                "too-large.png",
                                b"\x89PNG\r\n\x1a\n" + b"x" * (5 * 1024 * 1024),
                                "image/png",
                            )
                        },
                        headers=_headers(),
                    )
                    assert oversize_upload.status_code == 413
                    assert "5MB" in oversize_upload.json()["error"]["message"]

                    image_message = await client.post(
                        f"/api/v1/groups/{group.id}/messages",
                        json={
                            "client_message_id": str(uuid4()),
                            "message_type": "image",
                            "image_file_id": upload_data["file_id"],
                        },
                        headers=_headers(),
                    )
                    assert image_message.status_code == 201, image_message.text
                    image_url = image_message.json()["data"]["image_url"]
                    assert image_url and "token=" in image_url
                    download = await client.get(image_url)
                    assert download.status_code == 200
                    assert download.content == VALID_PAYMENT_PROOF_PNG
                    bad_token_url = image_url.rsplit("=", maxsplit=1)[0] + "=tampered"
                    rejected = await client.get(bad_token_url)
                    assert rejected.status_code == 403

                    holder["context"] = _context(
                        user_id=user_b.id,
                        tenant_id=tenant.id,
                        community_id=community.id,
                        member_id=memberships[(user_b.id, group.id)].id,
                    )
                    foreign_image_send = await client.post(
                        f"/api/v1/groups/{group.id}/messages",
                        json={
                            "client_message_id": str(uuid4()),
                            "message_type": "image",
                            "image_file_id": upload_data["file_id"],
                        },
                        headers=_headers(),
                    )
                    assert foreign_image_send.status_code == 403

                    # Report is idempotent per message and reporter.
                    report = await client.post(
                        f"/api/v1/groups/{group.id}/messages/{message['message_id']}/report",
                        json={"reason": "垃圾信息"},
                    )
                    assert report.status_code == 200, report.text
                    report_data = report.json()["data"]
                    assert report_data["status"] == "pending"
                    report_again = await client.post(
                        f"/api/v1/groups/{group.id}/messages/{message['message_id']}/report",
                        json={"reason": "重复举报"},
                    )
                    assert report_again.status_code == 200
                    assert report_again.json()["data"]["report_id"] == report_data["report_id"]

                    ticket = await client.post("/api/v1/chat/ws-ticket")
                    assert ticket.status_code == 200
                    ticket_data = ticket.json()["data"]
                    assert ticket_data["ws_path"] == "/api/v1/chat/ws"
                    claims = manager.verify_ws_ticket(ticket_data["ticket"])
                    assert claims.user_id == user_b.id

                stored = await session.scalar(
                    select(ChatMessage).where(ChatMessage.id == UUID(message["message_id"]))
                )
                assert stored is not None
            finally:
                await session.close()
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
