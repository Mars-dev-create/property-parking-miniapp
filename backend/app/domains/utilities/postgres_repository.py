from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.billing.schemas import RecordPaymentRequest, ReversePaymentRequest
from app.domains.billing.service import BillingRuleViolationError, money_to_cents
from app.domains.files.postgres_repository import FileNotAvailableError
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.resource_scope import (
    ResourceScope,
    room_scope_condition,
    shop_scope_condition,
)
from app.domains.utilities.schemas import (
    CorrectUtilityRecordRequest,
    CreatedUnitUtilityMeterItemData,
    CreatedUnitUtilityRecordItemData,
    CreateUnitUtilityMetersData,
    CreateUnitUtilityMetersRequest,
    CreateUnitUtilityRecordsData,
    CreateUnitUtilityRecordsRequest,
    CreateUtilityMeterRequest,
    CreateUtilityRecordRequest,
    PreviewUnitUtilityMetersRequest,
    PreviewUnitUtilityRecordsRequest,
    ReplaceUtilityMeterRequest,
    SetUtilityMeterKindRequest,
    UnitUtilityMeterBatchPreviewData,
    UnitUtilityMeterPreviewItemData,
    UnitUtilityRecordBatchPreviewData,
    UnitUtilityRecordPreviewItemData,
    UtilityMeterData,
    UtilityMeterListData,
    UtilityMeterMutationData,
    UtilityMeterReplacementData,
    UtilityPaymentData,
    UtilityPaymentMutationData,
    UtilityPaymentsData,
    UtilityRecordData,
    UtilityRecordListData,
    UtilityRecordMutationData,
    UtilityRiskActionRequest,
)
from app.domains.utilities.service import (
    UtilityRuleViolationError,
    UtilityStateConflictError,
    calculate_usage_and_cents,
    cents_to_money,
    reading_value,
    unit_price_value,
    utility_fingerprint,
)
from app.models.billing import Payment
from app.models.buildings import BuildingUnit, Room
from app.models.files import FileBinding, StoredFile
from app.models.parking import ParkingSpace
from app.models.shops import Shop
from app.models.utilities import UtilityMeter, UtilityMeterReplacement, UtilityRecord


class UtilityNotFoundError(RuntimeError):
    pass


class UtilityDuplicateError(RuntimeError):
    pass


class UtilityPaymentNotFoundError(RuntimeError):
    pass


class UtilityBatchPreviewStaleError(RuntimeError):
    pass


MAX_UNIT_UTILITY_BATCH_ROOMS = 200


def _shop_scope_condition(scope: ResourceScope):
    return shop_scope_condition(
        scope,
        shop_column=Shop.id,
        building_column=Shop.building_id,
    )


@dataclass(frozen=True)
class UtilityActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope
    business_date: date


@dataclass(frozen=True)
class _UnitUtilityBatchRow:
    room: Room
    meter: UtilityMeter | None
    latest_record: UtilityRecord | None
    existing_record: UtilityRecord | None
    eligibility: str


@dataclass(frozen=True)
class _UnitUtilityBatchSnapshot:
    unit: BuildingUnit
    rows: tuple[_UnitUtilityBatchRow, ...]


@dataclass(frozen=True)
class _UnitUtilityMeterBatchRow:
    room: Room
    meter: UtilityMeter | None
    eligibility: str


@dataclass(frozen=True)
class _UnitUtilityMeterBatchSnapshot:
    unit: BuildingUnit
    rows: tuple[_UnitUtilityMeterBatchRow, ...]


@dataclass(frozen=True)
class _UnitUtilityFinalizeRow:
    room: Room
    record: UtilityRecord | None


class PostgresUtilityRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def meter_asset_kind(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        meter_id: UUID,
    ) -> str:
        parking_space_id = await self.session.scalar(
            select(UtilityMeter.parking_space_id).where(
                UtilityMeter.id == meter_id,
                UtilityMeter.tenant_id == tenant_id,
                UtilityMeter.community_id == community_id,
            )
        )
        if parking_space_id is not None:
            return "parking"
        shop_id = await self.session.scalar(
            select(UtilityMeter.shop_id).where(
                UtilityMeter.id == meter_id,
                UtilityMeter.tenant_id == tenant_id,
                UtilityMeter.community_id == community_id,
            )
        )
        if shop_id is not None:
            return "shop"
        room_id = await self.session.scalar(
            select(UtilityMeter.room_id).where(
                UtilityMeter.id == meter_id,
                UtilityMeter.tenant_id == tenant_id,
                UtilityMeter.community_id == community_id,
            )
        )
        if room_id is not None:
            return "room"
        raise UtilityNotFoundError("utility meter is unavailable in current scope")

    async def record_asset_kind(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        record_id: UUID,
    ) -> str:
        parking_space_id = await self.session.scalar(
            select(UtilityRecord.parking_space_id).where(
                UtilityRecord.id == record_id,
                UtilityRecord.tenant_id == tenant_id,
                UtilityRecord.community_id == community_id,
            )
        )
        if parking_space_id is not None:
            return "parking"
        shop_id = await self.session.scalar(
            select(UtilityRecord.shop_id).where(
                UtilityRecord.id == record_id,
                UtilityRecord.tenant_id == tenant_id,
                UtilityRecord.community_id == community_id,
            )
        )
        if shop_id is not None:
            return "shop"
        room_id = await self.session.scalar(
            select(UtilityRecord.room_id).where(
                UtilityRecord.id == record_id,
                UtilityRecord.tenant_id == tenant_id,
                UtilityRecord.community_id == community_id,
            )
        )
        if room_id is not None:
            return "room"
        raise UtilityNotFoundError("utility record is unavailable in current scope")

    async def payment_asset_kind(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        payment_id: UUID,
    ) -> str:
        record_id = await self.session.scalar(
            select(Payment.utility_record_id).where(
                Payment.id == payment_id,
                Payment.tenant_id == tenant_id,
                Payment.community_id == community_id,
                Payment.utility_record_id.is_not(None),
            )
        )
        if record_id is None:
            raise UtilityPaymentNotFoundError("utility payment is unavailable in current scope")
        return await self.record_asset_kind(
            tenant_id=tenant_id,
            community_id=community_id,
            record_id=record_id,
        )

    async def payment_proof_asset_kind(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        proof_file_id: UUID,
    ) -> str:
        record_id = await self.session.scalar(
            select(Payment.utility_record_id).where(
                Payment.tenant_id == tenant_id,
                Payment.community_id == community_id,
                Payment.proof_file_id == proof_file_id,
                Payment.utility_record_id.is_not(None),
            )
        )
        if record_id is None:
            raise UtilityPaymentNotFoundError(
                "utility payment proof is unavailable in current scope"
            )
        return await self.record_asset_kind(
            tenant_id=tenant_id,
            community_id=community_id,
            record_id=record_id,
        )

    async def list_meters(self, *, actor: UtilityActorScope, room_id: UUID) -> UtilityMeterListData:
        await self._require_room_access(self.session, actor=actor, room_id=room_id)
        meters = list(
            (
                await self.session.scalars(
                    select(UtilityMeter)
                    .where(
                        UtilityMeter.tenant_id == actor.tenant_id,
                        UtilityMeter.community_id == actor.community_id,
                        UtilityMeter.room_id == room_id,
                    )
                    .order_by(
                        UtilityMeter.utility_type,
                        UtilityMeter.installed_on.desc(),
                        UtilityMeter.created_at.desc(),
                    )
                )
            ).all()
        )
        return UtilityMeterListData(
            room_id=room_id,
            items=[self._meter_data(meter) for meter in meters],
            total=len(meters),
        )

    async def list_shop_meters(
        self, *, actor: UtilityActorScope, shop_id: UUID
    ) -> UtilityMeterListData:
        await self._require_shop_access(self.session, actor=actor, shop_id=shop_id)
        meters = list(
            (
                await self.session.scalars(
                    select(UtilityMeter)
                    .where(
                        UtilityMeter.tenant_id == actor.tenant_id,
                        UtilityMeter.community_id == actor.community_id,
                        UtilityMeter.shop_id == shop_id,
                    )
                    .order_by(
                        UtilityMeter.utility_type,
                        UtilityMeter.installed_on.desc(),
                        UtilityMeter.created_at.desc(),
                    )
                )
            ).all()
        )
        return UtilityMeterListData(
            shop_id=shop_id,
            items=[self._meter_data(meter) for meter in meters],
            total=len(meters),
        )

    async def list_parking_meters(
        self,
        *,
        actor: UtilityActorScope,
        parking_space_id: UUID,
    ) -> UtilityMeterListData:
        await self._require_parking_access(
            self.session,
            actor=actor,
            parking_space_id=parking_space_id,
        )
        meters = list(
            (
                await self.session.scalars(
                    select(UtilityMeter)
                    .where(
                        UtilityMeter.tenant_id == actor.tenant_id,
                        UtilityMeter.community_id == actor.community_id,
                        UtilityMeter.parking_space_id == parking_space_id,
                    )
                    .order_by(
                        UtilityMeter.utility_type,
                        UtilityMeter.installed_on.desc(),
                        UtilityMeter.created_at.desc(),
                    )
                )
            ).all()
        )
        return UtilityMeterListData(
            parking_space_id=parking_space_id,
            items=[self._meter_data(meter) for meter in meters],
            total=len(meters),
        )

    async def create_meter(
        self,
        *,
        actor: UtilityActorScope,
        room_id: UUID,
        payload: CreateUtilityMeterRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityMeterMutationData:
        current_time = now or datetime.now(UTC)
        meter_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await self._require_room_access(
                session, actor=actor, room_id=room_id, require_active=True
            )
            active = await session.scalar(
                select(UtilityMeter.id).where(
                    UtilityMeter.tenant_id == actor.tenant_id,
                    UtilityMeter.community_id == actor.community_id,
                    UtilityMeter.room_id == room.id,
                    UtilityMeter.utility_type == payload.utility_type,
                    UtilityMeter.status == "active",
                )
            )
            if active is not None:
                raise UtilityDuplicateError("room already has an active utility meter")
            meter = UtilityMeter(
                id=meter_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=room.id,
                shop_id=None,
                parking_space_id=None,
                utility_type=payload.utility_type,
                meter_kind=payload.meter_kind,
                meter_number=payload.meter_number,
                installed_on=payload.installed_on,
                initial_reading=reading_value(payload.initial_reading),
                status="active",
            )
            session.add(meter)
            await session.flush()
            data = self._meter_data(meter)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="utility_meter",
                resource_id=meter.id,
                before={},
                after=self._meter_audit_snapshot(meter),
                event_type="utility_meter.created",
                event_payload={
                    "meter_id": str(meter.id),
                    "room_id": str(room.id),
                    "utility_type": meter.utility_type,
                },
                reason="登记户号水电表计",
            )

        try:
            result = await self._execute(
                actor=actor,
                action="utility_meter.create",
                resource_id=room_id,
                payload=payload.model_dump(mode="json"),
                idempotency_key=idempotency_key,
                request_id=request_id,
                current_time=current_time,
                mutation=mutation,
            )
        except IntegrityError as error:
            constraint_name = getattr(error.orig, "constraint_name", None)
            if constraint_name == "uq_utility_meters_room_type_active":
                raise UtilityDuplicateError("room already has an active utility meter") from error
            raise
        return UtilityMeterMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def preview_unit_meters(
        self,
        *,
        actor: UtilityActorScope,
        unit_id: UUID,
        payload: PreviewUnitUtilityMetersRequest,
    ) -> UnitUtilityMeterBatchPreviewData:
        snapshot = await self._unit_utility_meter_batch_snapshot(
            self.session,
            actor=actor,
            unit_id=unit_id,
            payload=payload,
            lock=False,
        )
        return self._unit_utility_meter_batch_preview_data(
            payload=payload,
            snapshot=snapshot,
        )

    async def create_unit_meters(
        self,
        *,
        actor: UtilityActorScope,
        unit_id: UUID,
        payload: CreateUnitUtilityMetersRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> CreateUnitUtilityMetersData:
        current_time = now or datetime.now(UTC)
        operation_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            snapshot = await self._unit_utility_meter_batch_snapshot(
                session,
                actor=actor,
                unit_id=unit_id,
                payload=payload,
                lock=True,
            )
            current_token = self._unit_utility_meter_batch_preview_token(
                payload=payload,
                snapshot=snapshot,
            )
            if current_token != payload.preview_token:
                raise UtilityBatchPreviewStaleError("unit utility meter batch preview is stale")

            ready_rows = {row.room.id: row for row in snapshot.rows if row.eligibility == "ready"}
            submitted_room_ids = {entry.room_id for entry in payload.entries}
            if not submitted_room_ids.issubset(ready_rows):
                raise UtilityBatchPreviewStaleError(
                    "submitted room is no longer eligible for batch utility meter creation"
                )

            meters: list[UtilityMeter] = []
            response_items: list[CreatedUnitUtilityMeterItemData] = []
            for entry in sorted(payload.entries, key=lambda item: str(item.room_id)):
                room = ready_rows[entry.room_id].room
                initial_reading = reading_value(entry.initial_reading)
                meter = UtilityMeter(
                    id=uuid4(),
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    room_id=room.id,
                    shop_id=None,
                    parking_space_id=None,
                    utility_type=payload.utility_type,
                    meter_kind="fixed",
                    meter_number=entry.meter_number,
                    installed_on=payload.installed_on,
                    initial_reading=initial_reading,
                    status="active",
                )
                meters.append(meter)
                response_items.append(
                    CreatedUnitUtilityMeterItemData(
                        meter_id=meter.id,
                        room_id=room.id,
                        meter_number=meter.meter_number,
                        initial_reading=initial_reading,
                    )
                )

            session.add_all(meters)
            await session.flush()
            data = CreateUnitUtilityMetersData(
                operation_id=operation_id,
                unit_id=snapshot.unit.id,
                utility_type=payload.utility_type,
                installed_on=payload.installed_on or actor.business_date,
                created_count=len(meters),
                items=response_items,
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json", exclude={"idempotency_replayed"}),
                resource_type="utility_meter_batch",
                resource_id=operation_id,
                before={
                    "unit_id": str(snapshot.unit.id),
                    "utility_type": payload.utility_type,
                    "installed_on": payload.installed_on.isoformat(),
                },
                after={
                    "unit_id": str(snapshot.unit.id),
                    "created_count": len(meters),
                },
                event_type="utility_meters.batch_created",
                event_payload={
                    "operation_id": str(operation_id),
                    "unit_id": str(snapshot.unit.id),
                    "utility_type": payload.utility_type,
                    "installed_on": payload.installed_on.isoformat(),
                    "created_count": len(meters),
                },
                reason="按单元批量登记住宅水电表计",
            )

        try:
            result = await self._execute(
                actor=actor,
                action="utility_meter.batch_create",
                resource_id=unit_id,
                payload=payload.model_dump(mode="json"),
                idempotency_key=idempotency_key,
                request_id=request_id,
                current_time=current_time,
                mutation=mutation,
            )
        except IntegrityError as error:
            constraint_name = getattr(error.orig, "constraint_name", None)
            if constraint_name == "uq_utility_meters_room_type_active":
                raise UtilityDuplicateError("room already has an active utility meter") from error
            raise
        return CreateUnitUtilityMetersData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def create_shop_meter(
        self,
        *,
        actor: UtilityActorScope,
        shop_id: UUID,
        payload: CreateUtilityMeterRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityMeterMutationData:
        current_time = now or datetime.now(UTC)
        meter_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            shop = await self._require_shop_access(
                session, actor=actor, shop_id=shop_id, require_active=True
            )
            active = await session.scalar(
                select(UtilityMeter.id).where(
                    UtilityMeter.tenant_id == actor.tenant_id,
                    UtilityMeter.community_id == actor.community_id,
                    UtilityMeter.shop_id == shop.id,
                    UtilityMeter.utility_type == payload.utility_type,
                    UtilityMeter.status == "active",
                )
            )
            if active is not None:
                raise UtilityDuplicateError("shop already has an active utility meter")
            meter = UtilityMeter(
                id=meter_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=None,
                shop_id=shop.id,
                parking_space_id=None,
                utility_type=payload.utility_type,
                meter_kind=payload.meter_kind,
                meter_number=payload.meter_number,
                installed_on=payload.installed_on,
                initial_reading=reading_value(payload.initial_reading),
                status="active",
            )
            session.add(meter)
            await session.flush()
            data = self._meter_data(meter)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="utility_meter",
                resource_id=meter.id,
                before={},
                after=self._meter_audit_snapshot(meter),
                event_type="utility_meter.created",
                event_payload={
                    "meter_id": str(meter.id),
                    "shop_id": str(shop.id),
                    "utility_type": meter.utility_type,
                },
                reason="登记商铺水电表计",
            )

        try:
            result = await self._execute(
                actor=actor,
                action="shop_utility_meter.create",
                resource_id=shop_id,
                payload=payload.model_dump(mode="json"),
                idempotency_key=idempotency_key,
                request_id=request_id,
                current_time=current_time,
                mutation=mutation,
            )
        except IntegrityError as error:
            if getattr(error.orig, "constraint_name", None) == "uq_utility_meters_shop_type_active":
                raise UtilityDuplicateError("shop already has an active utility meter") from error
            raise
        return UtilityMeterMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def create_parking_meter(
        self,
        *,
        actor: UtilityActorScope,
        parking_space_id: UUID,
        payload: CreateUtilityMeterRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityMeterMutationData:
        current_time = now or datetime.now(UTC)
        meter_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            space = await self._require_parking_access(
                session,
                actor=actor,
                parking_space_id=parking_space_id,
                require_active=True,
            )
            active = await session.scalar(
                select(UtilityMeter.id).where(
                    UtilityMeter.tenant_id == actor.tenant_id,
                    UtilityMeter.community_id == actor.community_id,
                    UtilityMeter.parking_space_id == space.id,
                    UtilityMeter.utility_type == payload.utility_type,
                    UtilityMeter.status == "active",
                )
            )
            if active is not None:
                raise UtilityDuplicateError("parking space already has an active utility meter")
            meter = UtilityMeter(
                id=meter_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=None,
                shop_id=None,
                parking_space_id=space.id,
                utility_type=payload.utility_type,
                meter_kind=payload.meter_kind,
                meter_number=payload.meter_number,
                installed_on=payload.installed_on,
                initial_reading=reading_value(payload.initial_reading),
                status="active",
            )
            session.add(meter)
            await session.flush()
            data = self._meter_data(meter)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="utility_meter",
                resource_id=meter.id,
                before={},
                after=self._meter_audit_snapshot(meter),
                event_type="utility_meter.created",
                event_payload={
                    "meter_id": str(meter.id),
                    "parking_space_id": str(space.id),
                    "utility_type": meter.utility_type,
                },
                reason="登记车位水电表计",
            )

        try:
            result = await self._execute(
                actor=actor,
                action="parking_utility_meter.create",
                resource_id=parking_space_id,
                payload=payload.model_dump(mode="json"),
                idempotency_key=idempotency_key,
                request_id=request_id,
                current_time=current_time,
                mutation=mutation,
            )
        except IntegrityError as error:
            if (
                getattr(error.orig, "constraint_name", None)
                == "uq_utility_meters_parking_type_active"
            ):
                raise UtilityDuplicateError(
                    "parking space already has an active utility meter"
                ) from error
            raise
        return UtilityMeterMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def replace_meter(
        self,
        *,
        actor: UtilityActorScope,
        meter_id: UUID,
        payload: ReplaceUtilityMeterRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityMeterReplacementData:
        current_time = now or datetime.now(UTC)
        replacement_id = uuid4()
        new_meter_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            old_meter = await self._locked_meter(session, actor=actor, meter_id=meter_id)
            await self._require_meter_asset_access(
                session, actor=actor, meter=old_meter, require_active=True
            )
            self._assert_version(old_meter.version, payload.version)
            if old_meter.status != "active":
                raise UtilityStateConflictError("only an active meter can be replaced")
            previous = await self._latest_meter_reading(session, meter=old_meter)
            old_final = reading_value(payload.old_final_reading)
            new_initial = reading_value(payload.new_initial_reading)
            if old_final < previous:
                raise UtilityRuleViolationError("旧表终止读数不能小于最近有效读数")
            if old_final > previous:
                raise UtilityStateConflictError(
                    "旧表仍有未出账用量，请先录入并发布最终读数后再换表"
                )
            before = self._meter_audit_snapshot(old_meter)
            old_meter.status = "inactive"
            old_meter.deactivated_at = payload.replaced_at
            old_meter.version += 1
            await session.flush()
            new_meter = UtilityMeter(
                id=new_meter_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=old_meter.room_id,
                shop_id=old_meter.shop_id,
                parking_space_id=old_meter.parking_space_id,
                utility_type=old_meter.utility_type,
                meter_kind=old_meter.meter_kind,
                meter_number=payload.new_meter_number,
                installed_on=payload.replaced_at.date(),
                initial_reading=new_initial,
                status="active",
            )
            replacement = UtilityMeterReplacement(
                id=replacement_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=old_meter.room_id,
                shop_id=old_meter.shop_id,
                parking_space_id=old_meter.parking_space_id,
                utility_type=old_meter.utility_type,
                old_meter_id=old_meter.id,
                new_meter_id=new_meter.id,
                old_final_reading=old_final,
                new_initial_reading=new_initial,
                reason=payload.reason,
                replaced_at=payload.replaced_at,
                operator_member_id=actor.member_id,
            )
            session.add_all([new_meter, replacement])
            await session.flush()
            response = UtilityMeterReplacementData(
                replacement_id=replacement.id,
                old_meter=self._meter_data(old_meter),
                new_meter=self._meter_data(new_meter),
                old_final_reading=old_final,
                new_initial_reading=new_initial,
                replaced_at=payload.replaced_at,
                reason=payload.reason,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=response.model_dump(mode="json"),
                resource_type="utility_meter_replacement",
                resource_id=replacement.id,
                before=before,
                after={
                    "old_meter_id": str(old_meter.id),
                    "new_meter_id": str(new_meter.id),
                    "utility_type": old_meter.utility_type,
                    "old_final_reading": str(old_final),
                    "new_initial_reading": str(new_initial),
                },
                event_type="utility_meter.replaced",
                event_payload={
                    "replacement_id": str(replacement.id),
                    "room_id": str(old_meter.room_id) if old_meter.room_id else None,
                    "shop_id": str(old_meter.shop_id) if old_meter.shop_id else None,
                    "parking_space_id": (
                        str(old_meter.parking_space_id) if old_meter.parking_space_id else None
                    ),
                    "utility_type": old_meter.utility_type,
                },
                reason=payload.reason,
            )

        result = await self._execute(
            actor=actor,
            action="utility_meter.replace",
            resource_id=meter_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return UtilityMeterReplacementData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def set_meter_kind(
        self,
        *,
        actor: UtilityActorScope,
        meter_id: UUID,
        payload: SetUtilityMeterKindRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityMeterMutationData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            meter = await self._locked_meter(session, actor=actor, meter_id=meter_id)
            await self._require_meter_asset_access(
                session, actor=actor, meter=meter, require_active=True
            )
            self._assert_version(meter.version, payload.version)
            if meter.status != "active":
                raise UtilityStateConflictError("only an active meter can change kind")
            next_number = (
                payload.meter_number if payload.meter_number is not None else meter.meter_number
            )
            if payload.meter_kind != "property" and not next_number:
                raise UtilityRuleViolationError("业主表和固定水厂表需要表号")
            before = self._meter_audit_snapshot(meter)
            if meter.meter_kind != payload.meter_kind or (
                payload.meter_number is not None and meter.meter_number != payload.meter_number
            ):
                meter.meter_kind = payload.meter_kind
                if payload.meter_number is not None:
                    meter.meter_number = payload.meter_number
                meter.version += 1
                await session.flush()
            data = self._meter_data(meter)
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="utility_meter",
                resource_id=meter.id,
                before=before,
                after=self._meter_audit_snapshot(meter),
                event_type="utility_meter.kind_set",
                event_payload={
                    "meter_id": str(meter.id),
                    "room_id": str(meter.room_id) if meter.room_id else None,
                    "shop_id": str(meter.shop_id) if meter.shop_id else None,
                    "parking_space_id": (
                        str(meter.parking_space_id) if meter.parking_space_id else None
                    ),
                    "utility_type": meter.utility_type,
                    "meter_kind": meter.meter_kind,
                },
                reason="设置在用表计类型",
            )

        result = await self._execute(
            actor=actor,
            action="utility_meter.set_kind",
            resource_id=meter_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return UtilityMeterMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def list_records(
        self,
        *,
        actor: UtilityActorScope,
        room_id: UUID,
        billing_year: int | None = None,
    ) -> UtilityRecordListData:
        await self._require_room_access(self.session, actor=actor, room_id=room_id)
        query = select(UtilityRecord).where(
            UtilityRecord.tenant_id == actor.tenant_id,
            UtilityRecord.community_id == actor.community_id,
            UtilityRecord.room_id == room_id,
        )
        if billing_year is not None:
            query = query.where(UtilityRecord.billing_year == billing_year)
        records = list(
            (
                await self.session.scalars(
                    query.order_by(
                        UtilityRecord.billing_year.desc(),
                        UtilityRecord.billing_month.desc(),
                        UtilityRecord.created_at.desc(),
                    )
                )
            ).all()
        )
        return UtilityRecordListData(
            room_id=room_id,
            items=[self._record_data(record) for record in records],
            total=len(records),
        )

    async def list_shop_records(
        self,
        *,
        actor: UtilityActorScope,
        shop_id: UUID,
        billing_year: int | None = None,
    ) -> UtilityRecordListData:
        await self._require_shop_access(self.session, actor=actor, shop_id=shop_id)
        query = select(UtilityRecord).where(
            UtilityRecord.tenant_id == actor.tenant_id,
            UtilityRecord.community_id == actor.community_id,
            UtilityRecord.shop_id == shop_id,
        )
        if billing_year is not None:
            query = query.where(UtilityRecord.billing_year == billing_year)
        records = list(
            (
                await self.session.scalars(
                    query.order_by(
                        UtilityRecord.billing_year.desc(),
                        UtilityRecord.billing_month.desc(),
                        UtilityRecord.created_at.desc(),
                    )
                )
            ).all()
        )
        return UtilityRecordListData(
            shop_id=shop_id,
            items=[self._record_data(record) for record in records],
            total=len(records),
        )

    async def list_parking_records(
        self,
        *,
        actor: UtilityActorScope,
        parking_space_id: UUID,
        billing_year: int | None = None,
    ) -> UtilityRecordListData:
        await self._require_parking_access(
            self.session,
            actor=actor,
            parking_space_id=parking_space_id,
        )
        query = select(UtilityRecord).where(
            UtilityRecord.tenant_id == actor.tenant_id,
            UtilityRecord.community_id == actor.community_id,
            UtilityRecord.parking_space_id == parking_space_id,
        )
        if billing_year is not None:
            query = query.where(UtilityRecord.billing_year == billing_year)
        records = list(
            (
                await self.session.scalars(
                    query.order_by(
                        UtilityRecord.billing_year.desc(),
                        UtilityRecord.billing_month.desc(),
                        UtilityRecord.created_at.desc(),
                    )
                )
            ).all()
        )
        return UtilityRecordListData(
            parking_space_id=parking_space_id,
            items=[self._record_data(record) for record in records],
            total=len(records),
        )

    async def create_record(
        self,
        *,
        actor: UtilityActorScope,
        room_id: UUID,
        payload: CreateUtilityRecordRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityRecordMutationData:
        current_time = now or datetime.now(UTC)
        record_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            await self._require_room_access(
                session, actor=actor, room_id=room_id, require_active=True
            )
            meter = await session.scalar(
                select(UtilityMeter)
                .where(
                    UtilityMeter.tenant_id == actor.tenant_id,
                    UtilityMeter.community_id == actor.community_id,
                    UtilityMeter.room_id == room_id,
                    UtilityMeter.utility_type == payload.utility_type,
                    UtilityMeter.status == "active",
                )
                .with_for_update()
            )
            if meter is None:
                raise UtilityNotFoundError("active utility meter is required")
            if meter.meter_kind == "property":
                raise UtilityRuleViolationError(
                    "物业自用表不参与业主账单，请先调整表计类型后再录入读数"
                )
            latest = await self._latest_current_record(session, meter=meter)
            if latest is not None and (payload.billing_year, payload.billing_month) <= (
                latest.billing_year,
                latest.billing_month,
            ):
                raise UtilityDuplicateError("utility period must be newer than the latest record")
            previous = latest.current_reading if latest is not None else meter.initial_reading
            current = reading_value(payload.current_reading)
            price = unit_price_value(payload.unit_price)
            usage, amount_cents = calculate_usage_and_cents(
                previous_reading=previous,
                current_reading=current,
                unit_price=price,
            )
            record = UtilityRecord(
                id=record_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=room_id,
                shop_id=None,
                parking_space_id=None,
                meter_id=meter.id,
                utility_type=payload.utility_type,
                billing_year=payload.billing_year,
                billing_month=payload.billing_month,
                previous_reading=previous,
                current_reading=current,
                usage_amount=usage,
                unit_price=price,
                amount_payable_cents=amount_cents,
                amount_paid_cents=0,
                due_date=payload.due_date,
                reading_status="issued",
                pricing_snapshot={
                    "version": 1,
                    "method": "flat",
                    "unit_price": str(price),
                    "usage_amount": str(usage),
                    "rounding": "half_up_cent",
                },
                issued_at=current_time,
            )
            session.add(record)
            await session.flush()
            data = self._record_data(record)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="utility_record",
                resource_id=record.id,
                before={},
                after=self._record_audit_snapshot(record),
                event_type="utility_record.created",
                event_payload={
                    "record_id": str(record.id),
                    "room_id": str(room_id),
                    "utility_type": record.utility_type,
                    "billing_period": f"{record.billing_year:04d}-{record.billing_month:02d}",
                },
                reason="录入户号月度水电读数并立即生效",
            )

        try:
            result = await self._execute(
                actor=actor,
                action="utility_record.create",
                resource_id=room_id,
                payload=payload.model_dump(mode="json"),
                idempotency_key=idempotency_key,
                request_id=request_id,
                current_time=current_time,
                mutation=mutation,
            )
        except IntegrityError as error:
            constraint_name = getattr(error.orig, "constraint_name", None)
            if constraint_name == "uq_utility_records_room_type_period_current":
                raise UtilityDuplicateError(
                    "room already has a current record for this period"
                ) from error
            raise
        return UtilityRecordMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def preview_unit_records(
        self,
        *,
        actor: UtilityActorScope,
        unit_id: UUID,
        payload: PreviewUnitUtilityRecordsRequest,
    ) -> UnitUtilityRecordBatchPreviewData:
        snapshot = await self._unit_utility_batch_snapshot(
            self.session,
            actor=actor,
            unit_id=unit_id,
            payload=payload,
            lock=False,
        )
        return self._unit_utility_batch_preview_data(payload=payload, snapshot=snapshot)

    async def create_unit_records(
        self,
        *,
        actor: UtilityActorScope,
        unit_id: UUID,
        payload: CreateUnitUtilityRecordsRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> CreateUnitUtilityRecordsData:
        current_time = now or datetime.now(UTC)
        operation_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            snapshot = await self._unit_utility_batch_snapshot(
                session,
                actor=actor,
                unit_id=unit_id,
                payload=payload,
                lock=True,
            )
            current_token = self._unit_utility_batch_preview_token(
                payload=payload,
                snapshot=snapshot,
            )
            if current_token != payload.preview_token:
                raise UtilityBatchPreviewStaleError("unit utility batch preview is stale")

            ready_rows = {
                row.room.id: row
                for row in snapshot.rows
                if row.eligibility == "ready" and row.meter is not None
            }
            submitted_room_ids = {entry.room_id for entry in payload.entries}
            if not submitted_room_ids.issubset(ready_rows):
                raise UtilityBatchPreviewStaleError(
                    "submitted room is no longer eligible for batch utility reading"
                )

            price = unit_price_value(payload.unit_price)
            records: list[UtilityRecord] = []
            response_items: list[CreatedUnitUtilityRecordItemData] = []
            for entry in sorted(payload.entries, key=lambda item: str(item.room_id)):
                row = ready_rows[entry.room_id]
                meter = row.meter
                assert meter is not None
                previous = (
                    row.latest_record.current_reading
                    if row.latest_record is not None
                    else meter.initial_reading
                )
                current = reading_value(entry.current_reading)
                usage, amount_cents = calculate_usage_and_cents(
                    previous_reading=previous,
                    current_reading=current,
                    unit_price=price,
                )
                record = UtilityRecord(
                    id=uuid4(),
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    room_id=row.room.id,
                    shop_id=None,
                    parking_space_id=None,
                    meter_id=meter.id,
                    utility_type=payload.utility_type,
                    billing_year=payload.billing_year,
                    billing_month=payload.billing_month,
                    previous_reading=previous,
                    current_reading=current,
                    usage_amount=usage,
                    unit_price=price,
                    amount_payable_cents=amount_cents,
                    amount_paid_cents=0,
                    due_date=payload.due_date,
                    reading_status="issued",
                    pricing_snapshot={
                        "version": 1,
                        "method": "flat",
                        "unit_price": str(price),
                        "usage_amount": str(usage),
                        "rounding": "half_up_cent",
                    },
                    issued_at=current_time,
                )
                records.append(record)
                response_items.append(
                    CreatedUnitUtilityRecordItemData(
                        record_id=record.id,
                        room_id=row.room.id,
                        previous_reading=previous,
                        current_reading=current,
                        usage_amount=usage,
                        reading_status="issued",
                        amount_payable=cents_to_money(amount_cents),
                    )
                )

            session.add_all(records)
            await session.flush()
            data = CreateUnitUtilityRecordsData(
                operation_id=operation_id,
                unit_id=snapshot.unit.id,
                utility_type=payload.utility_type,
                billing_year=payload.billing_year,
                billing_month=payload.billing_month,
                created_count=len(records),
                items=response_items,
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json", exclude={"idempotency_replayed"}),
                resource_type="utility_record_batch",
                resource_id=operation_id,
                before={
                    "unit_id": str(snapshot.unit.id),
                    "utility_type": payload.utility_type,
                    "billing_period": (f"{payload.billing_year:04d}-{payload.billing_month:02d}"),
                },
                after={
                    "unit_id": str(snapshot.unit.id),
                    "created_count": len(records),
                    "unit_price": str(price),
                },
                event_type="utility_records.batch_created",
                event_payload={
                    "operation_id": str(operation_id),
                    "unit_id": str(snapshot.unit.id),
                    "utility_type": payload.utility_type,
                    "billing_period": (f"{payload.billing_year:04d}-{payload.billing_month:02d}"),
                    "created_count": len(records),
                },
                reason="按单元批量录入住宅月度水电读数并立即生效",
            )

        try:
            result = await self._execute(
                actor=actor,
                action="utility_record.batch_create",
                resource_id=unit_id,
                payload=payload.model_dump(mode="json"),
                idempotency_key=idempotency_key,
                request_id=request_id,
                current_time=current_time,
                mutation=mutation,
            )
        except IntegrityError as error:
            constraint_name = getattr(error.orig, "constraint_name", None)
            if constraint_name == "uq_utility_records_room_type_period_current":
                raise UtilityDuplicateError(
                    "room already has a current record for this period"
                ) from error
            raise
        return CreateUnitUtilityRecordsData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def create_shop_record(
        self,
        *,
        actor: UtilityActorScope,
        shop_id: UUID,
        payload: CreateUtilityRecordRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityRecordMutationData:
        current_time = now or datetime.now(UTC)
        record_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            await self._require_shop_access(
                session, actor=actor, shop_id=shop_id, require_active=True
            )
            meter = await session.scalar(
                select(UtilityMeter)
                .where(
                    UtilityMeter.tenant_id == actor.tenant_id,
                    UtilityMeter.community_id == actor.community_id,
                    UtilityMeter.shop_id == shop_id,
                    UtilityMeter.utility_type == payload.utility_type,
                    UtilityMeter.status == "active",
                )
                .with_for_update()
            )
            if meter is None:
                raise UtilityNotFoundError("active shop utility meter is required")
            latest = await self._latest_current_record(session, meter=meter)
            if latest is not None and (payload.billing_year, payload.billing_month) <= (
                latest.billing_year,
                latest.billing_month,
            ):
                raise UtilityDuplicateError("utility period must be newer than the latest record")
            previous = latest.current_reading if latest is not None else meter.initial_reading
            current = reading_value(payload.current_reading)
            price = unit_price_value(payload.unit_price)
            usage, amount_cents = calculate_usage_and_cents(
                previous_reading=previous,
                current_reading=current,
                unit_price=price,
            )
            record = UtilityRecord(
                id=record_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=None,
                shop_id=shop_id,
                parking_space_id=None,
                meter_id=meter.id,
                utility_type=payload.utility_type,
                billing_year=payload.billing_year,
                billing_month=payload.billing_month,
                previous_reading=previous,
                current_reading=current,
                usage_amount=usage,
                unit_price=price,
                amount_payable_cents=amount_cents,
                amount_paid_cents=0,
                due_date=payload.due_date,
                reading_status="issued",
                pricing_snapshot={
                    "version": 1,
                    "method": "flat",
                    "unit_price": str(price),
                    "usage_amount": str(usage),
                    "rounding": "half_up_cent",
                },
                issued_at=current_time,
            )
            session.add(record)
            await session.flush()
            data = self._record_data(record)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="utility_record",
                resource_id=record.id,
                before={},
                after=self._record_audit_snapshot(record),
                event_type="utility_record.created",
                event_payload={
                    "record_id": str(record.id),
                    "shop_id": str(shop_id),
                    "utility_type": record.utility_type,
                    "billing_period": f"{record.billing_year:04d}-{record.billing_month:02d}",
                },
                reason="录入商铺月度水电读数并立即生效",
            )

        try:
            result = await self._execute(
                actor=actor,
                action="shop_utility_record.create",
                resource_id=shop_id,
                payload=payload.model_dump(mode="json"),
                idempotency_key=idempotency_key,
                request_id=request_id,
                current_time=current_time,
                mutation=mutation,
            )
        except IntegrityError as error:
            if (
                getattr(error.orig, "constraint_name", None)
                == "uq_utility_records_shop_type_period_current"
            ):
                raise UtilityDuplicateError(
                    "shop already has a current record for this period"
                ) from error
            raise
        return UtilityRecordMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def create_parking_record(
        self,
        *,
        actor: UtilityActorScope,
        parking_space_id: UUID,
        payload: CreateUtilityRecordRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityRecordMutationData:
        current_time = now or datetime.now(UTC)
        record_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            await self._require_parking_access(
                session,
                actor=actor,
                parking_space_id=parking_space_id,
                require_active=True,
            )
            meter = await session.scalar(
                select(UtilityMeter)
                .where(
                    UtilityMeter.tenant_id == actor.tenant_id,
                    UtilityMeter.community_id == actor.community_id,
                    UtilityMeter.parking_space_id == parking_space_id,
                    UtilityMeter.utility_type == payload.utility_type,
                    UtilityMeter.status == "active",
                )
                .with_for_update()
            )
            if meter is None:
                raise UtilityNotFoundError("active parking utility meter is required")
            latest = await self._latest_current_record(session, meter=meter)
            if latest is not None and (payload.billing_year, payload.billing_month) <= (
                latest.billing_year,
                latest.billing_month,
            ):
                raise UtilityDuplicateError("utility period must be newer than the latest record")
            previous = latest.current_reading if latest is not None else meter.initial_reading
            current = reading_value(payload.current_reading)
            price = unit_price_value(payload.unit_price)
            usage, amount_cents = calculate_usage_and_cents(
                previous_reading=previous,
                current_reading=current,
                unit_price=price,
            )
            record = UtilityRecord(
                id=record_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=None,
                shop_id=None,
                parking_space_id=parking_space_id,
                meter_id=meter.id,
                utility_type=payload.utility_type,
                billing_year=payload.billing_year,
                billing_month=payload.billing_month,
                previous_reading=previous,
                current_reading=current,
                usage_amount=usage,
                unit_price=price,
                amount_payable_cents=amount_cents,
                amount_paid_cents=0,
                due_date=payload.due_date,
                reading_status="issued",
                pricing_snapshot={
                    "version": 1,
                    "method": "flat",
                    "unit_price": str(price),
                    "usage_amount": str(usage),
                    "rounding": "half_up_cent",
                },
                issued_at=current_time,
            )
            session.add(record)
            await session.flush()
            data = self._record_data(record)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="utility_record",
                resource_id=record.id,
                before={},
                after=self._record_audit_snapshot(record),
                event_type="utility_record.created",
                event_payload={
                    "record_id": str(record.id),
                    "parking_space_id": str(parking_space_id),
                    "utility_type": record.utility_type,
                    "billing_period": (f"{record.billing_year:04d}-{record.billing_month:02d}"),
                },
                reason="录入车位月度水电读数并立即生效",
            )

        try:
            result = await self._execute(
                actor=actor,
                action="parking_utility_record.create",
                resource_id=parking_space_id,
                payload=payload.model_dump(mode="json"),
                idempotency_key=idempotency_key,
                request_id=request_id,
                current_time=current_time,
                mutation=mutation,
            )
        except IntegrityError as error:
            if (
                getattr(error.orig, "constraint_name", None)
                == "uq_utility_records_parking_type_period_current"
            ):
                raise UtilityDuplicateError(
                    "parking space already has a current record for this period"
                ) from error
            raise
        return UtilityRecordMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def void_record(
        self,
        *,
        actor: UtilityActorScope,
        record_id: UUID,
        payload: UtilityRiskActionRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityRecordMutationData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            record = await self._locked_record(session, actor=actor, record_id=record_id)
            await self._require_record_asset_access(
                session, actor=actor, record=record, require_active=True
            )
            self._assert_version(record.version, payload.version)
            before = self._record_audit_snapshot(record)
            if record.reading_status != "issued":
                raise UtilityStateConflictError("only an issued record can be voided")
            paid_cents = (
                await session.scalar(
                    select(func.coalesce(func.sum(Payment.amount_cents), 0)).where(
                        Payment.utility_record_id == record.id,
                        Payment.status == "succeeded",
                    )
                )
                or 0
            )
            if paid_cents:
                raise UtilityStateConflictError(
                    "paid utility records must be fully reversed before voiding"
                )
            record.reading_status = "void"
            record.voided_at = current_time
            record.version += 1
            await session.flush()
            data = self._record_data(record)
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="utility_record",
                resource_id=record.id,
                before=before,
                after=self._record_audit_snapshot(record),
                event_type="utility_record.voided",
                event_payload={"record_id": str(record.id), "version": record.version},
                reason=payload.reason,
            )

        result = await self._execute(
            actor=actor,
            action="utility_record.void",
            resource_id=record_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return UtilityRecordMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def correct_record(
        self,
        *,
        actor: UtilityActorScope,
        record_id: UUID,
        payload: CorrectUtilityRecordRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityRecordMutationData:
        current_time = now or datetime.now(UTC)
        replacement_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            original = await self._locked_record(session, actor=actor, record_id=record_id)
            await self._require_record_asset_access(
                session, actor=actor, record=original, require_active=True
            )
            self._assert_version(original.version, payload.version)
            if original.reading_status != "issued":
                raise UtilityStateConflictError("only an issued record can be corrected")
            if original.amount_paid_cents != 0:
                raise UtilityStateConflictError(
                    "paid utility records must be fully reversed before correction"
                )
            if await self._has_later_current_record(session, record=original):
                raise UtilityStateConflictError(
                    "存在更晚账期的水电记录，请先作废或更正后续账期后再更正"
                )
            before = self._record_audit_snapshot(original)
            current = reading_value(payload.current_reading)
            price = unit_price_value(payload.unit_price)
            usage, amount_cents = calculate_usage_and_cents(
                previous_reading=original.previous_reading,
                current_reading=current,
                unit_price=price,
            )
            original.reading_status = "corrected"
            original.corrected_at = current_time
            original.version += 1
            await session.flush()
            replacement = UtilityRecord(
                id=replacement_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=original.room_id,
                shop_id=original.shop_id,
                parking_space_id=original.parking_space_id,
                meter_id=original.meter_id,
                utility_type=original.utility_type,
                billing_year=original.billing_year,
                billing_month=original.billing_month,
                previous_reading=original.previous_reading,
                current_reading=current,
                usage_amount=usage,
                unit_price=price,
                amount_payable_cents=amount_cents,
                amount_paid_cents=0,
                due_date=payload.due_date,
                reading_status="issued",
                pricing_snapshot={
                    "version": 1,
                    "method": "flat",
                    "unit_price": str(price),
                    "usage_amount": str(usage),
                    "rounding": "half_up_cent",
                },
                issued_at=current_time,
                supersedes_id=original.id,
            )
            session.add(replacement)
            await session.flush()
            data = self._record_data(replacement)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="utility_record",
                resource_id=replacement.id,
                before=before,
                after={
                    **self._record_audit_snapshot(replacement),
                    "corrected_record_id": str(original.id),
                },
                event_type="utility_record.corrected",
                event_payload={
                    "record_id": str(replacement.id),
                    "supersedes_id": str(original.id),
                    "room_id": str(original.room_id) if original.room_id else None,
                    "shop_id": str(original.shop_id) if original.shop_id else None,
                    "parking_space_id": (
                        str(original.parking_space_id) if original.parking_space_id else None
                    ),
                },
                reason=payload.reason,
            )

        result = await self._execute(
            actor=actor,
            action="utility_record.correct",
            resource_id=record_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return UtilityRecordMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def record_payment(
        self,
        *,
        actor: UtilityActorScope,
        record_id: UUID,
        payload: RecordPaymentRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityPaymentMutationData:
        current_time = now or datetime.now(UTC)
        payment_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            record = await self._locked_record(session, actor=actor, record_id=record_id)
            await self._require_record_asset_access(
                session, actor=actor, record=record, require_active=True
            )
            self._assert_version(record.version, payload.version)
            if record.reading_status != "issued":
                raise UtilityStateConflictError(
                    "utility record does not accept payments in current state"
                )
            proof = await self._payment_proof(
                session,
                actor=actor,
                record_id=record.id,
                file_id=payload.proof_file_id,
            )
            amount_cents = money_to_cents(payload.amount)
            outstanding_cents = record.amount_payable_cents - record.amount_paid_cents
            if amount_cents > outstanding_cents:
                raise UtilityRuleViolationError("缴费金额不能超过当前未缴金额")
            before = self._record_audit_snapshot(record)
            payment = Payment(
                id=payment_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                property_fee_bill_id=None,
                shop_fee_bill_id=None,
                parking_fee_bill_id=None,
                utility_record_id=record.id,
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
                binding = await session.scalar(
                    select(FileBinding)
                    .where(
                        FileBinding.tenant_id == actor.tenant_id,
                        FileBinding.community_id == actor.community_id,
                        FileBinding.file_id == proof.id,
                        FileBinding.resource_type == "utility_record",
                        FileBinding.resource_id == record.id,
                        FileBinding.binding_type == "payment_proof",
                        FileBinding.status == "active",
                    )
                    .with_for_update()
                )
                if binding is None:
                    raise FileNotAvailableError(
                        "payment proof is not scoped to this utility record"
                    )
                binding.resource_type = "payment"
                binding.resource_id = payment.id
                binding.version += 1
                proof.expires_at = None
                proof.version += 1
            record.amount_paid_cents += amount_cents
            record.version += 1
            await session.flush()
            data = UtilityPaymentMutationData(
                record=self._record_data(record),
                payment=self._payment_data(payment),
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="payment",
                resource_id=payment.id,
                before=before,
                after=self._record_audit_snapshot(record),
                event_type="utility_record.payment_recorded",
                event_payload={
                    "record_id": str(record.id),
                    "room_id": str(record.room_id) if record.room_id else None,
                    "shop_id": str(record.shop_id) if record.shop_id else None,
                    "parking_space_id": (
                        str(record.parking_space_id) if record.parking_space_id else None
                    ),
                    "payment_id": str(payment.id),
                    "amount": str(cents_to_money(payment.amount_cents)),
                    "payment_status": data.record.payment_status,
                    "version": record.version,
                },
                reason="人工登记水电缴费",
            )

        try:
            result = await self._execute(
                actor=actor,
                action="utility_record.payment.record",
                resource_id=record_id,
                payload=payload.model_dump(mode="json"),
                idempotency_key=idempotency_key,
                request_id=request_id,
                current_time=current_time,
                mutation=mutation,
            )
        except BillingRuleViolationError as error:
            raise UtilityRuleViolationError(str(error)) from error
        return UtilityPaymentMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def reverse_payment(
        self,
        *,
        actor: UtilityActorScope,
        payment_id: UUID,
        payload: ReversePaymentRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UtilityPaymentMutationData:
        current_time = now or datetime.now(UTC)
        reversal_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            payment = await session.scalar(
                select(Payment)
                .where(
                    Payment.id == payment_id,
                    Payment.tenant_id == actor.tenant_id,
                    Payment.community_id == actor.community_id,
                    Payment.utility_record_id.is_not(None),
                )
                .with_for_update()
            )
            if payment is None:
                raise UtilityPaymentNotFoundError("utility payment is unavailable in current scope")
            if payment.source != "manual" or payment.status != "succeeded":
                raise UtilityStateConflictError("utility payment cannot be reversed")
            assert payment.utility_record_id is not None
            record = await self._locked_record(
                session,
                actor=actor,
                record_id=payment.utility_record_id,
            )
            await self._require_record_asset_access(
                session, actor=actor, record=record, require_active=True
            )
            self._assert_version(record.version, payload.bill_version)
            if record.amount_paid_cents < payment.amount_cents:
                raise UtilityRuleViolationError("记录有效实缴金额不足以执行冲正")
            before = self._record_audit_snapshot(record)
            payment.status = "reversed"
            payment.version += 1
            reversal = Payment(
                id=reversal_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                property_fee_bill_id=None,
                shop_fee_bill_id=None,
                parking_fee_bill_id=None,
                utility_record_id=record.id,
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
            record.amount_paid_cents -= payment.amount_cents
            record.version += 1
            await session.flush()
            data = UtilityPaymentMutationData(
                record=self._record_data(record),
                payment=self._payment_data(reversal),
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="payment",
                resource_id=reversal.id,
                before=before,
                after=self._record_audit_snapshot(record),
                event_type="utility_record.payment_reversed",
                event_payload={
                    "record_id": str(record.id),
                    "room_id": str(record.room_id) if record.room_id else None,
                    "shop_id": str(record.shop_id) if record.shop_id else None,
                    "parking_space_id": (
                        str(record.parking_space_id) if record.parking_space_id else None
                    ),
                    "payment_id": str(payment.id),
                    "reversal_id": str(reversal.id),
                    "amount": str(cents_to_money(payment.amount_cents)),
                    "payment_status": data.record.payment_status,
                    "version": record.version,
                },
                reason=payload.reason,
            )

        result = await self._execute(
            actor=actor,
            action="utility_record.payment.reverse",
            resource_id=payment_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            current_time=current_time,
            mutation=mutation,
        )
        return UtilityPaymentMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def list_payments(
        self,
        *,
        actor: UtilityActorScope,
        record_id: UUID,
    ) -> UtilityPaymentsData:
        record = await self._require_record(
            self.session,
            actor=actor,
            record_id=record_id,
        )
        await self._require_record_asset_access(self.session, actor=actor, record=record)
        payments = list(
            (
                await self.session.scalars(
                    select(Payment)
                    .where(
                        Payment.tenant_id == actor.tenant_id,
                        Payment.community_id == actor.community_id,
                        Payment.utility_record_id == record_id,
                    )
                    .order_by(Payment.paid_at.desc(), Payment.created_at.desc())
                )
            ).all()
        )
        return UtilityPaymentsData(
            utility_record_id=record_id,
            items=[self._payment_data(payment) for payment in payments],
            total=len(payments),
        )

    async def _unit_utility_meter_batch_snapshot(
        self,
        session: AsyncSession,
        *,
        actor: UtilityActorScope,
        unit_id: UUID,
        payload: PreviewUnitUtilityMetersRequest | CreateUnitUtilityMetersRequest,
        lock: bool,
    ) -> _UnitUtilityMeterBatchSnapshot:
        unit_query = select(BuildingUnit).where(
            BuildingUnit.id == unit_id,
            BuildingUnit.tenant_id == actor.tenant_id,
            BuildingUnit.community_id == actor.community_id,
            BuildingUnit.deleted_at.is_(None),
        )
        if lock:
            unit_query = unit_query.with_for_update()
        unit = await session.scalar(unit_query)
        if unit is None:
            raise UtilityNotFoundError("unit is unavailable in current scope")

        rooms_query = (
            select(Room)
            .where(
                Room.tenant_id == actor.tenant_id,
                Room.community_id == actor.community_id,
                Room.building_id == unit.building_id,
                Room.unit_id == unit.id,
                Room.deleted_at.is_(None),
                room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
            )
            .order_by(Room.floor_no.desc(), Room.position_order, Room.id)
            .limit(MAX_UNIT_UTILITY_BATCH_ROOMS + 1)
        )
        if lock:
            rooms_query = rooms_query.with_for_update()
        rooms = list((await session.scalars(rooms_query)).all())
        if not rooms and not actor.resource_scope.allows_building(
            unit.building_id, require_full=True
        ):
            raise UtilityNotFoundError("unit is unavailable in current scope")
        if len(rooms) > MAX_UNIT_UTILITY_BATCH_ROOMS:
            raise UtilityRuleViolationError(
                f"单元户号超过 {MAX_UNIT_UTILITY_BATCH_ROOMS} 户，请缩小范围后再批量登记表计"
            )
        if not rooms:
            return _UnitUtilityMeterBatchSnapshot(unit=unit, rows=())

        room_ids = [room.id for room in rooms]
        meters_query = (
            select(UtilityMeter)
            .where(
                UtilityMeter.tenant_id == actor.tenant_id,
                UtilityMeter.community_id == actor.community_id,
                UtilityMeter.room_id.in_(room_ids),
                UtilityMeter.utility_type == payload.utility_type,
                UtilityMeter.status == "active",
            )
            .order_by(UtilityMeter.room_id, UtilityMeter.id)
        )
        if lock:
            meters_query = meters_query.with_for_update()
        meters = list((await session.scalars(meters_query)).all())
        meters_by_room = {meter.room_id: meter for meter in meters}

        rows: list[_UnitUtilityMeterBatchRow] = []
        for room in rooms:
            meter = meters_by_room.get(room.id)
            if room.status != "active":
                eligibility = "inactive_room"
            elif meter is not None:
                eligibility = "existing_meter"
            else:
                eligibility = "ready"
            rows.append(
                _UnitUtilityMeterBatchRow(
                    room=room,
                    meter=meter,
                    eligibility=eligibility,
                )
            )
        return _UnitUtilityMeterBatchSnapshot(unit=unit, rows=tuple(rows))

    def _unit_utility_meter_batch_preview_data(
        self,
        *,
        payload: PreviewUnitUtilityMetersRequest | CreateUnitUtilityMetersRequest,
        snapshot: _UnitUtilityMeterBatchSnapshot,
    ) -> UnitUtilityMeterBatchPreviewData:
        counts = {"ready": 0, "existing_meter": 0, "inactive_room": 0}
        items: list[UnitUtilityMeterPreviewItemData] = []
        for row in snapshot.rows:
            counts[row.eligibility] += 1
            items.append(
                UnitUtilityMeterPreviewItemData(
                    room_id=row.room.id,
                    floor_no=row.room.floor_no,
                    room_no=row.room.room_no,
                    display_name=row.room.display_name,
                    room_status=row.room.status,
                    eligibility=row.eligibility,
                    existing_meter_id=row.meter.id if row.meter is not None else None,
                    existing_meter_number=(
                        row.meter.meter_number if row.meter is not None else None
                    ),
                )
            )
        return UnitUtilityMeterBatchPreviewData(
            unit_id=snapshot.unit.id,
            building_id=snapshot.unit.building_id,
            unit_name=snapshot.unit.name,
            utility_type=payload.utility_type,
            installed_on=payload.installed_on,
            target_room_count=len(snapshot.rows),
            ready_count=counts["ready"],
            existing_meter_count=counts["existing_meter"],
            inactive_room_count=counts["inactive_room"],
            can_create=counts["ready"] > 0,
            preview_token=self._unit_utility_meter_batch_preview_token(
                payload=payload,
                snapshot=snapshot,
            ),
            items=items,
        )

    @staticmethod
    def _unit_utility_meter_batch_preview_token(
        *,
        payload: PreviewUnitUtilityMetersRequest | CreateUnitUtilityMetersRequest,
        snapshot: _UnitUtilityMeterBatchSnapshot,
    ) -> str:
        return utility_fingerprint(
            action="utility_meter.batch_create.preview",
            resource_id=snapshot.unit.id,
            payload={
                "utility_type": payload.utility_type,
                "installed_on": payload.installed_on.isoformat(),
                "unit_version": snapshot.unit.version,
                "rows": [
                    {
                        "room_id": str(row.room.id),
                        "room_version": row.room.version,
                        "room_status": row.room.status,
                        "eligibility": row.eligibility,
                        "meter_id": str(row.meter.id) if row.meter is not None else None,
                        "meter_version": row.meter.version if row.meter is not None else None,
                        "meter_status": row.meter.status if row.meter is not None else None,
                        "meter_number": (row.meter.meter_number if row.meter is not None else None),
                        "meter_installed_on": (
                            row.meter.installed_on.isoformat()
                            if row.meter is not None and row.meter.installed_on is not None
                            else None
                        ),
                        "meter_initial_reading": (
                            str(row.meter.initial_reading) if row.meter is not None else None
                        ),
                    }
                    for row in sorted(snapshot.rows, key=lambda item: str(item.room.id))
                ],
            },
        )

    async def _unit_utility_batch_snapshot(
        self,
        session: AsyncSession,
        *,
        actor: UtilityActorScope,
        unit_id: UUID,
        payload: PreviewUnitUtilityRecordsRequest | CreateUnitUtilityRecordsRequest,
        lock: bool,
    ) -> _UnitUtilityBatchSnapshot:
        unit_query = select(BuildingUnit).where(
            BuildingUnit.id == unit_id,
            BuildingUnit.tenant_id == actor.tenant_id,
            BuildingUnit.community_id == actor.community_id,
            BuildingUnit.deleted_at.is_(None),
        )
        if lock:
            unit_query = unit_query.with_for_update()
        unit = await session.scalar(unit_query)
        if unit is None:
            raise UtilityNotFoundError("unit is unavailable in current scope")

        rooms_query = (
            select(Room)
            .where(
                Room.tenant_id == actor.tenant_id,
                Room.community_id == actor.community_id,
                Room.building_id == unit.building_id,
                Room.unit_id == unit.id,
                Room.deleted_at.is_(None),
                room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
            )
            .order_by(Room.floor_no.desc(), Room.position_order, Room.id)
            .limit(MAX_UNIT_UTILITY_BATCH_ROOMS + 1)
        )
        if lock:
            rooms_query = rooms_query.with_for_update()
        rooms = list((await session.scalars(rooms_query)).all())
        if not rooms and not actor.resource_scope.allows_building(
            unit.building_id, require_full=True
        ):
            raise UtilityNotFoundError("unit is unavailable in current scope")
        if len(rooms) > MAX_UNIT_UTILITY_BATCH_ROOMS:
            raise UtilityRuleViolationError(
                f"单元户号超过 {MAX_UNIT_UTILITY_BATCH_ROOMS} 户，请缩小范围后再批量抄表"
            )
        if not rooms:
            return _UnitUtilityBatchSnapshot(unit=unit, rows=())

        room_ids = [room.id for room in rooms]
        meter_query = (
            select(UtilityMeter)
            .where(
                UtilityMeter.tenant_id == actor.tenant_id,
                UtilityMeter.community_id == actor.community_id,
                UtilityMeter.room_id.in_(room_ids),
                UtilityMeter.utility_type == payload.utility_type,
                UtilityMeter.status == "active",
                UtilityMeter.meter_kind != "property",
            )
            .order_by(UtilityMeter.room_id, UtilityMeter.id)
        )
        if lock:
            meter_query = meter_query.with_for_update()
        meters = list((await session.scalars(meter_query)).all())
        meters_by_room = {meter.room_id: meter for meter in meters}

        existing_query = (
            select(UtilityRecord)
            .where(
                UtilityRecord.tenant_id == actor.tenant_id,
                UtilityRecord.community_id == actor.community_id,
                UtilityRecord.room_id.in_(room_ids),
                UtilityRecord.utility_type == payload.utility_type,
                UtilityRecord.billing_year == payload.billing_year,
                UtilityRecord.billing_month == payload.billing_month,
                UtilityRecord.reading_status.not_in(("corrected", "void")),
            )
            .order_by(UtilityRecord.room_id, UtilityRecord.id)
        )
        if lock:
            existing_query = existing_query.with_for_update()
        existing_records = list((await session.scalars(existing_query)).all())
        existing_by_room = {record.room_id: record for record in existing_records}

        latest_by_meter: dict[UUID, UtilityRecord] = {}
        meter_ids = [meter.id for meter in meters]
        if meter_ids:
            latest_ids = (
                select(UtilityRecord.id)
                .where(
                    UtilityRecord.tenant_id == actor.tenant_id,
                    UtilityRecord.community_id == actor.community_id,
                    UtilityRecord.meter_id.in_(meter_ids),
                    UtilityRecord.reading_status.not_in(("corrected", "void")),
                )
                .distinct(UtilityRecord.meter_id)
                .order_by(
                    UtilityRecord.meter_id,
                    UtilityRecord.billing_year.desc(),
                    UtilityRecord.billing_month.desc(),
                    UtilityRecord.created_at.desc(),
                )
            )
            latest_query = select(UtilityRecord).where(UtilityRecord.id.in_(latest_ids))
            if lock:
                latest_query = latest_query.order_by(UtilityRecord.id).with_for_update()
            latest_records = list((await session.scalars(latest_query)).all())
            latest_by_meter = {record.meter_id: record for record in latest_records}

        rows: list[_UnitUtilityBatchRow] = []
        target_period = (payload.billing_year, payload.billing_month)
        for room in rooms:
            meter = meters_by_room.get(room.id)
            latest = latest_by_meter.get(meter.id) if meter is not None else None
            existing = existing_by_room.get(room.id)
            if room.status != "active":
                eligibility = "inactive_room"
            elif existing is not None:
                eligibility = "existing_record"
            elif meter is None:
                eligibility = "missing_meter"
            elif latest is not None and target_period <= (
                latest.billing_year,
                latest.billing_month,
            ):
                eligibility = "period_not_newer"
            else:
                eligibility = "ready"
            rows.append(
                _UnitUtilityBatchRow(
                    room=room,
                    meter=meter,
                    latest_record=latest,
                    existing_record=existing,
                    eligibility=eligibility,
                )
            )
        return _UnitUtilityBatchSnapshot(unit=unit, rows=tuple(rows))

    def _unit_utility_batch_preview_data(
        self,
        *,
        payload: PreviewUnitUtilityRecordsRequest | CreateUnitUtilityRecordsRequest,
        snapshot: _UnitUtilityBatchSnapshot,
    ) -> UnitUtilityRecordBatchPreviewData:
        counts = {
            "ready": 0,
            "missing_meter": 0,
            "existing_record": 0,
            "period_not_newer": 0,
            "inactive_room": 0,
        }
        items: list[UnitUtilityRecordPreviewItemData] = []
        for row in snapshot.rows:
            counts[row.eligibility] += 1
            previous = None
            if row.meter is not None:
                previous = (
                    row.latest_record.current_reading
                    if row.latest_record is not None
                    else row.meter.initial_reading
                )
            items.append(
                UnitUtilityRecordPreviewItemData(
                    room_id=row.room.id,
                    floor_no=row.room.floor_no,
                    room_no=row.room.room_no,
                    display_name=row.room.display_name,
                    room_status=row.room.status,
                    eligibility=row.eligibility,
                    meter_id=row.meter.id if row.meter is not None else None,
                    meter_number=(row.meter.meter_number if row.meter is not None else None),
                    previous_reading=previous,
                    latest_billing_year=(
                        row.latest_record.billing_year if row.latest_record is not None else None
                    ),
                    latest_billing_month=(
                        row.latest_record.billing_month if row.latest_record is not None else None
                    ),
                    existing_record_id=(
                        row.existing_record.id if row.existing_record is not None else None
                    ),
                    existing_reading_status=(
                        row.existing_record.reading_status
                        if row.existing_record is not None
                        else None
                    ),
                )
            )
        return UnitUtilityRecordBatchPreviewData(
            unit_id=snapshot.unit.id,
            building_id=snapshot.unit.building_id,
            unit_name=snapshot.unit.name,
            utility_type=payload.utility_type,
            billing_year=payload.billing_year,
            billing_month=payload.billing_month,
            unit_price=unit_price_value(payload.unit_price),
            due_date=payload.due_date,
            target_room_count=len(snapshot.rows),
            ready_count=counts["ready"],
            missing_meter_count=counts["missing_meter"],
            existing_record_count=counts["existing_record"],
            period_not_newer_count=counts["period_not_newer"],
            inactive_room_count=counts["inactive_room"],
            can_create=counts["ready"] > 0,
            preview_token=self._unit_utility_batch_preview_token(
                payload=payload,
                snapshot=snapshot,
            ),
            items=items,
        )

    @staticmethod
    def _unit_utility_batch_preview_token(
        *,
        payload: PreviewUnitUtilityRecordsRequest | CreateUnitUtilityRecordsRequest,
        snapshot: _UnitUtilityBatchSnapshot,
    ) -> str:
        return utility_fingerprint(
            action="utility_record.batch_create.preview",
            resource_id=snapshot.unit.id,
            payload={
                "utility_type": payload.utility_type,
                "billing_year": payload.billing_year,
                "billing_month": payload.billing_month,
                "unit_price": str(unit_price_value(payload.unit_price)),
                "due_date": payload.due_date.isoformat(),
                "unit_version": snapshot.unit.version,
                "rows": [
                    {
                        "room_id": str(row.room.id),
                        "room_version": row.room.version,
                        "room_status": row.room.status,
                        "eligibility": row.eligibility,
                        "meter_id": str(row.meter.id) if row.meter is not None else None,
                        "meter_version": row.meter.version if row.meter is not None else None,
                        "meter_status": row.meter.status if row.meter is not None else None,
                        "latest_record_id": (
                            str(row.latest_record.id) if row.latest_record is not None else None
                        ),
                        "latest_record_version": (
                            row.latest_record.version if row.latest_record is not None else None
                        ),
                        "latest_period": (
                            f"{row.latest_record.billing_year:04d}-"
                            f"{row.latest_record.billing_month:02d}"
                            if row.latest_record is not None
                            else None
                        ),
                        "latest_reading": (
                            str(row.latest_record.current_reading)
                            if row.latest_record is not None
                            else str(row.meter.initial_reading)
                            if row.meter is not None
                            else None
                        ),
                        "existing_record_id": (
                            str(row.existing_record.id) if row.existing_record is not None else None
                        ),
                        "existing_record_version": (
                            row.existing_record.version if row.existing_record is not None else None
                        ),
                        "existing_record_status": (
                            row.existing_record.reading_status
                            if row.existing_record is not None
                            else None
                        ),
                    }
                    for row in sorted(snapshot.rows, key=lambda item: str(item.room.id))
                ],
            },
        )

    async def _execute(
        self,
        *,
        actor: UtilityActorScope,
        action: str,
        resource_id: UUID,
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
                request_fingerprint=utility_fingerprint(
                    action=action, resource_id=resource_id, payload=payload
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )

    @staticmethod
    async def _require_room_access(
        session: AsyncSession,
        *,
        actor: UtilityActorScope,
        room_id: UUID,
        require_active: bool = False,
    ) -> Room:
        room = await session.scalar(
            select(Room).where(
                Room.id == room_id,
                Room.tenant_id == actor.tenant_id,
                Room.community_id == actor.community_id,
                Room.deleted_at.is_(None),
            )
        )
        if room is None or (require_active and room.status != "active"):
            raise UtilityNotFoundError("room is unavailable in current scope")
        if not actor.resource_scope.allows_room(building_id=room.building_id, room_id=room.id):
            raise UtilityNotFoundError("room is unavailable in current scope")
        return room

    @staticmethod
    async def _require_shop_access(
        session: AsyncSession,
        *,
        actor: UtilityActorScope,
        shop_id: UUID,
        require_active: bool = False,
    ) -> Shop:
        conditions = [
            Shop.id == shop_id,
            Shop.tenant_id == actor.tenant_id,
            Shop.community_id == actor.community_id,
            Shop.deleted_at.is_(None),
            _shop_scope_condition(actor.resource_scope),
        ]
        if require_active:
            conditions.append(Shop.status == "active")
        shop = await session.scalar(select(Shop).where(*conditions))
        if shop is None:
            raise UtilityNotFoundError("shop is unavailable in current scope")
        return shop

    @staticmethod
    async def _require_parking_access(
        session: AsyncSession,
        *,
        actor: UtilityActorScope,
        parking_space_id: UUID,
        require_active: bool = False,
    ) -> ParkingSpace:
        conditions = [
            ParkingSpace.id == parking_space_id,
            ParkingSpace.tenant_id == actor.tenant_id,
            ParkingSpace.community_id == actor.community_id,
            ParkingSpace.deleted_at.is_(None),
        ]
        if require_active:
            conditions.append(ParkingSpace.status == "active")
        space = await session.scalar(select(ParkingSpace).where(*conditions))
        if space is None or not actor.resource_scope.allows_parking_ledger(space.ledger_id):
            raise UtilityNotFoundError("parking space is unavailable in current scope")
        return space

    @classmethod
    async def _require_meter_asset_access(
        cls,
        session: AsyncSession,
        *,
        actor: UtilityActorScope,
        meter: UtilityMeter,
        require_active: bool = False,
    ) -> Room | Shop | ParkingSpace:
        if meter.room_id is not None:
            return await cls._require_room_access(
                session,
                actor=actor,
                room_id=meter.room_id,
                require_active=require_active,
            )
        if meter.shop_id is not None:
            return await cls._require_shop_access(
                session,
                actor=actor,
                shop_id=meter.shop_id,
                require_active=require_active,
            )
        if meter.parking_space_id is not None:
            return await cls._require_parking_access(
                session,
                actor=actor,
                parking_space_id=meter.parking_space_id,
                require_active=require_active,
            )
        raise UtilityNotFoundError("utility meter has no accessible asset")

    @classmethod
    async def _require_record_asset_access(
        cls,
        session: AsyncSession,
        *,
        actor: UtilityActorScope,
        record: UtilityRecord,
        require_active: bool = False,
    ) -> Room | Shop | ParkingSpace:
        if record.room_id is not None:
            return await cls._require_room_access(
                session,
                actor=actor,
                room_id=record.room_id,
                require_active=require_active,
            )
        if record.shop_id is not None:
            return await cls._require_shop_access(
                session,
                actor=actor,
                shop_id=record.shop_id,
                require_active=require_active,
            )
        if record.parking_space_id is not None:
            return await cls._require_parking_access(
                session,
                actor=actor,
                parking_space_id=record.parking_space_id,
                require_active=require_active,
            )
        raise UtilityNotFoundError("utility record has no accessible asset")

    @staticmethod
    async def _locked_meter(
        session: AsyncSession, *, actor: UtilityActorScope, meter_id: UUID
    ) -> UtilityMeter:
        meter = await session.scalar(
            select(UtilityMeter)
            .where(
                UtilityMeter.id == meter_id,
                UtilityMeter.tenant_id == actor.tenant_id,
                UtilityMeter.community_id == actor.community_id,
            )
            .with_for_update()
        )
        if meter is None:
            raise UtilityNotFoundError("utility meter is unavailable in current scope")
        return meter

    @staticmethod
    async def _locked_record(
        session: AsyncSession, *, actor: UtilityActorScope, record_id: UUID
    ) -> UtilityRecord:
        record = await session.scalar(
            select(UtilityRecord)
            .where(
                UtilityRecord.id == record_id,
                UtilityRecord.tenant_id == actor.tenant_id,
                UtilityRecord.community_id == actor.community_id,
            )
            .with_for_update()
        )
        if record is None:
            raise UtilityNotFoundError("utility record is unavailable in current scope")
        return record

    @staticmethod
    async def _require_record(
        session: AsyncSession,
        *,
        actor: UtilityActorScope,
        record_id: UUID,
    ) -> UtilityRecord:
        record = await session.scalar(
            select(UtilityRecord).where(
                UtilityRecord.id == record_id,
                UtilityRecord.tenant_id == actor.tenant_id,
                UtilityRecord.community_id == actor.community_id,
            )
        )
        if record is None:
            raise UtilityNotFoundError("utility record is unavailable in current scope")
        return record

    @staticmethod
    async def _payment_proof(
        session: AsyncSession,
        *,
        actor: UtilityActorScope,
        record_id: UUID,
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
        scoped_binding = await session.scalar(
            select(FileBinding.id).where(
                FileBinding.tenant_id == actor.tenant_id,
                FileBinding.community_id == actor.community_id,
                FileBinding.file_id == proof.id,
                FileBinding.resource_type == "utility_record",
                FileBinding.resource_id == record_id,
                FileBinding.binding_type == "payment_proof",
                FileBinding.status == "active",
            )
        )
        if scoped_binding is None:
            raise FileNotAvailableError("payment proof is not scoped to this utility record")
        used_proof = await session.scalar(
            select(Payment.id).where(Payment.proof_file_id == proof.id)
        )
        if used_proof is not None:
            raise UtilityStateConflictError("payment proof is already bound")
        return proof

    @staticmethod
    async def _latest_current_record(
        session: AsyncSession, *, meter: UtilityMeter
    ) -> UtilityRecord | None:
        return await session.scalar(
            select(UtilityRecord)
            .where(
                UtilityRecord.tenant_id == meter.tenant_id,
                UtilityRecord.community_id == meter.community_id,
                UtilityRecord.meter_id == meter.id,
                UtilityRecord.reading_status.not_in(("corrected", "void")),
            )
            .order_by(
                UtilityRecord.billing_year.desc(),
                UtilityRecord.billing_month.desc(),
                UtilityRecord.created_at.desc(),
            )
            .limit(1)
        )

    @classmethod
    async def _latest_meter_reading(cls, session: AsyncSession, *, meter: UtilityMeter) -> Decimal:
        latest = await cls._latest_current_record(session, meter=meter)
        return latest.current_reading if latest is not None else meter.initial_reading

    @staticmethod
    async def _has_later_current_record(session: AsyncSession, *, record: UtilityRecord) -> bool:
        conditions = [
            UtilityRecord.tenant_id == record.tenant_id,
            UtilityRecord.community_id == record.community_id,
            UtilityRecord.utility_type == record.utility_type,
            UtilityRecord.reading_status.not_in(("corrected", "void")),
            or_(
                UtilityRecord.billing_year > record.billing_year,
                and_(
                    UtilityRecord.billing_year == record.billing_year,
                    UtilityRecord.billing_month > record.billing_month,
                ),
            ),
        ]
        if record.room_id is not None:
            conditions.append(UtilityRecord.room_id == record.room_id)
        elif record.shop_id is not None:
            conditions.append(UtilityRecord.shop_id == record.shop_id)
        else:
            conditions.append(UtilityRecord.parking_space_id == record.parking_space_id)
        later = await session.scalar(select(UtilityRecord.id).where(*conditions).limit(1))
        return later is not None

    @staticmethod
    def _assert_version(current: int, expected: int) -> None:
        if current != expected:
            raise GovernedVersionConflictError(
                f"expected version {expected}, current version is {current}"
            )

    @staticmethod
    def _meter_data(meter: UtilityMeter) -> UtilityMeterData:
        return UtilityMeterData(
            meter_id=meter.id,
            room_id=meter.room_id,
            shop_id=meter.shop_id,
            parking_space_id=meter.parking_space_id,
            utility_type=meter.utility_type,
            meter_kind=meter.meter_kind,
            meter_number=meter.meter_number,
            installed_on=meter.installed_on,
            initial_reading=meter.initial_reading,
            status=meter.status,
            version=meter.version,
            deactivated_at=meter.deactivated_at,
        )

    @staticmethod
    def _record_data(record: UtilityRecord) -> UtilityRecordData:
        outstanding_cents = max(0, record.amount_payable_cents - record.amount_paid_cents)
        if (
            record.amount_payable_cents > 0
            and record.amount_paid_cents >= record.amount_payable_cents
        ):
            payment_status = "paid"
        elif record.amount_paid_cents > 0:
            payment_status = "partially_paid"
        else:
            payment_status = "unpaid"
        return UtilityRecordData(
            record_id=record.id,
            room_id=record.room_id,
            shop_id=record.shop_id,
            parking_space_id=record.parking_space_id,
            meter_id=record.meter_id,
            utility_type=record.utility_type,
            billing_year=record.billing_year,
            billing_month=record.billing_month,
            previous_reading=record.previous_reading,
            current_reading=record.current_reading,
            usage_amount=record.usage_amount,
            unit_price=record.unit_price,
            amount_payable=cents_to_money(record.amount_payable_cents),
            amount_paid=cents_to_money(record.amount_paid_cents),
            outstanding_amount=cents_to_money(outstanding_cents),
            due_date=record.due_date,
            reading_status=record.reading_status,
            payment_status=payment_status,
            pricing_snapshot=dict(record.pricing_snapshot),
            supersedes_id=record.supersedes_id,
            version=record.version,
            issued_at=record.issued_at,
        )

    @staticmethod
    def _payment_data(payment: Payment) -> UtilityPaymentData:
        assert payment.utility_record_id is not None
        return UtilityPaymentData(
            payment_id=payment.id,
            utility_record_id=payment.utility_record_id,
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
    def _meter_audit_snapshot(meter: UtilityMeter) -> dict[str, str | int | None]:
        return {
            "room_id": str(meter.room_id) if meter.room_id else None,
            "shop_id": str(meter.shop_id) if meter.shop_id else None,
            "parking_space_id": (str(meter.parking_space_id) if meter.parking_space_id else None),
            "utility_type": meter.utility_type,
            "meter_kind": meter.meter_kind,
            "meter_number": meter.meter_number,
            "installed_on": meter.installed_on.isoformat() if meter.installed_on else None,
            "initial_reading": str(meter.initial_reading),
            "status": meter.status,
            "version": meter.version,
        }

    @staticmethod
    def _record_audit_snapshot(record: UtilityRecord) -> dict[str, str | int | None]:
        return {
            "room_id": str(record.room_id) if record.room_id else None,
            "shop_id": str(record.shop_id) if record.shop_id else None,
            "parking_space_id": (str(record.parking_space_id) if record.parking_space_id else None),
            "meter_id": str(record.meter_id),
            "utility_type": record.utility_type,
            "billing_year": record.billing_year,
            "billing_month": record.billing_month,
            "previous_reading": str(record.previous_reading),
            "current_reading": str(record.current_reading),
            "usage_amount": str(record.usage_amount),
            "unit_price": str(record.unit_price),
            "amount_payable": str(cents_to_money(record.amount_payable_cents)),
            "amount_paid": str(cents_to_money(record.amount_paid_cents)),
            "reading_status": record.reading_status,
            "version": record.version,
        }
