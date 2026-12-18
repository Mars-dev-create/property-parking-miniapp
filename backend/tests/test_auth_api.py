import os
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.infrastructure.database import get_session
from app.infrastructure.wechat import (
    DevelopmentWechatAuthProvider,
    UnavailableWechatAuthProvider,
    get_wechat_auth_provider,
)
from app.main import create_app


class FakeWechatProvider:
    def __init__(self) -> None:
        self.codes: list[str] = []

    async def exchange_code(self, code: str) -> WechatIdentity:
        self.codes.append(code)
        return WechatIdentity(
            openid="fake-openid-auth-api",
            unionid="fake-unionid-auth-api",
            session_key=SecretStr("fake-provider-session-key"),
        )


def valid_payload(code: str = "wx-code-once") -> dict[str, object]:
    return {
        "code": code,
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-04T02:00:00+00:00",
        },
    }


@pytest.mark.anyio
async def test_wechat_login_is_atomic_reusable_and_default_deny() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for auth API integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("auth-api-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("auth-api-identity-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("auth-api-session-hash-key-at-least-32-bytes")
    )
    provider = FakeWechatProvider()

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
                app.dependency_overrides[get_wechat_auth_provider] = lambda: provider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    first = await client.post("/api/v1/auth/wechat/login", json=valid_payload())
                    assert first.status_code == 200
                    first_data = first.json()["data"]
                    assert first_data["user"]["requires_onboarding"] is True
                    assert first_data["access_token"] != first_data["refresh_token"]

                    second = await client.post(
                        "/api/v1/auth/wechat/login",
                        json=valid_payload("wx-code-twice"),
                    )
                    assert second.status_code == 200
                    second_data = second.json()["data"]
                    assert second_data["user"]["id"] == first_data["user"]["id"]
                    assert second_data["access_token"] != first_data["access_token"]

                    user_id = UUID(first_data["user"]["id"])
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM user_profiles WHERE id = :user_id"),
                            {"user_id": user_id},
                        )
                        == 1
                    )
                    consent_count = await connection.scalar(
                        text("SELECT count(*) FROM privacy_consents WHERE user_id = :user_id"),
                        {"user_id": user_id},
                    )
                    assert consent_count == 1
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM sessions WHERE user_id = :user_id"),
                            {"user_id": user_id},
                        )
                        == 2
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM sessions "
                                "WHERE user_id = :user_id "
                                "AND tenant_id IS NULL AND community_id IS NULL"
                            ),
                            {"user_id": user_id},
                        )
                        == 2
                    )
                    raw_access = first_data["access_token"]
                    stored_hash = await connection.scalar(
                        text(
                            "SELECT access_token_hash FROM sessions "
                            "WHERE user_id = :user_id ORDER BY created_at LIMIT 1"
                        ),
                        {"user_id": user_id},
                    )
                    assert stored_hash != raw_access

                    invalid = valid_payload("must-not-reach-provider")
                    invalid["privacy_consent"]["agreed"] = False  # type: ignore[index]
                    rejected = await client.post("/api/v1/auth/wechat/login", json=invalid)
                    assert rejected.status_code == 400
                    assert "must-not-reach-provider" not in provider.codes

                    await connection.execute(
                        text("UPDATE user_profiles SET status = 'disabled' WHERE id = :user_id"),
                        {"user_id": user_id},
                    )
                    disabled = await client.post(
                        "/api/v1/auth/wechat/login",
                        json=valid_payload("disabled-user-code"),
                    )
                    assert disabled.status_code == 403
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM sessions WHERE user_id = :user_id"),
                            {"user_id": user_id},
                        )
                        == 2
                    )

                    app.dependency_overrides[get_wechat_auth_provider] = lambda: (
                        UnavailableWechatAuthProvider()
                    )
                    unavailable = await client.post(
                        "/api/v1/auth/wechat/login",
                        json=valid_payload("default-provider-deny"),
                    )
                    assert unavailable.status_code == 502
                    assert unavailable.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM sessions WHERE user_id = :user_id"),
                            {"user_id": user_id},
                        )
                        == 2
                    )
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_development_provider_uses_real_session_and_loopback_only() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for auth API integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = IdentityProtector(
        hash_key=SecretStr("dev-auth-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("dev-auth-identity-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("dev-auth-session-hash-key-at-least-32-bytes")
    )
    provider = DevelopmentWechatAuthProvider(environment="development")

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
                app.dependency_overrides[get_wechat_auth_provider] = lambda: provider
                app.dependency_overrides[get_identity_protector] = lambda: protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager

                loopback_transport = ASGITransport(app=app, client=("127.0.0.1", 4174))
                async with AsyncClient(
                    transport=loopback_transport,
                    base_url="http://testserver",
                ) as client:
                    login_response = await client.post(
                        "/api/v1/auth/wechat/login",
                        json=valid_payload("owner_pro"),
                    )
                    assert login_response.status_code == 200
                    login_data = login_response.json()["data"]

                    session_response = await client.get(
                        "/api/v1/auth/session",
                        headers={"Authorization": f"Bearer {login_data['access_token']}"},
                    )
                    assert session_response.status_code == 200
                    assert session_response.json()["data"]["tenant_id"] is None

                    arbitrary = await client.post(
                        "/api/v1/auth/wechat/login",
                        json=valid_payload("role=superuser"),
                    )
                    assert arbitrary.status_code == 400
                    assert arbitrary.json()["error"]["code"] == "VALIDATION_ERROR"

                    user_id = UUID(login_data["user"]["id"])
                    assert (
                        await connection.scalar(
                            text("SELECT count(*) FROM sessions WHERE user_id = :user_id"),
                            {"user_id": user_id},
                        )
                        == 1
                    )
                    assert (
                        await connection.scalar(
                            text("SELECT source FROM privacy_consents WHERE user_id = :user_id"),
                            {"user_id": user_id},
                        )
                        == "h5_development"
                    )

                remote_transport = ASGITransport(app=app, client=("203.0.113.10", 4174))
                async with AsyncClient(
                    transport=remote_transport,
                    base_url="http://testserver",
                ) as client:
                    rejected = await client.post(
                        "/api/v1/auth/wechat/login",
                        json=valid_payload("owner_pro"),
                    )
                    assert rejected.status_code == 403
                    assert rejected.json()["error"]["code"] == "PERMISSION_DENIED"
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
