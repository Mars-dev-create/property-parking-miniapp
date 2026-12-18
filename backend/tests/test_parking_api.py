import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_session_token_manager
from app.api.v1.billing import get_file_storage
from app.api.v1.people import get_subject_data_protector
from app.api.v1.vehicles import get_vehicle_data_protector
from app.domains.identity.security import SessionTokenManager
from app.domains.people.security import SubjectDataProtector
from app.domains.vehicles.security import VehicleDataProtector
from app.infrastructure.database import get_session
from app.infrastructure.file_storage import FileStorage
from app.main import create_app
from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.files import FileBinding, StoredFile
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    Session,
    Tenant,
    UserProfile,
)
from app.models.parking import ParkingLedger, ParkingSpace
from app.models.workspace_persistence import Plan, Subscription


async def _create_actor(
    session: AsyncSession,
    *,
    manager: SessionTokenManager,
    role_code: str,
    plan_code: str,
    label: str,
    data_scope_type: str = "TENANT_ALL",
    data_scope_json: dict[str, object] | None = None,
) -> dict[str, str]:
    role = await session.scalar(
        select(Role).where(Role.code == role_code, Role.is_system.is_(True))
    )
    plan = await session.scalar(select(Plan).where(Plan.code == plan_code))
    assert role is not None and plan is not None
    user = UserProfile(
        id=uuid4(),
        wechat_openid_hash=uuid4().hex * 2,
        wechat_openid_ciphertext=b"parking-api-user",
        nickname=label,
        status="active",
    )
    session.add(user)
    await session.flush()
    tenant = Tenant(
        id=uuid4(),
        name=f"{label}物业",
        owner_user_id=user.id,
        status="active",
    )
    session.add(tenant)
    await session.flush()
    community = Community(
        id=uuid4(),
        tenant_id=tenant.id,
        name=f"{label}小区",
        status="active",
    )
    session.add(community)
    await session.flush()
    group = Group(
        id=uuid4(),
        tenant_id=tenant.id,
        primary_community_id=community.id,
        name=f"{label}运营组",
        status="active",
    )
    session.add(group)
    await session.flush()
    session.add(
        GroupMember(
            id=uuid4(),
            tenant_id=tenant.id,
            group_id=group.id,
            user_id=user.id,
            role_id=role.id,
            data_scope_type=data_scope_type,
            data_scope_json=data_scope_json or {},
            status="active",
        )
    )
    now = datetime.now(UTC)
    session.add(
        Subscription(
            id=uuid4(),
            tenant_id=tenant.id,
            plan_id=plan.id,
            status="active",
            source="admin",
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=365),
            entitlement_snapshot_json=dict(plan.entitlements_json),
        )
    )
    tokens = manager.issue(now)
    session.add(
        Session(
            id=uuid4(),
            user_id=user.id,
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


def _preview_payload() -> dict[str, object]:
    return {
        "ledger_name": "地下车库一期",
        "generation_mode": "rules",
        "rules": {
            "segments": [
                {
                    "floor_label": "B1",
                    "zone_name": "A区",
                    "count": 2,
                    "number_prefix": "A-",
                    "start_number": 1,
                    "number_width": 3,
                }
            ]
        },
    }


async def _preview_and_create(
    client: AsyncClient,
    *,
    headers: dict[str, str],
    payload: dict[str, object],
    idempotency_key: str | None = None,
):
    preview = await client.post(
        "/api/v1/parking-ledgers/actions/preview",
        headers=headers,
        json=payload,
    )
    assert preview.status_code == 200
    fingerprint = preview.json()["data"]["fingerprint"]
    return await client.post(
        "/api/v1/parking-ledgers",
        headers={**headers, "Idempotency-Key": idempotency_key or str(uuid4())},
        json={**payload, "preview_fingerprint": fingerprint},
    )


@pytest.mark.anyio
async def test_parking_preview_list_entitlement_permission_and_scope_contracts() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for parking API checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(hash_key=SecretStr("parking-api-session-key-at-least-32-bytes"))
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="专业负责人",
                )
                basic_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="BASIC",
                    label="基础负责人",
                )
                readonly_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="ACCOUNTANT",
                    plan_code="PROFESSIONAL",
                    label="只读会计",
                )
                limited_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="楼栋范围负责人",
                    data_scope_type="BUILDING_SET",
                    data_scope_json={"building_ids": [str(uuid4())]},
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
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    empty = await client.get("/api/v1/parking-ledgers", headers=owner_auth)
                    assert empty.status_code == 200
                    assert empty.json()["data"] == {
                        "items": [],
                        "next_cursor": None,
                        "has_more": False,
                    }

                    preview = await client.post(
                        "/api/v1/parking-ledgers/actions/preview",
                        headers=owner_auth,
                        json=_preview_payload(),
                    )
                    assert preview.status_code == 200
                    assert preview.json()["data"]["total_spaces"] == 2
                    assert preview.json()["data"]["valid"] is True
                    assert len(preview.json()["data"]["fingerprint"]) == 64

                    basic_denied = await client.get(
                        "/api/v1/parking-ledgers",
                        headers=basic_auth,
                    )
                    assert basic_denied.status_code == 403
                    assert basic_denied.json()["error"]["code"] == "ENTITLEMENT_REQUIRED"

                    readonly_list = await client.get(
                        "/api/v1/parking-ledgers",
                        headers=readonly_auth,
                    )
                    assert readonly_list.status_code == 200
                    readonly_preview = await client.post(
                        "/api/v1/parking-ledgers/actions/preview",
                        headers=readonly_auth,
                        json=_preview_payload(),
                    )
                    assert readonly_preview.status_code == 403
                    assert readonly_preview.json()["error"]["code"] == "PERMISSION_DENIED"

                    limited_denied = await client.post(
                        "/api/v1/parking-ledgers/actions/preview",
                        headers=limited_auth,
                        json=_preview_payload(),
                    )
                    assert limited_denied.status_code == 403
                    assert limited_denied.json()["error"]["details"]["reason"] == (
                        "full_community_scope_required"
                    )

                    scale_payload = {
                        "ledger_name": "规模化车位分页台账",
                        "generation_mode": "rules",
                        "rules": {
                            "segments": [
                                {
                                    "floor_label": "B1",
                                    "zone_name": "A区",
                                    "count": 55,
                                    "number_prefix": "A-",
                                    "start_number": 1,
                                    "number_width": 3,
                                },
                                {
                                    "floor_label": "B2",
                                    "zone_name": "B区",
                                    "count": 3,
                                    "number_prefix": "B-",
                                    "start_number": 1,
                                    "number_width": 3,
                                },
                            ]
                        },
                    }
                    scale_created = await _preview_and_create(
                        client,
                        headers=owner_auth,
                        payload=scale_payload,
                    )
                    scale_ledger_id = scale_created.json()["data"]["ledger_id"]

                    first_page = await client.get(
                        f"/api/v1/parking-ledgers/{scale_ledger_id}/layout",
                        headers=owner_auth,
                    )
                    assert first_page.status_code == 200
                    first_page_data = first_page.json()["data"]
                    assert first_page_data["total_spaces"] == 58
                    assert first_page_data["filtered_count"] == 58
                    assert len(first_page_data["items"]) == 20
                    assert first_page_data["has_more"] is True
                    assert first_page_data["next_cursor"] is not None

                    fifty_page = await client.get(
                        f"/api/v1/parking-ledgers/{scale_ledger_id}/layout",
                        headers=owner_auth,
                        params={"page_size": 50},
                    )
                    assert fifty_page.status_code == 200
                    fifty_data = fifty_page.json()["data"]
                    assert len(fifty_data["items"]) == 50
                    remainder = await client.get(
                        f"/api/v1/parking-ledgers/{scale_ledger_id}/layout",
                        headers=owner_auth,
                        params={"page_size": 50, "cursor": fifty_data["next_cursor"]},
                    )
                    assert remainder.status_code == 200
                    assert len(remainder.json()["data"]["items"]) == 8
                    assert remainder.json()["data"]["has_more"] is False

                    too_large = await client.get(
                        f"/api/v1/parking-ledgers/{scale_ledger_id}/layout",
                        headers=owner_auth,
                        params={"page_size": 51},
                    )
                    assert too_large.status_code == 400

                    for search, expected in (("B-002", 1), ("B2", 3), ("B区", 3)):
                        searched = await client.get(
                            f"/api/v1/parking-ledgers/{scale_ledger_id}/layout",
                            headers=owner_auth,
                            params={"search": search, "page_size": 50},
                        )
                        assert searched.status_code == 200
                        assert searched.json()["data"]["filtered_count"] == expected
                        assert len(searched.json()["data"]["items"]) == expected

                    vacant = await client.get(
                        f"/api/v1/parking-ledgers/{scale_ledger_id}/layout",
                        headers=owner_auth,
                        params={"occupancy": "vacant", "page_size": 50},
                    )
                    assert vacant.status_code == 200
                    assert vacant.json()["data"]["filtered_count"] == 58
                    occupied = await client.get(
                        f"/api/v1/parking-ledgers/{scale_ledger_id}/layout",
                        headers=owner_auth,
                        params={"occupancy": "occupied"},
                    )
                    assert occupied.status_code == 200
                    assert occupied.json()["data"]["filtered_count"] == 0

                    clear = await client.get(
                        f"/api/v1/parking-ledgers/{scale_ledger_id}/layout",
                        headers=owner_auth,
                        params={"fee_status": "clear", "page_size": 50},
                    )
                    assert clear.status_code == 200
                    assert clear.json()["data"]["filtered_count"] == 58
                    arrears = await client.get(
                        f"/api/v1/parking-ledgers/{scale_ledger_id}/layout",
                        headers=owner_auth,
                        params={"fee_status": "arrears"},
                    )
                    assert arrears.status_code == 200
                    assert arrears.json()["data"]["filtered_count"] == 0

                    stale_cursor = await client.get(
                        f"/api/v1/parking-ledgers/{scale_ledger_id}/layout",
                        headers=owner_auth,
                        params={
                            "cursor": first_page_data["next_cursor"],
                            "search": "B2",
                        },
                    )
                    assert stale_cursor.status_code == 422
                    assert stale_cursor.json()["error"]["code"] == "VALIDATION_ERROR"
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_parking_create_detail_lifecycle_regenerate_and_history_protection() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for parking API checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(hash_key=SecretStr("parking-api-session-key-at-least-32-bytes"))
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="车位闭环负责人",
                )
                actor_member = await setup.scalar(
                    select(GroupMember)
                    .join(UserProfile, UserProfile.id == GroupMember.user_id)
                    .where(UserProfile.nickname == "车位闭环负责人")
                )
                assert actor_member is not None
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
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    create_key = str(uuid4())
                    created = await _preview_and_create(
                        client,
                        headers=owner_auth,
                        payload=_preview_payload(),
                        idempotency_key=create_key,
                    )
                    assert created.status_code == 201
                    created_data = created.json()["data"]
                    ledger_id = created_data["ledger_id"]
                    assert created_data["total_spaces"] == 2
                    assert created_data["version"] == 1

                    replay = await client.post(
                        "/api/v1/parking-ledgers",
                        headers={**owner_auth, "Idempotency-Key": create_key},
                        json={
                            **_preview_payload(),
                            "preview_fingerprint": (
                                await client.post(
                                    "/api/v1/parking-ledgers/actions/preview",
                                    headers=owner_auth,
                                    json=_preview_payload(),
                                )
                            ).json()["data"]["fingerprint"],
                        },
                    )
                    assert replay.status_code == 201
                    assert replay.json()["data"]["idempotency_replayed"] is True

                    changed_body = _preview_payload()
                    changed_body["ledger_name"] = "不同正文"
                    conflict = await client.post(
                        "/api/v1/parking-ledgers",
                        headers={**owner_auth, "Idempotency-Key": create_key},
                        json={**changed_body, "preview_fingerprint": "0" * 64},
                    )
                    assert conflict.status_code == 409

                    stale_fingerprint = await client.post(
                        "/api/v1/parking-ledgers",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={**changed_body, "preview_fingerprint": "0" * 64},
                    )
                    assert stale_fingerprint.status_code == 409
                    assert stale_fingerprint.json()["error"]["message"] == (
                        "车位结构已变化，请重新预览后再提交"
                    )

                    detail = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}",
                        headers=owner_auth,
                    )
                    assert detail.status_code == 200
                    detail_data = detail.json()["data"]
                    assert "spaces" not in detail_data
                    assert "generation" not in detail_data
                    assert "preview_fingerprint" not in detail_data
                    assert detail_data["status"] == "active"
                    assert "protection" not in detail_data

                    for action in ("activate", "deactivate", "archive", "restore"):
                        action_gone = await client.post(
                            f"/api/v1/parking-ledgers/{ledger_id}/actions/{action}",
                            headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                            json={"version": 1},
                        )
                        assert action_gone.status_code == 404
                    regenerate_gone = await client.post(
                        f"/api/v1/parking-ledgers/{ledger_id}/actions/regenerate",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={**_preview_payload(), "preview_fingerprint": "0" * 64},
                    )
                    assert regenerate_gone.status_code == 404
                    generation_gone = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}/generation",
                        headers=owner_auth,
                    )
                    assert generation_gone.status_code == 404

                    updated = await client.patch(
                        f"/api/v1/parking-ledgers/{ledger_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"name": "地下车库正式台账", "version": 1},
                    )
                    assert updated.status_code == 200
                    assert updated.json()["data"]["version"] == 2

                    stale_version = await client.patch(
                        f"/api/v1/parking-ledgers/{ledger_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"name": "过期编辑", "version": 1},
                    )
                    assert stale_version.status_code == 409
                    assert stale_version.json()["error"]["code"] == "VERSION_CONFLICT"

                    explicit_payload = {
                        "ledger_name": "显式车位台账",
                        "generation_mode": "explicit",
                        "explicit_spaces": [
                            {
                                "space_no": "X-001",
                                "floor_label": "B2",
                                "zone_name": "X区",
                                "position_order": 1,
                                "space_type": "normal",
                                "charging_enabled": False,
                            }
                        ],
                    }
                    explicit = await _preview_and_create(
                        client,
                        headers=owner_auth,
                        payload=explicit_payload,
                    )
                    assert explicit.status_code == 201
                    explicit_id = explicit.json()["data"]["ledger_id"]
                    explicit_regenerate = await client.post(
                        f"/api/v1/parking-ledgers/{explicit_id}/actions/regenerate",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            **_preview_payload(),
                            "preview_fingerprint": (
                                await client.post(
                                    "/api/v1/parking-ledgers/actions/preview",
                                    headers=owner_auth,
                                    json=_preview_payload(),
                                )
                            ).json()["data"]["fingerprint"],
                            "version": 1,
                        },
                    )
                    assert explicit_regenerate.status_code == 404

                    history_payload = {
                        "ledger_name": "含历史车位台账",
                        "generation_mode": "explicit",
                        "explicit_spaces": [
                            {
                                "space_no": "H-001",
                                "floor_label": "B3",
                                "zone_name": "H区",
                                "position_order": 1,
                                "space_type": "normal",
                                "charging_enabled": False,
                            }
                        ],
                    }
                    history_created = await _preview_and_create(
                        client,
                        headers=owner_auth,
                        payload=history_payload,
                    )
                    history_id = history_created.json()["data"]["ledger_id"]

                history_session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                history_ledger = await history_session.get(ParkingLedger, history_id)
                history_space = await history_session.scalar(
                    select(ParkingSpace).where(ParkingSpace.ledger_id == history_id)
                )
                assert history_ledger is not None and history_space is not None
                stored_file = StoredFile(
                    id=uuid4(),
                    tenant_id=history_ledger.tenant_id,
                    community_id=history_ledger.community_id,
                    object_key=f"parking-history/{uuid4()}.pdf",
                    original_name="车位产权资料.pdf",
                    purpose="asset_document",
                    content_type="application/pdf",
                    size_bytes=128,
                    sha256="a" * 64,
                    scan_status="clean",
                    uploaded_by_member_id=actor_member.id,
                    status="active",
                )
                history_session.add(stored_file)
                await history_session.flush()
                history_session.add(
                    FileBinding(
                        id=uuid4(),
                        tenant_id=history_ledger.tenant_id,
                        community_id=history_ledger.community_id,
                        file_id=stored_file.id,
                        resource_type="parking",
                        resource_id=history_space.id,
                        binding_type="asset_document",
                        sort_order=0,
                        bound_by_member_id=actor_member.id,
                        status="active",
                    )
                )
                await history_session.commit()
                await history_session.close()

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    history_detail = await client.get(
                        f"/api/v1/parking-ledgers/{history_id}",
                        headers=owner_auth,
                    )
                    assert history_detail.status_code == 200
                    cascade_delete = await client.request(
                        "DELETE",
                        f"/api/v1/parking-ledgers/{history_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 1, "reason": "级联删除含附件台账"},
                    )
                    assert cascade_delete.status_code == 200
                    assert cascade_delete.json()["data"]["deleted"] is True

                verify_session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                assert (
                    await verify_session.scalar(
                        select(ParkingSpace.id).where(ParkingSpace.ledger_id == history_id)
                    )
                    is None
                )
                assert (
                    await verify_session.scalar(
                        select(FileBinding.id).where(
                            FileBinding.resource_type == "parking",
                            FileBinding.resource_id == history_space.id,
                        )
                    )
                    is None
                )
                deleted_ledger = await verify_session.get(ParkingLedger, history_id)
                assert deleted_ledger is None
                audit_actions = set(
                    await verify_session.scalars(
                        select(AuditLog.action).where(
                            AuditLog.action.in_(
                                {
                                    "parking_ledger.create",
                                    "parking_ledger.update",
                                    "parking_ledger.delete",
                                    "parking_ledger.regenerate",
                                    "parking_ledger.activate",
                                    "parking_ledger.deactivate",
                                    "parking_ledger.archive",
                                    "parking_ledger.restore",
                                }
                            )
                        )
                    )
                )
                assert "parking_ledger.create" in audit_actions
                assert "parking_ledger.update" in audit_actions
                assert "parking_ledger.delete" in audit_actions
                assert "parking_ledger.regenerate" not in audit_actions
                assert "parking_ledger.activate" not in audit_actions
                outbox_events = set(
                    await verify_session.scalars(
                        select(OutboxEvent.event_type).where(
                            OutboxEvent.aggregate_type == "parking_ledger"
                        )
                    )
                )
                assert "parking_ledger.created" in outbox_events
                assert "parking_ledger.updated" in outbox_events
                assert "parking_ledger.deleted" in outbox_events
                assert "parking_ledger.regenerated" not in outbox_events
                await verify_session.close()
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_parking_layout_relationships_files_and_space_detail_contracts(tmp_path) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for parking API checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("parking-layout-session-key-at-least-32-bytes")
    )
    subject_protector = SubjectDataProtector(
        secret_key=SecretStr("parking-subject-data-key-for-tests-at-least-32-bytes")
    )
    vehicle_protector = VehicleDataProtector(
        secret_key=SecretStr("parking-vehicle-data-key-for-tests-at-least-32-bytes")
    )
    file_storage = FileStorage(tmp_path / "files")
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="车位布局负责人",
                )
                foreign_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="其他小区负责人",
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
                app.dependency_overrides[get_subject_data_protector] = lambda: subject_protector
                app.dependency_overrides[get_vehicle_data_protector] = lambda: vehicle_protector
                app.dependency_overrides[get_file_storage] = lambda: file_storage

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    created = await _preview_and_create(
                        client,
                        headers=owner_auth,
                        payload=_preview_payload(),
                    )
                    assert created.status_code == 201
                    ledger_id = created.json()["data"]["ledger_id"]

                    layout = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}/layout",
                        headers=owner_auth,
                    )
                    assert layout.status_code == 200
                    layout_data = layout.json()["data"]
                    assert layout_data["total_spaces"] == 2
                    assert layout_data["filtered_count"] == 2
                    assert layout_data["has_more"] is False
                    first_space, second_space = layout_data["items"]
                    first_space_id = first_space["space_id"]
                    second_space_id = second_space["space_id"]
                    assert first_space["occupancy"] == "vacant"
                    assert first_space["has_registration"] is False
                    assert first_space["subject_count"] == 0
                    assert first_space["vehicle_count"] == 0
                    assert first_space["attachment_count"] == 0

                    first_subject = await client.post(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/subjects",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "subject": {
                                "subject_type": "individual",
                                "individual_name": "李明",
                                "contacts": [
                                    {
                                        "value": "13800001234",
                                        "contact_type": "phone",
                                        "label": "mobile",
                                        "is_primary": True,
                                    }
                                ],
                                "note": "仅敏感读取可见的车位联系人备注",
                            },
                            "relation_type": "owner",
                            "is_primary": True,
                        },
                    )
                    assert first_subject.status_code == 201
                    first_subject_data = first_subject.json()["data"]
                    assert first_subject_data["subject"]["contacts"][0]["display_value"] == (
                        "+8613****1234"
                    )
                    assert first_subject_data["subject"]["contacts"][0]["full_value"] is None
                    assert first_subject_data["subject"]["note"] is None

                    additional_subject = await client.post(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/subjects",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "subject": {
                                "subject_type": "individual",
                                "individual_name": "王红",
                                "contacts": [],
                            },
                            "relation_type": "contact",
                            "is_primary": False,
                        },
                    )
                    assert additional_subject.status_code == 201

                    invalid_primary_contact = await client.post(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/subjects",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "subject": {
                                "subject_type": "individual",
                                "individual_name": "错误主要联系人",
                                "contacts": [],
                            },
                            "relation_type": "contact",
                            "is_primary": True,
                        },
                    )
                    assert invalid_primary_contact.status_code == 400
                    assert invalid_primary_contact.json()["error"]["code"] == "VALIDATION_ERROR"

                    conflicting_subject = await client.post(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/subjects",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "subject": {
                                "subject_type": "individual",
                                "individual_name": "赵强",
                                "contacts": [],
                            },
                            "relation_type": "tenant",
                            "is_primary": True,
                        },
                    )
                    assert conflicting_subject.status_code == 409
                    assert conflicting_subject.json()["error"]["code"] == "STATE_CONFLICT"

                    first_vehicle = await client.post(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/vehicles",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "vehicle": {
                                "plate_number": "京A12345",
                                "plate_color": "blue",
                                "vehicle_type": "small_car",
                                "brand": "比亚迪 汉",
                            },
                            "relation_type": "resident",
                            "is_primary": True,
                        },
                    )
                    assert first_vehicle.status_code == 201
                    first_vehicle_data = first_vehicle.json()["data"]
                    vehicle_id = first_vehicle_data["vehicle"]["vehicle_id"]
                    assert first_vehicle_data["vehicle"]["display_plate_number"] == "京A***45"
                    assert first_vehicle_data["vehicle"]["full_plate_number"] is None

                    additional_vehicle = await client.post(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/vehicles",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "vehicle": {
                                "plate_number": "沪B67890",
                                "plate_color": "green",
                                "vehicle_type": "small_car",
                            },
                            "relation_type": "visitor",
                            "is_primary": False,
                        },
                    )
                    assert additional_vehicle.status_code == 201

                    conflicting_vehicle = await client.post(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{second_space_id}/vehicles",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "vehicle_id": vehicle_id,
                            "relation_type": "resident",
                            "is_primary": True,
                        },
                    )
                    assert conflicting_vehicle.status_code == 409
                    assert conflicting_vehicle.json()["error"]["code"] == "STATE_CONFLICT"

                    masked_detail = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}",
                        headers=owner_auth,
                    )
                    assert masked_detail.status_code == 200
                    masked = masked_detail.json()["data"]
                    assert masked["space"]["occupancy"] == "occupied"
                    assert masked["space"]["has_registration"] is True
                    assert masked["subjects"]["total"] == 2
                    assert masked["vehicles"]["total"] == 2
                    assert (
                        masked["subjects"]["items"][0]["subject"]["contacts"][0]["full_value"]
                        is None
                    )
                    assert masked["vehicles"]["items"][0]["vehicle"]["full_plate_number"] is None

                    sensitive_detail = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}",
                        headers=owner_auth,
                        params={"include_sensitive": "true"},
                    )
                    assert sensitive_detail.status_code == 200
                    sensitive = sensitive_detail.json()["data"]
                    assert (
                        sensitive["subjects"]["items"][0]["subject"]["contacts"][0]["full_value"]
                        == "+8613800001234"
                    )
                    assert sensitive["subjects"]["items"][0]["subject"]["note"] == (
                        "仅敏感读取可见的车位联系人备注"
                    )
                    assert (
                        sensitive["vehicles"]["items"][0]["vehicle"]["full_plate_number"]
                        == "京A12345"
                    )

                    png = bytes.fromhex(
                        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                        "0000000d4944415408d763f8cfc0f01f00050001ff89993d1d0000000049454e44"
                        "ae426082"
                    )
                    uploaded_file = await client.post(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/files",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        files={"file": ("车位产权证明.png", png, "image/png")},
                        data={"sort_order": "1"},
                    )
                    assert uploaded_file.status_code == 201
                    uploaded = uploaded_file.json()["data"]
                    assert uploaded["file"]["purpose"] == "asset_document"
                    assert uploaded["binding"]["resource_type"] == "parking"

                    downloaded_file = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/files/"
                        f"{uploaded['file']['file_id']}/content",
                        headers=owner_auth,
                    )
                    assert downloaded_file.status_code == 200
                    assert downloaded_file.content == png

                    adjusted = await client.patch(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "version": masked["space"]["version"],
                            "charging_enabled": True,
                        },
                    )
                    assert adjusted.status_code == 200
                    assert adjusted.json()["data"]["charging_enabled"] is True

                    protected_ledger = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}",
                        headers=owner_auth,
                    )
                    assert protected_ledger.status_code == 200
                    assert "protection" not in protected_ledger.json()["data"]

                    for path in (
                        f"/api/v1/parking-ledgers/{ledger_id}/layout",
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}",
                    ):
                        foreign_denied = await client.get(path, headers=foreign_auth)
                        assert foreign_denied.status_code == 404

                    unbound_subject = await client.request(
                        "DELETE",
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/subjects/"
                        f"{first_subject_data['binding_id']}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 1, "reason": "产权关系已结束"},
                    )
                    assert unbound_subject.status_code == 200
                    assert unbound_subject.json()["data"]["occupancy"] == "occupied"

                    unbound_vehicle = await client.request(
                        "DELETE",
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/vehicles/"
                        f"{first_vehicle_data['binding_id']}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 1, "reason": "主要车辆已迁出"},
                    )
                    assert unbound_vehicle.status_code == 200
                    assert unbound_vehicle.json()["data"]["occupancy"] == "vacant"

                    unbound_file = await client.request(
                        "DELETE",
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/files/"
                        f"{uploaded['binding']['binding_id']}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 1, "reason": "附件已替换"},
                    )
                    assert unbound_file.status_code == 200
                    unavailable_file = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}/files/"
                        f"{uploaded['file']['file_id']}/content",
                        headers=owner_auth,
                    )
                    assert unavailable_file.status_code == 404

                    final_detail = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}/spaces/{first_space_id}",
                        headers=owner_auth,
                    )
                    final_space = final_detail.json()["data"]["space"]
                    assert final_space["occupancy"] == "vacant"
                    assert final_space["subject_count"] == 1
                    assert final_space["vehicle_count"] == 1
                    assert final_space["attachment_count"] == 0

                verify_session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                actions = set(
                    await verify_session.scalars(
                        select(AuditLog.action).where(
                            AuditLog.action.in_(
                                {
                                    "parking_subject.bind",
                                    "parking_subject.unbind",
                                    "parking_vehicle.bind",
                                    "parking_vehicle.unbind",
                                    "parking_space.update",
                                    "file.upload.asset_document",
                                    "file.unbind.parking_asset_document",
                                }
                            )
                        )
                    )
                )
                assert {
                    "parking_subject.bind",
                    "parking_subject.unbind",
                    "parking_vehicle.bind",
                    "parking_vehicle.unbind",
                    "parking_space.update",
                    "file.unbind.parking_asset_document",
                }.issubset(actions)
                event_types = set(
                    await verify_session.scalars(
                        select(OutboxEvent.event_type).where(
                            OutboxEvent.event_type.in_(
                                {
                                    "subject.created_and_bound_to_parking",
                                    "parking_subject.unbound",
                                    "vehicle.created_and_bound_to_parking",
                                    "parking_vehicle.unbound",
                                    "parking_space.updated",
                                    "file.uploaded",
                                    "file.unbound",
                                }
                            )
                        )
                    )
                )
                assert {
                    "subject.created_and_bound_to_parking",
                    "parking_subject.unbound",
                    "vehicle.created_and_bound_to_parking",
                    "parking_vehicle.unbound",
                    "parking_space.updated",
                    "file.uploaded",
                    "file.unbound",
                }.issubset(event_types)
                await verify_session.close()
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()


def _payload_with(floor_label: str, zone_name: str, *, name: str) -> dict[str, object]:
    return {
        "ledger_name": name,
        "generation_mode": "rules",
        "rules": {
            "segments": [
                {
                    "floor_label": floor_label,
                    "zone_name": zone_name,
                    "count": 2,
                    "number_prefix": "A-",
                    "start_number": 1,
                    "number_width": 3,
                }
            ]
        },
    }


@pytest.mark.anyio
async def test_parking_ledger_rejects_floor_or_zone_already_used_in_community() -> None:
    """一个小区只能有一套楼层与区域：已用过的楼层号或区域代号不得再新增。"""
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for parking API checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(hash_key=SecretStr("parking-api-session-key-at-least-32-bytes"))
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="楼层区域唯一性负责人",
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
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    first = await _preview_and_create(
                        client,
                        headers=owner_auth,
                        payload=_payload_with("B1", "A区", name="地下车库一期"),
                    )
                    assert first.status_code == 201, first.text

                    # 换了名字但楼层重复：小写也要挡住，并回显库里已有的写法
                    same_floor = await _preview_and_create(
                        client,
                        headers=owner_auth,
                        payload=_payload_with("b1", "B区", name="地下车库二期"),
                    )
                    assert same_floor.status_code == 409, same_floor.text
                    assert same_floor.json()["error"]["code"] == "DUPLICATE_RESOURCE"
                    assert same_floor.json()["error"]["message"] == (
                        "当前小区楼层 B1已设置，请改用其他编号"
                    )

                    # 楼层换了但区域代号重复
                    same_zone = await _preview_and_create(
                        client,
                        headers=owner_auth,
                        payload=_payload_with("B2", "A区", name="地下车库三期"),
                    )
                    assert same_zone.status_code == 409, same_zone.text
                    assert same_zone.json()["error"]["message"] == (
                        "当前小区区域代号 A区已设置，请改用其他编号"
                    )

                    # 楼层与区域都是新的：放行
                    fresh = await _preview_and_create(
                        client,
                        headers=owner_auth,
                        payload=_payload_with("B2", "B区", name="地下车库四期"),
                    )
                    assert fresh.status_code == 201, fresh.text
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
