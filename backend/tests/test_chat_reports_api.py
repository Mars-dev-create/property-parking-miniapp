from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import AuthenticatedSessionContext, get_authenticated_session
from app.api.v1.chat import get_chat_repository
from app.domains.chat.moderation import DisabledContentSecurityProvider
from app.domains.chat.postgres_repository import PostgresChatRepository
from app.domains.chat.security import ChatTokenManager
from app.domains.identity.repository import ScopeGrant
from app.domains.subscriptions.schemas import CurrentEntitlementsData, EffectiveEntitlementData
from app.infrastructure.database import get_session
from app.infrastructure.file_storage import FileStorage
from app.main import create_app
from app.models.chat import ChatMessage, ChatReport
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

TEST_TOKEN_KEY = SecretStr("chat-reports-test-token-key-at-least-32-bytes")
LONG_TEXT = "这是一条用于举报预览的超长消息" * 10


def _entitlements(*, tenant_id: UUID, enabled: bool = True) -> CurrentEntitlementsData:
    return CurrentEntitlementsData(
        subscription_id=uuid4(),
        tenant_id=tenant_id,
        plan_code="PROFESSIONAL",
        subscription_status="active",
        access_mode="full",
        access_ends_at=datetime.now(UTC) + timedelta(days=30),
        entitlements=[
            EffectiveEntitlementData(
                code="custom_rbac.enabled",
                name="自定义角色",
                description="自定义角色与权限",
                kind="boolean",
                value=True,
                available=enabled,
                write_allowed=enabled,
            )
        ],
    )


def _context(
    *,
    user_id: UUID,
    tenant_id: UUID,
    community_id: UUID,
    member_id: UUID,
    permissions: frozenset[str] = frozenset({"member.manage"}),
    entitlements: CurrentEntitlementsData | None = None,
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
        permissions=permissions,
        permission_member_ids={code: member_id for code in permissions},
        permission_resource_scopes={},
    )
    return AuthenticatedSessionContext(
        session_record=session_record,
        grant=grant,
        entitlements=entitlements,
    )


async def _seed(session: AsyncSession) -> dict[str, Any]:
    owner_role = await session.scalar(
        select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
    )
    assert owner_role is not None

    def user(nickname: str) -> UserProfile:
        return UserProfile(
            id=uuid4(),
            wechat_openid_hash=uuid4().hex + uuid4().hex,
            wechat_openid_ciphertext=b"reports-openid",
            nickname=nickname,
            status="active",
        )

    reporter = user("举报人张三")
    manager = user("管理员李四")
    outsider = user("非成员王五")
    foreign_owner = user("外部物业赵六")
    session.add_all([reporter, manager, outsider, foreign_owner])
    await session.flush()

    tenant = Tenant(id=uuid4(), name="举报测试物业", owner_user_id=manager.id, status="active")
    foreign_tenant = Tenant(
        id=uuid4(), name="外部物业", owner_user_id=foreign_owner.id, status="active"
    )
    session.add_all([tenant, foreign_tenant])
    await session.flush()

    community = Community(id=uuid4(), tenant_id=tenant.id, name="举报测试小区", status="active")
    other_community = Community(id=uuid4(), tenant_id=tenant.id, name="其他小区", status="active")
    foreign_community = Community(
        id=uuid4(), tenant_id=foreign_tenant.id, name="外部小区", status="active"
    )
    session.add_all([community, other_community, foreign_community])
    await session.flush()

    group = Group(
        id=uuid4(),
        tenant_id=tenant.id,
        primary_community_id=community.id,
        name="举报测试群",
        created_by_user_id=manager.id,
        status="active",
        default_role_id=owner_role.id,
    )
    other_scope_group = Group(
        id=uuid4(),
        tenant_id=tenant.id,
        primary_community_id=other_community.id,
        name="其他小区群",
        created_by_user_id=manager.id,
        status="active",
        default_role_id=owner_role.id,
    )
    foreign_group = Group(
        id=uuid4(),
        tenant_id=foreign_tenant.id,
        primary_community_id=foreign_community.id,
        name="外部群",
        created_by_user_id=foreign_owner.id,
        status="active",
        default_role_id=owner_role.id,
    )
    session.add_all([group, other_scope_group, foreign_group])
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

    reporter_member = member(reporter.id, group.id)
    manager_member = member(manager.id, group.id)
    session.add_all([reporter_member, manager_member, member(outsider.id, group.id)])
    await session.flush()

    file = StoredFile(
        id=uuid4(),
        tenant_id=tenant.id,
        community_id=community.id,
        object_key=f"{tenant.id}/{community.id}/chat_image/{uuid4()}.png",
        original_name="report.png",
        purpose="chat_image",
        content_type="image/png",
        size_bytes=68,
        sha256=(uuid4().hex + uuid4().hex)[:64],
        scan_status="clean",
        uploaded_by_member_id=reporter_member.id,
        status="active",
    )
    session.add(file)
    await session.flush()

    text_message = ChatMessage(
        id=uuid4(),
        tenant_id=tenant.id,
        community_id=community.id,
        group_id=group.id,
        sender_user_id=outsider.id,
        client_message_id=uuid4(),
        message_type="text",
        text_content=LONG_TEXT,
        moderation_status="approved",
        created_at=datetime.now(UTC) - timedelta(minutes=5),
    )
    image_message = ChatMessage(
        id=uuid4(),
        tenant_id=tenant.id,
        community_id=community.id,
        group_id=group.id,
        sender_user_id=outsider.id,
        client_message_id=uuid4(),
        message_type="image",
        image_file_id=file.id,
        moderation_status="approved",
        created_at=datetime.now(UTC) - timedelta(minutes=4),
    )
    session.add_all([text_message, image_message])
    await session.flush()

    text_report = ChatReport(
        id=uuid4(),
        tenant_id=tenant.id,
        community_id=community.id,
        group_id=group.id,
        message_id=text_message.id,
        reporter_user_id=reporter.id,
        reason="广告骚扰",
        status="pending",
        created_at=datetime.now(UTC) - timedelta(minutes=3),
    )
    image_report = ChatReport(
        id=uuid4(),
        tenant_id=tenant.id,
        community_id=community.id,
        group_id=group.id,
        message_id=image_message.id,
        reporter_user_id=reporter.id,
        reason="不雅图片",
        status="pending",
        created_at=datetime.now(UTC) - timedelta(minutes=2),
    )
    session.add_all([text_report, image_report])
    await session.commit()
    return {
        "tenant": tenant,
        "community": community,
        "group": group,
        "other_scope_group": other_scope_group,
        "foreign_group": foreign_group,
        "reporter": reporter,
        "manager": manager,
        "outsider": outsider,
        "manager_member": manager_member,
        "text_message": text_message,
        "image_message": image_message,
        "text_report": text_report,
        "image_report": image_report,
        "file": file,
    }


@asynccontextmanager
async def _api(
    tmp_path,
) -> AsyncIterator[tuple[AsyncClient, AsyncSession, dict[str, Any], dict[str, Any]]]:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for chat report integration checks")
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
        holder: dict[str, Any] = {
            "context": _context(
                user_id=data["manager"].id,
                tenant_id=data["tenant"].id,
                community_id=data["community"].id,
                member_id=data["manager_member"].id,
                entitlements=_entitlements(tenant_id=data["tenant"].id),
            )
        }
        storage = FileStorage(tmp_path / "files")
        token_manager = ChatTokenManager(secret_key=TEST_TOKEN_KEY)

        async def no_openid(_: UUID) -> str | None:
            return None

        def repository() -> PostgresChatRepository:
            return PostgresChatRepository(
                session,
                storage=storage,
                token_manager=token_manager,
                image_url_prefix="/api/v1/chat/images",
                media_url_prefix="/api/v1/chat/media",
                content_security=DisabledContentSecurityProvider(),
                openid_resolver=no_openid,
            )

        app = create_app()

        async def session_override():
            yield session

        def auth_override() -> AuthenticatedSessionContext:
            return holder["context"]

        app.dependency_overrides[get_session] = session_override
        app.dependency_overrides[get_authenticated_session] = auth_override
        app.dependency_overrides[get_chat_repository] = repository

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            yield client, session, data, holder
    finally:
        await session.close()
        await outer_transaction.rollback()
        await engine.dispose()


def _reports_url(group_id: UUID) -> str:
    return f"/api/v1/groups/{group_id}/reports"


async def test_reports_require_member_manage_and_custom_rbac(tmp_path) -> None:
    async with _api(tmp_path) as (client, _session, data, holder):
        group_id = data["group"].id
        holder["context"] = _context(
            user_id=data["manager"].id,
            tenant_id=data["tenant"].id,
            community_id=data["community"].id,
            member_id=data["manager_member"].id,
            permissions=frozenset(),
            entitlements=_entitlements(tenant_id=data["tenant"].id),
        )
        missing_permission: Any = await client.get(_reports_url(group_id))
        assert missing_permission.status_code == 403
        assert missing_permission.json()["error"]["code"] == "PERMISSION_DENIED"

        holder["context"] = _context(
            user_id=data["manager"].id,
            tenant_id=data["tenant"].id,
            community_id=data["community"].id,
            member_id=data["manager_member"].id,
        )
        missing_entitlement: Any = await client.get(_reports_url(group_id))
        assert missing_entitlement.status_code == 403
        assert missing_entitlement.json()["error"]["code"] == "ENTITLEMENT_REQUIRED"

        holder["context"] = _context(
            user_id=data["manager"].id,
            tenant_id=data["tenant"].id,
            community_id=data["community"].id,
            member_id=data["manager_member"].id,
            entitlements=_entitlements(tenant_id=data["tenant"].id, enabled=False),
        )
        disabled_entitlement: Any = await client.get(_reports_url(group_id))
        assert disabled_entitlement.status_code == 403
        assert disabled_entitlement.json()["error"]["code"] == "ENTITLEMENT_REQUIRED"


async def test_reports_list_preview_and_status_filter(tmp_path) -> None:
    async with _api(tmp_path) as (client, _session, data, _holder):
        response: Any = await client.get(_reports_url(data["group"].id), params={"page_size": 20})
        assert response.status_code == 200, response.text
        payload = response.json()["data"]
        assert payload["has_more"] is False
        assert len(payload["items"]) == 2
        by_message = {item["message_id"]: item for item in payload["items"]}

        text_item = by_message[str(data["text_message"].id)]
        assert text_item["report_id"] == str(data["text_report"].id)
        assert text_item["reporter_user_id"] == str(data["reporter"].id)
        assert text_item["reporter_name"] == "举报人张三"
        assert text_item["reason"] == "广告骚扰"
        assert text_item["status"] == "pending"
        assert text_item["message"] == {
            "type": "text",
            "preview": LONG_TEXT[:80],
        }
        assert LONG_TEXT[:81] not in response.text
        assert "text_content" not in text_item

        image_item = by_message[str(data["image_message"].id)]
        assert image_item["message"] == {"type": "image", "preview": "[图片]"}
        assert "image_url" not in image_item["message"]

        empty: Any = await client.get(
            _reports_url(data["group"].id),
            params={"status": "handled"},
        )
        assert empty.status_code == 200
        assert empty.json()["data"]["items"] == []


async def test_reports_scope_isolation_returns_404(tmp_path) -> None:
    async with _api(tmp_path) as (client, _session, data, _holder):
        foreign: Any = await client.get(_reports_url(data["foreign_group"].id))
        assert foreign.status_code == 404
        other_community: Any = await client.get(_reports_url(data["other_scope_group"].id))
        assert other_community.status_code == 404
        foreign_report: Any = await client.post(
            f"{_reports_url(data['foreign_group'].id)}/{data['text_report'].id}/actions/resolve",
            json={"action": "hide"},
        )
        assert foreign_report.status_code == 404


async def test_resolve_hide_and_dismiss_are_idempotent(tmp_path) -> None:
    async with _api(tmp_path) as (client, session, data, _holder):
        group_id = data["group"].id
        hide = await client.post(
            f"{_reports_url(group_id)}/{data['text_report'].id}/actions/resolve",
            json={"action": "hide", "reason": "确认违规"},
        )
        assert hide.status_code == 200, hide.text
        assert hide.json()["data"] == {
            "report_id": str(data["text_report"].id),
            "message_id": str(data["text_message"].id),
            "status": "handled",
        }
        hidden_message = await session.get(ChatMessage, data["text_message"].id)
        assert hidden_message is not None
        assert hidden_message.deleted_at is not None
        text_report = await session.get(ChatReport, data["text_report"].id)
        assert text_report is not None
        assert text_report.status == "handled"
        assert text_report.handled_by_user_id == data["manager"].id
        assert text_report.handled_at is not None

        hidden_again = await client.post(
            f"{_reports_url(group_id)}/{data['text_report'].id}/actions/resolve",
            json={"action": "hide"},
        )
        assert hidden_again.status_code == 200
        assert hidden_again.json()["data"]["status"] == "handled"

        dismiss = await client.post(
            f"{_reports_url(group_id)}/{data['image_report'].id}/actions/resolve",
            json={"action": "dismiss"},
        )
        assert dismiss.status_code == 200, dismiss.text
        assert dismiss.json()["data"]["status"] == "dismissed"
        image_message = await session.get(ChatMessage, data["image_message"].id)
        assert image_message is not None
        assert image_message.deleted_at is None

        dismissed_again = await client.post(
            f"{_reports_url(group_id)}/{data['image_report'].id}/actions/resolve",
            json={"action": "dismiss"},
        )
        assert dismissed_again.status_code == 200
        assert dismissed_again.json()["data"]["status"] == "dismissed"

        handled_list: Any = await client.get(
            _reports_url(group_id),
            params={"status": "handled"},
        )
        assert [item["report_id"] for item in handled_list.json()["data"]["items"]] == [
            str(data["text_report"].id)
        ]


async def test_resolve_unknown_report_returns_404(tmp_path) -> None:
    async with _api(tmp_path) as (client, _session, data, _holder):
        response: Any = await client.post(
            f"{_reports_url(data['group'].id)}/{uuid4()}/actions/resolve",
            json={"action": "hide"},
        )
        assert response.status_code == 404
