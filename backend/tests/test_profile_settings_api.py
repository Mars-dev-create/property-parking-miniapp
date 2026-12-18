import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.api.v1.billing import get_file_storage
from app.dev.build_h5_e2e_fixtures import VALID_AVATAR_JPEG, VALID_PAYMENT_PROOF_PNG
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.infrastructure.database import get_session
from app.infrastructure.file_storage import FileStorage
from app.infrastructure.wechat import get_wechat_auth_provider
from app.main import create_app


class ProfileFakeProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"profile-api-{code}",
            unionid=None,
            session_key=SecretStr("profile-api-provider-session-key"),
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


async def login(client: AsyncClient, code: str) -> tuple[UUID, dict[str, str], str]:
    response = await client.post("/api/v1/auth/wechat/login", json=login_payload(code))
    assert response.status_code == 200
    data = response.json()["data"]
    return (
        UUID(data["user"]["id"]),
        {"Authorization": f"Bearer {data['access_token']}"},
        data["refresh_token"],
    )


async def create_scope_fixture(
    connection,
    *,
    user_id: UUID,
) -> tuple[UUID, UUID, UUID]:
    owner_role_id = await connection.scalar(
        text("SELECT id FROM roles WHERE code = 'OWNER' AND is_system")
    )
    assert owner_role_id is not None
    tenant_id = uuid4()
    first_community_id = uuid4()
    second_community_id = uuid4()
    group_id = uuid4()
    await connection.execute(
        text(
            "INSERT INTO tenants (id, name, owner_user_id, status) "
            "VALUES (:id, '资料测试物业', :user_id, 'active')"
        ),
        {"id": tenant_id, "user_id": user_id},
    )
    for community_id, name in (
        (first_community_id, "资料测试一号小区"),
        (second_community_id, "资料测试二号小区"),
    ):
        await connection.execute(
            text(
                "INSERT INTO communities (id, tenant_id, name, city_code, status) "
                "VALUES (:id, :tenant_id, :name, '110000', 'active')"
            ),
            {"id": community_id, "tenant_id": tenant_id, "name": name},
        )
    await connection.execute(
        text(
            "INSERT INTO groups "
            "(id, tenant_id, primary_community_id, name, status) "
            "VALUES (:id, :tenant_id, :community_id, '资料测试负责人组', 'active')"
        ),
        {
            "id": group_id,
            "tenant_id": tenant_id,
            "community_id": first_community_id,
        },
    )
    await connection.execute(
        text(
            "INSERT INTO group_members "
            "(id, tenant_id, group_id, user_id, role_id, data_scope_type, status) "
            "VALUES (:id, :tenant_id, :group_id, :user_id, :role_id, "
            "'TENANT_ALL', 'active')"
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "group_id": group_id,
            "user_id": user_id,
            "role_id": owner_role_id,
        },
    )
    tenant_group_id = uuid4()
    await connection.execute(
        text(
            "INSERT INTO groups "
            "(id, tenant_id, primary_community_id, name, status) "
            "VALUES (:id, :tenant_id, NULL, '资料测试全域组', 'active')"
        ),
        {"id": tenant_group_id, "tenant_id": tenant_id},
    )
    await connection.execute(
        text(
            "INSERT INTO group_members "
            "(id, tenant_id, group_id, user_id, role_id, data_scope_type, status) "
            "VALUES (:id, :tenant_id, :group_id, :user_id, :role_id, "
            "'TENANT_ALL', 'active')"
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "group_id": tenant_group_id,
            "user_id": user_id,
            "role_id": owner_role_id,
        },
    )
    return tenant_id, first_community_id, second_community_id


async def bind_scope(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    tenant_id: UUID,
    community_id: UUID,
) -> None:
    response = await client.post(
        "/api/v1/auth/session/scope",
        headers=headers,
        json={"tenant_id": str(tenant_id), "community_id": str(community_id)},
    )
    assert response.status_code == 200


def governed_headers(headers: dict[str, str]) -> dict[str, str]:
    return {**headers, "Idempotency-Key": str(uuid4())}


@pytest.mark.anyio
async def test_profile_settings_avatar_cache_semantics_and_security(tmp_path: Path) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for profile API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("profile-api-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("profile-api-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("profile-api-session-hash-key-at-least-32-bytes")
    )
    storage = FileStorage(tmp_path / "files")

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
                app.dependency_overrides[get_wechat_auth_provider] = ProfileFakeProvider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager
                app.dependency_overrides[get_file_storage] = lambda: storage

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    user_id, headers, refresh_token = await login(client, "owner")
                    tenant_id, first_community_id, second_community_id = await create_scope_fixture(
                        connection, user_id=user_id
                    )
                    await bind_scope(
                        client,
                        headers,
                        tenant_id=tenant_id,
                        community_id=first_community_id,
                    )

                    profile = await client.get("/api/v1/profile", headers=headers)
                    assert profile.status_code == 200
                    assert profile.json()["data"] == {
                        "user_id": str(user_id),
                        "nickname": None,
                        "city_code": None,
                        "avatar_file_id": None,
                        "default_scope": None,
                        "version": 1,
                    }

                    profile_groups = await client.get("/api/v1/profile/groups", headers=headers)
                    assert profile_groups.status_code == 200
                    memberships = {
                        item["group_name"]: item for item in profile_groups.json()["data"]
                    }
                    assert set(memberships) == {"资料测试负责人组", "资料测试全域组"}
                    membership = memberships["资料测试负责人组"]
                    assert membership["group_name"] == "资料测试负责人组"
                    assert membership["community_id"] == str(first_community_id)
                    assert membership["role_code"] == "OWNER"
                    assert membership["role_name"] == "负责人"
                    assert membership["data_scope_type"] == "TENANT_ALL"
                    assert membership["is_owner_group"] is True
                    tenant_membership = memberships["资料测试全域组"]
                    assert tenant_membership["community_id"] == str(first_community_id)
                    assert tenant_membership["community_name"] == "资料测试一号小区"
                    assert tenant_membership["role_code"] == "OWNER"
                    assert tenant_membership["is_owner_group"] is True

                    await bind_scope(
                        client,
                        headers,
                        tenant_id=tenant_id,
                        community_id=second_community_id,
                    )
                    second_scope_groups = await client.get(
                        "/api/v1/profile/groups", headers=headers
                    )
                    assert second_scope_groups.status_code == 200
                    assert [item["group_name"] for item in second_scope_groups.json()["data"]] == [
                        "资料测试全域组"
                    ]
                    assert second_scope_groups.json()["data"][0]["community_id"] == str(
                        second_community_id
                    )
                    await bind_scope(
                        client,
                        headers,
                        tenant_id=tenant_id,
                        community_id=first_community_id,
                    )

                    access_summary = await client.get(
                        "/api/v1/profile/access-summary", headers=headers
                    )
                    assert access_summary.status_code == 200
                    access_data = access_summary.json()["data"]
                    assert access_data["roles"] == [{"code": "OWNER", "name": "负责人"}]
                    assert access_data["plan"] is None
                    assert access_data["can_manage_roles"] is False
                    permission_by_code = {item["code"]: item for item in access_data["permissions"]}
                    assert permission_by_code["building.read"]["granted"] is True
                    assert (
                        permission_by_code["building.read"]["entitlement_code"]
                        == "building.enabled"
                    )
                    assert permission_by_code["building.read"]["entitlement_available"] is False
                    assert permission_by_code["room_feature.read"]["category"] == ("楼栋与户号")

                    updated = await client.patch(
                        "/api/v1/profile",
                        headers=governed_headers(headers),
                        json={
                            "version": 1,
                            "nickname": "  锦云  负责人 ",
                            "city_code": "110000",
                            "default_scope": {
                                "tenant_id": str(tenant_id),
                                "community_id": str(second_community_id),
                            },
                        },
                    )
                    assert updated.status_code == 200
                    updated_data = updated.json()["data"]
                    assert updated_data["nickname"] == "锦云 负责人"
                    assert updated_data["default_scope"]["community_name"] == "资料测试二号小区"
                    assert updated_data["version"] == 2

                    hostile_nickname = "<img src=x onerror=window.__xss=1> ' OR 1=1 --"
                    hostile = await client.patch(
                        "/api/v1/profile",
                        headers=governed_headers(headers),
                        json={"version": 2, "nickname": hostile_nickname},
                    )
                    assert hostile.status_code == 200
                    assert hostile.json()["data"]["nickname"] == hostile_nickname
                    hostile_read = await client.get("/api/v1/profile", headers=headers)
                    assert hostile_read.status_code == 200
                    assert hostile_read.json()["data"]["nickname"] == hostile_nickname

                    _, unscoped_headers, _ = await login(client, "unscoped-reader")
                    unscoped_profile = await client.get("/api/v1/profile", headers=unscoped_headers)
                    assert unscoped_profile.status_code == 200
                    assert unscoped_profile.json()["data"]["default_scope"] is None
                    unscoped_groups = await client.get(
                        "/api/v1/profile/groups", headers=unscoped_headers
                    )
                    assert unscoped_groups.status_code == 403
                    unscoped_access = await client.get(
                        "/api/v1/profile/access-summary", headers=unscoped_headers
                    )
                    assert unscoped_access.status_code == 403

                    current_session = await client.get("/api/v1/auth/session", headers=headers)
                    assert current_session.status_code == 200
                    assert current_session.json()["data"]["community_id"] == str(first_community_id)

                    stale = await client.patch(
                        "/api/v1/profile",
                        headers=governed_headers(headers),
                        json={"version": 2, "nickname": "旧版本名称"},
                    )
                    assert stale.status_code == 409
                    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"

                    malicious = await client.patch(
                        "/api/v1/profile",
                        headers=governed_headers(headers),
                        json={"version": 3, "role": "OWNER", "tenant_id": str(uuid4())},
                    )
                    assert malicious.status_code == 400
                    assert malicious.json()["error"]["code"] == "VALIDATION_ERROR"

                    unavailable_scope = await client.patch(
                        "/api/v1/profile",
                        headers=governed_headers(headers),
                        json={
                            "version": 3,
                            "default_scope": {
                                "tenant_id": str(tenant_id),
                                "community_id": str(uuid4()),
                            },
                        },
                    )
                    assert unavailable_scope.status_code == 422
                    assert unavailable_scope.json()["error"]["code"] == ("BUSINESS_RULE_VIOLATION")

                    jpeg_content = VALID_AVATAR_JPEG
                    avatar = await client.post(
                        "/api/v1/profile/avatar",
                        headers=governed_headers(headers),
                        files={"file": ("avatar.jpg", jpeg_content, "image/jpeg")},
                    )
                    assert avatar.status_code == 201
                    avatar_data = avatar.json()["data"]
                    assert avatar_data["content_type"] == "image/jpeg"
                    assert avatar_data["profile_version"] == 4
                    first_avatar_id = avatar_data["file_id"]

                    avatar_content = await client.get(
                        "/api/v1/profile/avatar/content", headers=headers
                    )
                    assert avatar_content.status_code == 200
                    assert avatar_content.content == jpeg_content

                    wrong_mime = await client.post(
                        "/api/v1/profile/avatar",
                        headers=governed_headers(headers),
                        files={"file": ("avatar.jpg", jpeg_content, "image/png")},
                    )
                    assert wrong_mime.status_code == 422
                    assert wrong_mime.json()["error"]["code"] == "BUSINESS_RULE_VIOLATION"

                    too_large = await client.post(
                        "/api/v1/profile/avatar",
                        headers=governed_headers(headers),
                        files={
                            "file": (
                                "avatar.png",
                                b"\x89PNG\r\n\x1a\n" + b"x" * (5 * 1024 * 1024),
                                "image/png",
                            )
                        },
                    )
                    assert too_large.status_code == 422

                    png_content = VALID_PAYMENT_PROOF_PNG
                    replacement = await client.post(
                        "/api/v1/profile/avatar",
                        headers=governed_headers(headers),
                        files={"file": ("avatar.png", png_content, "image/png")},
                    )
                    assert replacement.status_code == 201
                    assert replacement.json()["data"]["file_id"] != first_avatar_id
                    old_binding = (
                        await connection.execute(
                            text(
                                "SELECT fb.status, fb.ended_reason, f.expires_at "
                                "FROM file_bindings fb JOIN files f ON f.id = fb.file_id "
                                "WHERE fb.file_id = :file_id"
                            ),
                            {"file_id": UUID(first_avatar_id)},
                        )
                    ).one()
                    assert old_binding.status == "inactive"
                    assert old_binding.ended_reason == "用户上传新头像"
                    assert old_binding.expires_at is not None

                    settings = await client.get("/api/v1/settings", headers=headers)
                    assert settings.status_code == 200
                    assert settings.json()["data"] == {
                        "in_app_notifications_enabled": True,
                        "wechat_notifications_enabled": False,
                        "version": 1,
                    }
                    saved_settings = await client.put(
                        "/api/v1/settings",
                        headers=governed_headers(headers),
                        json={
                            "version": 1,
                            "in_app_notifications_enabled": True,
                            "wechat_notifications_enabled": True,
                        },
                    )
                    assert saved_settings.status_code == 200
                    assert saved_settings.json()["data"]["version"] == 2

                    stale_settings = await client.put(
                        "/api/v1/settings",
                        headers=governed_headers(headers),
                        json={
                            "version": 1,
                            "in_app_notifications_enabled": False,
                            "wechat_notifications_enabled": False,
                        },
                    )
                    assert stale_settings.status_code == 409
                    assert stale_settings.json()["error"]["code"] == "VERSION_CONFLICT"

                    second_user_id, second_headers, _ = await login(client, "other")
                    second_tenant, second_first, _ = await create_scope_fixture(
                        connection, user_id=second_user_id
                    )
                    await bind_scope(
                        client,
                        second_headers,
                        tenant_id=second_tenant,
                        community_id=second_first,
                    )
                    other_avatar = await client.get(
                        "/api/v1/profile/avatar/content", headers=second_headers
                    )
                    assert other_avatar.status_code == 404

                    logout = await client.post("/api/v1/auth/logout", headers=headers)
                    assert logout.status_code == 200
                    assert (await client.get("/api/v1/profile", headers=headers)).status_code == 401
                    refresh = await client.post(
                        "/api/v1/auth/refresh",
                        json={"refresh_token": refresh_token},
                    )
                    assert refresh.status_code == 401

                    settings_row = (
                        await connection.execute(
                            text(
                                "SELECT in_app_notifications_enabled, "
                                "wechat_notifications_enabled, version "
                                "FROM user_settings WHERE user_id = :user_id"
                            ),
                            {"user_id": user_id},
                        )
                    ).one()
                    assert settings_row == (True, True, 2)
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM audit_logs "
                                "WHERE actor_user_id = :user_id "
                                "AND action IN ('profile.update', 'profile.avatar.update', "
                                "'profile.settings.update')"
                            ),
                            {"user_id": user_id},
                        )
                        == 5
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM outbox_events "
                                "WHERE aggregate_id = :user_id "
                                "AND event_type IN ('profile.updated', 'profile.avatar_updated', "
                                "'profile.settings_updated')"
                            ),
                            {"user_id": user_id},
                        )
                        == 5
                    )
                    assert datetime.now(UTC).tzinfo is not None
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
