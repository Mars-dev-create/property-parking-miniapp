import os
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.domains.governance.outbox_worker import LocalOutboxProjector
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.infrastructure.database import get_session
from app.infrastructure.wechat import get_wechat_auth_provider
from app.main import create_app
from app.models.audit_outbox import OutboxEvent
from app.models.identity_organization import Community, Tenant
from app.models.notifications import Notification
from app.models.profile import UserSettings


class NotificationFakeProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"notification-api-{code}",
            unionid=None,
            session_key=SecretStr("notification-api-provider-session-key"),
        )


def login_payload(code: str) -> dict[str, object]:
    return {
        "code": code,
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-04T03:30:00+00:00",
        },
    }


async def login(client: AsyncClient, code: str) -> tuple[UUID, dict[str, str]]:
    response = await client.post("/api/v1/auth/wechat/login", json=login_payload(code))
    assert response.status_code == 200
    data = response.json()["data"]
    return UUID(data["user"]["id"]), {"Authorization": f"Bearer {data['access_token']}"}


def outbox_event(
    *,
    tenant_id: UUID,
    community_id: UUID,
    actor_user_id: UUID,
    event_type: str,
    aggregate_type: str,
    aggregate_id: UUID,
    payload: dict[str, object],
) -> OutboxEvent:
    return OutboxEvent(
        tenant_id=tenant_id,
        community_id=community_id,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        payload_json=payload,
        headers_json={"actor_user_id": str(actor_user_id), "request_id": uuid4().hex},
        dedup_key=uuid4().hex,
        status="pending",
        available_at=datetime.now(UTC),
    )


@pytest.mark.anyio
async def test_notification_feed_projection_isolated_and_idempotent() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for notification API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("notification-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("notification-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("notification-session-hash-key-at-least-32-bytes")
    )
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                app = create_app()

                async def session_override():
                    async with AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    ) as session:
                        yield session

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_wechat_auth_provider] = NotificationFakeProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    unauthenticated = await client.get("/api/v1/notifications")
                    assert unauthenticated.status_code == 401
                    first_user_id, first_headers = await login(client, "first")
                    second_user_id, second_headers = await login(client, "second")
                    tenant_id = uuid4()
                    community_id = uuid4()
                    projection_events = [
                        outbox_event(
                            tenant_id=tenant_id,
                            community_id=community_id,
                            actor_user_id=first_user_id,
                            event_type="property_bill.issued",
                            aggregate_type="property_fee_bill",
                            aggregate_id=(bill_id := uuid4()),
                            payload={"bill_id": str(bill_id)},
                        ),
                        outbox_event(
                            tenant_id=tenant_id,
                            community_id=community_id,
                            actor_user_id=second_user_id,
                            event_type="group_member.updated",
                            aggregate_type="group_member",
                            aggregate_id=(membership_id := uuid4()),
                            payload={
                                "user_id": str(first_user_id),
                                "membership_id": str(membership_id),
                            },
                        ),
                        outbox_event(
                            tenant_id=tenant_id,
                            community_id=community_id,
                            actor_user_id=first_user_id,
                            event_type="data_import.completed",
                            aggregate_type="data_import",
                            aggregate_id=(import_id := uuid4()),
                            payload={"import_id": str(import_id)},
                        ),
                        outbox_event(
                            tenant_id=tenant_id,
                            community_id=community_id,
                            actor_user_id=second_user_id,
                            event_type="parking_bill.issued",
                            aggregate_type="parking_fee_bill",
                            aggregate_id=(second_bill_id := uuid4()),
                            payload={"bill_id": str(second_bill_id)},
                        ),
                    ]

                    async with (
                        AsyncSession(
                            bind=connection,
                            expire_on_commit=False,
                            join_transaction_mode="create_savepoint",
                        ) as session,
                        session.begin(),
                    ):
                        tenant = Tenant(
                            id=tenant_id,
                            name="消息验收物业",
                            owner_user_id=first_user_id,
                            status="active",
                        )
                        session.add(tenant)
                        await session.flush()
                        session.add(
                            Community(
                                id=community_id,
                                tenant_id=tenant_id,
                                name="消息验收小区",
                                status="active",
                            )
                        )
                        await session.flush()
                        session.add(
                            UserSettings(
                                user_id=second_user_id,
                                in_app_notifications_enabled=False,
                                wechat_notifications_enabled=False,
                            )
                        )
                        session.add_all(projection_events)
                        await session.flush()
                        projector = LocalOutboxProjector()
                        for event in projection_events:
                            await projector.project(session, event, now=now)
                        await projector.project(session, projection_events[0], now=now)

                    assert (
                        await connection.scalar(select(func.count()).select_from(Notification)) == 4
                    )

                    first_list = await client.get("/api/v1/notifications", headers=first_headers)
                    assert first_list.status_code == 200
                    first_data = first_list.json()["data"]
                    assert len(first_data["items"]) == 3
                    assert first_data["next_cursor"] is None
                    assert first_data["has_more"] is False
                    assert {item["notification_type"] for item in first_data["items"]} == {
                        "system",
                        "payment",
                        "team",
                    }
                    assert {item["community_name"] for item in first_data["items"]} == {
                        "消息验收小区"
                    }
                    first_page = await client.get(
                        "/api/v1/notifications?page_size=1",
                        headers=first_headers,
                    )
                    assert first_page.status_code == 200
                    first_page_data = first_page.json()["data"]
                    assert len(first_page_data["items"]) == 1
                    assert first_page_data["has_more"] is True
                    assert first_page_data["next_cursor"] is not None
                    second_page = await client.get(
                        "/api/v1/notifications",
                        headers=first_headers,
                        params={
                            "page_size": 1,
                            "cursor": first_page_data["next_cursor"],
                        },
                    )
                    assert second_page.status_code == 200
                    assert len(second_page.json()["data"]["items"]) == 1
                    assert (
                        second_page.json()["data"]["items"][0]["notification_id"]
                        != first_page_data["items"][0]["notification_id"]
                    )
                    invalid_type = await client.get(
                        "/api/v1/notifications?type=unknown",
                        headers=first_headers,
                    )
                    assert invalid_type.status_code == 400
                    assert invalid_type.json()["error"]["code"] == "VALIDATION_ERROR"
                    payment_item = next(
                        item
                        for item in first_data["items"]
                        if item["notification_type"] == "payment"
                    )
                    assert payment_item["business_type"] == "property_fee_bill"
                    assert payment_item["business_id"] == str(bill_id)
                    assert payment_item["target"] == {
                        "route": "/pages/building/index",
                        "label": "查看房产与费用",
                    }

                    unread = await client.get(
                        "/api/v1/notifications/unread-count",
                        headers=first_headers,
                    )
                    assert unread.status_code == 200
                    assert unread.json()["data"]["count"] == 3

                    payment_list = await client.get(
                        "/api/v1/notifications?type=payment",
                        headers=first_headers,
                    )
                    assert payment_list.status_code == 200
                    assert len(payment_list.json()["data"]["items"]) == 1

                    first_read = await client.post(
                        f"/api/v1/notifications/{payment_item['notification_id']}/read",
                        headers=first_headers,
                    )
                    assert first_read.status_code == 200
                    assert first_read.json()["data"]["idempotent_replay"] is False
                    replay_read = await client.post(
                        f"/api/v1/notifications/{payment_item['notification_id']}/read",
                        headers=first_headers,
                    )
                    assert replay_read.status_code == 200
                    assert replay_read.json()["data"]["idempotent_replay"] is True

                    cross_user = await client.post(
                        f"/api/v1/notifications/{payment_item['notification_id']}/read",
                        headers=second_headers,
                    )
                    assert cross_user.status_code == 404

                    team_read_all = await client.post(
                        "/api/v1/notifications/read-all?type=team",
                        headers=first_headers,
                    )
                    assert team_read_all.status_code == 200
                    assert team_read_all.json()["data"]["updated_count"] == 1
                    replay_read_all = await client.post(
                        "/api/v1/notifications/read-all?type=team",
                        headers=first_headers,
                    )
                    assert replay_read_all.status_code == 200
                    assert replay_read_all.json()["data"]["updated_count"] == 0

                    remaining = await client.get(
                        "/api/v1/notifications/unread-count",
                        headers=first_headers,
                    )
                    assert remaining.json()["data"]["count"] == 1
                    suppressed = await client.get(
                        "/api/v1/notifications",
                        headers=second_headers,
                    )
                    assert suppressed.status_code == 200
                    assert suppressed.json()["data"]["items"] == []
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
