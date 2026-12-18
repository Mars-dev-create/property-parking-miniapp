import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_session_token_manager
from app.api.v1.vehicles import get_vehicle_data_protector
from app.core.config import Settings
from app.dev.seed_h5_demo import seed_h5_demo, stable_uuid
from app.domains.identity.security import SessionTokenManager
from app.domains.vehicles.security import build_vehicle_data_protector
from app.infrastructure.database import get_session
from app.main import create_app
from app.models.identity_organization import GroupMember, Role, Session, UserProfile


async def _session_headers(
    session: AsyncSession,
    *,
    manager: SessionTokenManager,
    user_id,
) -> dict[str, str]:
    now = datetime.now(UTC)
    tokens = manager.issue(now)
    session.add(
        Session(
            id=uuid4(),
            user_id=user_id,
            tenant_id=stable_uuid("tenant:pro"),
            community_id=stable_uuid("community:jinyun"),
            access_token_hash=manager.hash_token(tokens.access_token),
            refresh_token_hash=manager.hash_token(tokens.refresh_token),
            status="active",
            issued_at=tokens.issued_at,
            expires_at=tokens.expires_at,
            refresh_expires_at=tokens.refresh_expires_at,
        )
    )
    await session.flush()
    return {"Authorization": f"Bearer {tokens.access_token.get_secret_value()}"}


@pytest.mark.anyio
async def test_resident_dashboard_is_self_only_read_only_and_role_protected() -> None:
    database_url = os.getenv("TEST_H5_DEMO_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_H5_DEMO_DATABASE_URL is required for resident dashboard checks")

    settings = Settings(
        app_env="test",
        database_url=SecretStr(database_url),
        identity_hash_key=SecretStr("resident-identity-hash-key-at-least-32-bytes"),
        identity_encryption_key=SecretStr("resident-identity-encryption-key-at-least-32-bytes"),
        session_token_hash_key=SecretStr("resident-session-token-key-at-least-32-bytes"),
        subject_data_key=SecretStr("resident-subject-data-key-at-least-32-bytes"),
        vehicle_data_key=SecretStr("resident-vehicle-data-key-at-least-32-bytes"),
        invitation_code_key=SecretStr("resident-invitation-code-key-at-least-32-bytes"),
    )
    await seed_h5_demo(settings)
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(hash_key=settings.session_token_hash_key)
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                resident_headers = await _session_headers(
                    setup,
                    manager=manager,
                    user_id=stable_uuid("user:resident_101"),
                )
                owner_headers = await _session_headers(
                    setup,
                    manager=manager,
                    user_id=stable_uuid("user:owner_pro"),
                )

                unbound_user = UserProfile(
                    id=uuid4(),
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"resident-unbound-user",
                    nickname="未核验业主",
                    status="active",
                )
                setup.add(unbound_user)
                await setup.flush()
                resident_role = await setup.scalar(
                    select(Role).where(Role.code == "RESIDENT", Role.is_system.is_(True))
                )
                assert resident_role is not None
                setup.add(
                    GroupMember(
                        id=uuid4(),
                        tenant_id=stable_uuid("tenant:pro"),
                        group_id=stable_uuid("group:jinyun-team"),
                        user_id=unbound_user.id,
                        role_id=resident_role.id,
                        data_scope_type="SELF",
                        data_scope_json={},
                        status="active",
                    )
                )
                unbound_headers = await _session_headers(
                    setup,
                    manager=manager,
                    user_id=unbound_user.id,
                )
                await setup.commit()
                await setup.close()

                app = create_app()

                async def session_override():
                    async with AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    ) as session:
                        yield session

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_session_token_manager] = lambda: manager
                app.dependency_overrides[get_vehicle_data_protector] = lambda: (
                    build_vehicle_data_protector(settings)
                )
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    unauthenticated = await client.get("/api/v1/resident/dashboard")
                    assert unauthenticated.status_code == 401

                    response = await client.get(
                        "/api/v1/resident/dashboard",
                        headers=resident_headers,
                    )
                    assert response.status_code == 200
                    data = response.json()["data"]
                    assert data["subject_name"] == "林晓安"
                    assert [item["display_name"] for item in data["rooms"]] == ["1-101"]
                    assert [item["shop_no"] for item in data["shops"]] == ["A101"]
                    assert [item["space_no"] for item in data["parking_spaces"]] == ["B1-A-101"]
                    assert [item["plate_number"] for item in data["vehicles"]] == ["京AD01001"]
                    assert {item["asset_type"] for item in data["bills"]} == {
                        "property",
                        "shop",
                        "parking",
                    }
                    assert {item["asset_type"] for item in data["utilities"]} == {
                        "property",
                        "shop",
                        "parking",
                    }
                    assert data["unread_notification_count"] == 1
                    serialized = response.text
                    assert "A102" not in serialized
                    assert "B1-A-102" not in serialized
                    assert "13800001001" not in serialized
                    assert "锦云府 1号楼 101 室演示业主" not in serialized

                    owner_denied = await client.get(
                        "/api/v1/resident/dashboard",
                        headers=owner_headers,
                    )
                    assert owner_denied.status_code == 403
                    assert owner_denied.json()["error"]["code"] == "PERMISSION_DENIED"

                    unbound = await client.get(
                        "/api/v1/resident/dashboard",
                        headers=unbound_headers,
                    )
                    assert unbound.status_code == 404

                    other_room_id = stable_uuid("building:jinyun-b1:unit:1:floor:1:room:102")
                    other_room = await client.get(
                        f"/api/v1/rooms/{other_room_id}",
                        headers=resident_headers,
                    )
                    assert other_room.status_code == 404

                    own_room_id = stable_uuid("building:jinyun-b1:unit:1:floor:1:room:101")
                    own_room = await client.get(
                        f"/api/v1/rooms/{own_room_id}",
                        headers=resident_headers,
                    )
                    assert own_room.status_code == 200
                    write_denied = await client.patch(
                        f"/api/v1/rooms/{own_room_id}",
                        headers={
                            **resident_headers,
                            "Idempotency-Key": str(uuid4()),
                        },
                        json={
                            "version": own_room.json()["data"]["version"],
                            "living_status": "long_stay",
                        },
                    )
                    assert write_denied.status_code == 403
                    assert write_denied.json()["error"]["code"] == "PERMISSION_DENIED"

                app.dependency_overrides.clear()
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
