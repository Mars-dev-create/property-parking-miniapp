import os
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.domains.billing.schemas import RecordPaymentRequest, ReversePaymentRequest
from app.domains.organization.resource_scope import ResourceScope
from app.domains.utilities.postgres_repository import (
    PostgresUtilityRepository,
    UtilityActorScope,
)
from app.domains.utilities.schemas import (
    CorrectUtilityRecordRequest,
    CreateUtilityMeterRequest,
    CreateUtilityRecordRequest,
    ReplaceUtilityMeterRequest,
)
from app.domains.utilities.service import UtilityRuleViolationError, UtilityStateConflictError
from app.models.billing import Payment
from app.models.buildings import Building, BuildingUnit, Room
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    Tenant,
    UserProfile,
)
from app.models.parking import ParkingLedger, ParkingSpace
from app.models.shops import Shop


@pytest.mark.anyio
async def test_room_shop_and_parking_utilities_share_payment_and_correction_contracts() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for Night 21 utility checks")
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
                    wechat_openid_ciphertext=b"night16-user",
                    nickname="虚构水电负责人",
                    status="active",
                )
                session.add(user)
                await session.flush()
                tenant = Tenant(
                    id=uuid4(),
                    name="虚构水电物业",
                    owner_user_id=user.id,
                    status="active",
                )
                session.add(tenant)
                await session.flush()
                community = Community(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    name="虚构水电小区",
                    status="active",
                )
                session.add(community)
                await session.flush()
                group = Group(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    primary_community_id=community.id,
                    name="虚构水电运营组",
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
                building = Building(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="水电一号楼",
                    unit_count=1,
                    start_floor=1,
                    highest_floor=1,
                    rooms_per_floor=1,
                    generation_config={},
                    status="active",
                )
                session.add_all([member, building])
                await session.flush()
                unit = BuildingUnit(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    building_id=building.id,
                    unit_no=1,
                    name="1单元",
                    sort_order=1,
                    status="active",
                )
                session.add(unit)
                await session.flush()
                room = Room(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    building_id=building.id,
                    unit_id=unit.id,
                    floor_no=1,
                    room_no="101",
                    display_name="1-101",
                    position_order=1,
                    status="active",
                )
                shop = Shop(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    building_id=building.id,
                    shop_no="S101",
                    floor_no=1,
                    area_sqm=Decimal("60.00"),
                    business_type="retail",
                    operation_status="self_operated",
                    status="active",
                )
                ledger = ParkingLedger(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="Night 21 车位水电",
                    generation_mode="explicit",
                    generation_config_json={"ledger_name": "Night 21 车位水电"},
                    preview_fingerprint="c" * 64,
                    total_spaces=1,
                    status="active",
                )
                session.add_all([room, shop, ledger])
                await session.flush()
                parking_space = ParkingSpace(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    ledger_id=ledger.id,
                    space_no="N21-A001",
                    floor_label="B1",
                    zone_name="充电区",
                    position_order=1,
                    space_type="normal",
                    charging_enabled=True,
                    status="active",
                )
                session.add(parking_space)
                await session.flush()
                room_id = room.id
                shop_id = shop.id
                parking_space_id = parking_space.id
                actor = UtilityActorScope(
                    user_id=user.id,
                    member_id=member.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    resource_scope=ResourceScope.all(),
                    business_date=date(2026, 8, 14),
                )
                repository = PostgresUtilityRepository(session)

                room_meter = await repository.create_meter(
                    actor=actor,
                    room_id=room_id,
                    payload=CreateUtilityMeterRequest(
                        utility_type="water",
                        meter_kind="fixed",
                        meter_number="R-W-001",
                        installed_on="2026-01-01",
                        initial_reading="100.000",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night16-room-meter",
                )
                shop_meter = await repository.create_shop_meter(
                    actor=actor,
                    shop_id=shop_id,
                    payload=CreateUtilityMeterRequest(
                        utility_type="electricity",
                        meter_kind="fixed",
                        meter_number="S-E-001",
                        installed_on="2026-01-01",
                        initial_reading="10.000",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night16-shop-meter",
                )
                parking_meter = await repository.create_parking_meter(
                    actor=actor,
                    parking_space_id=parking_space_id,
                    payload=CreateUtilityMeterRequest(
                        utility_type="electricity",
                        meter_kind="fixed",
                        meter_number="P-E-001",
                        installed_on="2026-01-01",
                        initial_reading="50.000",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night21-parking-meter",
                )
                assert room_meter.room_id == room_id and room_meter.shop_id is None
                assert shop_meter.shop_id == shop_id and shop_meter.room_id is None
                assert parking_meter.parking_space_id == parking_space_id
                assert parking_meter.room_id is None and parking_meter.shop_id is None

                # 物业自用表可以登记，但不能从户号单录路径生成业主账单。
                await repository.create_meter(
                    actor=actor,
                    room_id=room_id,
                    payload=CreateUtilityMeterRequest(
                        utility_type="electricity",
                        meter_kind="property",
                        meter_number=None,
                        installed_on="2026-01-01",
                        initial_reading="0.000",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night21-property-meter",
                )
                with pytest.raises(UtilityRuleViolationError, match="物业自用表"):
                    await repository.create_record(
                        actor=actor,
                        room_id=room_id,
                        payload=CreateUtilityRecordRequest(
                            utility_type="electricity",
                            billing_year=2026,
                            billing_month=8,
                            current_reading="10.000",
                            unit_price="0.5500",
                            due_date="2026-12-31",
                        ),
                        idempotency_key=uuid4(),
                        request_id="night21-property-record",
                    )

                async def issued_record(*, asset_kind: str):
                    payload = CreateUtilityRecordRequest(
                        utility_type="water" if asset_kind == "room" else "electricity",
                        billing_year=2026,
                        billing_month=8,
                        current_reading=(
                            "105.000"
                            if asset_kind == "room"
                            else "20.000"
                            if asset_kind == "shop"
                            else "60.000"
                        ),
                        unit_price="3.0000" if asset_kind == "room" else "0.8000",
                        due_date="2026-12-31",
                    )
                    if asset_kind == "room":
                        created = await repository.create_record(
                            actor=actor,
                            room_id=room_id,
                            payload=payload,
                            idempotency_key=uuid4(),
                            request_id="night16-room-record",
                        )
                    elif asset_kind == "shop":
                        created = await repository.create_shop_record(
                            actor=actor,
                            shop_id=shop_id,
                            payload=payload,
                            idempotency_key=uuid4(),
                            request_id="night16-shop-record",
                        )
                    else:
                        created = await repository.create_parking_record(
                            actor=actor,
                            parking_space_id=parking_space_id,
                            payload=payload,
                            idempotency_key=uuid4(),
                            request_id="night21-parking-record",
                        )
                    return created

                room_record = await issued_record(asset_kind="room")
                shop_record = await issued_record(asset_kind="shop")
                parking_record = await issued_record(asset_kind="parking")
                assert room_record.amount_payable == Decimal("15.00")
                assert shop_record.amount_payable == Decimal("8.00")
                assert parking_record.amount_payable == Decimal("8.00")

                room_payment = await repository.record_payment(
                    actor=actor,
                    record_id=room_record.record_id,
                    payload=RecordPaymentRequest(
                        version=room_record.version,
                        amount="5.00",
                        method="cash",
                        paid_at=datetime.now(UTC),
                    ),
                    idempotency_key=uuid4(),
                    request_id="night16-room-payment",
                )
                assert room_payment.record.payment_status == "partially_paid"
                assert room_payment.record.outstanding_amount == Decimal("10.00")
                shop_payment = await repository.record_payment(
                    actor=actor,
                    record_id=shop_record.record_id,
                    payload=RecordPaymentRequest(
                        version=shop_record.version,
                        amount="8.00",
                        method="bank_transfer",
                        paid_at=datetime.now(UTC),
                    ),
                    idempotency_key=uuid4(),
                    request_id="night16-shop-payment",
                )
                assert shop_payment.record.payment_status == "paid"
                parking_payment = await repository.record_payment(
                    actor=actor,
                    record_id=parking_record.record_id,
                    payload=RecordPaymentRequest(
                        version=parking_record.version,
                        amount="3.00",
                        method="cash",
                        paid_at=datetime.now(UTC),
                    ),
                    idempotency_key=uuid4(),
                    request_id="night21-parking-payment",
                )
                assert parking_payment.record.payment_status == "partially_paid"
                assert parking_payment.record.outstanding_amount == Decimal("5.00")

                with pytest.raises(UtilityRuleViolationError):
                    await repository.record_payment(
                        actor=actor,
                        record_id=room_record.record_id,
                        payload=RecordPaymentRequest(
                            version=room_payment.record.version,
                            amount="10.01",
                            method="cash",
                            paid_at=datetime.now(UTC),
                        ),
                        idempotency_key=uuid4(),
                        request_id="night16-room-overpay",
                    )
                await session.rollback()

                with pytest.raises(UtilityStateConflictError):
                    await repository.correct_record(
                        actor=actor,
                        record_id=shop_record.record_id,
                        payload=CorrectUtilityRecordRequest(
                            version=shop_payment.record.version,
                            current_reading="21.000",
                            unit_price="0.8000",
                            due_date="2026-12-31",
                            reason="缴费后尝试更正",
                        ),
                        idempotency_key=uuid4(),
                        request_id="night16-paid-correction",
                    )
                await session.rollback()

                room_current = await repository.list_records(actor=actor, room_id=room_id)
                shop_current = await repository.list_shop_records(actor=actor, shop_id=shop_id)
                parking_current = await repository.list_parking_records(
                    actor=actor,
                    parking_space_id=parking_space_id,
                )
                room_reversal = await repository.reverse_payment(
                    actor=actor,
                    payment_id=room_payment.payment.payment_id,
                    payload=ReversePaymentRequest(
                        bill_version=room_current.items[0].version,
                        reason="现金登记有误",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night16-room-reversal",
                )
                shop_reversal = await repository.reverse_payment(
                    actor=actor,
                    payment_id=shop_payment.payment.payment_id,
                    payload=ReversePaymentRequest(
                        bill_version=shop_current.items[0].version,
                        reason="转账登记有误",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night16-shop-reversal",
                )
                parking_reversal = await repository.reverse_payment(
                    actor=actor,
                    payment_id=parking_payment.payment.payment_id,
                    payload=ReversePaymentRequest(
                        bill_version=parking_current.items[0].version,
                        reason="车位电费现金登记有误",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night21-parking-reversal",
                )
                assert room_reversal.record.amount_paid == Decimal("0.00")
                assert shop_reversal.record.amount_paid == Decimal("0.00")
                assert parking_reversal.record.amount_paid == Decimal("0.00")

                correction = await repository.correct_record(
                    actor=actor,
                    record_id=shop_record.record_id,
                    payload=CorrectUtilityRecordRequest(
                        version=shop_reversal.record.version,
                        current_reading="21.000",
                        unit_price="0.8000",
                        due_date="2026-12-31",
                        reason="冲正后修正抄表读数",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night16-shop-correction",
                )
                assert correction.shop_id == shop_id
                assert correction.supersedes_id == shop_record.record_id

                parking_correction = await repository.correct_record(
                    actor=actor,
                    record_id=parking_record.record_id,
                    payload=CorrectUtilityRecordRequest(
                        version=parking_reversal.record.version,
                        current_reading="61.000",
                        unit_price="0.8000",
                        due_date="2026-12-31",
                        reason="冲正后修正车位电表读数",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night21-parking-correction",
                )
                assert parking_correction.parking_space_id == parking_space_id
                assert parking_correction.supersedes_id == parking_record.record_id

                with pytest.raises(UtilityStateConflictError, match="最终读数"):
                    await repository.replace_meter(
                        actor=actor,
                        meter_id=room_meter.meter_id,
                        payload=ReplaceUtilityMeterRequest(
                            version=room_meter.version,
                            new_meter_number="R-W-002",
                            replaced_at=datetime.now(UTC),
                            old_final_reading="110.000",
                            new_initial_reading="0.000",
                            reason="旧表存在未出账用量",
                        ),
                        idempotency_key=uuid4(),
                        request_id="night16-room-replacement-gap",
                    )

                replacement = await repository.replace_meter(
                    actor=actor,
                    meter_id=room_meter.meter_id,
                    payload=ReplaceUtilityMeterRequest(
                        version=room_meter.version,
                        new_meter_number="R-W-002",
                        replaced_at=datetime.now(UTC),
                        old_final_reading="105.000",
                        new_initial_reading="0.000",
                        reason="水表损坏换表",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night16-room-replacement-cleared",
                )
                assert replacement.old_meter.status == "inactive"
                assert replacement.old_final_reading == Decimal("105.000")

                september_shop_record = await repository.create_shop_record(
                    actor=actor,
                    shop_id=shop_id,
                    payload=CreateUtilityRecordRequest(
                        utility_type="electricity",
                        billing_year=2026,
                        billing_month=9,
                        current_reading="22.000",
                        unit_price="0.8000",
                        due_date="2026-12-31",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night16-shop-september",
                )
                with pytest.raises(UtilityStateConflictError, match="更晚账期"):
                    await repository.correct_record(
                        actor=actor,
                        record_id=correction.record_id,
                        payload=CorrectUtilityRecordRequest(
                            version=correction.version,
                            current_reading="21.500",
                            unit_price="0.8000",
                            due_date="2026-12-31",
                            reason="尝试更正已存在后续账期的记录",
                        ),
                        idempotency_key=uuid4(),
                        request_id="night16-stale-correction",
                    )
                latest_correction = await repository.correct_record(
                    actor=actor,
                    record_id=september_shop_record.record_id,
                    payload=CorrectUtilityRecordRequest(
                        version=september_shop_record.version,
                        current_reading="22.500",
                        unit_price="0.8000",
                        due_date="2026-12-31",
                        reason="更正最新账期读数",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night16-latest-correction",
                )
                assert latest_correction.supersedes_id == september_shop_record.record_id

                payments = list(
                    (
                        await session.scalars(
                            select(Payment).where(
                                Payment.utility_record_id.in_(
                                    [
                                        room_record.record_id,
                                        shop_record.record_id,
                                        parking_record.record_id,
                                    ]
                                )
                            )
                        )
                    ).all()
                )
                assert len(payments) == 6
                assert all(payment.property_fee_bill_id is None for payment in payments)
                assert all(payment.shop_fee_bill_id is None for payment in payments)
                assert all(payment.parking_fee_bill_id is None for payment in payments)
                assert all(payment.utility_record_id is not None for payment in payments)
                await session.close()
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
