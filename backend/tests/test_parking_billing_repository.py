import os
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.domains.billing.parking_postgres_repository import (
    ParkingBillingActorScope,
    PostgresParkingBillingRepository,
)
from app.domains.billing.postgres_repository import BillDuplicateError, BillNotFoundError
from app.domains.billing.schemas import (
    GenerateParkingBillsRequest,
    RecordPaymentRequest,
    ReversePaymentRequest,
)
from app.domains.billing.service import BillingRuleViolationError
from app.domains.organization.resource_scope import ResourceScope
from app.models.billing import ParkingFeeBill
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
async def test_parking_billing_batch_lifecycle_payments_and_scope() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for parking billing checks")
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
                    wechat_openid_ciphertext=b"night20-user",
                    nickname="虚构车位费负责人",
                    status="active",
                )
                session.add(user)
                await session.flush()
                tenant = Tenant(
                    id=uuid4(),
                    name="虚构车位费物业",
                    owner_user_id=user.id,
                    status="active",
                )
                session.add(tenant)
                await session.flush()
                community = Community(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    name="虚构车位费小区",
                    status="active",
                )
                foreign_community = Community(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    name="虚构其他小区",
                    status="active",
                )
                session.add_all([community, foreign_community])
                await session.flush()
                group = Group(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    primary_community_id=community.id,
                    name="虚构车位费运营组",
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
                ledger = ParkingLedger(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="Night 20 车库",
                    generation_mode="explicit",
                    generation_config_json={"ledger_name": "Night 20 车库"},
                    preview_fingerprint="a" * 64,
                    total_spaces=2,
                    status="active",
                )
                foreign_ledger = ParkingLedger(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=foreign_community.id,
                    name="其他小区车库",
                    generation_mode="explicit",
                    generation_config_json={"ledger_name": "其他小区车库"},
                    preview_fingerprint="b" * 64,
                    total_spaces=1,
                    status="active",
                )
                session.add_all([ledger, foreign_ledger])
                await session.flush()
                first_space = ParkingSpace(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    ledger_id=ledger.id,
                    space_no="N20-A001",
                    floor_label="B1",
                    zone_name="A区",
                    position_order=1,
                    space_type="normal",
                    charging_enabled=False,
                    status="active",
                )
                second_space = ParkingSpace(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    ledger_id=ledger.id,
                    space_no="N20-A002",
                    floor_label="B1",
                    zone_name="A区",
                    position_order=2,
                    space_type="normal",
                    charging_enabled=False,
                    status="active",
                )
                foreign_space = ParkingSpace(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=foreign_community.id,
                    ledger_id=foreign_ledger.id,
                    space_no="OTHER-001",
                    floor_label="B1",
                    zone_name="Z区",
                    position_order=1,
                    space_type="normal",
                    charging_enabled=False,
                    status="active",
                )
                session.add_all([first_space, second_space, foreign_space])
                await session.flush()
                ledger_id = ledger.id
                foreign_ledger_id = foreign_ledger.id
                tenant_id = tenant.id
                community_id = community.id
                first_space_id = first_space.id
                second_space_id = second_space.id
                actor = ParkingBillingActorScope(
                    user_id=user.id,
                    member_id=member.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    resource_scope=ResourceScope.all(),
                    business_date=date(2026, 8, 15),
                )
                repository = PostgresParkingBillingRepository(session)
                current_time = datetime.now(UTC)
                generated = await repository.generate_bills(
                    actor=actor,
                    payload=GenerateParkingBillsRequest(
                        ledger_id=ledger_id,
                        billing_period_start="2026-01-01",
                        billing_period_end="2026-08-14",
                        fixed_amount="1200.00",
                        discount_amount="100.00",
                        due_date="2026-08-14",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night20-generate",
                    now=current_time,
                )
                assert generated.created_count == 2
                assert {item.space_id for item in generated.items} == {
                    first_space_id,
                    second_space_id,
                }
                assert all(item.amount_payable == Decimal("1100.00") for item in generated.items)

                with pytest.raises(BillDuplicateError):
                    await repository.generate_bills(
                        actor=actor,
                        payload=GenerateParkingBillsRequest(
                            ledger_id=ledger_id,
                            space_ids=[first_space_id],
                            billing_period_start="2026-01-01",
                            billing_period_end="2026-08-14",
                            fixed_amount="1200.00",
                            due_date="2026-08-14",
                        ),
                        idempotency_key=uuid4(),
                        request_id="night20-duplicate",
                    )
                await session.rollback()

                overlapping_preview = await repository.preview_bills(
                    actor=actor,
                    payload=GenerateParkingBillsRequest(
                        ledger_id=ledger_id,
                        space_ids=[first_space_id],
                        billing_period_start="2026-06-01",
                        billing_period_end="2026-09-30",
                        fixed_amount="1200.00",
                        due_date="2026-09-30",
                    ),
                )
                assert overlapping_preview.existing_bill_count == 1
                assert overlapping_preview.can_generate is False
                with pytest.raises(BillDuplicateError):
                    await repository.generate_bills(
                        actor=actor,
                        payload=GenerateParkingBillsRequest(
                            ledger_id=ledger_id,
                            space_ids=[first_space_id],
                            billing_period_start="2026-06-01",
                            billing_period_end="2026-09-30",
                            fixed_amount="1200.00",
                            due_date="2026-09-30",
                        ),
                        idempotency_key=uuid4(),
                        request_id="night20-overlap",
                    )
                await session.rollback()

                adjacent = await repository.generate_bills(
                    actor=actor,
                    payload=GenerateParkingBillsRequest(
                        ledger_id=ledger_id,
                        space_ids=[first_space_id],
                        billing_period_start="2026-08-15",
                        billing_period_end="2026-12-31",
                        fixed_amount="1200.00",
                        due_date="2026-12-31",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night20-adjacent",
                )
                assert adjacent.created_count == 1
                await session.rollback()

                session.add(
                    ParkingFeeBill(
                        id=uuid4(),
                        tenant_id=tenant_id,
                        community_id=community_id,
                        ledger_id=ledger_id,
                        space_id=first_space_id,
                        billing_period_start=date(2026, 2, 1),
                        billing_period_end=date(2026, 3, 1),
                        billing_year=2026,
                        amount_due_cents=10000,
                        amount_payable_cents=10000,
                        amount_paid_cents=0,
                        due_date=date(2026, 3, 1),
                        status="issued",
                        issued_at=current_time,
                        pricing_snapshot={"version": 1, "method": "direct"},
                    )
                )
                with pytest.raises(IntegrityError) as exclusion_error:
                    await session.flush()
                assert "ex_parking_fee_bills_space_period_active" in str(exclusion_error.value.orig)
                await session.rollback()

                with pytest.raises(BillNotFoundError):
                    await repository.generate_bills(
                        actor=actor,
                        payload=GenerateParkingBillsRequest(
                            ledger_id=foreign_ledger_id,
                            billing_period_start="2026-01-01",
                            billing_period_end="2026-12-31",
                            fixed_amount="1200.00",
                            due_date="2026-12-31",
                        ),
                        idempotency_key=uuid4(),
                        request_id="night20-cross-community",
                    )
                await session.rollback()

                issued = await repository.get_bill(
                    actor=actor,
                    bill_id=generated.items[0].bill_id,
                    today=current_time.date(),
                )
                assert issued.status == "overdue"
                partial = await repository.record_payment(
                    actor=actor,
                    bill_id=issued.bill_id,
                    payload=RecordPaymentRequest(
                        version=issued.version,
                        amount="400.00",
                        method="bank_transfer",
                        paid_at=current_time,
                    ),
                    idempotency_key=uuid4(),
                    request_id="night20-partial",
                    now=current_time,
                )
                assert partial.bill.status == "overdue"
                assert partial.bill.outstanding_amount == Decimal("700.00")
                with pytest.raises(BillingRuleViolationError):
                    await repository.record_payment(
                        actor=actor,
                        bill_id=issued.bill_id,
                        payload=RecordPaymentRequest(
                            version=partial.bill.version,
                            amount="701.00",
                            method="cash",
                            paid_at=current_time,
                        ),
                        idempotency_key=uuid4(),
                        request_id="night20-overpay",
                    )
                await session.rollback()

                partial_bill = await repository.get_bill(
                    actor=actor,
                    bill_id=issued.bill_id,
                    today=current_time.date(),
                )
                settled = await repository.record_payment(
                    actor=actor,
                    bill_id=issued.bill_id,
                    payload=RecordPaymentRequest(
                        version=partial_bill.version,
                        amount="700.00",
                        method="cash",
                        paid_at=current_time,
                    ),
                    idempotency_key=uuid4(),
                    request_id="night20-settle",
                    now=current_time,
                )
                assert settled.bill.status == "paid"
                reversed_payment = await repository.reverse_payment(
                    actor=actor,
                    payment_id=settled.payment.payment_id,
                    payload=ReversePaymentRequest(
                        bill_version=settled.bill.version,
                        reason="录入金额有误",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night20-reverse",
                    now=current_time,
                )
                assert reversed_payment.bill.status == "overdue"
                assert reversed_payment.payment.amount == Decimal("-700.00")
                payments = await repository.list_payments(
                    actor=actor,
                    bill_id=issued.bill_id,
                )
                assert payments.total == 3
                await session.close()
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
