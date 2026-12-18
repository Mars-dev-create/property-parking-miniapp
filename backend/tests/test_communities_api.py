import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_session_token_manager
from app.api.v1.billing import get_file_storage
from app.api.v1.communities import get_community_data_protector
from app.dev.build_h5_e2e_fixtures import VALID_AVATAR_JPEG, VALID_PAYMENT_PROOF_PNG
from app.domains.identity.security import SessionTokenManager
from app.domains.organization.community_security import CommunityDataProtector
from app.infrastructure.database import get_session
from app.infrastructure.file_storage import FileStorage
from app.main import create_app
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    Session,
    Tenant,
    UserProfile,
)
from app.models.workspace_persistence import Plan, Subscription


async def _create_owner_scope(
    session: AsyncSession,
    *,
    now: datetime,
) -> tuple[UserProfile, Tenant, Community]:
    owner_role = await session.scalar(
        select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
    )
    professional = await session.scalar(select(Plan).where(Plan.code == "PROFESSIONAL"))
    assert owner_role is not None and professional is not None

    owner = UserProfile(
        id=uuid4(),
        wechat_openid_hash=uuid4().hex * 2,
        wechat_openid_ciphertext=b"communities-api-owner",
        nickname="陆闻川",
        status="active",
    )
    session.add(owner)
    await session.flush()
    tenant = Tenant(
        id=uuid4(),
        name="城北演示物业",
        owner_user_id=owner.id,
        status="active",
    )
    session.add(tenant)
    await session.flush()
    community = Community(
        id=uuid4(),
        tenant_id=tenant.id,
        name="城北一期",
        status="active",
    )
    session.add(community)
    await session.flush()
    group = Group(
        id=uuid4(),
        tenant_id=tenant.id,
        primary_community_id=community.id,
        name="城北负责人组",
        default_role_id=owner_role.id,
        status="active",
    )
    session.add(group)
    await session.flush()
    session.add_all(
        [
            GroupMember(
                id=uuid4(),
                tenant_id=tenant.id,
                group_id=group.id,
                user_id=owner.id,
                role_id=owner_role.id,
                data_scope_type="TENANT_ALL",
                data_scope_json={},
                status="active",
            ),
            Subscription(
                id=uuid4(),
                tenant_id=tenant.id,
                plan_id=professional.id,
                status="active",
                source="admin",
                starts_at=now - timedelta(days=1),
                ends_at=now + timedelta(days=365),
                entitlement_snapshot_json=dict(professional.entitlements_json),
            ),
        ]
    )
    await session.flush()
    return owner, tenant, community


async def _auth_headers(
    session: AsyncSession,
    *,
    manager: SessionTokenManager,
    owner: UserProfile,
    tenant: Tenant,
    community: Community,
    now: datetime,
) -> dict[str, str]:
    tokens = manager.issue(now)
    session.add(
        Session(
            id=uuid4(),
            user_id=owner.id,
            tenant_id=tenant.id,
            community_id=community.id,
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
async def test_communities_api_crud_scope_logo_and_safe_delete(tmp_path: Path) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for communities API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("communities-api-session-hash-key-at-least-32-bytes")
    )
    protector = CommunityDataProtector(
        secret_key=SecretStr("communities-api-data-key-at-least-32-bytes")
    )
    storage = FileStorage(tmp_path / "files")
    now = datetime.now(UTC)
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner, tenant, current_community = await _create_owner_scope(
                    setup,
                    now=now,
                )
                headers = await _auth_headers(
                    setup,
                    manager=manager,
                    owner=owner,
                    tenant=tenant,
                    community=current_community,
                    now=now,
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
                app.dependency_overrides[get_community_data_protector] = lambda: protector
                app.dependency_overrides[get_file_storage] = lambda: storage

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    listing = await client.get("/api/v1/communities", headers=headers)
                    assert listing.status_code == 200
                    assert len(listing.json()["data"]["items"]) == 1
                    assert listing.json()["data"]["items"][0]["logo_file_id"] is None

                    first_logo_key = str(uuid4())
                    first_logo = await client.post(
                        f"/api/v1/communities/{current_community.id}/logo",
                        headers={**headers, "Idempotency-Key": first_logo_key},
                        files={
                            "file": (
                                "community.png",
                                VALID_PAYMENT_PROOF_PNG,
                                "image/png",
                            )
                        },
                    )
                    assert first_logo.status_code == 201
                    first_logo_data = first_logo.json()["data"]
                    assert first_logo_data["content_type"] == "image/png"
                    assert first_logo_data["idempotency_replayed"] is False
                    first_logo_id = first_logo_data["file_id"]

                    replayed_logo = await client.post(
                        f"/api/v1/communities/{current_community.id}/logo",
                        headers={**headers, "Idempotency-Key": first_logo_key},
                        files={
                            "file": (
                                "community.png",
                                VALID_PAYMENT_PROOF_PNG,
                                "image/png",
                            )
                        },
                    )
                    assert replayed_logo.status_code == 201
                    assert replayed_logo.json()["data"] == {
                        **first_logo_data,
                        "idempotency_replayed": True,
                    }

                    logo_content = await client.get(
                        f"/api/v1/communities/{current_community.id}/logo/content",
                        headers=headers,
                    )
                    assert logo_content.status_code == 200
                    assert logo_content.headers["content-type"] == "image/png"
                    assert logo_content.content == VALID_PAYMENT_PROOF_PNG

                    replacement_logo = await client.post(
                        f"/api/v1/communities/{current_community.id}/logo",
                        headers={**headers, "Idempotency-Key": str(uuid4())},
                        files={
                            "file": (
                                "community.jpg",
                                VALID_AVATAR_JPEG,
                                "image/jpeg",
                            )
                        },
                    )
                    assert replacement_logo.status_code == 201
                    replacement_logo_id = replacement_logo.json()["data"]["file_id"]
                    assert replacement_logo_id != first_logo_id

                    old_logo = (
                        await connection.execute(
                            text(
                                "SELECT fb.status, fb.ended_reason, f.expires_at "
                                "FROM file_bindings fb JOIN files f ON f.id = fb.file_id "
                                "WHERE fb.file_id = :file_id"
                            ),
                            {"file_id": UUID(first_logo_id)},
                        )
                    ).one()
                    assert old_logo.status == "inactive"
                    assert old_logo.ended_reason == "小区上传新商标"
                    assert old_logo.expires_at is not None

                    listing_with_logo = await client.get(
                        "/api/v1/communities",
                        headers=headers,
                    )
                    assert listing_with_logo.status_code == 200
                    assert (
                        listing_with_logo.json()["data"]["items"][0]["logo_file_id"]
                        == replacement_logo_id
                    )

                    unavailable_logo = await client.get(
                        f"/api/v1/communities/{uuid4()}/logo/content",
                        headers=headers,
                    )
                    assert unavailable_logo.status_code == 404

                    created = await client.post(
                        "/api/v1/communities",
                        headers={**headers, "Idempotency-Key": str(uuid4())},
                        json={
                            "name": "城北二期",
                            "city_code": "110105",
                            "address": "北京市朝阳区演示路 8 号",
                            "timezone": "Asia/Shanghai",
                        },
                    )
                    assert created.status_code == 201
                    created_data = created.json()["data"]
                    created_id = created_data["community_id"]
                    assert created_data["has_address"] is True

                    updated = await client.patch(
                        f"/api/v1/communities/{created_id}",
                        headers={**headers, "Idempotency-Key": str(uuid4())},
                        json={
                            "name": "城北二期南区",
                            "city_code": "110105",
                            "address": "北京市朝阳区演示路 10 号",
                            "timezone": "Asia/Shanghai",
                            "expected_version": created_data["version"],
                            "reason": "补充南区名称",
                        },
                    )
                    assert updated.status_code == 200
                    updated_data = updated.json()["data"]
                    assert updated_data["name"] == "城北二期南区"
                    assert updated_data["address"] == "北京市朝阳区演示路 10 号"

                    deactivated = await client.post(
                        f"/api/v1/communities/{created_id}/actions/deactivate",
                        headers={**headers, "Idempotency-Key": str(uuid4())},
                        json={
                            "expected_version": updated_data["version"],
                            "reason": "测试安全停用",
                        },
                    )
                    assert deactivated.status_code == 200
                    deactivated_data = deactivated.json()["data"]
                    assert deactivated_data["status"] == "inactive"

                    deleted = await client.request(
                        "DELETE",
                        f"/api/v1/communities/{created_id}",
                        headers={**headers, "Idempotency-Key": str(uuid4())},
                        json={
                            "expected_version": deactivated_data["version"],
                            "reason": "测试受控删除",
                        },
                    )
                    assert deleted.status_code == 200
                    assert deleted.json()["data"]["deleted"] is True

                    final_listing = await client.get(
                        "/api/v1/communities",
                        headers=headers,
                    )
                    assert final_listing.status_code == 200
                    assert [
                        item["community_id"] for item in final_listing.json()["data"]["items"]
                    ] == [str(current_community.id)]

                app.dependency_overrides.clear()
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
