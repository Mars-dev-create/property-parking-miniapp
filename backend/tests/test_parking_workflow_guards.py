import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.domains.organization.resource_scope import ResourceScope
from app.domains.parking.postgres_repository import (
    ParkingActorScope,
    ParkingLedgerDeletionBlockedError,
    ParkingSpaceDuplicateError,
    PostgresParkingRepository,
)
from app.domains.parking.reservations_repository import (
    ParkingReservationConflictError,
    PostgresParkingReservationRepository,
)
from app.domains.parking.schemas import (
    DeleteParkingLedgerRequest,
    ParkingReservationCreateRequest,
    UpdateParkingSpaceRequest,
)
from app.domains.parking.service import ParkingStateConflictError
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    Tenant,
    UserProfile,
)
from app.models.parking import ParkingLedger, ParkingSpace


@pytest.mark.anyio
async def test_parking_reservation_expiry_space_invariants_and_delete_guard() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for parking workflow guard checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            try:
                session = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                role = await session.scalar(
                    select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
                )
                assert role is not None
                user = UserProfile(
                    id=uuid4(),
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"parking-guard-user",
                    nickname="虚构车位流程负责人",
                    status="active",
                )
                session.add(user)
                await session.flush()
                tenant = Tenant(
                    id=uuid4(),
                    name="虚构车位流程物业",
                    owner_user_id=user.id,
                    status="active",
                )
                session.add(tenant)
                await session.flush()
                community = Community(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    name="虚构车位流程小区",
                    status="active",
                )
                session.add(community)
                await session.flush()
                group = Group(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    primary_community_id=community.id,
                    name="虚构车位流程运营组",
                    status="active",
                )
                session.add(group)
                await session.flush()
                member = GroupMember(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    group_id=group.id,
                    user_id=user.id,
                    role_id=role.id,
                    data_scope_type="TENANT_ALL",
                    data_scope_json={},
                    status="active",
                )
                session.add(member)
                await session.flush()

                ledger = ParkingLedger(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="虚构机械车库",
                    generation_mode="explicit",
                    generation_config_json={"ledger_name": "虚构机械车库"},
                    preview_fingerprint="c" * 64,
                    total_spaces=3,
                    status="active",
                )
                deletable_ledger = ParkingLedger(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="虚构空置车库",
                    generation_mode="explicit",
                    generation_config_json={"ledger_name": "虚构空置车库"},
                    preview_fingerprint="d" * 64,
                    total_spaces=1,
                    status="active",
                )
                session.add_all([ledger, deletable_ledger])
                await session.flush()

                parent = ParkingSpace(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    ledger_id=ledger.id,
                    space_no="M-001",
                    floor_label="B1",
                    zone_name="A区",
                    position_order=1,
                    space_type="tandem",
                    charging_enabled=False,
                    status="active",
                )
                session.add(parent)
                await session.flush()
                child = ParkingSpace(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    ledger_id=ledger.id,
                    space_no="M-002",
                    floor_label="B1",
                    zone_name="A区",
                    position_order=2,
                    space_type="tandem",
                    charging_enabled=False,
                    parent_space_id=parent.id,
                    status="active",
                )
                reservation_space = ParkingSpace(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    ledger_id=ledger.id,
                    space_no="R-001",
                    floor_label="B1",
                    zone_name="B区",
                    position_order=3,
                    space_type="normal",
                    charging_enabled=False,
                    status="active",
                )
                deletable_space = ParkingSpace(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    ledger_id=deletable_ledger.id,
                    space_no="E-001",
                    floor_label="B1",
                    zone_name="C区",
                    position_order=1,
                    space_type="normal",
                    charging_enabled=False,
                    status="active",
                )
                session.add_all([child, reservation_space, deletable_space])
                await session.flush()
                ledger_id = ledger.id
                deletable_ledger_id = deletable_ledger.id
                parent_id = parent.id
                parent_space_no = parent.space_no
                reservation_space_id = reservation_space.id
                reservation_space_version = reservation_space.version

                current_time = datetime.now(UTC)
                actor = ParkingActorScope(
                    user_id=user.id,
                    member_id=member.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    resource_scope=ResourceScope.all(),
                    business_date=current_time.date(),
                )
                reservations = PostgresParkingReservationRepository(session)
                parking = PostgresParkingRepository(session)

                first = await reservations.create(
                    actor=actor,
                    space_id=reservation_space_id,
                    payload=ParkingReservationCreateRequest(
                        reserved_for="虚构访客乙",
                        starts_at=current_time,
                        ends_at=current_time + timedelta(days=1),
                        space_version=reservation_space_version,
                    ),
                    idempotency_key=uuid4(),
                    request_id="guard-active",
                    now=current_time,
                )
                assert first.status == "active"

                with pytest.raises(ParkingReservationConflictError):
                    await reservations.create(
                        actor=actor,
                        space_id=reservation_space_id,
                        payload=ParkingReservationCreateRequest(
                            reserved_for="虚构访客甲",
                            starts_at=current_time - timedelta(hours=1),
                            ends_at=current_time,
                            space_version=reservation_space_version,
                        ),
                        idempotency_key=uuid4(),
                        request_id="guard-expired-end",
                        now=current_time,
                    )

                later = current_time + timedelta(days=2)
                listed = await reservations.list(
                    actor=actor,
                    space_id=reservation_space_id,
                    now=later,
                )
                assert [item.status for item in listed] == ["expired"]

                second = await reservations.create(
                    actor=actor,
                    space_id=reservation_space_id,
                    payload=ParkingReservationCreateRequest(
                        reserved_for="虚构访客丙",
                        starts_at=later,
                        ends_at=later + timedelta(days=1),
                        space_version=reservation_space_version,
                    ),
                    idempotency_key=uuid4(),
                    request_id="guard-after-expiry",
                    now=later,
                )
                assert second.status == "active"
                listed_after = await reservations.list(
                    actor=actor,
                    space_id=reservation_space_id,
                    now=later,
                )
                assert {item.status for item in listed_after} == {"active", "expired"}

                with pytest.raises(ParkingStateConflictError):
                    await parking.update_space(
                        actor=actor,
                        ledger_id=ledger_id,
                        space_id=parent_id,
                        payload=UpdateParkingSpaceRequest(version=1, floor_label="B2"),
                        idempotency_key=uuid4(),
                        request_id="guard-parent-floor",
                        now=current_time,
                    )
                with pytest.raises(ParkingStateConflictError):
                    await parking.update_space(
                        actor=actor,
                        ledger_id=ledger_id,
                        space_id=parent_id,
                        payload=UpdateParkingSpaceRequest(
                            version=1,
                            space_type="normal",
                        ),
                        idempotency_key=uuid4(),
                        request_id="guard-parent-type",
                        now=current_time,
                    )
                with pytest.raises(ParkingSpaceDuplicateError):
                    await parking.update_space(
                        actor=actor,
                        ledger_id=ledger_id,
                        space_id=reservation_space_id,
                        payload=UpdateParkingSpaceRequest(
                            version=reservation_space_version,
                            space_no=parent_space_no,
                        ),
                        idempotency_key=uuid4(),
                        request_id="guard-duplicate-number",
                        now=current_time,
                    )

                with pytest.raises(ParkingLedgerDeletionBlockedError):
                    await parking.delete(
                        actor=actor,
                        ledger_id=ledger_id,
                        payload=DeleteParkingLedgerRequest(version=1, reason="验证删除保护"),
                        idempotency_key=uuid4(),
                        request_id="guard-delete-blocked",
                        now=current_time,
                    )
                deleted = await parking.delete(
                    actor=actor,
                    ledger_id=deletable_ledger_id,
                    payload=DeleteParkingLedgerRequest(version=1, reason="删除空置车库"),
                    idempotency_key=uuid4(),
                    request_id="guard-delete-empty",
                    now=current_time,
                )
                assert deleted.deleted is True
                await session.close()
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
