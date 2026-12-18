from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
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
    GenerateParkingBillsData,
    GenerateParkingBillsRequest,
    ParkingBillData,
    ParkingBillPreviewIssueData,
    ParkingBillsData,
    ParkingPaymentMutationData,
    PaymentData,
    PreviewParkingBillsData,
    RecordPaymentRequest,
    ReversePaymentRequest,
)
from app.domains.billing.service import (
    BillingRuleViolationError,
    BillStateConflictError,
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
from app.domains.organization.resource_scope import parking_ledger_scope_condition
from app.models.billing import ParkingFeeBill, Payment
from app.models.files import FileBinding, StoredFile
from app.models.parking import ParkingLedger, ParkingSpace


@dataclass(frozen=True)
class ParkingBillingActorScope(BillingActorScope):
    pass


class ParkingBillPeriodConflictError(BillDuplicateError):
    """车位在所选账期内已存在有效账单。"""


class PostgresParkingBillingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def preview_bills(
        self,
        *,
        actor: ParkingBillingActorScope,
        payload: GenerateParkingBillsRequest,
    ) -> PreviewParkingBillsData:
        ledger = await self._require_ledger(
            self.session,
            actor=actor,
            ledger_id=payload.ledger_id,
            active_only=True,
        )
        spaces = await self._billable_spaces(
            self.session,
            actor=actor,
            ledger_id=ledger.id,
            space_ids=payload.space_ids,
        )
        existing_space_ids = await self._existing_period_bill_space_ids(
            self.session,
            actor=actor,
            space_ids=[space.id for space in spaces],
            billing_period_start=payload.billing_period_start,
            billing_period_end=payload.billing_period_end,
        )
        amount_due_cents = money_to_cents(payload.fixed_amount) * len(spaces)
        discount_cents = money_to_cents(payload.discount_amount) * len(spaces)
        issues = [
            ParkingBillPreviewIssueData(
                space_id=space.id,
                space_no=space.space_no,
                reasons=["existing_bill"],
            )
            for space in spaces
            if space.id in existing_space_ids
        ]
        issue_limit = 20
        return PreviewParkingBillsData(
            ledger_id=ledger.id,
            billing_period_start=payload.billing_period_start,
            billing_period_end=payload.billing_period_end,
            target_count=len(spaces),
            ready_count=len(spaces) - len(existing_space_ids),
            existing_bill_count=len(existing_space_ids),
            can_generate=not existing_space_ids,
            amount_due=cents_to_money(amount_due_cents),
            discount_amount=cents_to_money(discount_cents),
            amount_payable=cents_to_money(amount_due_cents - discount_cents),
            issues=issues[:issue_limit],
            issues_truncated=len(issues) > issue_limit,
        )

    async def generate_bills(
        self,
        *,
        actor: ParkingBillingActorScope,
        payload: GenerateParkingBillsRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> GenerateParkingBillsData:
        current_time = now or datetime.now(UTC)
        batch_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            ledger = await self._require_ledger(
                session,
                actor=actor,
                ledger_id=payload.ledger_id,
                active_only=True,
            )
            spaces = await self._billable_spaces(
                session,
                actor=actor,
                ledger_id=ledger.id,
                space_ids=payload.space_ids,
                lock=True,
            )
            existing_space_ids = await self._existing_period_bill_space_ids(
                session,
                actor=actor,
                space_ids=[space.id for space in spaces],
                billing_period_start=payload.billing_period_start,
                billing_period_end=payload.billing_period_end,
            )
            if existing_space_ids:
                raise ParkingBillPeriodConflictError("该车位在所选账期内已有有效账单")
            amount_due_cents = money_to_cents(payload.fixed_amount)
            discount_cents = money_to_cents(payload.discount_amount)
            amount_payable_cents = amount_due_cents - discount_cents
            created: list[ParkingFeeBill] = []
            for space in spaces:
                bill = ParkingFeeBill(
                    id=uuid4(),
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    ledger_id=ledger.id,
                    space_id=space.id,
                    billing_period_start=payload.billing_period_start,
                    billing_period_end=payload.billing_period_end,
                    billing_year=payload.billing_period_start.year,
                    amount_due_cents=amount_due_cents,
                    discount_amount_cents=discount_cents,
                    amount_payable_cents=amount_payable_cents,
                    amount_paid_cents=0,
                    due_date=payload.due_date,
                    bill_type=payload.bill_type,
                    status="issued",
                    issued_at=current_time,
                    pricing_snapshot={
                        "version": 1,
                        "method": "fixed",
                        "fixed_amount": str(payload.fixed_amount),
                        "discount_amount": str(payload.discount_amount),
                        "batch_id": str(batch_id),
                    },
                )
                session.add(bill)
                created.append(bill)
            await session.flush()
            response = GenerateParkingBillsData(
                batch_id=batch_id,
                created_count=len(created),
                items=[self._bill_data(bill, today=actor.business_date) for bill in created],
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=response.model_dump(mode="json"),
                resource_type="parking_bill_batch",
                resource_id=batch_id,
                before={},
                after={
                    "ledger_id": str(ledger.id),
                    "billing_period_start": payload.billing_period_start.isoformat(),
                    "billing_period_end": payload.billing_period_end.isoformat(),
                    "created_count": len(created),
                    "amount_payable": str(cents_to_money(amount_payable_cents)),
                },
                event_type="parking_bills.generated",
                event_payload={
                    "batch_id": str(batch_id),
                    "ledger_id": str(ledger.id),
                    "space_ids": [str(space.id) for space in spaces],
                    "created_count": len(created),
                },
                reason="批量生成车位费账单并立即生效",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="parking_bill.generate",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_billing_fingerprint(
                        action="parking_bill.generate",
                        resource_id=payload.ledger_id,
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
            if constraint_name == "ex_parking_fee_bills_space_period_active":
                raise ParkingBillPeriodConflictError("该车位在所选账期内已有有效账单") from error
            raise
        return GenerateParkingBillsData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def list_bills(
        self,
        *,
        actor: ParkingBillingActorScope,
        space_id: UUID,
        billing_year: int | None = None,
        today: date | None = None,
    ) -> ParkingBillsData:
        await self._require_space(self.session, actor=actor, space_id=space_id)
        query = select(ParkingFeeBill).where(
            ParkingFeeBill.tenant_id == actor.tenant_id,
            ParkingFeeBill.community_id == actor.community_id,
            ParkingFeeBill.space_id == space_id,
        )
        if billing_year is not None:
            query = query.where(ParkingFeeBill.billing_year == billing_year)
        bills = list(
            (
                await self.session.scalars(
                    query.order_by(
                        ParkingFeeBill.billing_period_start.desc(),
                        ParkingFeeBill.created_at.desc(),
                    )
                )
            ).all()
        )
        current_date = today or actor.business_date
        return ParkingBillsData(
            space_id=space_id,
            items=[self._bill_data(bill, today=current_date) for bill in bills],
            total=len(bills),
        )

    async def get_bill(
        self,
        *,
        actor: ParkingBillingActorScope,
        bill_id: UUID,
        today: date | None = None,
    ) -> ParkingBillData:
        bill = await self._require_bill(self.session, actor=actor, bill_id=bill_id)
        return self._bill_data(bill, today=today or actor.business_date)

    async def void_bill(
        self,
        *,
        actor: ParkingBillingActorScope,
        bill_id: UUID,
        payload: BillRiskActionRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingBillData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            bill = await self._locked_bill(session, actor=actor, bill_id=bill_id)
            await self._assert_writable_space(session, actor=actor, bill=bill)
            self._assert_version(bill.version, payload.version)
            if bill.status != "issued" or bill.amount_paid_cents != 0:
                raise BillStateConflictError("only unpaid issued parking bills can be voided")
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
                event_type="parking_bill.voided",
                reason=payload.reason,
            )

        result = await self._execute(
            actor=actor,
            resource_id=bill_id,
            action="parking_bill.void",
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return ParkingBillData.model_validate(result.response_data)

    async def record_payment(
        self,
        *,
        actor: ParkingBillingActorScope,
        bill_id: UUID,
        payload: RecordPaymentRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingPaymentMutationData:
        current_time = now or datetime.now(UTC)
        payment_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            bill = await self._locked_bill(session, actor=actor, bill_id=bill_id)
            await self._assert_writable_space(session, actor=actor, bill=bill)
            self._assert_version(bill.version, payload.version)
            effective_status = resolve_effective_bill_status(
                stored_status=bill.status,
                due_date=bill.due_date,
                amount_payable_cents=bill.amount_payable_cents,
                amount_paid_cents=bill.amount_paid_cents,
                today=actor.business_date,
            )
            if effective_status not in {"issued", "partially_paid", "overdue"}:
                raise BillStateConflictError(
                    "parking bill does not accept payments in current state"
                )
            proof = await self._payment_proof(
                session,
                actor=actor,
                file_id=payload.proof_file_id,
            )
            amount_cents = money_to_cents(payload.amount)
            outstanding_cents = bill.amount_payable_cents - bill.amount_paid_cents
            if amount_cents > outstanding_cents:
                raise BillingRuleViolationError("缴费金额不能超过当前未缴金额")
            before = self._bill_audit_snapshot(bill)
            payment = Payment(
                id=payment_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                parking_fee_bill_id=bill.id,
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
            data = ParkingPaymentMutationData(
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
                event_type="parking_bill.payment_recorded",
                event_payload={
                    "bill_id": str(bill.id),
                    "space_id": str(bill.space_id),
                    "payment_id": str(payment.id),
                    "amount": str(cents_to_money(payment.amount_cents)),
                    "bill_status": data.bill.status,
                    "version": bill.version,
                },
                reason="人工登记车位费缴费",
            )

        result = await self._execute(
            actor=actor,
            resource_id=bill_id,
            action="parking_bill.payment.record",
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return ParkingPaymentMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def reverse_payment(
        self,
        *,
        actor: ParkingBillingActorScope,
        payment_id: UUID,
        payload: ReversePaymentRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingPaymentMutationData:
        current_time = now or datetime.now(UTC)
        reversal_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            payment = await session.scalar(
                select(Payment)
                .join(ParkingFeeBill, ParkingFeeBill.id == Payment.parking_fee_bill_id)
                .join(ParkingSpace, ParkingSpace.id == ParkingFeeBill.space_id)
                .where(
                    Payment.id == payment_id,
                    Payment.tenant_id == actor.tenant_id,
                    Payment.community_id == actor.community_id,
                    ParkingSpace.deleted_at.is_(None),
                    parking_ledger_scope_condition(actor.resource_scope, ParkingSpace.ledger_id),
                )
                .with_for_update()
            )
            if payment is None:
                raise PaymentNotFoundError("parking payment is unavailable in current scope")
            if payment.source != "manual" or payment.status != "succeeded":
                raise BillStateConflictError("parking payment cannot be reversed")
            assert payment.parking_fee_bill_id is not None
            bill = await self._locked_bill(
                session,
                actor=actor,
                bill_id=payment.parking_fee_bill_id,
            )
            await self._assert_writable_space(session, actor=actor, bill=bill)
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
                parking_fee_bill_id=bill.id,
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
            data = ParkingPaymentMutationData(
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
                event_type="parking_bill.payment_reversed",
                event_payload={
                    "bill_id": str(bill.id),
                    "space_id": str(bill.space_id),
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
            action="parking_bill.payment.reverse",
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return ParkingPaymentMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def list_payments(
        self,
        *,
        actor: ParkingBillingActorScope,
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
                        Payment.parking_fee_bill_id == bill_id,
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
        actor: ParkingBillingActorScope,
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
    async def _require_ledger(
        session: AsyncSession,
        *,
        actor: ParkingBillingActorScope,
        ledger_id: UUID,
        active_only: bool = False,
        lock: bool = False,
    ) -> ParkingLedger:
        conditions = [
            ParkingLedger.id == ledger_id,
            ParkingLedger.tenant_id == actor.tenant_id,
            ParkingLedger.community_id == actor.community_id,
            ParkingLedger.deleted_at.is_(None),
            parking_ledger_scope_condition(actor.resource_scope, ParkingLedger.id),
        ]
        if active_only:
            conditions.append(ParkingLedger.status == "active")
        query = select(ParkingLedger).where(*conditions)
        if lock:
            query = query.with_for_update()
        ledger = await session.scalar(query)
        if ledger is None:
            raise BillNotFoundError("parking ledger is unavailable in current scope")
        return ledger

    @staticmethod
    async def _require_space(
        session: AsyncSession,
        *,
        actor: ParkingBillingActorScope,
        space_id: UUID,
    ) -> ParkingSpace:
        space = await session.scalar(
            select(ParkingSpace).where(
                ParkingSpace.id == space_id,
                ParkingSpace.tenant_id == actor.tenant_id,
                ParkingSpace.community_id == actor.community_id,
                ParkingSpace.deleted_at.is_(None),
                parking_ledger_scope_condition(actor.resource_scope, ParkingSpace.ledger_id),
            )
        )
        if space is None:
            raise BillNotFoundError("parking space is unavailable in current scope")
        return space

    @staticmethod
    async def _billable_spaces(
        session: AsyncSession,
        *,
        actor: ParkingBillingActorScope,
        ledger_id: UUID,
        space_ids: list[UUID],
        lock: bool = False,
    ) -> list[ParkingSpace]:
        query = select(ParkingSpace).where(
            ParkingSpace.tenant_id == actor.tenant_id,
            ParkingSpace.community_id == actor.community_id,
            ParkingSpace.ledger_id == ledger_id,
            ParkingSpace.status == "active",
            ParkingSpace.deleted_at.is_(None),
            parking_ledger_scope_condition(actor.resource_scope, ParkingSpace.ledger_id),
        )
        if space_ids:
            query = query.where(ParkingSpace.id.in_(space_ids))
        query = query.order_by(ParkingSpace.position_order.asc(), ParkingSpace.id.asc())
        if lock:
            query = query.with_for_update()
        spaces = list((await session.scalars(query)).all())
        if not spaces:
            raise BillNotFoundError("no active parking spaces are available for billing")
        if space_ids and {space.id for space in spaces} != set(space_ids):
            raise BillNotFoundError("one or more parking spaces are unavailable in current scope")
        return spaces

    @staticmethod
    async def _existing_period_bill_space_ids(
        session: AsyncSession,
        *,
        actor: ParkingBillingActorScope,
        space_ids: list[UUID],
        billing_period_start: date,
        billing_period_end: date,
    ) -> set[UUID]:
        if not space_ids:
            return set()
        return set(
            (
                await session.scalars(
                    select(ParkingFeeBill.space_id).where(
                        ParkingFeeBill.tenant_id == actor.tenant_id,
                        ParkingFeeBill.community_id == actor.community_id,
                        ParkingFeeBill.space_id.in_(space_ids),
                        ParkingFeeBill.billing_period_start <= billing_period_end,
                        ParkingFeeBill.billing_period_end >= billing_period_start,
                        ParkingFeeBill.status != "void",
                    )
                )
            ).all()
        )

    @staticmethod
    async def _active_period_bills(
        session: AsyncSession,
        *,
        actor: ParkingBillingActorScope,
        space_ids: list[UUID],
        billing_period_start: date,
        billing_period_end: date,
        lock: bool = False,
    ) -> dict[UUID, ParkingFeeBill]:
        if not space_ids:
            return {}
        query = select(ParkingFeeBill).where(
            ParkingFeeBill.tenant_id == actor.tenant_id,
            ParkingFeeBill.community_id == actor.community_id,
            ParkingFeeBill.space_id.in_(space_ids),
            ParkingFeeBill.billing_period_start <= billing_period_end,
            ParkingFeeBill.billing_period_end >= billing_period_start,
            ParkingFeeBill.status != "void",
        )
        if lock:
            query = query.order_by(ParkingFeeBill.space_id, ParkingFeeBill.id).with_for_update()
        bills = list((await session.scalars(query)).all())
        return {bill.space_id: bill for bill in bills}

    @staticmethod
    async def _voided_period_bill_space_ids(
        session: AsyncSession,
        *,
        actor: ParkingBillingActorScope,
        space_ids: list[UUID],
        billing_period_start: date,
        billing_period_end: date,
    ) -> set[UUID]:
        if not space_ids:
            return set()
        return set(
            (
                await session.scalars(
                    select(ParkingFeeBill.space_id)
                    .where(
                        ParkingFeeBill.tenant_id == actor.tenant_id,
                        ParkingFeeBill.community_id == actor.community_id,
                        ParkingFeeBill.space_id.in_(space_ids),
                        ParkingFeeBill.billing_period_start <= billing_period_end,
                        ParkingFeeBill.billing_period_end >= billing_period_start,
                        ParkingFeeBill.status == "void",
                    )
                    .distinct()
                )
            ).all()
        )

    @staticmethod
    async def _require_bill(
        session: AsyncSession,
        *,
        actor: ParkingBillingActorScope,
        bill_id: UUID,
    ) -> ParkingFeeBill:
        bill = await session.scalar(
            select(ParkingFeeBill)
            .join(ParkingSpace, ParkingSpace.id == ParkingFeeBill.space_id)
            .where(
                ParkingFeeBill.id == bill_id,
                ParkingFeeBill.tenant_id == actor.tenant_id,
                ParkingFeeBill.community_id == actor.community_id,
                ParkingSpace.deleted_at.is_(None),
                parking_ledger_scope_condition(actor.resource_scope, ParkingSpace.ledger_id),
            )
        )
        if bill is None:
            raise BillNotFoundError("parking bill is unavailable in current scope")
        return bill

    @staticmethod
    async def _locked_bill(
        session: AsyncSession,
        *,
        actor: ParkingBillingActorScope,
        bill_id: UUID,
    ) -> ParkingFeeBill:
        bill = await session.scalar(
            select(ParkingFeeBill)
            .join(ParkingSpace, ParkingSpace.id == ParkingFeeBill.space_id)
            .where(
                ParkingFeeBill.id == bill_id,
                ParkingFeeBill.tenant_id == actor.tenant_id,
                ParkingFeeBill.community_id == actor.community_id,
                ParkingSpace.deleted_at.is_(None),
                parking_ledger_scope_condition(actor.resource_scope, ParkingSpace.ledger_id),
            )
            .with_for_update()
        )
        if bill is None:
            raise BillNotFoundError("parking bill is unavailable in current scope")
        return bill

    @staticmethod
    async def _payment_proof(
        session: AsyncSession,
        *,
        actor: ParkingBillingActorScope,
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
                StoredFile.scan_status == "clean",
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
    def _bill_data(bill: ParkingFeeBill, *, today: date) -> ParkingBillData:
        effective_status = resolve_effective_bill_status(
            stored_status=bill.status,
            due_date=bill.due_date,
            amount_payable_cents=bill.amount_payable_cents,
            amount_paid_cents=bill.amount_paid_cents,
            today=today,
        )
        return ParkingBillData(
            bill_id=bill.id,
            ledger_id=bill.ledger_id,
            space_id=bill.space_id,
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
            bill_type=bill.bill_type,
            status=effective_status,
            pricing_snapshot=dict(bill.pricing_snapshot),
            version=bill.version,
            issued_at=bill.issued_at,
        )

    @staticmethod
    def _payment_data(payment: Payment) -> PaymentData:
        assert payment.parking_fee_bill_id is not None
        return PaymentData(
            payment_id=payment.id,
            bill_id=payment.parking_fee_bill_id,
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
    def _bill_audit_snapshot(bill: ParkingFeeBill) -> dict[str, str | int | None]:
        return {
            "ledger_id": str(bill.ledger_id),
            "space_id": str(bill.space_id),
            "billing_period_start": bill.billing_period_start.isoformat(),
            "billing_period_end": bill.billing_period_end.isoformat(),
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
        bill: ParkingFeeBill,
        data: ParkingBillData,
        before: dict[str, object],
        event_type: str,
        reason: str,
    ) -> GovernedActionOutcome:
        return GovernedActionOutcome(
            response_status=200,
            response_data=data.model_dump(mode="json"),
            resource_type="parking_fee_bill",
            resource_id=bill.id,
            before=before,
            after=cls._bill_audit_snapshot(bill),
            event_type=event_type,
            event_payload={
                "bill_id": str(bill.id),
                "ledger_id": str(bill.ledger_id),
                "space_id": str(bill.space_id),
                "billing_period_start": bill.billing_period_start.isoformat(),
                "billing_period_end": bill.billing_period_end.isoformat(),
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
    async def _assert_writable_space(
        session: AsyncSession,
        *,
        actor: ParkingBillingActorScope,
        bill: ParkingFeeBill,
    ) -> None:
        statuses = await session.execute(
            select(ParkingSpace.status, ParkingLedger.status)
            .join(ParkingLedger, ParkingLedger.id == ParkingSpace.ledger_id)
            .where(
                ParkingSpace.id == bill.space_id,
                ParkingSpace.tenant_id == actor.tenant_id,
                ParkingSpace.community_id == actor.community_id,
                ParkingSpace.deleted_at.is_(None),
                ParkingLedger.deleted_at.is_(None),
                parking_ledger_scope_condition(actor.resource_scope, ParkingLedger.id),
            )
        )
        row = statuses.one_or_none()
        if row is None or row[0] != "active" or row[1] != "active":
            raise BillStateConflictError("parking billing is unavailable for a deleted asset")
