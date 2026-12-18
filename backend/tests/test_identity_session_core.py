import asyncio
import os
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.domains.identity.repository import IdentityRepository, SessionRepository
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import (
    IdentityCiphertextError,
    IdentityProtector,
    SecurityConfigurationError,
    SessionTokenManager,
    build_identity_protector,
    build_session_token_manager,
)
from app.domains.identity.session_service import (
    IdentityAccountUnavailableError,
    IdentitySessionService,
)
from app.models.identity_organization import Session, UserProfile

IDENTITY_HASH_KEY = SecretStr("test-identity-hash-key-32-bytes-minimum")
IDENTITY_ENCRYPTION_KEY = SecretStr("test-identity-encryption-key-32-bytes-minimum")
SESSION_HASH_KEY = SecretStr("test-session-hash-key-32-bytes-minimum")


def build_protector() -> IdentityProtector:
    return IdentityProtector(
        hash_key=IDENTITY_HASH_KEY,
        encryption_key=IDENTITY_ENCRYPTION_KEY,
    )


def build_token_manager() -> SessionTokenManager:
    return SessionTokenManager(hash_key=SESSION_HASH_KEY)


def test_identity_protector_uses_deterministic_hash_and_randomized_ciphertext() -> None:
    protector = build_protector()

    first_hash = protector.hash_identifier("test-openid")
    second_hash = protector.hash_identifier("test-openid")
    first_ciphertext = protector.encrypt_identifier("test-openid")
    second_ciphertext = protector.encrypt_identifier("test-openid")

    assert first_hash == second_hash
    assert len(first_hash) == 64
    assert first_ciphertext != second_ciphertext
    assert b"test-openid" not in first_ciphertext
    assert protector.decrypt_identifier(first_ciphertext) == "test-openid"

    with pytest.raises(IdentityCiphertextError):
        protector.decrypt_identifier(first_ciphertext[:-1] + b"x")


def test_security_components_reject_missing_or_short_keys() -> None:
    with pytest.raises(SecurityConfigurationError, match="IDENTITY_HASH_KEY is required"):
        IdentityProtector(hash_key=None, encryption_key=IDENTITY_ENCRYPTION_KEY)  # type: ignore[arg-type]

    with pytest.raises(SecurityConfigurationError, match="at least 32"):
        SessionTokenManager(hash_key=SecretStr("too-short"))

    settings = Settings(
        identity_hash_key=IDENTITY_HASH_KEY,
        identity_encryption_key=IDENTITY_ENCRYPTION_KEY,
        session_token_hash_key=SESSION_HASH_KEY,
    )
    assert isinstance(build_identity_protector(settings), IdentityProtector)
    assert isinstance(build_session_token_manager(settings), SessionTokenManager)


def test_session_tokens_are_one_time_secrets_and_hash_deterministically() -> None:
    manager = build_token_manager()
    issued = manager.issue(datetime(2026, 8, 4, tzinfo=UTC))

    assert issued.access_token.get_secret_value() != issued.refresh_token.get_secret_value()
    assert "test" not in repr(issued)
    assert "**********" in repr(issued)
    assert manager.hash_token(issued.access_token) == manager.hash_token(issued.access_token)
    assert manager.hash_token(issued.access_token) != manager.hash_token(issued.refresh_token)
    assert issued.expires_at == issued.issued_at + timedelta(minutes=15)
    assert issued.refresh_expires_at == issued.issued_at + timedelta(days=7)


@pytest.mark.anyio
async def test_identity_repository_and_session_lifecycle_against_postgresql() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for identity repository integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    protector = build_protector()
    token_manager = build_token_manager()
    now = datetime(2026, 8, 4, 1, 0, tzinfo=UTC)
    identity = WechatIdentity(
        openid="test-openid-phase-1e-a",
        unionid="test-unionid-phase-1e-a",
        session_key=SecretStr("provider-session-key-not-persisted"),
    )

    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                async_session = AsyncSession(bind=connection, expire_on_commit=False)
                identity_repository = IdentityRepository(async_session, protector)
                session_repository = SessionRepository(async_session, token_manager)
                service = IdentitySessionService(
                    identity_repository,
                    session_repository,
                    token_manager,
                )

                user = await service.resolve_active_user(identity)
                repeated_user = await service.resolve_active_user(identity)
                assert repeated_user.id == user.id

                stored_user = await async_session.scalar(
                    select(UserProfile).where(UserProfile.id == user.id)
                )
                assert stored_user is not None
                assert stored_user.wechat_openid_hash == protector.hash_identifier(identity.openid)
                assert stored_user.wechat_openid_hash != identity.openid
                assert identity.openid.encode() not in stored_user.wechat_openid_ciphertext
                assert (
                    protector.decrypt_identifier(stored_user.wechat_openid_ciphertext)
                    == identity.openid
                )

                issued = await service.issue_unscoped_session(user, now=now)
                stored_session = await async_session.scalar(
                    select(Session).where(Session.id == issued.session_id)
                )
                assert stored_session is not None
                assert stored_session.tenant_id is None
                assert stored_session.community_id is None
                assert stored_session.access_token_hash == token_manager.hash_token(
                    issued.tokens.access_token
                )
                assert (
                    stored_session.access_token_hash
                    != issued.tokens.access_token.get_secret_value()
                )
                assert (
                    stored_session.refresh_token_hash
                    != issued.tokens.refresh_token.get_secret_value()
                )

                authenticated = await service.authenticate(issued.tokens.access_token, now=now)
                assert authenticated is not None
                assert authenticated.id == issued.session_id

                await session_repository.revoke(stored_session, now=now + timedelta(minutes=1))
                assert await service.authenticate(issued.tokens.access_token, now=now) is None

                user.status = "disabled"
                await async_session.flush()
                with pytest.raises(IdentityAccountUnavailableError):
                    await service.issue_unscoped_session(user, now=now)

                await async_session.close()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_concurrent_refresh_rotation_succeeds_exactly_once() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for refresh concurrency checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    protector = build_protector()
    token_manager = build_token_manager()
    identity = WechatIdentity(
        openid=f"concurrent-refresh-{datetime.now(UTC).timestamp()}",
        unionid=None,
        session_key=SecretStr("provider-session-key-not-persisted"),
    )
    now = datetime.now(UTC)
    user_id = None
    refresh_token = None

    try:
        async with session_factory() as session:
            service = IdentitySessionService(
                IdentityRepository(session, protector),
                SessionRepository(session, token_manager),
                token_manager,
            )
            user = await service.resolve_active_user(identity)
            issued = await service.issue_unscoped_session(user, now=now)
            await session.commit()
            user_id = user.id
            refresh_token = issued.tokens.refresh_token

        async def rotate_once() -> bool:
            assert refresh_token is not None
            async with session_factory() as session:
                repository = SessionRepository(session, token_manager)
                current = await repository.find_active_by_refresh_token(
                    refresh_token,
                    now=now,
                )
                if current is None:
                    await session.rollback()
                    return False
                service = IdentitySessionService(
                    IdentityRepository(session, protector),
                    repository,
                    token_manager,
                )
                await service.rotate(current, now=now + timedelta(seconds=1))
                await session.commit()
                return True

        results = await asyncio.gather(rotate_once(), rotate_once())
        assert sorted(results) == [False, True]
        assert user_id is not None
        async with session_factory() as session:
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(Session)
                    .where(Session.user_id == user_id, Session.status == "active")
                )
                == 1
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(Session)
                    .where(Session.user_id == user_id, Session.status == "revoked")
                )
                == 1
            )
    finally:
        if user_id is not None:
            async with session_factory() as session:
                await session.execute(delete(Session).where(Session.user_id == user_id))
                await session.execute(delete(UserProfile).where(UserProfile.id == user_id))
                await session.commit()
        await engine.dispose()
