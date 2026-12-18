from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.billing.schemas import (
    BillPaymentsData,
    BillRiskActionRequest,
    GeneratePropertyBillsData,
    GeneratePropertyBillsRequest,
    PaymentData,
    PaymentMutationData,
    PaymentProofData,
    PreviewPropertyBillsData,
    PropertyBillData,
    PropertyBillPreviewIssueData,
    PropertyBillPreviewIssueReason,
    PropertyBillPreviewLineData,
    RecordPaymentRequest,
    ReversePaymentRequest,
    RoomBillsData,
    SettleRoomArrearsData,
    SettleRoomArrearsLineData,
    SettleRoomArrearsRequest,
)
from app.domains.billing.service import (
    BillingRuleViolationError,
    BillStateConflictError,
    area_amount_to_cents,
    build_billing_fingerprint,
    cents_to_money,
    money_to_cents,
    property_bill_is_overdue,
    property_settlement_status,
    settlement_status,
)
from app.domains.files.postgres_repository import (
    FileActorScope,
    FileNotAvailableError,
    PostgresFileRepository,
)
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.resource_scope import ResourceScope, room_scope_condition
from app.infrastructure.file_storage import FileStorage
from app.models.billing import Payment, PaymentBatch, PropertyFeeBill
from app.models.buildings import Room
from app.models.files import FileBinding, StoredFile


class BillNotFoundError(RuntimeError):
    pass


class PaymentNotFoundError(RuntimeError):
    pass


class BillDuplicateError(RuntimeError):
    pass


class BillBatchPreviewStaleError(RuntimeError):
    pass


@dataclass(frozen=True)
class BillingActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope
    business_date: date


class PostgresBillingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def preview_property_bills(
        self,
        *,
        actor: BillingActorScope,
        payload: GeneratePropertyBillsRequest,
    ) -> PreviewPropertyBillsData:
        rooms = await self._select_generation_rooms(
            self.session,
            actor=actor,
            payload=payload,
        )
        if not rooms:
            raise BillingRuleViolationError("没有符合条件的有效户号")

        periods = self._monthly_periods(payload)
        existing_room_ids = await self._existing_period_bill_room_ids(
            self.session,
            actor=actor,
            room_ids=[room.id for room in rooms],
            period_starts=[period_start for period_start, _ in periods],
        )
        custom_amounts = {item.room_id: item for item in payload.custom_amounts}
        all_issues: list[PropertyBillPreviewIssueData] = []
        all_lines: list[PropertyBillPreviewLineData] = []
        missing_area_count = 0
        total_amount_due_cents = 0
        total_discount_cents = 0
        pricing_complete = True

        for room in rooms:
            reasons: list[PropertyBillPreviewIssueReason] = []
            amount_due = None
            discount_amount = None
            amount_payable = None
            if room.id in existing_room_ids:
                reasons.append("existing_bill")
            if payload.pricing_method == "area" and room.area_sqm is None:
                reasons.append("missing_area")
                missing_area_count += 1
                pricing_complete = False
            else:
                amount_due_cents, discount_cents, _ = self._pricing_for_room(
                    room=room,
                    payload=payload,
                    custom_amounts=custom_amounts,
                )
                total_amount_due_cents += amount_due_cents * len(periods)
                total_discount_cents += discount_cents * len(periods)
                amount_due = cents_to_money(amount_due_cents)
                discount_amount = cents_to_money(discount_cents)
                amount_payable = cents_to_money(amount_due_cents - discount_cents)
            all_lines.append(
                PropertyBillPreviewLineData(
                    room_id=room.id,
                    display_name=room.display_name,
                    amount_due=amount_due,
                    discount_amount=discount_amount,
                    amount_payable=amount_payable,
                    reasons=reasons,
                )
            )
            if reasons:
                all_issues.append(
                    PropertyBillPreviewIssueData(
                        room_id=room.id,
                        display_name=room.display_name,
                        reasons=reasons,
                    )
                )

        issue_limit = 20
        line_limit = 200
        ordered_lines = sorted(all_lines, key=lambda line: (not line.reasons, line.display_name))
        total_amount_due = cents_to_money(total_amount_due_cents) if pricing_complete else None
        total_discount_amount = cents_to_money(total_discount_cents) if pricing_complete else None
        total_amount_payable = (
            cents_to_money(total_amount_due_cents - total_discount_cents)
            if pricing_complete
            else None
        )
        return PreviewPropertyBillsData(
            billing_period_start=payload.billing_period_start,
            billing_period_end=payload.billing_period_end,
            target_count=len(rooms),
            ready_count=len(rooms) - len(all_issues),
            existing_bill_count=len(existing_room_ids),
            missing_area_count=missing_area_count,
            can_generate=not all_issues,
            amount_due=total_amount_due,
            discount_amount=total_discount_amount,
            amount_payable=total_amount_payable,
            issues=all_issues[:issue_limit],
            issues_truncated=len(all_issues) > issue_limit,
            lines=ordered_lines[:line_limit],
            lines_truncated=len(ordered_lines) > line_limit,
        )

    async def generate_property_bills(
        self,
        *,
        actor: BillingActorScope,
        payload: GeneratePropertyBillsRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> GeneratePropertyBillsData:
        current_time = now or datetime.now(UTC)
        batch_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            rooms = await self._select_generation_rooms(
                session,
                actor=actor,
                payload=payload,
            )
            if not rooms:
                raise BillingRuleViolationError("没有符合条件的有效户号")

            periods = self._monthly_periods(payload)
            existing_pairs = await self._existing_period_bill_pairs(
                session,
                actor=actor,
                room_ids=[room.id for room in rooms],
                period_starts=[period_start for period_start, _ in periods],
            )
            skipped_periods: list[str] = []
            voided_count = 0
            if existing_pairs:
                policy = payload.conflict_policy
                if policy == "abort":
                    raise BillDuplicateError(
                        "selected room already has an active bill for the billing period"
                    )
                if policy == "overwrite":
                    # 覆盖：把冲突的旧账单作废（保留历史），再按新金额重建。
                    voided_count = await self._void_conflicting_bills(
                        session,
                        actor=actor,
                        existing_pairs=existing_pairs,
                        now=current_time,
                    )
                else:
                    # 跳过：冲突的户号-账期组合直接不生成，其余照常。
                    skipped_periods = sorted(
                        {period_start.isoformat() for _, period_start in existing_pairs}
                    )

            custom_amounts = {item.room_id: item for item in payload.custom_amounts}
            bills: list[PropertyFeeBill] = []
            total_payable_cents = 0
            skipped_count = 0
            for room in rooms:
                amount_due_cents, discount_cents, pricing_snapshot = self._pricing_for_room(
                    room=room,
                    payload=payload,
                    custom_amounts=custom_amounts,
                )
                payable_cents = amount_due_cents - discount_cents
                if payable_cents < 0:
                    raise BillingRuleViolationError("减免金额不能超过应缴金额")
                for period_start, period_end in periods:
                    # skip 策略下，已有账单的户号-账期组合不重复生成。
                    if payload.conflict_policy == "skip" and (
                        room.id,
                        period_start,
                    ) in existing_pairs:
                        skipped_count += 1
                        continue
                    bill = PropertyFeeBill(
                        id=uuid4(),
                        tenant_id=actor.tenant_id,
                        community_id=actor.community_id,
                        room_id=room.id,
                        billing_period_start=period_start,
                        billing_period_end=period_end,
                        billing_year=period_start.year,
                        amount_due_cents=amount_due_cents,
                        discount_amount_cents=discount_cents,
                        amount_payable_cents=payable_cents,
                        amount_paid_cents=0,
                        due_date=period_end,
                        status="issued",
                        issued_at=current_time,
                        pricing_snapshot=pricing_snapshot,
                    )
                    bills.append(bill)
                    total_payable_cents += payable_cents
            session.add_all(bills)
            await session.flush()

            items = [self._bill_data(bill, today=actor.business_date) for bill in bills]
            response_data = {
                "batch_id": str(batch_id),
                "created_count": len(items),
                "items": [item.model_dump(mode="json") for item in items],
                "skipped_count": skipped_count,
                "voided_count": voided_count,
                "skipped_periods": skipped_periods,
            }
            return GovernedActionOutcome(
                response_status=201,
                response_data=response_data,
                resource_type="property_bill_batch",
                resource_id=batch_id,
                before={},
                after={
                    "billing_period_start": payload.billing_period_start.isoformat(),
                    "billing_period_end": payload.billing_period_end.isoformat(),
                    "pricing_method": payload.pricing_method,
                    "conflict_policy": payload.conflict_policy,
                    "created_count": len(items),
                    "skipped_count": skipped_count,
                    "voided_count": voided_count,
                    "total_payable": str(cents_to_money(total_payable_cents)),
                },
                event_type="property_bills.generated",
                event_payload={
                    "batch_id": str(batch_id),
                    "community_id": str(actor.community_id),
                    "billing_period_start": payload.billing_period_start.isoformat(),
                    "billing_period_end": payload.billing_period_end.isoformat(),
                    "created_count": len(items),
                    "skipped_count": skipped_count,
                    "voided_count": voided_count,
                },
                reason="按账期生成物业费账单并立即生效",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="property_bill.generate",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_billing_fingerprint(
                        action="property_bill.generate",
                        resource_id=None,
                        payload=payload.model_dump(mode="json"),
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            constraint_name = getattr(error.orig, "constraint_name", None)
            if constraint_name == "uq_property_fee_bills_room_period_active":
                raise BillDuplicateError("selected room already has an active bill") from error
            raise

        return GeneratePropertyBillsData.model_validate(
            {
                **result.response_data,
                "idempotency_replayed": result.idempotency_replayed,
            }
        )

    async def list_room_bills(
        self,
        *,
        actor: BillingActorScope,
        room_id: UUID,
        billing_year: int | None = None,
        today: date | None = None,
    ) -> RoomBillsData:
        await self._require_room(
            self.session,
            actor=actor,
            room_id=room_id,
        )
        query = select(PropertyFeeBill).where(
            PropertyFeeBill.tenant_id == actor.tenant_id,
            PropertyFeeBill.community_id == actor.community_id,
            PropertyFeeBill.room_id == room_id,
        )
        if billing_year is not None:
            query = query.where(PropertyFeeBill.billing_year == billing_year)
        bills = list(
            (
                await self.session.scalars(
                    query.order_by(
                        PropertyFeeBill.billing_year.desc(),
                        PropertyFeeBill.created_at.desc(),
                    )
                )
            ).all()
        )
        current_date = today or actor.business_date
        items = [self._bill_data(bill, today=current_date) for bill in bills]
        return RoomBillsData(room_id=room_id, items=items, total=len(items))

    async def get_bill(
        self,
        *,
        actor: BillingActorScope,
        bill_id: UUID,
        today: date | None = None,
    ) -> PropertyBillData:
        bill = await self._require_bill(
            self.session,
            actor=actor,
            bill_id=bill_id,
        )
        return self._bill_data(bill, today=today or actor.business_date)

    async def upload_payment_proof(
        self,
        *,
        actor: BillingActorScope,
        original_name: str,
        content_type: str,
        content: bytes,
        storage: FileStorage,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> PaymentProofData:
        result = await PostgresFileRepository(self.session, storage).upload_unbound_payment_proof(
            actor=FileActorScope(
                user_id=actor.user_id,
                member_id=actor.member_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                resource_scope=actor.resource_scope,
            ),
            original_name=original_name,
            content_type=content_type,
            content=content,
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=now,
        )
        return PaymentProofData.model_validate(
            {
                "proof_file_id": result.file.file_id,
                "original_name": result.file.original_name,
                "content_type": result.file.content_type,
                "size_bytes": result.file.size_bytes,
                "sha256": result.file.sha256,
                "created_at": result.file.created_at,
                "idempotency_replayed": result.idempotency_replayed,
            }
        )

    async def get_payment_proof(
        self,
        *,
        actor: BillingActorScope,
        proof_file_id: UUID,
        storage: FileStorage,
    ) -> StoredFile:
        return await PostgresFileRepository(self.session, storage).get_payment_proof(
            actor=FileActorScope(
                user_id=actor.user_id,
                member_id=actor.member_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                resource_scope=actor.resource_scope,
            ),
            file_id=proof_file_id,
        )

    async def void_bill(
        self,
        *,
        actor: BillingActorScope,
        bill_id: UUID,
        payload: BillRiskActionRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> PropertyBillData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            bill = await self._locked_bill(session, actor=actor, bill_id=bill_id)
            self._assert_version(bill.version, payload.version)
            if bill.status != "issued" or bill.amount_paid_cents != 0:
                raise BillStateConflictError("only unpaid issued bills can be voided")
            before = self._bill_audit_snapshot(bill)
            bill.status = "void"
            bill.voided_at = current_time
            bill.version += 1
            await session.flush()
            data = self._bill_data(bill, today=actor.business_date)
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="property_fee_bill",
                resource_id=bill.id,
                before=before,
                after=self._bill_audit_snapshot(bill),
                event_type="property_bill.voided",
                event_payload={
                    "bill_id": str(bill.id),
                    "room_id": str(bill.room_id),
                    "version": bill.version,
                },
                reason=payload.reason,
            )

        result = await self._execute_bill_action(
            actor=actor,
            bill_id=bill_id,
            action="property_bill.void",
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return PropertyBillData.model_validate(result.response_data)

    async def record_payment(
        self,
        *,
        actor: BillingActorScope,
        bill_id: UUID,
        payload: RecordPaymentRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> PaymentMutationData:
        current_time = now or datetime.now(UTC)
        payment_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            bill = await self._locked_bill(session, actor=actor, bill_id=bill_id)
            self._assert_version(bill.version, payload.version)
            if bill.status not in {"issued", "partially_paid", "overdue"}:
                raise BillStateConflictError("bill does not accept payments in current state")
            proof: StoredFile | None = None
            if payload.proof_file_id is not None:
                proof = await session.scalar(
                    select(StoredFile).where(
                        StoredFile.id == payload.proof_file_id,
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
            amount_cents = money_to_cents(payload.amount)
            outstanding_cents = bill.amount_payable_cents - bill.amount_paid_cents
            if amount_cents > outstanding_cents:
                raise BillingRuleViolationError("缴费金额不能超过当前未缴金额")
            before = self._bill_audit_snapshot(bill)
            payment = Payment(
                id=payment_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                property_fee_bill_id=bill.id,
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
            data = PaymentMutationData(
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
                event_type="property_bill.payment_recorded",
                event_payload={
                    "bill_id": str(bill.id),
                    "payment_id": str(payment.id),
                    "amount": str(cents_to_money(payment.amount_cents)),
                    "bill_status": data.bill.status,
                    "version": bill.version,
                },
                reason="人工登记物业费缴费",
            )

        result = await self._execute_bill_action(
            actor=actor,
            bill_id=bill_id,
            action="property_bill.payment.record",
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return PaymentMutationData.model_validate(
            {
                **result.response_data,
                "idempotency_replayed": result.idempotency_replayed,
            }
        )

    async def reverse_payment(
        self,
        *,
        actor: BillingActorScope,
        payment_id: UUID,
        payload: ReversePaymentRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> PaymentMutationData:
        current_time = now or datetime.now(UTC)
        reversal_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            payment = await session.scalar(
                select(Payment)
                .join(PropertyFeeBill, PropertyFeeBill.id == Payment.property_fee_bill_id)
                .join(Room, Room.id == PropertyFeeBill.room_id)
                .where(
                    Payment.id == payment_id,
                    Payment.tenant_id == actor.tenant_id,
                    Payment.community_id == actor.community_id,
                    Room.tenant_id == actor.tenant_id,
                    Room.community_id == actor.community_id,
                    Room.deleted_at.is_(None),
                    room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                )
                .with_for_update()
            )
            if payment is None:
                raise PaymentNotFoundError("payment is unavailable in current scope")
            if payment.source != "manual" or payment.status != "succeeded":
                raise BillStateConflictError("payment cannot be reversed in current state")
            assert payment.property_fee_bill_id is not None
            bill = await self._locked_bill(
                session,
                actor=actor,
                bill_id=payment.property_fee_bill_id,
            )
            self._assert_version(bill.version, payload.bill_version)
            before = self._bill_audit_snapshot(bill)
            if bill.amount_paid_cents < payment.amount_cents:
                raise BillingRuleViolationError("账单有效实缴金额不足以执行冲正")

            payment.status = "reversed"
            payment.version += 1
            reversal = Payment(
                id=reversal_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                property_fee_bill_id=bill.id,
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
            data = PaymentMutationData(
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
                event_type="property_bill.payment_reversed",
                event_payload={
                    "bill_id": str(bill.id),
                    "payment_id": str(payment.id),
                    "reversal_id": str(reversal.id),
                    "amount": str(cents_to_money(payment.amount_cents)),
                    "bill_status": data.bill.status,
                    "version": bill.version,
                },
                reason=payload.reason,
            )

        result = await self._execute_bill_action(
            actor=actor,
            bill_id=payment_id,
            action="property_bill.payment.reverse",
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return PaymentMutationData.model_validate(
            {
                **result.response_data,
                "idempotency_replayed": result.idempotency_replayed,
            }
        )

    async def settle_room_arrears(
        self,
        *,
        actor: BillingActorScope,
        room_id: UUID,
        payload: SettleRoomArrearsRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> SettleRoomArrearsData:
        """按户号一次性结清全部欠费（可跨年）。

        分配规则：按账期从早到晚逐张填充，直到实收金额用尽。
        payments 表要求一笔流水只对应一张账单，因此每张被清偿的账单各自产生
        一条 payments 行（各自绑定自己的凭证），共享同一个 batch_id。
        """

        current_time = now or datetime.now(UTC)
        batch_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await self._require_room(session, actor=actor, room_id=room_id)
            bills = list(
                (
                    await session.scalars(
                        select(PropertyFeeBill)
                        .where(
                            PropertyFeeBill.tenant_id == actor.tenant_id,
                            PropertyFeeBill.community_id == actor.community_id,
                            PropertyFeeBill.room_id == room.id,
                            PropertyFeeBill.status.in_(
                                {"issued", "partially_paid", "overdue"}
                            ),
                        )
                        .order_by(PropertyFeeBill.billing_period_start)
                        .with_for_update()
                    )
                ).all()
            )
            outstanding = [
                bill for bill in bills if bill.amount_payable_cents > bill.amount_paid_cents
            ]
            if not outstanding:
                raise BillingRuleViolationError("当前户号没有未结清的欠费")

            total_due_cents = sum(
                bill.amount_payable_cents - bill.amount_paid_cents for bill in outstanding
            )
            if payload.amount is None:
                target_cents = total_due_cents
            else:
                target_cents = money_to_cents(payload.amount)
                if target_cents > total_due_cents:
                    raise BillingRuleViolationError(
                        f"实收金额超出全部欠费 {cents_to_money(target_cents - total_due_cents)} 元"
                    )

            # 凭证按账单顺序一一对应；未提供的账单不带凭证。
            proofs = list(payload.proof_files)
            lines: list[SettleRoomArrearsLineData] = []
            remaining = target_cents
            allocated_cents = 0
            for index, bill in enumerate(outstanding):
                if remaining <= 0:
                    break
                due_cents = bill.amount_payable_cents - bill.amount_paid_cents
                take_cents = min(due_cents, remaining)
                proof_file_id = proofs[index] if index < len(proofs) else None
                if proof_file_id is not None:
                    proof = await session.scalar(
                        select(StoredFile).where(
                            StoredFile.id == proof_file_id,
                            StoredFile.tenant_id == actor.tenant_id,
                            StoredFile.community_id == actor.community_id,
                            StoredFile.uploaded_by_member_id == actor.member_id,
                            StoredFile.purpose == "payment_proof",
                            StoredFile.status == "active",
                        )
                    )
                    if proof is None:
                        raise FileNotAvailableError(
                            "payment proof is unavailable in current scope"
                        )
                    used = await session.scalar(
                        select(Payment.id).where(Payment.proof_file_id == proof.id)
                    )
                    if used is not None:
                        raise BillStateConflictError("payment proof is already bound")

                paid_before = bill.amount_paid_cents
                payment_id = uuid4()
                session.add(
                    Payment(
                        id=payment_id,
                        tenant_id=actor.tenant_id,
                        community_id=actor.community_id,
                        property_fee_bill_id=bill.id,
                        amount_cents=take_cents,
                        method=payload.method,
                        source="manual",
                        status="succeeded",
                        paid_at=payload.paid_at,
                        operator_member_id=actor.member_id,
                        proof_file_id=proof_file_id,
                        batch_id=batch_id,
                    )
                )
                bill.amount_paid_cents = paid_before + take_cents
                # 与 record_payment 保持一致：状态由 settlement_status 派生，
                # PropertyFeeBill 没有 paid_at 列（只有 issued_at / voided_at）。
                bill.status = settlement_status(
                    amount_payable_cents=bill.amount_payable_cents,
                    amount_paid_cents=bill.amount_paid_cents,
                )
                bill.version += 1
                lines.append(
                    SettleRoomArrearsLineData(
                        bill_id=bill.id,
                        billing_period_start=bill.billing_period_start,
                        billing_period_end=bill.billing_period_end,
                        amount_cents=take_cents,
                        paid_cents_before=paid_before,
                        paid_cents_after=bill.amount_paid_cents,
                        payment_id=payment_id,
                        proof_file_id=proof_file_id,
                    )
                )
                remaining -= take_cents
                allocated_cents += take_cents

            session.add(
                PaymentBatch(
                    id=batch_id,
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    room_id=room.id,
                    total_amount_cents=allocated_cents,
                    method=payload.method,
                    paid_at=payload.paid_at.date(),
                    operator_member_id=actor.member_id,
                    status="succeeded",
                    note=payload.note,
                )
            )
            await session.flush()

            return GovernedActionOutcome(
                response_status=201,
                response_data={
                    "batch_id": str(batch_id),
                    "room_id": str(room.id),
                    "total_amount": str(cents_to_money(allocated_cents)),
                    "allocated_amount": str(cents_to_money(allocated_cents)),
                    "bill_count": len(lines),
                    "lines": [line.model_dump(mode="json") for line in lines],
                },
                resource_type="payment_batch",
                resource_id=batch_id,
                before={},
                after={
                    "room_id": str(room.id),
                    "bill_count": len(lines),
                    "allocated_amount": str(cents_to_money(allocated_cents)),
                },
                event_type="property_bills.settled",
                event_payload={
                    "batch_id": str(batch_id),
                    "community_id": str(actor.community_id),
                    "room_id": str(room.id),
                    "bill_count": len(lines),
                },
                reason="按户号一次性结清欠费",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="property_bill.settle_arrears",
                idempotency_key=idempotency_key,
                request_fingerprint=build_billing_fingerprint(
                    action="property_bill.settle_arrears",
                    resource_id=room_id,
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return SettleRoomArrearsData.model_validate(
            {
                **result.response_data,
                "idempotency_replayed": result.idempotency_replayed,
            }
        )

    async def list_payments(
        self,
        *,
        actor: BillingActorScope,
        bill_id: UUID,
    ) -> BillPaymentsData:
        await self._require_bill(
            self.session,
            actor=actor,
            bill_id=bill_id,
        )
        payments = list(
            (
                await self.session.scalars(
                    select(Payment)
                    .where(
                        Payment.tenant_id == actor.tenant_id,
                        Payment.community_id == actor.community_id,
                        Payment.property_fee_bill_id == bill_id,
                    )
                    .order_by(Payment.paid_at.desc(), Payment.created_at.desc())
                )
            ).all()
        )
        items = [self._payment_data(payment) for payment in payments]
        return BillPaymentsData(bill_id=bill_id, items=items, total=len(items))

    async def _execute_bill_action(
        self,
        *,
        actor: BillingActorScope,
        bill_id: UUID,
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
                    resource_id=bill_id,
                    payload=payload,
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )

    async def _select_generation_rooms(
        self,
        session: AsyncSession,
        *,
        actor: BillingActorScope,
        payload: GeneratePropertyBillsRequest,
    ) -> list[Room]:
        query = select(Room).where(
            Room.tenant_id == actor.tenant_id,
            Room.community_id == actor.community_id,
            Room.status == "active",
            Room.deleted_at.is_(None),
            room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
        )
        custom_ids = [item.room_id for item in payload.custom_amounts]
        if custom_ids:
            query = query.where(Room.id.in_(custom_ids))
        elif payload.room_id is not None:
            query = query.where(Room.id == payload.room_id)
        elif payload.unit_id is not None:
            query = query.where(Room.unit_id == payload.unit_id)
        elif payload.building_id is not None:
            query = query.where(Room.building_id == payload.building_id)
        rooms = list(
            (
                await session.scalars(
                    query.order_by(
                        Room.building_id,
                        Room.unit_id,
                        Room.floor_no,
                        Room.position_order,
                    )
                )
            ).all()
        )
        if custom_ids and {room.id for room in rooms} != set(custom_ids):
            raise BillNotFoundError("one or more custom rooms are unavailable in current scope")
        return rooms

    async def _active_annual_bills(
        session: AsyncSession,
        *,
        actor: BillingActorScope,
        room_ids: list[UUID],
        billing_year: int,
        lock: bool = False,
    ) -> dict[UUID, PropertyFeeBill]:
        query = select(PropertyFeeBill).where(
            PropertyFeeBill.tenant_id == actor.tenant_id,
            PropertyFeeBill.community_id == actor.community_id,
            PropertyFeeBill.room_id.in_(room_ids),
            PropertyFeeBill.billing_year == billing_year,
            PropertyFeeBill.status != "void",
        )
        if lock:
            query = query.order_by(PropertyFeeBill.room_id, PropertyFeeBill.id).with_for_update()
        bills = list((await session.scalars(query)).all())
        return {bill.room_id: bill for bill in bills}

    @staticmethod
    def _monthly_periods(payload: GeneratePropertyBillsRequest) -> list[tuple[date, date]]:
        periods: list[tuple[date, date]] = []
        current = payload.billing_period_start
        while current <= payload.billing_period_end:
            if current.month == 12:
                next_month = date(current.year + 1, 1, 1)
            else:
                next_month = date(current.year, current.month + 1, 1)
            periods.append((current, next_month - timedelta(days=1)))
            current = next_month
        return periods

    @staticmethod
    async def _existing_period_bill_room_ids(
        session: AsyncSession,
        *,
        actor: BillingActorScope,
        room_ids: list[UUID],
        period_starts: list[date],
    ) -> set[UUID]:
        if not room_ids:
            return set()
        return set(
            (
                await session.scalars(
                    select(PropertyFeeBill.room_id).where(
                        PropertyFeeBill.tenant_id == actor.tenant_id,
                        PropertyFeeBill.community_id == actor.community_id,
                        PropertyFeeBill.room_id.in_(room_ids),
                        PropertyFeeBill.billing_period_start.in_(period_starts),
                        PropertyFeeBill.status != "void",
                    )
                )
            ).all()
        )

    async def _existing_period_bill_pairs(
        self,
        session: AsyncSession,
        *,
        actor: BillingActorScope,
        room_ids: list[UUID],
        period_starts: list[date],
    ) -> set[tuple[UUID, date]]:
        """返回已存在有效账单的 (room_id, billing_period_start) 组合。

        与 _existing_period_bill_room_ids 的区别：按「户号+账期」精确到月，
        skip 策略可以只跳过冲突月份、保留其余月份。
        """

        if not room_ids or not period_starts:
            return set()
        rows = (
            await session.execute(
                select(PropertyFeeBill.room_id, PropertyFeeBill.billing_period_start).where(
                    PropertyFeeBill.tenant_id == actor.tenant_id,
                    PropertyFeeBill.community_id == actor.community_id,
                    PropertyFeeBill.room_id.in_(room_ids),
                    PropertyFeeBill.billing_period_start.in_(period_starts),
                    PropertyFeeBill.status != "void",
                )
            )
        ).all()
        return {(room_id, period_start) for room_id, period_start in rows}

    async def _void_conflicting_bills(
        self,
        session: AsyncSession,
        *,
        actor: BillingActorScope,
        existing_pairs: set[tuple[UUID, date]],
        now: datetime,
    ) -> int:
        """把冲突的旧账单置为 void，保留行与金额快照用于追溯，返回作废条数。

        已有实缴的账单不允许静默作废：先冲正到 0 才能重建，避免账实不符。
        """

        if not existing_pairs:
            return 0
        room_ids = {room_id for room_id, _ in existing_pairs}
        period_starts = {period_start for _, period_start in existing_pairs}
        rows = list(
            (
                await session.scalars(
                    select(PropertyFeeBill)
                    .where(
                        PropertyFeeBill.tenant_id == actor.tenant_id,
                        PropertyFeeBill.community_id == actor.community_id,
                        PropertyFeeBill.room_id.in_(room_ids),
                        PropertyFeeBill.billing_period_start.in_(period_starts),
                        PropertyFeeBill.status != "void",
                    )
                    .with_for_update()
                )
            ).all()
        )
        voided = 0
        for bill in rows:
            if (bill.room_id, bill.billing_period_start) not in existing_pairs:
                continue
            if bill.amount_paid_cents > 0:
                raise BillingRuleViolationError(
                    f"户号账单 {bill.billing_period_start.isoformat()} 已有实缴，"
                    "需先冲正到 0 才能覆盖重建"
                )
            bill.status = "void"
            bill.voided_at = now
            voided += 1
        await session.flush()
        return voided

    @staticmethod
    def _pricing_for_room(
        *,
        room: Room,
        payload: GeneratePropertyBillsRequest,
        custom_amounts,
    ) -> tuple[int, int, dict[str, object]]:
        if payload.pricing_method == "fixed":
            assert payload.fixed_amount is not None
            amount_due_cents = money_to_cents(payload.fixed_amount)
            discount_cents = money_to_cents(payload.discount_amount)
            snapshot = {
                "version": 1,
                "method": "fixed",
                "fixed_amount": str(payload.fixed_amount),
                "monthly": True,
                "months": 1,
                "discount_amount": str(payload.discount_amount),
            }
        elif payload.pricing_method == "area":
            assert payload.unit_price is not None
            if room.area_sqm is None:
                raise BillingRuleViolationError(
                    f"户号 {room.display_name} 缺少面积，不能按面积生成账单"
                )
            amount_due_cents = area_amount_to_cents(
                area_sqm=room.area_sqm,
                unit_price=payload.unit_price,
            )
            discount_cents = money_to_cents(payload.discount_amount)
            snapshot = {
                "version": 1,
                "method": "area",
                "area_sqm": str(room.area_sqm),
                "unit_price": str(payload.unit_price),
                "monthly": True,
                "months": 1,
                "rounding": "half_up_cent",
                "discount_amount": str(payload.discount_amount),
            }
        else:
            custom = custom_amounts[room.id]
            amount_due_cents = money_to_cents(custom.amount_due)
            discount_cents = money_to_cents(custom.discount_amount)
            snapshot = {
                "version": 1,
                "method": "custom",
                "amount_due": str(custom.amount_due),
                "monthly": True,
                "months": 1,
                "discount_amount": str(custom.discount_amount),
            }
        if discount_cents > amount_due_cents:
            raise BillingRuleViolationError("减免金额不能超过应缴金额")
        return amount_due_cents, discount_cents, snapshot

    @staticmethod
    async def _require_room(
        session: AsyncSession,
        *,
        actor: BillingActorScope,
        room_id: UUID,
    ) -> Room:
        room = await session.scalar(
            select(Room).where(
                Room.id == room_id,
                Room.tenant_id == actor.tenant_id,
                Room.community_id == actor.community_id,
                Room.deleted_at.is_(None),
                room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
            )
        )
        if room is None:
            raise BillNotFoundError("room is unavailable in current scope")
        return room

    @staticmethod
    async def _require_bill(
        session: AsyncSession,
        *,
        actor: BillingActorScope,
        bill_id: UUID,
    ) -> PropertyFeeBill:
        bill = await session.scalar(
            select(PropertyFeeBill).where(
                PropertyFeeBill.id == bill_id,
                PropertyFeeBill.tenant_id == actor.tenant_id,
                PropertyFeeBill.community_id == actor.community_id,
                PropertyFeeBill.room_id.in_(
                    select(Room.id).where(
                        Room.tenant_id == actor.tenant_id,
                        Room.community_id == actor.community_id,
                        Room.deleted_at.is_(None),
                        room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                    )
                ),
            )
        )
        if bill is None:
            raise BillNotFoundError("bill is unavailable in current scope")
        return bill

    @staticmethod
    async def _locked_bill(
        session: AsyncSession,
        *,
        actor: BillingActorScope,
        bill_id: UUID,
    ) -> PropertyFeeBill:
        bill = await session.scalar(
            select(PropertyFeeBill)
            .where(
                PropertyFeeBill.id == bill_id,
                PropertyFeeBill.tenant_id == actor.tenant_id,
                PropertyFeeBill.community_id == actor.community_id,
                PropertyFeeBill.room_id.in_(
                    select(Room.id).where(
                        Room.tenant_id == actor.tenant_id,
                        Room.community_id == actor.community_id,
                        Room.deleted_at.is_(None),
                        room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                    )
                ),
            )
            .with_for_update()
        )
        if bill is None:
            raise BillNotFoundError("bill is unavailable in current scope")
        return bill

    @staticmethod
    def _assert_version(current: int, expected: int) -> None:
        if current != expected:
            raise GovernedVersionConflictError(
                f"expected version {expected}, current version is {current}"
            )

    @staticmethod
    def _bill_data(bill: PropertyFeeBill, *, today: date) -> PropertyBillData:
        settlement = property_settlement_status(
            stored_status=bill.status,
            amount_payable_cents=bill.amount_payable_cents,
            amount_paid_cents=bill.amount_paid_cents,
        )
        overdue = property_bill_is_overdue(
            stored_status=bill.status,
            due_date=bill.due_date,
            amount_payable_cents=bill.amount_payable_cents,
            amount_paid_cents=bill.amount_paid_cents,
            today=today,
        )
        outstanding_cents = max(0, bill.amount_payable_cents - bill.amount_paid_cents)
        return PropertyBillData(
            bill_id=bill.id,
            room_id=bill.room_id,
            billing_year=bill.billing_year,
            billing_period_start=bill.billing_period_start,
            billing_period_end=bill.billing_period_end,
            amount_due=cents_to_money(bill.amount_due_cents),
            discount_amount=cents_to_money(bill.discount_amount_cents),
            amount_payable=cents_to_money(bill.amount_payable_cents),
            amount_paid=cents_to_money(bill.amount_paid_cents),
            outstanding_amount=cents_to_money(outstanding_cents),
            due_date=bill.due_date,
            status=settlement,
            is_overdue=overdue,
            pricing_snapshot=dict(bill.pricing_snapshot),
            version=bill.version,
            issued_at=bill.issued_at,
        )

    @staticmethod
    def _payment_data(payment: Payment) -> PaymentData:
        bill_id = (
            payment.property_fee_bill_id or payment.shop_fee_bill_id or payment.parking_fee_bill_id
        )
        assert bill_id is not None
        return PaymentData(
            payment_id=payment.id,
            bill_id=bill_id,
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
    def _proof_data(proof: StoredFile) -> PaymentProofData:
        return PaymentProofData(
            proof_file_id=proof.id,
            original_name=proof.original_name,
            content_type=proof.content_type,
            size_bytes=proof.size_bytes,
            sha256=proof.sha256,
            created_at=proof.created_at,
        )

    @staticmethod
    def _bill_audit_snapshot(bill: PropertyFeeBill) -> dict[str, str | int | None]:
        return {
            "room_id": str(bill.room_id),
            "billing_year": bill.billing_year,
            "amount_due": str(cents_to_money(bill.amount_due_cents)),
            "discount_amount": str(cents_to_money(bill.discount_amount_cents)),
            "amount_payable": str(cents_to_money(bill.amount_payable_cents)),
            "amount_paid": str(cents_to_money(bill.amount_paid_cents)),
            "due_date": bill.due_date.isoformat(),
            "status": bill.status,
            "version": bill.version,
        }
