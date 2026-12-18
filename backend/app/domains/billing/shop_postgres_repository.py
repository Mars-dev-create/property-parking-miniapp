from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.billing.postgres_repository import (
    BillDuplicateError,
    BillingActorScope,
    BillNotFoundError,
    PaymentNotFoundError,
)
from app.domains.billing.schemas import (
    BillPaymentsData,
    BillRiskActionRequest,
    GenerateShopBillData,
    GenerateShopBillRequest,
    PaymentData,
    RecordPaymentRequest,
    ReversePaymentRequest,
    ShopBillData,
    ShopBillsData,
    ShopPaymentMutationData,
)
from app.domains.billing.service import (
    BillingRuleViolationError,
    BillStateConflictError,
    area_amount_to_cents,
    build_billing_fingerprint,
    cents_to_money,
    money_to_cents,
    resolve_effective_bill_status,
    settlement_status,
)
from app.domains.files.postgres_repository import FileNotAvailableError
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.resource_scope import ResourceScope, shop_scope_condition
from app.models.billing import Payment, ShopFeeBill
from app.models.files import FileBinding, StoredFile
from app.models.shops import Shop


@dataclass(frozen=True)
class ShopBillingActorScope(BillingActorScope):
    pass


def _shop_scope_condition(scope: ResourceScope):
    return shop_scope_condition(
        scope,
        shop_column=Shop.id,
        building_column=Shop.building_id,
    )


class PostgresShopBillingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def generate_shop_bill(
        self,
        *,
        actor: ShopBillingActorScope,
        payload: GenerateShopBillRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> GenerateShopBillData:
        current_time = now or datetime.now(UTC)
        batch_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            shop = await self._require_shop(
                session,
                actor=actor,
                shop_id=payload.shop_id,
                active_only=True,
            )
            period_start, period_end = self._bill_period(payload)
            existing = await session.scalar(
                select(ShopFeeBill.id).where(
                    ShopFeeBill.tenant_id == actor.tenant_id,
                    ShopFeeBill.community_id == actor.community_id,
                    ShopFeeBill.shop_id == shop.id,
                    ShopFeeBill.billing_period_start <= period_end,
                    ShopFeeBill.billing_period_end >= period_start,
                    ShopFeeBill.status != "void",
                )
            )
            if existing is not None:
                raise BillDuplicateError("该商铺在所选账期内已有有效账单")
            amount_due_cents, discount_cents, snapshot = self._pricing_for_shop(
                shop=shop,
                payload=payload,
            )
            bill = ShopFeeBill(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                shop_id=shop.id,
                billing_period_start=period_start,
                billing_period_end=period_end,
                billing_year=payload.billing_year,
                amount_due_cents=amount_due_cents,
                discount_amount_cents=discount_cents,
                amount_payable_cents=amount_due_cents - discount_cents,
                amount_paid_cents=0,
                due_date=payload.due_date,
                status="issued",
                issued_at=current_time,
                pricing_snapshot=snapshot,
            )
            session.add(bill)
            await session.flush()
            item = self._bill_data(bill, today=actor.business_date)
            response = GenerateShopBillData(
                batch_id=batch_id,
                created_count=1,
                items=[item],
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=response.model_dump(mode="json"),
                resource_type="shop_bill_batch",
                resource_id=batch_id,
                before={},
                after={
                    "shop_id": str(shop.id),
                    "billing_year": payload.billing_year,
                    "pricing_method": payload.pricing_method,
                    "amount_payable": str(item.amount_payable),
                },
                event_type="shop_bills.generated",
                event_payload={
                    "batch_id": str(batch_id),
                    "shop_id": str(shop.id),
                    "billing_year": payload.billing_year,
                    "created_count": 1,
                },
                reason="生成商铺费账单并立即生效",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="shop_bill.generate",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_billing_fingerprint(
                        action="shop_bill.generate",
                        resource_id=payload.shop_id,
                        payload=payload.model_dump(mode="json"),
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            constraint_name = getattr(error.orig, "constraint_name", None) or getattr(
                getattr(error.orig, "__cause__", None), "constraint_name", None
            )
            if constraint_name == "ex_shop_fee_bills_shop_period_active":
                raise BillDuplicateError("该商铺在所选账期内已有有效账单") from error
            raise
        return GenerateShopBillData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def list_shop_bills(
        self,
        *,
        actor: ShopBillingActorScope,
        shop_id: UUID,
        billing_year: int | None = None,
        today: date | None = None,
    ) -> ShopBillsData:
        await self._require_shop(self.session, actor=actor, shop_id=shop_id)
        query = select(ShopFeeBill).where(
            ShopFeeBill.tenant_id == actor.tenant_id,
            ShopFeeBill.community_id == actor.community_id,
            ShopFeeBill.shop_id == shop_id,
        )
        if billing_year is not None:
            year_start = date(billing_year, 1, 1)
            year_end = date(billing_year, 12, 31)
            query = query.where(
                ShopFeeBill.billing_period_start <= year_end,
                ShopFeeBill.billing_period_end >= year_start,
            )
        bills = list(
            (
                await self.session.scalars(
                    query.order_by(
                        ShopFeeBill.billing_period_start.desc(),
                        ShopFeeBill.created_at.desc(),
                    )
                )
            ).all()
        )
        current_date = today or actor.business_date
        return ShopBillsData(
            shop_id=shop_id,
            items=[self._bill_data(bill, today=current_date) for bill in bills],
            total=len(bills),
        )

    async def get_bill(
        self,
        *,
        actor: ShopBillingActorScope,
        bill_id: UUID,
        today: date | None = None,
    ) -> ShopBillData:
        bill = await self._require_bill(self.session, actor=actor, bill_id=bill_id)
        return self._bill_data(bill, today=today or actor.business_date)

    async def void_bill(
        self,
        *,
        actor: ShopBillingActorScope,
        bill_id: UUID,
        payload: BillRiskActionRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ShopBillData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            bill = await self._locked_bill(session, actor=actor, bill_id=bill_id)
            await self._assert_writable_shop(session, actor=actor, bill=bill)
            self._assert_version(bill.version, payload.version)
            if bill.status != "issued" or bill.amount_paid_cents != 0:
                raise BillStateConflictError("only unpaid issued shop bills can be voided")
            before = self._bill_audit_snapshot(bill)
            bill.status = "void"
            bill.voided_at = current_time
            bill.version += 1
            await session.flush()
            data = self._bill_data(bill, today=actor.business_date)
            return self._bill_outcome(
                bill=bill,
                data=data,
                before=before,
                event_type="shop_bill.voided",
                reason=payload.reason,
            )

        result = await self._execute(
            actor=actor,
            resource_id=bill_id,
            action="shop_bill.void",
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return ShopBillData.model_validate(result.response_data)

    async def record_payment(
        self,
        *,
        actor: ShopBillingActorScope,
        bill_id: UUID,
        payload: RecordPaymentRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ShopPaymentMutationData:
        current_time = now or datetime.now(UTC)
        payment_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            bill = await self._locked_bill(session, actor=actor, bill_id=bill_id)
            await self._assert_writable_shop(session, actor=actor, bill=bill)
            self._assert_version(bill.version, payload.version)
            if bill.status not in {"issued", "partially_paid", "overdue"}:
                raise BillStateConflictError("shop bill does not accept payments in current state")
            proof = await self._payment_proof(session, actor=actor, file_id=payload.proof_file_id)
            amount_cents = money_to_cents(payload.amount)
            outstanding_cents = bill.amount_payable_cents - bill.amount_paid_cents
            if amount_cents > outstanding_cents:
                raise BillingRuleViolationError("缴费金额不能超过当前未缴金额")
            before = self._bill_audit_snapshot(bill)
            payment = Payment(
                id=payment_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                shop_fee_bill_id=bill.id,
                amount_cents=amount_cents,
                method=payload.method,
                source="manual",
                status="succeeded",
                paid_at=payload.paid_at,
                operator_member_id=actor.member_id,
                proof_file_id=payload.proof_file_id,
            )
            session.add(payment)
            if proof is not None:
                session.add(
                    FileBinding(
                        id=uuid4(),
                        tenant_id=actor.tenant_id,
                        community_id=actor.community_id,
                        file_id=proof.id,
                        resource_type="payment",
                        resource_id=payment.id,
                        binding_type="payment_proof",
                        sort_order=0,
                        bound_by_member_id=actor.member_id,
                        status="active",
                    )
                )
                proof.expires_at = None
                proof.version += 1
            bill.amount_paid_cents += amount_cents
            bill.status = settlement_status(
                amount_payable_cents=bill.amount_payable_cents,
                amount_paid_cents=bill.amount_paid_cents,
            )
            bill.version += 1
            await session.flush()
            data = ShopPaymentMutationData(
                bill=self._bill_data(bill, today=actor.business_date),
                payment=self._payment_data(payment),
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="payment",
                resource_id=payment.id,
                before=before,
                after=self._bill_audit_snapshot(bill),
                event_type="shop_bill.payment_recorded",
                event_payload={
                    "bill_id": str(bill.id),
                    "shop_id": str(bill.shop_id),
                    "payment_id": str(payment.id),
                    "amount": str(cents_to_money(payment.amount_cents)),
                    "bill_status": data.bill.status,
                    "version": bill.version,
                },
                reason="人工登记商铺费缴费",
            )

        result = await self._execute(
            actor=actor,
            resource_id=bill_id,
            action="shop_bill.payment.record",
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return ShopPaymentMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def reverse_payment(
        self,
        *,
        actor: ShopBillingActorScope,
        payment_id: UUID,
        payload: ReversePaymentRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ShopPaymentMutationData:
        current_time = now or datetime.now(UTC)
        reversal_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            payment = await session.scalar(
                select(Payment)
                .join(ShopFeeBill, ShopFeeBill.id == Payment.shop_fee_bill_id)
                .join(Shop, Shop.id == ShopFeeBill.shop_id)
                .where(
                    Payment.id == payment_id,
                    Payment.tenant_id == actor.tenant_id,
                    Payment.community_id == actor.community_id,
                    Shop.deleted_at.is_(None),
                    _shop_scope_condition(actor.resource_scope),
                )
                .with_for_update()
            )
            if payment is None:
                raise PaymentNotFoundError("shop payment is unavailable in current scope")
            if payment.source != "manual" or payment.status != "succeeded":
                raise BillStateConflictError("shop payment cannot be reversed")
            assert payment.shop_fee_bill_id is not None
            bill = await self._locked_bill(
                session,
                actor=actor,
                bill_id=payment.shop_fee_bill_id,
            )
            await self._assert_writable_shop(session, actor=actor, bill=bill)
            self._assert_version(bill.version, payload.bill_version)
            if bill.amount_paid_cents < payment.amount_cents:
                raise BillingRuleViolationError("账单有效实缴金额不足以执行冲正")
            before = self._bill_audit_snapshot(bill)
            payment.status = "reversed"
            payment.version += 1
            reversal = Payment(
                id=reversal_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                shop_fee_bill_id=bill.id,
                amount_cents=-payment.amount_cents,
                method=payment.method,
                source="reversal",
                status="succeeded",
                paid_at=current_time,
                operator_member_id=actor.member_id,
                reason=payload.reason,
                reverses_payment_id=payment.id,
            )
            session.add(reversal)
            bill.amount_paid_cents -= payment.amount_cents
            bill.status = settlement_status(
                amount_payable_cents=bill.amount_payable_cents,
                amount_paid_cents=bill.amount_paid_cents,
            )
            bill.version += 1
            await session.flush()
            data = ShopPaymentMutationData(
                bill=self._bill_data(bill, today=actor.business_date),
                payment=self._payment_data(reversal),
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="payment",
                resource_id=reversal.id,
                before=before,
                after=self._bill_audit_snapshot(bill),
                event_type="shop_bill.payment_reversed",
                event_payload={
                    "bill_id": str(bill.id),
                    "shop_id": str(bill.shop_id),
                    "payment_id": str(payment.id),
                    "reversal_id": str(reversal.id),
                    "amount": str(cents_to_money(payment.amount_cents)),
                    "bill_status": data.bill.status,
                    "version": bill.version,
                },
                reason=payload.reason,
            )

        result = await self._execute(
            actor=actor,
            resource_id=payment_id,
            action="shop_bill.payment.reverse",
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return ShopPaymentMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def list_payments(
        self,
        *,
        actor: ShopBillingActorScope,
        bill_id: UUID,
    ) -> BillPaymentsData:
        await self._require_bill(self.session, actor=actor, bill_id=bill_id)
        payments = list(
            (
                await self.session.scalars(
                    select(Payment)
                    .where(
                        Payment.tenant_id == actor.tenant_id,
                        Payment.community_id == actor.community_id,
                        Payment.shop_fee_bill_id == bill_id,
                    )
                    .order_by(Payment.paid_at.desc(), Payment.created_at.desc())
                )
            ).all()
        )
        return BillPaymentsData(
            bill_id=bill_id,
            items=[self._payment_data(payment) for payment in payments],
            total=len(payments),
        )

    async def _execute(
        self,
        *,
        actor: ShopBillingActorScope,
        resource_id: UUID,
        action: str,
        payload: dict[str, object],
        idempotency_key: UUID,
        request_id: str,
        current_time: datetime,
        mutation,
    ):
        return await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action=action,
                idempotency_key=idempotency_key,
                request_fingerprint=build_billing_fingerprint(
                    action=action,
                    resource_id=resource_id,
                    payload=payload,
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )

    @staticmethod
    async def _require_shop(
        session: AsyncSession,
        *,
        actor: ShopBillingActorScope,
        shop_id: UUID,
        active_only: bool = False,
    ) -> Shop:
        conditions = [
            Shop.id == shop_id,
            Shop.tenant_id == actor.tenant_id,
            Shop.community_id == actor.community_id,
            Shop.deleted_at.is_(None),
            _shop_scope_condition(actor.resource_scope),
        ]
        if active_only:
            conditions.append(Shop.status == "active")
        shop = await session.scalar(select(Shop).where(*conditions))
        if shop is None:
            raise BillNotFoundError("shop is unavailable in current scope")
        return shop

    @staticmethod
    async def _require_bill(
        session: AsyncSession,
        *,
        actor: ShopBillingActorScope,
        bill_id: UUID,
    ) -> ShopFeeBill:
        bill = await session.scalar(
            select(ShopFeeBill)
            .join(Shop, Shop.id == ShopFeeBill.shop_id)
            .where(
                ShopFeeBill.id == bill_id,
                ShopFeeBill.tenant_id == actor.tenant_id,
                ShopFeeBill.community_id == actor.community_id,
                Shop.deleted_at.is_(None),
                _shop_scope_condition(actor.resource_scope),
            )
        )
        if bill is None:
            raise BillNotFoundError("shop bill is unavailable in current scope")
        return bill

    @staticmethod
    async def _locked_bill(
        session: AsyncSession,
        *,
        actor: ShopBillingActorScope,
        bill_id: UUID,
    ) -> ShopFeeBill:
        bill = await session.scalar(
            select(ShopFeeBill)
            .join(Shop, Shop.id == ShopFeeBill.shop_id)
            .where(
                ShopFeeBill.id == bill_id,
                ShopFeeBill.tenant_id == actor.tenant_id,
                ShopFeeBill.community_id == actor.community_id,
                Shop.deleted_at.is_(None),
                _shop_scope_condition(actor.resource_scope),
            )
            .with_for_update()
        )
        if bill is None:
            raise BillNotFoundError("shop bill is unavailable in current scope")
        return bill

    @staticmethod
    async def _payment_proof(
        session: AsyncSession,
        *,
        actor: ShopBillingActorScope,
        file_id: UUID | None,
    ) -> StoredFile | None:
        if file_id is None:
            return None
        proof = await session.scalar(
            select(StoredFile).where(
                StoredFile.id == file_id,
                StoredFile.tenant_id == actor.tenant_id,
                StoredFile.community_id == actor.community_id,
                StoredFile.uploaded_by_member_id == actor.member_id,
                StoredFile.purpose == "payment_proof",
                StoredFile.status == "active",
            )
        )
        if proof is None:
            raise FileNotAvailableError("payment proof is unavailable in current scope")
        used_proof = await session.scalar(
            select(Payment.id).where(Payment.proof_file_id == proof.id)
        )
        if used_proof is not None:
            raise BillStateConflictError("payment proof is already bound")
        return proof

    @staticmethod
    def _bill_period(payload: GenerateShopBillRequest) -> tuple[date, date]:
        end_year = payload.end_year or payload.billing_year
        return (
            date(payload.billing_year, payload.start_month, 1),
            date(end_year, payload.end_month, monthrange(end_year, payload.end_month)[1]),
        )

    @staticmethod
    def _month_count(payload: GenerateShopBillRequest) -> int:
        end_year = payload.end_year or payload.billing_year
        return (end_year - payload.billing_year) * 12 + payload.end_month - payload.start_month + 1

    @staticmethod
    def _pricing_for_shop(
        *,
        shop: Shop,
        payload: GenerateShopBillRequest,
    ) -> tuple[int, int, dict[str, object]]:
        month_count = PostgresShopBillingRepository._month_count(payload)
        if payload.pricing_method == "fixed":
            assert payload.fixed_amount is not None
            amount_due_cents = money_to_cents(payload.fixed_amount) * month_count
            snapshot = {
                "version": 1,
                "method": "fixed",
                "fixed_amount": str(payload.fixed_amount),
                "monthly": True,
                "months": month_count,
                "discount_amount": str(payload.discount_amount),
            }
        elif payload.pricing_method == "area":
            assert payload.unit_price is not None
            amount_due_cents = (
                area_amount_to_cents(
                    area_sqm=Decimal(shop.area_sqm),
                    unit_price=payload.unit_price,
                )
                * month_count
            )
            snapshot = {
                "version": 1,
                "method": "area",
                "area_sqm": str(shop.area_sqm),
                "unit_price": str(payload.unit_price),
                "monthly": True,
                "months": month_count,
                "rounding": "half_up_cent",
                "discount_amount": str(payload.discount_amount),
            }
        else:
            assert payload.custom_amount is not None
            amount_due_cents = money_to_cents(payload.custom_amount) * month_count
            snapshot = {
                "version": 1,
                "method": "custom",
                "amount_due": str(payload.custom_amount),
                "monthly": True,
                "months": month_count,
                "discount_amount": str(payload.discount_amount),
            }
        discount_cents = money_to_cents(payload.discount_amount)
        if discount_cents > amount_due_cents:
            raise BillingRuleViolationError("减免金额不能超过应缴金额")
        return amount_due_cents, discount_cents, snapshot

    @staticmethod
    def _bill_data(bill: ShopFeeBill, *, today: date) -> ShopBillData:
        effective_status = resolve_effective_bill_status(
            stored_status=bill.status,
            due_date=bill.due_date,
            amount_payable_cents=bill.amount_payable_cents,
            amount_paid_cents=bill.amount_paid_cents,
            today=today,
        )
        return ShopBillData(
            bill_id=bill.id,
            shop_id=bill.shop_id,
            billing_year=bill.billing_year,
            billing_period_start=bill.billing_period_start,
            billing_period_end=bill.billing_period_end,
            amount_due=cents_to_money(bill.amount_due_cents),
            discount_amount=cents_to_money(bill.discount_amount_cents),
            amount_payable=cents_to_money(bill.amount_payable_cents),
            amount_paid=cents_to_money(bill.amount_paid_cents),
            outstanding_amount=cents_to_money(
                max(0, bill.amount_payable_cents - bill.amount_paid_cents)
            ),
            due_date=bill.due_date,
            status=effective_status,
            pricing_snapshot=dict(bill.pricing_snapshot),
            version=bill.version,
            issued_at=bill.issued_at,
        )

    @staticmethod
    def _payment_data(payment: Payment) -> PaymentData:
        assert payment.shop_fee_bill_id is not None
        return PaymentData(
            payment_id=payment.id,
            bill_id=payment.shop_fee_bill_id,
            amount=cents_to_money(payment.amount_cents),
            method=payment.method,
            source=payment.source,
            status=payment.status,
            paid_at=payment.paid_at,
            operator_member_id=payment.operator_member_id,
            reason=payment.reason,
            proof_file_id=payment.proof_file_id,
            reverses_payment_id=payment.reverses_payment_id,
            version=payment.version,
        )

    @staticmethod
    def _bill_audit_snapshot(bill: ShopFeeBill) -> dict[str, str | int | None]:
        return {
            "shop_id": str(bill.shop_id),
            "billing_year": bill.billing_year,
            "amount_due": str(cents_to_money(bill.amount_due_cents)),
            "discount_amount": str(cents_to_money(bill.discount_amount_cents)),
            "amount_payable": str(cents_to_money(bill.amount_payable_cents)),
            "amount_paid": str(cents_to_money(bill.amount_paid_cents)),
            "due_date": bill.due_date.isoformat(),
            "status": bill.status,
            "version": bill.version,
        }

    @classmethod
    def _bill_outcome(
        cls,
        *,
        bill: ShopFeeBill,
        data: ShopBillData,
        before: dict[str, object],
        event_type: str,
        reason: str,
    ) -> GovernedActionOutcome:
        return GovernedActionOutcome(
            response_status=200,
            response_data=data.model_dump(mode="json"),
            resource_type="shop_fee_bill",
            resource_id=bill.id,
            before=before,
            after=cls._bill_audit_snapshot(bill),
            event_type=event_type,
            event_payload={
                "bill_id": str(bill.id),
                "shop_id": str(bill.shop_id),
                "billing_year": bill.billing_year,
                "version": bill.version,
            },
            reason=reason,
        )

    @staticmethod
    def _assert_version(current: int, expected: int) -> None:
        if current != expected:
            raise GovernedVersionConflictError(
                f"expected version {expected}, current version is {current}"
            )

    @staticmethod
    async def _assert_writable_shop(
        session: AsyncSession,
        *,
        actor: ShopBillingActorScope,
        bill: ShopFeeBill,
    ) -> None:
        status = await session.scalar(
            select(Shop.status).where(
                Shop.id == bill.shop_id,
                Shop.tenant_id == actor.tenant_id,
                Shop.community_id == actor.community_id,
                Shop.deleted_at.is_(None),
            )
        )
        if status != "active":
            raise BillStateConflictError("shop billing is unavailable for a deleted asset")
