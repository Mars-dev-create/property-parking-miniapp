import os
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.domains.assets.cascade import delete_shop_cascade
from app.domains.billing.postgres_repository import BillDuplicateError
from app.domains.billing.schemas import (
    GenerateShopBillRequest,
    RecordPaymentRequest,
    ReversePaymentRequest,
)
from app.domains.billing.service import BillingRuleViolationError
from app.domains.billing.shop_postgres_repository import (
    PostgresShopBillingRepository,
    ShopBillingActorScope,
)
from app.domains.organization.resource_scope import ResourceScope
from app.models.files import FileBinding, StoredFile
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    Tenant,
    UserProfile,
)
from app.models.shops import Shop


@pytest.mark.anyio
async def test_shop_billing_full_lifecycle_and_constraints() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for shop billing checks")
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
                    wechat_openid_ciphertext=b"night15-user",
                    nickname="虚构商铺费负责人",
                    status="active",
                )
                session.add(user)
                await session.flush()
                tenant = Tenant(
                    id=uuid4(),
                    name="虚构商铺费物业",
                    owner_user_id=user.id,
                    status="active",
                )
                session.add(tenant)
                await session.flush()
                community = Community(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    name="虚构商铺费小区",
                    status="active",
                )
                session.add(community)
                await session.flush()
                group = Group(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    primary_community_id=community.id,
                    name="虚构商铺费运营组",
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
                shop = Shop(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    building_id=None,
                    shop_no="N15-A101",
                    floor_no=1,
                    area_sqm=Decimal("86.50"),
                    business_type="retail",
                    operation_status="self_operated",
                    status="active",
                )
                session.add(shop)
                await session.flush()
                cross_year_shop = Shop(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    community_id=community.id,
                    building_id=None,
                    shop_no="N15-B201",
                    floor_no=2,
                    area_sqm=Decimal("52.00"),
                    business_type="service",
                    operation_status="vacant",
                    status="active",
                )
                session.add(cross_year_shop)
                await session.flush()
                cross_year_shop_id = cross_year_shop.id
                actor = ShopBillingActorScope(
                    user_id=user.id,
                    member_id=member.id,
                    tenant_id=tenant.id,
                    community_id=community.id,
                    resource_scope=ResourceScope.all(),
                    business_date=date(2026, 8, 14),
                )
                tenant_id = tenant.id
                community_id = community.id
                member_id = member.id
                shop_id = shop.id
                repository = PostgresShopBillingRepository(session)
                generated = await repository.generate_shop_bill(
                    actor=actor,
                    payload=GenerateShopBillRequest(
                        shop_id=shop.id,
                        billing_year=2026,
                        start_month=1,
                        end_month=1,
                        pricing_method="area",
                        unit_price="2.50",
                        discount_amount="16.25",
                        due_date="2026-12-31",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night15-generate",
                )
                bill = generated.items[0]
                assert bill.amount_due == Decimal("216.25")
                assert bill.amount_payable == Decimal("200.00")

                with pytest.raises(BillDuplicateError):
                    await repository.generate_shop_bill(
                        actor=actor,
                        payload=GenerateShopBillRequest(
                            shop_id=shop.id,
                            billing_year=2026,
                            pricing_method="fixed",
                            fixed_amount="200.00",
                            due_date="2026-12-31",
                        ),
                        idempotency_key=uuid4(),
                        request_id="night15-duplicate",
                    )
                await session.rollback()

                cross_year = await repository.generate_shop_bill(
                    actor=actor,
                    payload=GenerateShopBillRequest(
                        shop_id=cross_year_shop_id,
                        billing_year=2025,
                        start_month=11,
                        end_year=2026,
                        end_month=2,
                        pricing_method="fixed",
                        fixed_amount="400.00",
                        due_date="2026-03-31",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night15-cross-year",
                )
                cross_year_bill = cross_year.items[0]
                assert cross_year_bill.billing_year == 2025
                listed_2026 = await repository.list_shop_bills(
                    actor=actor,
                    shop_id=cross_year_shop_id,
                    billing_year=2026,
                )
                assert [item.bill_id for item in listed_2026.items] == [cross_year_bill.bill_id]
                listed_2025 = await repository.list_shop_bills(
                    actor=actor,
                    shop_id=cross_year_shop_id,
                    billing_year=2025,
                )
                assert [item.bill_id for item in listed_2025.items] == [cross_year_bill.bill_id]
                listed_2027 = await repository.list_shop_bills(
                    actor=actor,
                    shop_id=cross_year_shop_id,
                    billing_year=2027,
                )
                assert listed_2027.total == 0

                with pytest.raises(BillDuplicateError):
                    await repository.generate_shop_bill(
                        actor=actor,
                        payload=GenerateShopBillRequest(
                            shop_id=cross_year_shop_id,
                            billing_year=2025,
                            start_month=12,
                            end_year=2026,
                            end_month=3,
                            pricing_method="fixed",
                            fixed_amount="400.00",
                            due_date="2026-03-31",
                        ),
                        idempotency_key=uuid4(),
                        request_id="night15-overlap",
                    )
                await session.rollback()

                issued = await repository.get_bill(
                    actor=actor,
                    bill_id=bill.bill_id,
                )
                assert issued.status == "issued"
                partial = await repository.record_payment(
                    actor=actor,
                    bill_id=issued.bill_id,
                    payload=RecordPaymentRequest(
                        version=issued.version,
                        amount="80.00",
                        method="bank_transfer",
                        paid_at=datetime.now(UTC),
                    ),
                    idempotency_key=uuid4(),
                    request_id="night15-partial",
                )
                assert partial.bill.status == "partially_paid"
                with pytest.raises(BillingRuleViolationError):
                    await repository.record_payment(
                        actor=actor,
                        bill_id=issued.bill_id,
                        payload=RecordPaymentRequest(
                            version=partial.bill.version,
                            amount="121.00",
                            method="cash",
                            paid_at=datetime.now(UTC),
                        ),
                        idempotency_key=uuid4(),
                        request_id="night15-overpay",
                    )
                await session.rollback()
                partial_bill = await repository.get_bill(actor=actor, bill_id=issued.bill_id)
                settled = await repository.record_payment(
                    actor=actor,
                    bill_id=issued.bill_id,
                    payload=RecordPaymentRequest(
                        version=partial_bill.version,
                        amount="120.00",
                        method="cash",
                        paid_at=datetime.now(UTC),
                    ),
                    idempotency_key=uuid4(),
                    request_id="night15-settle",
                )
                assert settled.bill.status == "paid"
                settled_payment_id = settled.payment.payment_id
                reversed_payment = await repository.reverse_payment(
                    actor=actor,
                    payment_id=settled.payment.payment_id,
                    payload=ReversePaymentRequest(
                        bill_version=settled.bill.version,
                        reason="录入金额有误",
                    ),
                    idempotency_key=uuid4(),
                    request_id="night15-reverse",
                )
                assert reversed_payment.bill.status == "partially_paid"
                assert reversed_payment.payment.amount == Decimal("-120.00")
                payments = await repository.list_payments(
                    actor=actor,
                    bill_id=issued.bill_id,
                )
                assert payments.total == 3

                proof_file = StoredFile(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    community_id=community_id,
                    object_key=f"payment-proof/{uuid4()}.png",
                    original_name="虚构缴费凭证.png",
                    purpose="payment_proof",
                    content_type="image/png",
                    size_bytes=128,
                    sha256="b" * 64,
                    scan_status="clean",
                    uploaded_by_member_id=member_id,
                    status="active",
                )
                session.add(proof_file)
                await session.flush()
                payment_binding = FileBinding(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    community_id=community_id,
                    file_id=proof_file.id,
                    resource_type="payment",
                    resource_id=settled_payment_id,
                    binding_type="payment_proof",
                    sort_order=0,
                    bound_by_member_id=member_id,
                    status="active",
                )
                session.add(payment_binding)
                await session.flush()
                payment_binding_id = payment_binding.id
                proof_file_id = proof_file.id

                shop = await session.get(Shop, shop_id)
                assert shop is not None
                await delete_shop_cascade(session, shop=shop)
                await session.flush()

                assert (
                    await session.scalar(
                        select(FileBinding.id).where(FileBinding.id == payment_binding_id)
                    )
                    is None
                )
                assert (
                    await session.scalar(
                        select(StoredFile.id).where(StoredFile.id == proof_file_id)
                    )
                    == proof_file_id
                )
                await session.close()
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
