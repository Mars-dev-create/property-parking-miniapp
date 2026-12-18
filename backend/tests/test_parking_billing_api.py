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
from app.domains.identity.security import SessionTokenManager
from app.infrastructure.database import get_session
from app.infrastructure.file_storage import FileStorage
from app.main import create_app
from app.models.audit_outbox import OutboxEvent
from app.models.billing import PropertyFeeBill
from app.models.buildings import Building, BuildingFloor, BuildingUnit, Room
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

from .test_parking_api import _preview_and_create, _preview_payload


async def _create_actor(
    session: AsyncSession,
    *,
    manager: SessionTokenManager,
    plan_code: str,
    label: str,
) -> dict[str, str]:
    role = await session.scalar(select(Role).where(Role.code == "OWNER", Role.is_system.is_(True)))
    plan = await session.scalar(select(Plan).where(Plan.code == plan_code))
    assert role is not None and plan is not None
    user = UserProfile(
        id=uuid4(),
        wechat_openid_hash=uuid4().hex * 2,
        wechat_openid_ciphertext=b"parking-billing-api-user",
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
            data_scope_type="TENANT_ALL",
            data_scope_json={},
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
    return {
        "Authorization": f"Bearer {tokens.access_token.get_secret_value()}",
        "tenant_id": str(tenant.id),
        "community_id": str(community.id),
    }


@pytest.mark.anyio
async def test_parking_billing_api_real_arrears_payment_proof_and_negative_control(
    tmp_path,
) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for parking billing API checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("parking-billing-session-key-at-least-32-bytes")
    )
    file_storage = FileStorage(tmp_path / "files")
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_auth = await _create_actor(
                    setup,
                    manager=manager,
                    plan_code="PROFESSIONAL",
                    label="车位费专业负责人",
                )
                basic_auth = await _create_actor(
                    setup,
                    manager=manager,
                    plan_code="BASIC",
                    label="车位费基础负责人",
                )
                foreign_auth = await _create_actor(
                    setup,
                    manager=manager,
                    plan_code="PROFESSIONAL",
                    label="车位费其他小区负责人",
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
                    first_space_id = layout.json()["data"]["items"][0]["space_id"]
                    assert layout.json()["data"]["items"][0]["has_arrears"] is False

                    billing_payload = {
                        "ledger_id": ledger_id,
                        "billing_period_start": "2025-01-01",
                        "billing_period_end": "2025-12-31",
                        "fixed_amount": "1200.00",
                        "due_date": "2025-12-31",
                    }

                    basic_denied = await client.post(
                        "/api/v1/billing/parking-bills/actions/generate",
                        headers={**basic_auth, "Idempotency-Key": str(uuid4())},
                        json=billing_payload,
                    )
                    assert basic_denied.status_code == 403
                    assert basic_denied.json()["error"]["code"] == "ENTITLEMENT_REQUIRED"

                    preview = await client.post(
                        "/api/v1/billing/parking-bills/actions/preview",
                        headers=owner_auth,
                        json=billing_payload,
                    )
                    assert preview.status_code == 200
                    assert preview.json()["data"] == {
                        "ledger_id": ledger_id,
                        "billing_period_start": "2025-01-01",
                        "billing_period_end": "2025-12-31",
                        "target_count": 2,
                        "ready_count": 2,
                        "existing_bill_count": 0,
                        "can_generate": True,
                        "amount_due": "2400.00",
                        "discount_amount": "0.00",
                        "amount_payable": "2400.00",
                        "issues": [],
                        "issues_truncated": False,
                    }

                    generated = await client.post(
                        "/api/v1/billing/parking-bills/actions/generate",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json=billing_payload,
                    )
                    assert generated.status_code == 201
                    assert generated.json()["data"]["created_count"] == 2
                    bill = generated.json()["data"]["items"][0]
                    second_bill = generated.json()["data"]["items"][1]
                    bill_id = bill["bill_id"]
                    if bill["space_id"] != first_space_id:
                        second_bill = bill
                        bill = generated.json()["data"]["items"][1]
                        bill_id = bill["bill_id"]

                    duplicate_preview = await client.post(
                        "/api/v1/billing/parking-bills/actions/preview",
                        headers=owner_auth,
                        json=billing_payload,
                    )
                    assert duplicate_preview.status_code == 200
                    assert duplicate_preview.json()["data"]["can_generate"] is False
                    assert duplicate_preview.json()["data"]["existing_bill_count"] == 2
                    assert len(duplicate_preview.json()["data"]["issues"]) == 2

                    issued = await client.get(
                        f"/api/v1/parking-bills/{bill_id}",
                        headers=owner_auth,
                    )
                    assert issued.status_code == 200
                    assert issued.json()["data"]["status"] == "overdue"

                    arrears_layout = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}/layout",
                        headers=owner_auth,
                    )
                    arrears_space = next(
                        item
                        for item in arrears_layout.json()["data"]["items"]
                        if item["space_id"] == first_space_id
                    )
                    assert arrears_space["has_arrears"] is True

                    png = bytes.fromhex(
                        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                        "0000000d4944415408d763f8cfc0f01f00050001ff89993d1d0000000049454e44"
                        "ae426082"
                    )
                    property_only_permission = set(app.dependency_overrides)
                    proof = await client.post(
                        "/api/v1/parking-payment-proofs",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        files={"file": ("车位费缴费凭证.png", png, "image/png")},
                    )
                    assert proof.status_code == 201
                    assert set(app.dependency_overrides) == property_only_permission
                    proof_id = proof.json()["data"]["proof_file_id"]
                    partial = await client.post(
                        f"/api/v1/parking-bills/{bill_id}/actions/record-payment",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "version": 1,
                            "amount": "400.00",
                            "method": "bank_transfer",
                            "paid_at": datetime.now(UTC).isoformat(),
                            "proof_file_id": proof_id,
                        },
                    )
                    assert partial.status_code == 201
                    assert partial.json()["data"]["bill"]["status"] == "overdue"
                    proof_content = await client.get(
                        f"/api/v1/parking-payment-proofs/{proof_id}/content",
                        headers=owner_auth,
                    )
                    assert proof_content.status_code == 200
                    assert proof_content.content == png

                    settled = await client.post(
                        f"/api/v1/parking-bills/{bill_id}/actions/record-payment",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "version": partial.json()["data"]["bill"]["version"],
                            "amount": "800.00",
                            "method": "cash",
                            "paid_at": datetime.now(UTC).isoformat(),
                        },
                    )
                    assert settled.status_code == 201
                    assert settled.json()["data"]["bill"]["status"] == "paid"
                    cleared_layout = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}/layout",
                        headers=owner_auth,
                    )
                    cleared_space = next(
                        item
                        for item in cleared_layout.json()["data"]["items"]
                        if item["space_id"] == first_space_id
                    )
                    assert cleared_space["has_arrears"] is False

                    reversed_payment = await client.post(
                        f"/api/v1/parking-payments/"
                        f"{settled.json()['data']['payment']['payment_id']}/actions/reverse",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "bill_version": settled.json()["data"]["bill"]["version"],
                            "reason": "录入金额有误",
                        },
                    )
                    assert reversed_payment.status_code == 201
                    assert reversed_payment.json()["data"]["bill"]["status"] == "overdue"
                    payments = await client.get(
                        f"/api/v1/parking-bills/{bill_id}/payments",
                        headers=owner_auth,
                    )
                    assert payments.status_code == 200
                    assert payments.json()["data"]["total"] == 3

                    second_issued = await client.get(
                        f"/api/v1/parking-bills/{second_bill['bill_id']}",
                        headers=owner_auth,
                    )
                    assert second_issued.status_code == 200
                    second_settled = await client.post(
                        f"/api/v1/parking-bills/{second_bill['bill_id']}/actions/record-payment",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "version": second_issued.json()["data"]["version"],
                            "amount": "1200.00",
                            "method": "cash",
                            "paid_at": datetime.now(UTC).isoformat(),
                        },
                    )
                    assert second_settled.status_code == 201
                    assert second_settled.json()["data"]["bill"]["status"] == "paid"

                    foreign_denied = await client.get(
                        f"/api/v1/parking-bills/{bill_id}",
                        headers=foreign_auth,
                    )
                    assert foreign_denied.status_code == 404

                negative = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                batch_events = list(
                    (
                        await negative.scalars(
                            select(OutboxEvent).where(
                                OutboxEvent.event_type == "parking_bills.generated"
                            )
                        )
                    ).all()
                )
                assert len(batch_events) >= 1
                tenant_id = owner_auth["tenant_id"]
                community_id = owner_auth["community_id"]
                owner_member = await negative.scalar(
                    select(GroupMember)
                    .join(Group, Group.id == GroupMember.group_id)
                    .where(
                        Group.tenant_id == tenant_id,
                        Group.primary_community_id == community_id,
                    )
                )
                assert owner_member is not None
                building = Building(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    community_id=community_id,
                    name="物业费负对照楼",
                    unit_count=1,
                    highest_floor=1,
                    start_floor=1,
                    rooms_per_floor=1,
                    generation_config={},
                    status="active",
                )
                negative.add(building)
                await negative.flush()
                unit = BuildingUnit(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_id=building.id,
                    unit_no=1,
                    name="1单元",
                    sort_order=1,
                    status="active",
                )
                negative.add(unit)
                await negative.flush()
                floor = BuildingFloor(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_id=building.id,
                    unit_id=unit.id,
                    floor_no=1,
                    floor_label="1F",
                    usage="residential",
                    sort_order=1,
                    status="active",
                )
                negative.add(floor)
                await negative.flush()
                room = Room(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_id=building.id,
                    unit_id=unit.id,
                    floor_no=1,
                    room_no="101",
                    display_name="1-101",
                    position_order=1,
                    status="active",
                )
                negative.add(room)
                await negative.flush()
                negative.add(
                    PropertyFeeBill(
                        id=uuid4(),
                        tenant_id=tenant_id,
                        community_id=community_id,
                        room_id=room.id,
                        billing_period_start=datetime(2025, 1, 1).date(),
                        billing_period_end=datetime(2025, 12, 31).date(),
                        billing_year=2025,
                        amount_due_cents=100000,
                        discount_amount_cents=0,
                        amount_payable_cents=100000,
                        amount_paid_cents=0,
                        due_date=datetime(2025, 12, 31).date(),
                        status="issued",
                        pricing_snapshot={"method": "fixed"},
                        issued_at=datetime.now(UTC),
                    )
                )
                await negative.commit()
                await negative.close()

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    layout_after_property_arrears = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}/layout",
                        headers=owner_auth,
                    )
                    second_space = next(
                        item
                        for item in layout_after_property_arrears.json()["data"]["items"]
                        if item["space_id"] != first_space_id
                    )
                    assert second_space["has_arrears"] is False
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
