import json
import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.infrastructure.database import get_session
from app.infrastructure.wechat import get_wechat_auth_provider
from app.main import create_app


class AvailableScopesFakeProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"available-scopes-{code}",
            unionid=None,
            session_key=SecretStr("available-scopes-provider-session-key"),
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


@pytest.mark.anyio
async def test_available_scopes_follow_active_membership_data_scope() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for available scope checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("available-scopes-identity-hash-key-32-bytes"),
        encryption_key=SecretStr("available-scopes-encryption-key-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("available-scopes-session-hash-key-32-bytes")
    )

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
                app.dependency_overrides[get_wechat_auth_provider] = AvailableScopesFakeProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    assert (await client.get("/api/v1/auth/session/scopes")).status_code == 401

                    login = await client.post(
                        "/api/v1/auth/wechat/login",
                        json=login_payload("member"),
                    )
                    assert login.status_code == 200
                    login_data = login.json()["data"]
                    user_id = login_data["user"]["id"]
                    auth_headers = {"Authorization": f"Bearer {login_data['access_token']}"}

                    tenant_id = uuid4()
                    self_community_id = uuid4()
                    selected_community_id = uuid4()
                    uncovered_community_id = uuid4()
                    self_group_id = uuid4()
                    selected_group_id = uuid4()
                    self_building_id = uuid4()
                    self_unit_id = uuid4()
                    self_floor_id = uuid4()
                    self_room_id = uuid4()
                    owner_role_id = await connection.scalar(
                        text("SELECT id FROM roles WHERE code = 'OWNER' AND is_system")
                    )
                    clerk_role_id = await connection.scalar(
                        text("SELECT id FROM roles WHERE code = 'CLERK' AND is_system")
                    )
                    assert owner_role_id is not None
                    assert clerk_role_id is not None

                    await connection.execute(
                        text(
                            """
                            INSERT INTO tenants (id, name, owner_user_id, status)
                            VALUES (:tenant_id, '甲物业', :user_id, 'active')
                            """
                        ),
                        {"tenant_id": tenant_id, "user_id": user_id},
                    )
                    for community_id, name in (
                        (self_community_id, "一号小区"),
                        (selected_community_id, "二号小区"),
                        (uncovered_community_id, "三号小区"),
                    ):
                        await connection.execute(
                            text(
                                """
                                INSERT INTO communities (id, tenant_id, name, status)
                                VALUES (:community_id, :tenant_id, :name, 'active')
                                """
                            ),
                            {
                                "community_id": community_id,
                                "tenant_id": tenant_id,
                                "name": name,
                            },
                        )

                    await connection.execute(
                        text(
                            """
                            INSERT INTO buildings (
                                id, tenant_id, community_id, name, unit_count,
                                highest_floor, start_floor, rooms_per_floor, status
                            ) VALUES (
                                :building_id, :tenant_id, :community_id, '自有楼栋',
                                1, 1, 1, 1, 'active'
                            )
                            """
                        ),
                        {
                            "building_id": self_building_id,
                            "tenant_id": tenant_id,
                            "community_id": self_community_id,
                        },
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO building_units (
                                id, tenant_id, community_id, building_id,
                                unit_no, name, sort_order, status
                            ) VALUES (
                                :unit_id, :tenant_id, :community_id, :building_id,
                                1, '1单元', 1, 'active'
                            )
                            """
                        ),
                        {
                            "unit_id": self_unit_id,
                            "tenant_id": tenant_id,
                            "community_id": self_community_id,
                            "building_id": self_building_id,
                        },
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO building_floors (
                                id, tenant_id, community_id, building_id, unit_id,
                                floor_no, floor_label, usage, sort_order, status
                            ) VALUES (
                                :floor_id, :tenant_id, :community_id, :building_id, :unit_id,
                                1, '1层', 'residential', 1, 'active'
                            )
                            """
                        ),
                        {
                            "floor_id": self_floor_id,
                            "tenant_id": tenant_id,
                            "community_id": self_community_id,
                            "building_id": self_building_id,
                            "unit_id": self_unit_id,
                        },
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO rooms (
                                id, tenant_id, community_id, building_id, unit_id,
                                floor_no, room_no, display_name, position_order, status
                            ) VALUES (
                                :room_id, :tenant_id, :community_id, :building_id, :unit_id,
                                1, '101', '1-101', 1, 'active'
                            )
                            """
                        ),
                        {
                            "room_id": self_room_id,
                            "tenant_id": tenant_id,
                            "community_id": self_community_id,
                            "building_id": self_building_id,
                            "unit_id": self_unit_id,
                        },
                    )

                    await connection.execute(
                        text(
                            """
                            INSERT INTO groups (
                                id, tenant_id, primary_community_id, name, status
                            ) VALUES (
                                :group_id, :tenant_id, :community_id, '一号小区文员组', 'active'
                            )
                            """
                        ),
                        {
                            "group_id": self_group_id,
                            "tenant_id": tenant_id,
                            "community_id": self_community_id,
                        },
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO groups (
                                id, tenant_id, primary_community_id, name, status
                            ) VALUES (
                                :group_id, :tenant_id, :community_id, '指定小区负责人组', 'active'
                            )
                            """
                        ),
                        {
                            "group_id": selected_group_id,
                            "tenant_id": tenant_id,
                            "community_id": selected_community_id,
                        },
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO group_members (
                                id, tenant_id, group_id, user_id, role_id,
                                data_scope_type, data_scope_json, status
                            ) VALUES (
                                :id, :tenant_id, :group_id, :user_id, :role_id,
                                'SELF', CAST(:data_scope_json AS jsonb), 'active'
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": tenant_id,
                            "group_id": self_group_id,
                            "user_id": user_id,
                            "role_id": clerk_role_id,
                            "data_scope_json": json.dumps({"room_ids": [str(self_room_id)]}),
                        },
                    )
                    await connection.execute(
                        text(
                            """
                            INSERT INTO group_members (
                                id, tenant_id, group_id, user_id, role_id,
                                data_scope_type, data_scope_json, status
                            ) VALUES (
                                :id, :tenant_id, :group_id, :user_id, :role_id,
                                'COMMUNITY_SET', CAST(:data_scope_json AS jsonb), 'active'
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": tenant_id,
                            "group_id": selected_group_id,
                            "user_id": user_id,
                            "role_id": owner_role_id,
                            "data_scope_json": json.dumps(
                                {"community_ids": [str(selected_community_id)]}
                            ),
                        },
                    )

                    membership_count_before = await connection.scalar(
                        text("SELECT count(*) FROM group_members")
                    )
                    first = await client.get(
                        "/api/v1/auth/session/scopes",
                        headers=auth_headers,
                    )
                    second = await client.get(
                        "/api/v1/auth/session/scopes",
                        headers=auth_headers,
                    )
                    assert first.status_code == 200
                    assert second.status_code == 200
                    assert first.json()["data"] == second.json()["data"]
                    assert (
                        await connection.scalar(text("SELECT count(*) FROM group_members"))
                        == membership_count_before
                    )

                    available = first.json()["data"]
                    assert [item["community_name"] for item in available] == [
                        "一号小区",
                        "二号小区",
                    ]
                    assert available[0]["role_codes"] == ["CLERK"]
                    assert "building.read" in available[0]["permissions"]
                    assert "member.manage" not in available[0]["permissions"]
                    assert available[1]["role_codes"] == ["OWNER"]
                    assert len(available[1]["permissions"]) == 20
                    assert "property_fee.record" in available[1]["permissions"]
                    assert str(uncovered_community_id) not in {
                        item["community_id"] for item in available
                    }

                    selected_self = await client.post(
                        "/api/v1/auth/session/scope",
                        headers=auth_headers,
                        json={
                            "tenant_id": str(tenant_id),
                            "community_id": str(self_community_id),
                        },
                    )
                    assert selected_self.status_code == 200
                    assert selected_self.json()["data"]["community_id"] == str(self_community_id)

                    denied = await client.post(
                        "/api/v1/auth/session/scope",
                        headers=auth_headers,
                        json={
                            "tenant_id": str(tenant_id),
                            "community_id": str(uncovered_community_id),
                        },
                    )
                    assert denied.status_code == 403

                    empty_login = await client.post(
                        "/api/v1/auth/wechat/login",
                        json=login_payload("no-membership"),
                    )
                    empty_headers = {
                        "Authorization": (f"Bearer {empty_login.json()['data']['access_token']}")
                    }
                    empty = await client.get(
                        "/api/v1/auth/session/scopes",
                        headers=empty_headers,
                    )
                    assert empty.status_code == 200
                    assert empty.json()["data"] == []
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
