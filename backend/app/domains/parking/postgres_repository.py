from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import and_, case, exists, func, or_, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.domains.assets.cascade import delete_parking_ledger_cascade
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.resource_scope import (
    ResourceScope,
    parking_ledger_scope_condition,
)
from app.domains.parking.schemas import (
    CreateParkingLedgerData,
    CreateParkingLedgerRequest,
    DeleteParkingLedgerRequest,
    ParkingFeeFilter,
    ParkingLedgerDeletedData,
    ParkingLedgerDetailData,
    ParkingLedgerLayoutData,
    ParkingLedgerListData,
    ParkingLedgerListItem,
    ParkingLedgerMutationData,
    ParkingOccupancy,
    ParkingSpaceDetailData,
    ParkingSpaceMutationData,
    ParkingSpaceSummaryData,
    PreviewParkingLedgerRequest,
    UpdateParkingLedgerRequest,
    UpdateParkingSpaceRequest,
)
from app.domains.parking.service import (
    ParkingSpaceNotFoundError,
    ParkingStateConflictError,
    assert_parking_preview_fingerprint,
    build_parking_action_fingerprint,
    preview_parking_ledger,
)
from app.models.billing import ParkingFeeBill, Payment
from app.models.files import FileBinding
from app.models.parking import (
    ParkingLedger,
    ParkingReservation,
    ParkingSpace,
    ParkingSubjectBinding,
    ParkingVehicleBinding,
)
from app.models.utilities import UtilityRecord


class ParkingLedgerDuplicateError(RuntimeError):
    pass


class ParkingLedgerLayoutConflictError(RuntimeError):
    """同一小区只能有一套楼层与区域：已用过的楼层号或区域代号不得再新增。"""

    def __init__(self, *, floors: list[str], zones: list[str]) -> None:
        super().__init__("parking floor or zone already used in this community")
        self.floors = floors
        self.zones = zones


class ParkingLedgerNotFoundError(RuntimeError):
    pass


class ParkingLedgerDeletionBlockedError(RuntimeError):
    """车位台账仍有账单、缴费、关系、预留或水电记录，不能级联删除。"""


class ParkingSpaceDuplicateError(RuntimeError):
    """同一车库内车位编号重复。"""


def _constraint_name(error: IntegrityError) -> str | None:
    for candidate in (error.orig, getattr(error.orig, "__cause__", None)):
        name = getattr(candidate, "constraint_name", None)
        if name:
            return name
    return None


@dataclass(frozen=True)
class ParkingActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope
    business_date: date


class PostgresParkingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        actor: ParkingActorScope,
        payload: CreateParkingLedgerRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> CreateParkingLedgerData:
        current_time = now or datetime.now(UTC)
        preview = assert_parking_preview_fingerprint(payload)
        ledger_id = uuid4()
        generation = self._generation_config(payload)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            await self._assert_name_available(session, actor=actor, name=payload.ledger_name)
            await self._assert_layout_available(session, actor=actor, payload=payload)
            ledger = ParkingLedger(
                id=ledger_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                name=payload.ledger_name,
                generation_mode=payload.generation_mode,
                generation_config_json=generation,
                preview_fingerprint=payload.preview_fingerprint,
                total_spaces=preview.total_spaces,
                status="active",
            )
            session.add(ledger)
            await session.flush()
            await self._add_preview_spaces(
                session,
                actor=actor,
                ledger_id=ledger.id,
                groups=preview.groups,
                status="active",
            )
            await session.flush()
            response_data = self._create_response(ledger)
            return GovernedActionOutcome(
                response_status=201,
                response_data=response_data,
                resource_type="parking_ledger",
                resource_id=ledger.id,
                before={},
                after={**response_data, "version": ledger.version},
                event_type="parking_ledger.created",
                event_payload={
                    "ledger_id": str(ledger.id),
                    "community_id": str(ledger.community_id),
                    "generation_mode": ledger.generation_mode,
                    "total_spaces": ledger.total_spaces,
                },
                reason="按已确认预览创建车位台账",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="parking_ledger.create",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_parking_action_fingerprint(
                        resource_id=None,
                        action="parking_ledger.create",
                        payload=payload.model_dump(mode="json"),
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return CreateParkingLedgerData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def list_ledgers(
        self,
        *,
        actor: ParkingActorScope,
        cursor: str | None,
        page_size: int,
        now: datetime | None = None,
    ) -> ParkingLedgerListData:
        current_time = now or datetime.now(UTC)
        conditions = [
            ParkingLedger.tenant_id == actor.tenant_id,
            ParkingLedger.community_id == actor.community_id,
            ParkingLedger.deleted_at.is_(None),
            parking_ledger_scope_condition(actor.resource_scope, ParkingLedger.id),
        ]
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_updated_at = datetime.fromisoformat(str(payload["updated_at"]))
                cursor_id = UUID(str(payload["id"]))
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("parking ledger cursor is invalid") from error
            if cursor_updated_at.tzinfo is None:
                raise InvalidCursorError("parking ledger cursor is invalid")
            conditions.append(
                or_(
                    ParkingLedger.updated_at < cursor_updated_at,
                    and_(
                        ParkingLedger.updated_at == cursor_updated_at,
                        ParkingLedger.id < cursor_id,
                    ),
                )
            )
        page = list(
            (
                await self.session.scalars(
                    select(ParkingLedger)
                    .where(*conditions)
                    .order_by(ParkingLedger.updated_at.desc(), ParkingLedger.id.desc())
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(page) > page_size
        rows = page[:page_size]
        ledger_ids = [row.id for row in rows]
        summary_by_ledger: dict[UUID, tuple[int, int, int, int]] = {}
        if ledger_ids:
            active_subject = exists(
                select(ParkingSubjectBinding.id).where(
                    ParkingSubjectBinding.space_id == ParkingSpace.id,
                    ParkingSubjectBinding.status == "active",
                    ParkingSubjectBinding.deleted_at.is_(None),
                )
            )
            active_vehicle = exists(
                select(ParkingVehicleBinding.id).where(
                    ParkingVehicleBinding.space_id == ParkingSpace.id,
                    ParkingVehicleBinding.status == "active",
                    ParkingVehicleBinding.deleted_at.is_(None),
                )
            )
            primary_occupied_subject = exists(
                select(ParkingSubjectBinding.id).where(
                    ParkingSubjectBinding.space_id == ParkingSpace.id,
                    ParkingSubjectBinding.is_primary.is_(True),
                    ParkingSubjectBinding.relation_type.in_(["tenant", "user"]),
                    ParkingSubjectBinding.status == "active",
                    ParkingSubjectBinding.deleted_at.is_(None),
                )
            )
            primary_subject = exists(
                select(ParkingSubjectBinding.id).where(
                    ParkingSubjectBinding.space_id == ParkingSpace.id,
                    ParkingSubjectBinding.is_primary.is_(True),
                    ParkingSubjectBinding.status == "active",
                    ParkingSubjectBinding.deleted_at.is_(None),
                )
            )
            primary_vehicle = exists(
                select(ParkingVehicleBinding.id).where(
                    ParkingVehicleBinding.space_id == ParkingSpace.id,
                    ParkingVehicleBinding.is_primary.is_(True),
                    ParkingVehicleBinding.status == "active",
                    ParkingVehicleBinding.deleted_at.is_(None),
                )
            )
            active_reservation = exists(
                select(ParkingReservation.id).where(
                    ParkingReservation.parking_space_id == ParkingSpace.id,
                    ParkingReservation.status == "active",
                    ParkingReservation.deleted_at.is_(None),
                    ParkingReservation.ends_at > current_time,
                )
            )
            has_arrears = exists(
                select(ParkingFeeBill.id).where(
                    ParkingFeeBill.tenant_id == ParkingSpace.tenant_id,
                    ParkingFeeBill.community_id == ParkingSpace.community_id,
                    ParkingFeeBill.space_id == ParkingSpace.id,
                    ParkingFeeBill.status.not_in(["void"]),
                    ParkingFeeBill.due_date < actor.business_date,
                    ParkingFeeBill.amount_paid_cents < ParkingFeeBill.amount_payable_cents,
                )
            )
            usable_space = ParkingSpace.status == "active"
            summary_rows = await self.session.execute(
                select(
                    ParkingSpace.ledger_id,
                    func.count(ParkingSpace.id).filter(or_(active_subject, active_vehicle)),
                    func.count(ParkingSpace.id).filter(
                        and_(usable_space, or_(primary_vehicle, primary_occupied_subject))
                    ),
                    func.count(ParkingSpace.id).filter(
                        and_(usable_space, ~primary_subject, ~primary_vehicle, ~active_reservation)
                    ),
                    func.count(ParkingSpace.id).filter(has_arrears),
                )
                .where(
                    ParkingSpace.tenant_id == actor.tenant_id,
                    ParkingSpace.community_id == actor.community_id,
                    ParkingSpace.ledger_id.in_(ledger_ids),
                    ParkingSpace.deleted_at.is_(None),
                )
                .group_by(ParkingSpace.ledger_id)
            )
            summary_by_ledger = {
                ledger_id: (
                    int(registered or 0),
                    int(occupied or 0),
                    int(vacant or 0),
                    int(arrears or 0),
                )
                for ledger_id, registered, occupied, vacant, arrears in summary_rows
            }
        next_cursor = None
        if has_more and rows:
            last_ledger = rows[-1]
            next_cursor = encode_cursor(
                {
                    "updated_at": last_ledger.updated_at.isoformat(),
                    "id": str(last_ledger.id),
                }
            )
        return ParkingLedgerListData(
            items=[
                ParkingLedgerListItem(
                    ledger_id=row.id,
                    name=row.name,
                    generation_mode=row.generation_mode,
                    total_spaces=row.total_spaces,
                    registered_spaces=summary_by_ledger.get(row.id, (0, 0, 0, 0))[0],
                    occupied_spaces=summary_by_ledger.get(row.id, (0, 0, 0, 0))[1],
                    vacant_spaces=summary_by_ledger.get(row.id, (0, 0, 0, 0))[2],
                    arrears_spaces=summary_by_ledger.get(row.id, (0, 0, 0, 0))[3],
                    status=row.status,
                    version=row.version,
                )
                for row in rows
            ],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
    ) -> ParkingLedgerDetailData:
        ledger = await self._visible_ledger(actor=actor, ledger_id=ledger_id)
        return ParkingLedgerDetailData(
            ledger_id=ledger.id,
            tenant_id=ledger.tenant_id,
            community_id=ledger.community_id,
            name=ledger.name,
            generation_mode=ledger.generation_mode,
            status=ledger.status,
            version=ledger.version,
            total_spaces=ledger.total_spaces,
            created_at=ledger.created_at,
            updated_at=ledger.updated_at,
        )

    async def layout(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        cursor: str | None,
        page_size: int,
        search: str | None,
        occupancy: ParkingOccupancy | None,
        fee_status: ParkingFeeFilter | None,
        now: datetime | None = None,
    ) -> ParkingLedgerLayoutData:
        ledger = await self._visible_ledger(actor=actor, ledger_id=ledger_id)
        current_time = now or datetime.now(UTC)
        normalized_search = " ".join((search or "").strip().split())
        filter_signature = f"{normalized_search}|{occupancy or ''}|{fee_status or ''}"

        active_subject_count = (
            select(func.count(ParkingSubjectBinding.id))
            .where(
                ParkingSubjectBinding.space_id == ParkingSpace.id,
                ParkingSubjectBinding.status == "active",
                ParkingSubjectBinding.deleted_at.is_(None),
            )
            .correlate(ParkingSpace)
            .scalar_subquery()
        )
        active_vehicle_count = (
            select(func.count(ParkingVehicleBinding.id))
            .where(
                ParkingVehicleBinding.space_id == ParkingSpace.id,
                ParkingVehicleBinding.status == "active",
                ParkingVehicleBinding.deleted_at.is_(None),
            )
            .correlate(ParkingSpace)
            .scalar_subquery()
        )
        primary_subject_relation = (
            select(ParkingSubjectBinding.relation_type)
            .where(
                ParkingSubjectBinding.space_id == ParkingSpace.id,
                ParkingSubjectBinding.is_primary.is_(True),
                ParkingSubjectBinding.status == "active",
                ParkingSubjectBinding.deleted_at.is_(None),
            )
            .correlate(ParkingSpace)
            .limit(1)
            .scalar_subquery()
        )
        primary_vehicle_exists = exists(
            select(ParkingVehicleBinding.id).where(
                ParkingVehicleBinding.space_id == ParkingSpace.id,
                ParkingVehicleBinding.is_primary.is_(True),
                ParkingVehicleBinding.status == "active",
                ParkingVehicleBinding.deleted_at.is_(None),
            )
        )
        active_reservation_exists = exists(
            select(ParkingReservation.id).where(
                ParkingReservation.parking_space_id == ParkingSpace.id,
                ParkingReservation.status == "active",
                ParkingReservation.deleted_at.is_(None),
                ParkingReservation.ends_at > current_time,
            )
        )
        attachment_count = (
            select(func.count(FileBinding.id))
            .where(
                FileBinding.tenant_id == ParkingSpace.tenant_id,
                FileBinding.community_id == ParkingSpace.community_id,
                FileBinding.resource_type == "parking",
                FileBinding.resource_id == ParkingSpace.id,
                FileBinding.binding_type == "asset_document",
                FileBinding.status == "active",
            )
            .correlate(ParkingSpace)
            .scalar_subquery()
        )
        has_arrears = exists(
            select(ParkingFeeBill.id).where(
                ParkingFeeBill.tenant_id == ParkingSpace.tenant_id,
                ParkingFeeBill.community_id == ParkingSpace.community_id,
                ParkingFeeBill.space_id == ParkingSpace.id,
                ParkingFeeBill.status.not_in(["void"]),
                ParkingFeeBill.due_date < actor.business_date,
                ParkingFeeBill.amount_paid_cents < ParkingFeeBill.amount_payable_cents,
            )
        )
        occupancy_expression = case(
            (
                or_(
                    primary_vehicle_exists,
                    primary_subject_relation.in_(["tenant", "user"]),
                ),
                "occupied",
            ),
            (
                or_(
                    primary_subject_relation.is_not(None),
                    active_reservation_exists,
                ),
                "reserved",
            ),
            else_="vacant",
        )
        parent = aliased(ParkingSpace)
        parent_space_no = (
            select(parent.space_no)
            .where(parent.id == ParkingSpace.parent_space_id)
            .correlate(ParkingSpace)
            .scalar_subquery()
        )

        base_conditions = [
            ParkingSpace.tenant_id == actor.tenant_id,
            ParkingSpace.community_id == actor.community_id,
            ParkingSpace.ledger_id == ledger_id,
            ParkingSpace.deleted_at.is_(None),
        ]
        if normalized_search:
            escaped = (
                normalized_search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            search_pattern = f"%{escaped}%"
            base_conditions.append(
                or_(
                    ParkingSpace.space_no.ilike(search_pattern, escape="\\"),
                    ParkingSpace.floor_label.ilike(search_pattern, escape="\\"),
                    ParkingSpace.zone_name.ilike(search_pattern, escape="\\"),
                )
            )
        if occupancy is not None:
            base_conditions.append(occupancy_expression == occupancy)
        if fee_status == "arrears":
            base_conditions.append(has_arrears)
        elif fee_status == "clear":
            base_conditions.append(~has_arrears)

        conditions = list(base_conditions)
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_floor = str(payload["floor"])
                cursor_zone = str(payload["zone"])
                cursor_position = int(payload["position"])
                cursor_space_no = str(payload["space_no"])
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("parking layout cursor is invalid") from error
            if cursor_filter != filter_signature:
                raise InvalidCursorError("parking layout cursor does not match current filters")
            conditions.append(
                tuple_(
                    ParkingSpace.floor_label,
                    ParkingSpace.zone_name,
                    ParkingSpace.position_order,
                    ParkingSpace.space_no,
                    ParkingSpace.id,
                )
                > tuple_(
                    cursor_floor,
                    cursor_zone,
                    cursor_position,
                    cursor_space_no,
                    cursor_id,
                )
            )

        filtered_count = int(
            await self.session.scalar(select(func.count(ParkingSpace.id)).where(*base_conditions))
            or 0
        )
        rows = list(
            (
                await self.session.execute(
                    select(
                        ParkingSpace,
                        parent_space_no.label("parent_space_no"),
                        active_subject_count.label("subject_count"),
                        active_vehicle_count.label("vehicle_count"),
                        attachment_count.label("attachment_count"),
                        occupancy_expression.label("occupancy"),
                        has_arrears.label("has_arrears"),
                    )
                    .where(*conditions)
                    .order_by(
                        ParkingSpace.floor_label,
                        ParkingSpace.zone_name,
                        ParkingSpace.position_order,
                        ParkingSpace.space_no,
                        ParkingSpace.id,
                    )
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(rows) > page_size
        page = rows[:page_size]
        next_cursor = None
        if has_more and page:
            last_space = page[-1][0]
            next_cursor = encode_cursor(
                {
                    "floor": last_space.floor_label,
                    "zone": last_space.zone_name,
                    "position": last_space.position_order,
                    "space_no": last_space.space_no,
                    "id": str(last_space.id),
                    "filter": filter_signature,
                }
            )
        return ParkingLedgerLayoutData(
            ledger_id=ledger.id,
            name=ledger.name,
            status=ledger.status,
            total_spaces=ledger.total_spaces,
            filtered_count=filtered_count,
            items=[
                ParkingSpaceSummaryData(
                    space_id=space.id,
                    space_no=space.space_no,
                    floor_label=space.floor_label,
                    zone_name=space.zone_name,
                    position_order=space.position_order,
                    space_type=space.space_type,
                    charging_enabled=space.charging_enabled,
                    mechanical_level=space.mechanical_level,
                    usage_type=space.usage_type,
                    parent_space_no=parent_no,
                    status=space.status,
                    occupancy=space_occupancy,
                    has_registration=int(subject_count or 0) > 0 or int(vehicle_count or 0) > 0,
                    has_arrears=bool(space_has_arrears),
                    subject_count=int(subject_count or 0),
                    vehicle_count=int(vehicle_count or 0),
                    attachment_count=int(space_attachment_count or 0),
                    version=space.version,
                )
                for (
                    space,
                    parent_no,
                    subject_count,
                    vehicle_count,
                    space_attachment_count,
                    space_occupancy,
                    space_has_arrears,
                ) in page
            ],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get_space(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
        relationships,
        files: list,
        include_sensitive: bool,
        now: datetime | None = None,
    ) -> ParkingSpaceDetailData:
        space = await self._visible_space(
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
        )
        current_time = now or datetime.now(UTC)
        parent_space_no = None
        if space.parent_space_id is not None:
            parent_space_no = await self.session.scalar(
                select(ParkingSpace.space_no).where(ParkingSpace.id == space.parent_space_id)
            )
        return ParkingSpaceDetailData(
            space=await self._space_summary(
                space,
                parent_space_no=parent_space_no,
                business_date=actor.business_date,
                now=current_time,
            ),
            subjects=await relationships.list_subjects(
                actor=actor,
                ledger_id=ledger_id,
                space_id=space_id,
                include_sensitive=include_sensitive,
            ),
            vehicles=await relationships.list_vehicles(
                actor=actor,
                ledger_id=ledger_id,
                space_id=space_id,
                include_sensitive=include_sensitive,
            ),
            files=files,
        )

    async def update_space(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
        payload: UpdateParkingSpaceRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingSpaceMutationData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            space = await self._locked_space(
                session,
                actor=actor,
                ledger_id=ledger_id,
                space_id=space_id,
            )
            if space.version != payload.version:
                raise GovernedVersionConflictError(
                    expected_version=payload.version,
                    current_version=space.version,
                )
            before = self._space_snapshot(space)
            changed = payload.model_fields_set - {"version"}
            target_type = payload.space_type if "space_type" in changed else space.space_type
            target_level = (
                payload.mechanical_level
                if "mechanical_level" in changed
                else space.mechanical_level
            )
            if target_type == "mechanical" and target_level is None:
                raise ParkingStateConflictError("mechanical space requires mechanical_level")
            if target_type != "mechanical":
                target_level = None
            target_floor = (
                payload.floor_label or space.floor_label
                if "floor_label" in changed
                else space.floor_label
            )
            target_zone = (
                payload.zone_name or space.zone_name if "zone_name" in changed else space.zone_name
            )
            await self._assert_space_structure(
                session,
                space=space,
                target_type=target_type,
                target_level=target_level,
                target_floor=target_floor,
                target_zone=target_zone,
            )
            if "space_no" in changed:
                space.space_no = payload.space_no or space.space_no
            if "floor_label" in changed:
                space.floor_label = payload.floor_label or space.floor_label
            if "zone_name" in changed:
                space.zone_name = payload.zone_name or space.zone_name
            if "position_order" in changed:
                space.position_order = payload.position_order or space.position_order
            if "space_type" in changed:
                space.space_type = target_type
            if "charging_enabled" in changed:
                space.charging_enabled = bool(payload.charging_enabled)
            if "usage_type" in changed:
                space.usage_type = payload.usage_type
            space.mechanical_level = target_level
            space.manually_adjusted = True
            space.version += 1
            await session.flush()
            response = ParkingSpaceMutationData(
                space_id=space.id,
                space_type=space.space_type,
                charging_enabled=space.charging_enabled,
                mechanical_level=space.mechanical_level,
                usage_type=space.usage_type,
                status=space.status,
                version=space.version,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=response.model_dump(mode="json", exclude_none=True),
                resource_type="parking_space",
                resource_id=space.id,
                before=before,
                after=self._space_snapshot(space),
                event_type="parking_space.updated",
                event_payload={
                    "ledger_id": str(ledger_id),
                    "space_id": str(space.id),
                    "changed_fields": sorted(changed),
                    "version": space.version,
                },
                reason="调整单个车位属性",
            )

        try:
            result = await self._execute_action(
                actor=actor,
                action="parking_space.update",
                ledger_id=space_id,
                payload={"ledger_id": str(ledger_id), **payload.model_dump(mode="json")},
                idempotency_key=idempotency_key,
                request_id=request_id,
                mutation=mutation,
                now=current_time,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return ParkingSpaceMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def update_name(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        payload: UpdateParkingLedgerRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingLedgerMutationData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            ledger = await self._locked_ledger(session, actor=actor, ledger_id=ledger_id)
            self._assert_version(ledger.version, payload.version)
            await self._assert_name_available(
                session,
                actor=actor,
                name=payload.name,
                exclude_ledger_id=ledger.id,
            )
            before = self._safe_snapshot(ledger)
            ledger.name = payload.name
            generation = dict(ledger.generation_config_json)
            generation["ledger_name"] = payload.name
            ledger.generation_config_json = generation
            updated_preview = preview_parking_ledger(
                PreviewParkingLedgerRequest.model_validate(generation)
            )
            if updated_preview.fingerprint is None:
                raise ParkingStateConflictError("saved parking structure is no longer valid")
            ledger.preview_fingerprint = updated_preview.fingerprint
            ledger.version += 1
            await session.flush()
            response_data = self._mutation_response(ledger)
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="parking_ledger",
                resource_id=ledger.id,
                before=before,
                after=self._safe_snapshot(ledger),
                event_type="parking_ledger.updated",
                event_payload={
                    "ledger_id": str(ledger.id),
                    "community_id": str(ledger.community_id),
                    "version": ledger.version,
                },
                reason="编辑车位台账名称",
            )

        try:
            result = await self._execute_action(
                actor=actor,
                action="parking_ledger.update",
                ledger_id=ledger_id,
                payload=payload.model_dump(mode="json"),
                idempotency_key=idempotency_key,
                request_id=request_id,
                mutation=mutation,
                now=current_time,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return ParkingLedgerMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def delete(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        payload: DeleteParkingLedgerRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingLedgerDeletedData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            ledger = await self._locked_ledger(session, actor=actor, ledger_id=ledger_id)
            self._assert_version(ledger.version, payload.version)
            await self._assert_deletable(session, ledger=ledger)
            before = self._safe_snapshot(ledger)
            cascade = await delete_parking_ledger_cascade(session, ledger=ledger)
            response_data = {"ledger_id": str(ledger_id), "deleted": True}
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="parking_ledger",
                resource_id=ledger_id,
                before=before,
                after={"deleted": True, "cascade_counts": cascade.deleted_counts},
                event_type="parking_ledger.deleted",
                event_payload={
                    "ledger_id": str(ledger_id),
                    "community_id": str(actor.community_id),
                    "cascade_counts": cascade.deleted_counts,
                },
                reason=payload.reason,
            )

        result = await self._execute_action(
            actor=actor,
            action="parking_ledger.delete",
            ledger_id=ledger_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            mutation=mutation,
            now=current_time,
        )
        return ParkingLedgerDeletedData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def _execute_action(
        self,
        *,
        actor: ParkingActorScope,
        action: str,
        ledger_id: UUID,
        payload: dict[str, object],
        idempotency_key: UUID,
        request_id: str,
        mutation,
        now: datetime,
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
                request_fingerprint=build_parking_action_fingerprint(
                    resource_id=ledger_id,
                    action=action,
                    payload=payload,
                ),
                expires_at=now + timedelta(days=1),
            ),
            mutation,
            now=now,
        )

    async def _visible_ledger(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
    ) -> ParkingLedger:
        ledger = await self.session.scalar(
            select(ParkingLedger).where(
                ParkingLedger.id == ledger_id,
                ParkingLedger.tenant_id == actor.tenant_id,
                ParkingLedger.community_id == actor.community_id,
                ParkingLedger.deleted_at.is_(None),
                parking_ledger_scope_condition(actor.resource_scope, ParkingLedger.id),
            )
        )
        if ledger is None:
            raise ParkingLedgerNotFoundError("parking ledger is not visible in current scope")
        return ledger

    async def _visible_space(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
    ) -> ParkingSpace:
        space = await self.session.scalar(
            select(ParkingSpace).where(
                ParkingSpace.id == space_id,
                ParkingSpace.tenant_id == actor.tenant_id,
                ParkingSpace.community_id == actor.community_id,
                ParkingSpace.ledger_id == ledger_id,
                ParkingSpace.deleted_at.is_(None),
                parking_ledger_scope_condition(actor.resource_scope, ParkingSpace.ledger_id),
            )
        )
        if space is None:
            raise ParkingSpaceNotFoundError("parking space is not visible in current scope")
        return space

    @staticmethod
    async def _locked_space(
        session: AsyncSession,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
    ) -> ParkingSpace:
        space = await session.scalar(
            select(ParkingSpace)
            .where(
                ParkingSpace.id == space_id,
                ParkingSpace.tenant_id == actor.tenant_id,
                ParkingSpace.community_id == actor.community_id,
                ParkingSpace.ledger_id == ledger_id,
                ParkingSpace.deleted_at.is_(None),
                parking_ledger_scope_condition(actor.resource_scope, ParkingSpace.ledger_id),
            )
            .with_for_update()
        )
        if space is None:
            raise ParkingSpaceNotFoundError("parking space is not visible in current scope")
        return space

    @staticmethod
    async def _locked_ledger(
        session: AsyncSession,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
    ) -> ParkingLedger:
        ledger = await session.scalar(
            select(ParkingLedger)
            .where(
                ParkingLedger.id == ledger_id,
                ParkingLedger.tenant_id == actor.tenant_id,
                ParkingLedger.community_id == actor.community_id,
                ParkingLedger.deleted_at.is_(None),
                parking_ledger_scope_condition(actor.resource_scope, ParkingLedger.id),
            )
            .with_for_update()
        )
        if ledger is None:
            raise ParkingLedgerNotFoundError("parking ledger is not visible in current scope")
        return ledger

    @staticmethod
    async def _assert_name_available(
        session: AsyncSession,
        *,
        actor: ParkingActorScope,
        name: str,
        exclude_ledger_id: UUID | None = None,
    ) -> None:
        conditions = [
            ParkingLedger.tenant_id == actor.tenant_id,
            ParkingLedger.community_id == actor.community_id,
            ParkingLedger.name == name,
            ParkingLedger.deleted_at.is_(None),
        ]
        if exclude_ledger_id is not None:
            conditions.append(ParkingLedger.id != exclude_ledger_id)
        duplicate = await session.scalar(select(ParkingLedger.id).where(*conditions))
        if duplicate is not None:
            raise ParkingLedgerDuplicateError("parking ledger name already exists")

    @staticmethod
    async def _assert_layout_available(
        session: AsyncSession,
        *,
        actor: ParkingActorScope,
        payload: CreateParkingLedgerRequest,
    ) -> None:
        """楼层号与区域代号在一个小区内唯一：已用过的不许再建第二个车库。"""
        planned_floors, planned_zones = PostgresParkingRepository._payload_layout(payload)
        if not planned_floors and not planned_zones:
            return
        conditions = [
            ParkingSpace.tenant_id == actor.tenant_id,
            ParkingSpace.community_id == actor.community_id,
            ParkingSpace.deleted_at.is_(None),
        ]
        # 回显库里已有的写法（B1 而不是用户输入的 b1），大小写按不敏感比较。
        floor_rows = await session.scalars(
            select(ParkingSpace.floor_label).where(*conditions).distinct()
        )
        floor_by_key = {label.upper(): label for label in floor_rows.all()}
        zone_rows = await session.scalars(
            select(ParkingSpace.zone_name).where(*conditions).distinct()
        )
        zone_by_key = {name.upper(): name for name in zone_rows.all()}
        taken_floors = sorted(
            {
                floor_by_key[floor.upper()]
                for floor in planned_floors
                if floor.upper() in floor_by_key
            }
        )
        taken_zones = sorted(
            {zone_by_key[zone.upper()] for zone in planned_zones if zone.upper() in zone_by_key}
        )
        if taken_floors or taken_zones:
            raise ParkingLedgerLayoutConflictError(floors=taken_floors, zones=taken_zones)

    @staticmethod
    def _payload_layout(payload: CreateParkingLedgerRequest) -> tuple[set[str], set[str]]:
        floors: set[str] = set()
        zones: set[str] = set()
        if payload.rules is not None:
            for segment in payload.rules.segments:
                floors.add(segment.floor_label)
                zones.add(segment.zone_name)
        for space in payload.explicit_spaces or []:
            floors.add(space.floor_label)
            zones.add(space.zone_name)
        return floors, zones

    @staticmethod
    def _generation_config(
        payload: CreateParkingLedgerRequest,
    ) -> dict[str, object]:
        return payload.model_dump(
            mode="json",
            exclude={"preview_fingerprint", "version"},
            exclude_none=True,
        )

    @staticmethod
    async def _add_preview_spaces(
        session: AsyncSession,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        groups,
        status: str,
    ) -> None:
        preview_spaces = [space for group in groups for space in group.spaces]
        ids = {space.space_no: uuid4() for space in preview_spaces}
        rows = [
            ParkingSpace(
                id=ids[space.space_no],
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                ledger_id=ledger_id,
                space_no=space.space_no,
                floor_label=space.floor_label,
                zone_name=space.zone_name,
                position_order=space.position_order,
                space_type=space.space_type,
                charging_enabled=space.charging_enabled,
                mechanical_level=space.mechanical_level,
                parent_space_id=None,
                manually_adjusted=False,
                status=status,
            )
            for space in preview_spaces
        ]
        session.add_all(rows)
        await session.flush()
        preview_by_number = {space.space_no: space for space in preview_spaces}
        for row in rows:
            row.parent_space_id = ids.get(preview_by_number[row.space_no].parent_space_no)

    @staticmethod
    def _assert_version(current: int, expected: int) -> None:
        if current != expected:
            raise GovernedVersionConflictError("parking ledger version no longer matches")

    @staticmethod
    async def _assert_space_structure(
        session: AsyncSession,
        *,
        space: ParkingSpace,
        target_type: str,
        target_level: str | None,
        target_floor: str,
        target_zone: str,
    ) -> None:
        if space.parent_space_id is not None:
            parent = await session.scalar(
                select(ParkingSpace).where(
                    ParkingSpace.id == space.parent_space_id,
                    ParkingSpace.tenant_id == space.tenant_id,
                    ParkingSpace.community_id == space.community_id,
                    ParkingSpace.ledger_id == space.ledger_id,
                    ParkingSpace.deleted_at.is_(None),
                )
            )
            if parent is None:
                raise ParkingStateConflictError("parent parking space is unavailable")
            if target_type not in {"tandem", "mechanical"}:
                raise ParkingStateConflictError(
                    "only tandem or mechanical spaces may keep a parent relation"
                )
            if parent.floor_label != target_floor or parent.zone_name != target_zone:
                raise ParkingStateConflictError(
                    "parent and child parking spaces must share floor and zone"
                )
            if parent.space_type != target_type:
                raise ParkingStateConflictError(
                    "parent and child parking spaces must share space type"
                )
            if target_type == "mechanical" and parent.mechanical_level == target_level:
                raise ParkingStateConflictError(
                    "mechanical parent and child parking spaces cannot share the same level"
                )
        children = list(
            (
                await session.scalars(
                    select(ParkingSpace).where(
                        ParkingSpace.parent_space_id == space.id,
                        ParkingSpace.tenant_id == space.tenant_id,
                        ParkingSpace.community_id == space.community_id,
                        ParkingSpace.ledger_id == space.ledger_id,
                        ParkingSpace.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        if children and target_type not in {"tandem", "mechanical"}:
            raise ParkingStateConflictError(
                "parking space with children must remain tandem or mechanical"
            )
        for child in children:
            if child.floor_label != target_floor or child.zone_name != target_zone:
                raise ParkingStateConflictError(
                    "parent and child parking spaces must share floor and zone"
                )
            if child.space_type != target_type:
                raise ParkingStateConflictError(
                    "parent and child parking spaces must share space type"
                )
            if target_type == "mechanical" and child.mechanical_level == target_level:
                raise ParkingStateConflictError(
                    "mechanical parent and child parking spaces cannot share the same level"
                )

    @staticmethod
    async def _assert_deletable(session: AsyncSession, *, ledger: ParkingLedger) -> None:
        space_ids = select(ParkingSpace.id).where(
            ParkingSpace.tenant_id == ledger.tenant_id,
            ParkingSpace.community_id == ledger.community_id,
            ParkingSpace.ledger_id == ledger.id,
        )
        blockers: list[str] = []
        if await session.scalar(
            select(ParkingFeeBill.id)
            .where(
                ParkingFeeBill.tenant_id == ledger.tenant_id,
                ParkingFeeBill.community_id == ledger.community_id,
                ParkingFeeBill.ledger_id == ledger.id,
                ParkingFeeBill.status != "void",
            )
            .limit(1)
        ):
            blockers.append("有效账单")
        if await session.scalar(
            select(Payment.id)
            .join(ParkingFeeBill, ParkingFeeBill.id == Payment.parking_fee_bill_id)
            .where(
                ParkingFeeBill.tenant_id == ledger.tenant_id,
                ParkingFeeBill.community_id == ledger.community_id,
                ParkingFeeBill.ledger_id == ledger.id,
            )
            .limit(1)
        ):
            blockers.append("缴费流水")
        if await session.scalar(
            select(Payment.id)
            .join(UtilityRecord, UtilityRecord.id == Payment.utility_record_id)
            .where(UtilityRecord.parking_space_id.in_(space_ids))
            .limit(1)
        ):
            blockers.append("缴费流水")
        if await session.scalar(
            select(ParkingSubjectBinding.id)
            .where(
                ParkingSubjectBinding.tenant_id == ledger.tenant_id,
                ParkingSubjectBinding.community_id == ledger.community_id,
                ParkingSubjectBinding.space_id.in_(space_ids),
            )
            .limit(1)
        ):
            blockers.append("主体关系")
        if await session.scalar(
            select(ParkingVehicleBinding.id)
            .where(
                ParkingVehicleBinding.tenant_id == ledger.tenant_id,
                ParkingVehicleBinding.community_id == ledger.community_id,
                ParkingVehicleBinding.space_id.in_(space_ids),
            )
            .limit(1)
        ):
            blockers.append("车辆关系")
        if await session.scalar(
            select(ParkingReservation.id)
            .where(
                ParkingReservation.tenant_id == ledger.tenant_id,
                ParkingReservation.community_id == ledger.community_id,
                ParkingReservation.parking_space_id.in_(space_ids),
            )
            .limit(1)
        ):
            blockers.append("车位预留")
        if await session.scalar(
            select(UtilityRecord.id)
            .where(
                UtilityRecord.tenant_id == ledger.tenant_id,
                UtilityRecord.community_id == ledger.community_id,
                UtilityRecord.parking_space_id.in_(space_ids),
            )
            .limit(1)
        ):
            blockers.append("水电记录")
        if blockers:
            raise ParkingLedgerDeletionBlockedError(
                f"车位台账存在{'、'.join(dict.fromkeys(blockers))}，请先处理后再删除"
            )

    @staticmethod
    def _raise_integrity_error(error: IntegrityError) -> None:
        constraint_name = _constraint_name(error)
        if constraint_name == "uq_parking_ledgers_scope_name_active":
            raise ParkingLedgerDuplicateError("parking ledger name already exists") from error
        if constraint_name == "uq_parking_spaces_ledger_number_active":
            raise ParkingSpaceDuplicateError("该车库内车位编号重复") from error
        raise error

    @staticmethod
    def _safe_snapshot(ledger: ParkingLedger) -> dict[str, object]:
        return {
            "name": ledger.name,
            "generation_mode": ledger.generation_mode,
            "total_spaces": ledger.total_spaces,
            "status": ledger.status,
            "version": ledger.version,
        }

    async def _space_summary(
        self,
        space: ParkingSpace,
        *,
        parent_space_no: str | None,
        business_date: date,
        now: datetime,
    ) -> ParkingSpaceSummaryData:
        subject_count = int(
            await self.session.scalar(
                select(func.count(ParkingSubjectBinding.id)).where(
                    ParkingSubjectBinding.space_id == space.id,
                    ParkingSubjectBinding.status == "active",
                    ParkingSubjectBinding.deleted_at.is_(None),
                )
            )
            or 0
        )
        vehicle_count = int(
            await self.session.scalar(
                select(func.count(ParkingVehicleBinding.id)).where(
                    ParkingVehicleBinding.space_id == space.id,
                    ParkingVehicleBinding.status == "active",
                    ParkingVehicleBinding.deleted_at.is_(None),
                )
            )
            or 0
        )
        primary_subject = await self.session.scalar(
            select(ParkingSubjectBinding.relation_type).where(
                ParkingSubjectBinding.space_id == space.id,
                ParkingSubjectBinding.is_primary.is_(True),
                ParkingSubjectBinding.status == "active",
                ParkingSubjectBinding.deleted_at.is_(None),
            )
        )
        primary_vehicle = await self.session.scalar(
            select(ParkingVehicleBinding.id).where(
                ParkingVehicleBinding.space_id == space.id,
                ParkingVehicleBinding.is_primary.is_(True),
                ParkingVehicleBinding.status == "active",
                ParkingVehicleBinding.deleted_at.is_(None),
            )
        )
        active_reservation = await self.session.scalar(
            select(ParkingReservation.id).where(
                ParkingReservation.tenant_id == space.tenant_id,
                ParkingReservation.community_id == space.community_id,
                ParkingReservation.parking_space_id == space.id,
                ParkingReservation.status == "active",
                ParkingReservation.deleted_at.is_(None),
                ParkingReservation.ends_at > now,
            )
        )
        if primary_vehicle is not None or primary_subject in {"tenant", "user"}:
            occupancy = "occupied"
        elif active_reservation is not None or primary_subject is not None:
            occupancy = "reserved"
        else:
            occupancy = "vacant"
        attachment_count = int(
            await self.session.scalar(
                select(func.count(FileBinding.id)).where(
                    FileBinding.tenant_id == space.tenant_id,
                    FileBinding.community_id == space.community_id,
                    FileBinding.resource_type == "parking",
                    FileBinding.resource_id == space.id,
                    FileBinding.binding_type == "asset_document",
                    FileBinding.status == "active",
                )
            )
            or 0
        )
        has_arrears = bool(
            await self.session.scalar(
                select(ParkingFeeBill.id)
                .where(
                    ParkingFeeBill.tenant_id == space.tenant_id,
                    ParkingFeeBill.community_id == space.community_id,
                    ParkingFeeBill.space_id == space.id,
                    ParkingFeeBill.status.not_in(["void"]),
                    ParkingFeeBill.due_date < business_date,
                    ParkingFeeBill.amount_paid_cents < ParkingFeeBill.amount_payable_cents,
                )
                .limit(1)
            )
        )
        return ParkingSpaceSummaryData(
            space_id=space.id,
            space_no=space.space_no,
            floor_label=space.floor_label,
            zone_name=space.zone_name,
            position_order=space.position_order,
            space_type=space.space_type,
            charging_enabled=space.charging_enabled,
            mechanical_level=space.mechanical_level,
            usage_type=space.usage_type,
            parent_space_no=parent_space_no,
            status=space.status,
            occupancy=occupancy,
            has_registration=subject_count > 0 or vehicle_count > 0,
            has_arrears=has_arrears,
            subject_count=subject_count,
            vehicle_count=vehicle_count,
            attachment_count=attachment_count,
            version=space.version,
        )

    @staticmethod
    def _space_snapshot(space: ParkingSpace) -> dict[str, object]:
        return {
            "space_type": space.space_type,
            "charging_enabled": space.charging_enabled,
            "mechanical_level": space.mechanical_level,
            "usage_type": space.usage_type,
            "manually_adjusted": space.manually_adjusted,
            "status": space.status,
            "version": space.version,
        }

    @staticmethod
    def _create_response(ledger: ParkingLedger) -> dict[str, object]:
        return {
            "ledger_id": str(ledger.id),
            "tenant_id": str(ledger.tenant_id),
            "community_id": str(ledger.community_id),
            "name": ledger.name,
            "generation_mode": ledger.generation_mode,
            "total_spaces": ledger.total_spaces,
            "status": "active",
            "version": ledger.version,
        }

    @staticmethod
    def _mutation_response(ledger: ParkingLedger) -> dict[str, object]:
        return {
            "ledger_id": str(ledger.id),
            "name": ledger.name,
            "status": ledger.status,
            "version": ledger.version,
        }
