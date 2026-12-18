from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import Integer, and_, case, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.domains.assets.cascade import delete_building_cascade
from app.domains.billing.service import (
    cents_to_money,
    money_to_cents,
    property_bill_is_overdue,
    property_settlement_status,
)
from app.domains.buildings.floors import is_numeric_floor
from app.domains.buildings.persistence import persist_generated_building
from app.domains.buildings.schemas import (
    BuildingDeletedData,
    BuildingDetailData,
    BuildingGenerationData,
    BuildingListData,
    BuildingListItem,
    BuildingMutationData,
    BuildingStatus,
    BuildingUnitData,
    BuildingUnitMutationData,
    CreateBuildingData,
    CreateBuildingRequest,
    CreateBuildingUnitRequest,
    CreatedRoomData,
    CreateRoomCommunicationLogRequest,
    CreateUnitRoomRequest,
    DeleteBuildingRequest,
    DeleteRoomRequest,
    RoomCommunicationLogData,
    RoomCommunicationLogListData,
    RoomDeletedData,
    RoomDetailData,
    RoomGridItemData,
    RoomPropertyFeeYearData,
    RoomPropertyFeeYearsData,
    UnitRoomListData,
    UpdateBuildingRequest,
    UpdateBuildingUnitRequest,
    UpdateRoomPropertyFeeYearsRequest,
    UpdateRoomRequest,
)
from app.domains.buildings.service import (
    BuildingStateConflictError,
    UnitNameConflictError,
    assert_preview_fingerprint,
    build_building_action_fingerprint,
    build_create_building_fingerprint,
    build_room_communication_delete_fingerprint,
    build_room_communication_fingerprint,
    normalize_manual_room_number,
    plan_additional_unit,
    renamed_generation_config,
    room_display_name,
)
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.resource_scope import (
    ResourceScope,
    building_scope_condition,
    room_scope_condition,
)
from app.domains.room_features.catalog import ROOM_FEATURE_BY_CODE
from app.domains.room_features.schemas import RoomFeatureGridSummaryItem
from app.models.billing import PropertyFeeBill
from app.models.buildings import (
    Building,
    BuildingFloor,
    BuildingUnit,
    Room,
    RoomCommunicationLog,
    RoomPropertyFeeYear,
)
from app.models.identity_organization import UserProfile
from app.models.people import RoomSubjectBinding
from app.models.room_features import RoomFeatureRecord
from app.models.shops import Shop
from app.models.utilities import UtilityMeter
from app.models.vehicles import RoomVehicleBinding


class BuildingDuplicateError(RuntimeError):
    pass


class BuildingNotFoundError(RuntimeError):
    pass


class RoomDuplicateError(RuntimeError):
    pass


class RoomNotFoundError(RuntimeError):
    pass


class UnitNotFoundError(RuntimeError):
    pass


class FloorNotFoundError(RuntimeError):
    pass


class RoomCapacityError(RuntimeError):
    pass


class RoomHasDependenciesError(RuntimeError):
    """Raised when a room still owns bills or business bindings."""


@dataclass(frozen=True)
class BuildingActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope
    business_date: date


class PostgresBuildingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        actor: BuildingActorScope,
        payload: CreateBuildingRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> CreateBuildingData:
        current_time = now or datetime.now(UTC)
        assert_preview_fingerprint(payload)
        building_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            duplicate = await session.scalar(
                select(Building.id).where(
                    Building.tenant_id == actor.tenant_id,
                    Building.community_id == actor.community_id,
                    Building.name == payload.name,
                    Building.deleted_at.is_(None),
                )
            )
            if duplicate is not None:
                raise BuildingDuplicateError("building name already exists in community")

            persisted = await persist_generated_building(
                session,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                payload=payload,
                building_id=building_id,
            )

            response_data = {
                "building_id": str(building_id),
                "tenant_id": str(actor.tenant_id),
                "community_id": str(actor.community_id),
                "name": payload.name,
                "status": "active",
                "unit_count": persisted.unit_count,
                "floor_count": persisted.floor_count,
                "room_count": persisted.room_count,
                "special_floor_count": persisted.special_floor_count,
            }
            return GovernedActionOutcome(
                response_status=201,
                response_data=response_data,
                resource_type="building",
                resource_id=building_id,
                before={},
                after={
                    "name": payload.name,
                    "status": "active",
                    "unit_count": persisted.unit_count,
                    "floor_count": persisted.floor_count,
                    "room_count": persisted.room_count,
                    "version": 1,
                },
                event_type="building.created",
                event_payload={
                    "building_id": str(building_id),
                    "community_id": str(actor.community_id),
                    "unit_count": persisted.unit_count,
                    "floor_count": persisted.floor_count,
                    "room_count": persisted.room_count,
                    "version": 1,
                },
                reason="按模板创建楼栋、单元和户号",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="building.create",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_create_building_fingerprint(payload),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            constraint_name = getattr(error.orig, "constraint_name", None)
            if constraint_name == "uq_buildings_scope_name_active":
                raise BuildingDuplicateError("building name already exists in community") from error
            raise

        return CreateBuildingData.model_validate(
            {
                **result.response_data,
                "idempotency_replayed": result.idempotency_replayed,
            }
        )

    async def list(
        self,
        *,
        actor: BuildingActorScope,
        cursor: str | None,
        page_size: int,
        query: str | None,
        status: BuildingStatus | None,
        overdue_only: bool,
        building_id: UUID | None,
    ) -> BuildingListData:
        tenant_id = actor.tenant_id
        community_id = actor.community_id
        normalized_query = (query or "").strip()
        filter_signature = (
            f"{normalized_query}|{status or ''}|{int(overdue_only)}|{building_id or ''}"
        )
        conditions = [
            Building.tenant_id == tenant_id,
            Building.community_id == community_id,
            Building.deleted_at.is_(None),
            building_scope_condition(actor.resource_scope, Building.id),
        ]
        if normalized_query:
            escaped_query = (
                normalized_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            conditions.append(Building.name.ilike(f"%{escaped_query}%", escape="\\"))
        if status is not None:
            conditions.append(Building.status == status)
        if building_id is not None:
            conditions.append(Building.id == building_id)
        if overdue_only:
            conditions.append(
                exists(
                    select(PropertyFeeBill.id)
                    .join(
                        Room,
                        (PropertyFeeBill.room_id == Room.id)
                        & (PropertyFeeBill.tenant_id == Room.tenant_id)
                        & (PropertyFeeBill.community_id == Room.community_id),
                    )
                    .where(
                        Room.tenant_id == tenant_id,
                        Room.community_id == community_id,
                        Room.building_id == Building.id,
                        Room.deleted_at.is_(None),
                        room_scope_condition(
                            actor.resource_scope,
                            Room.building_id,
                            Room.id,
                        ),
                        PropertyFeeBill.billing_year == actor.business_date.year,
                        PropertyFeeBill.status.notin_(["void"]),
                        PropertyFeeBill.due_date < actor.business_date,
                        PropertyFeeBill.amount_paid_cents < PropertyFeeBill.amount_payable_cents,
                    )
                )
            )
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_created_at = datetime.fromisoformat(str(payload["created_at"]))
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("building cursor is invalid") from error
            if cursor_created_at.tzinfo is None or cursor_filter != filter_signature:
                raise InvalidCursorError("building cursor does not match current filters")
            conditions.append(
                or_(
                    Building.created_at < cursor_created_at,
                    and_(
                        Building.created_at == cursor_created_at,
                        Building.id < cursor_id,
                    ),
                )
            )
        page = list(
            (
                await self.session.scalars(
                    select(Building)
                    .where(*conditions)
                    .order_by(Building.created_at.desc(), Building.id.desc())
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(page) > page_size
        buildings = page[:page_size]
        if not buildings:
            return BuildingListData(items=[], next_cursor=None, has_more=False)

        counts = await self.session.execute(
            select(
                Room.building_id,
                func.count(func.distinct(Room.unit_id)),
                func.count(Room.id),
            )
            .where(
                Room.tenant_id == tenant_id,
                Room.community_id == community_id,
                Room.building_id.in_([building.id for building in buildings]),
                Room.deleted_at.is_(None),
                room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
            )
            .group_by(Room.building_id)
        )
        visible_counts = {
            building_id: (unit_count, room_count) for building_id, unit_count, room_count in counts
        }
        current_date = actor.business_date
        overdue_rows = await self.session.execute(
            select(Room.building_id, func.count(PropertyFeeBill.id))
            .join(
                PropertyFeeBill,
                (PropertyFeeBill.room_id == Room.id)
                & (PropertyFeeBill.tenant_id == Room.tenant_id)
                & (PropertyFeeBill.community_id == Room.community_id),
            )
            .where(
                Room.tenant_id == tenant_id,
                Room.community_id == community_id,
                Room.building_id.in_([building.id for building in buildings]),
                Room.deleted_at.is_(None),
                room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                PropertyFeeBill.billing_year == current_date.year,
                PropertyFeeBill.status.notin_(["void"]),
                PropertyFeeBill.due_date < current_date,
                PropertyFeeBill.amount_paid_cents < PropertyFeeBill.amount_payable_cents,
            )
            .group_by(Room.building_id)
        )
        overdue_counts = {building_id: count for building_id, count in overdue_rows}
        items = [
            BuildingListItem(
                building_id=building.id,
                name=building.name,
                status=building.status,
                unit_count=visible_counts.get(building.id, (0, 0))[0],
                room_count=visible_counts.get(building.id, (0, 0))[1],
                overdue_count=overdue_counts.get(building.id, 0),
                version=building.version,
            )
            for building in buildings
        ]
        next_cursor = None
        if has_more:
            last = buildings[-1]
            next_cursor = encode_cursor(
                {
                    "created_at": last.created_at.isoformat(),
                    "id": str(last.id),
                    "filter": filter_signature,
                }
            )
        return BuildingListData(items=items, next_cursor=next_cursor, has_more=has_more)

    async def get(
        self,
        *,
        actor: BuildingActorScope,
        building_id: UUID,
    ) -> BuildingDetailData:
        tenant_id = actor.tenant_id
        community_id = actor.community_id
        building = await self.session.scalar(
            select(Building).where(
                Building.id == building_id,
                Building.tenant_id == tenant_id,
                Building.community_id == community_id,
                Building.deleted_at.is_(None),
                building_scope_condition(actor.resource_scope, Building.id),
            )
        )
        if building is None:
            raise BuildingNotFoundError("building is unavailable in current scope")

        unit_rows = await self.session.execute(
            select(BuildingUnit, func.count(Room.id))
            .outerjoin(
                Room,
                (Room.unit_id == BuildingUnit.id)
                & Room.deleted_at.is_(None)
                & room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
            )
            .where(
                BuildingUnit.tenant_id == tenant_id,
                BuildingUnit.community_id == community_id,
                BuildingUnit.building_id == building_id,
                BuildingUnit.deleted_at.is_(None),
                or_(
                    building_scope_condition(
                        actor.resource_scope, BuildingUnit.building_id, require_full=True
                    ),
                    BuildingUnit.id.in_(
                        select(Room.unit_id).where(
                            Room.id.in_(actor.resource_scope.room_ids),
                            Room.tenant_id == tenant_id,
                            Room.community_id == community_id,
                            Room.building_id == building_id,
                            Room.deleted_at.is_(None),
                        )
                    ),
                ),
            )
            .group_by(BuildingUnit.id)
            .order_by(BuildingUnit.sort_order)
        )
        units = [
            BuildingUnitData(
                unit_id=unit.id,
                unit_no=unit.unit_no,
                name=unit.name,
                status=unit.status,
                room_count=room_count,
            )
            for unit, room_count in unit_rows
            if actor.resource_scope.allows_building(building_id, require_full=True)
            or room_count > 0
        ]
        has_full_building = actor.resource_scope.allows_building(building_id, require_full=True)
        if has_full_building:
            generation = BuildingGenerationData.model_validate(dict(building.generation_config))
            floor_count = await self.session.scalar(
                select(func.count(func.distinct(BuildingFloor.floor_no))).where(
                    BuildingFloor.tenant_id == tenant_id,
                    BuildingFloor.community_id == community_id,
                    BuildingFloor.building_id == building_id,
                    BuildingFloor.deleted_at.is_(None),
                )
            )
        else:
            visible_floor_rows = list(
                (
                    await self.session.scalars(
                        select(Room.floor_no)
                        .where(
                            Room.tenant_id == tenant_id,
                            Room.community_id == community_id,
                            Room.building_id == building_id,
                            Room.deleted_at.is_(None),
                            room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                        )
                        .distinct()
                        # floor_no 是 varchar：纯数字要按数值排，字母/中文排在后面。
                        .order_by(
                            case(
                                (
                                    Room.floor_no.op("~")(r"^-?[0-9]+$"),
                                    Room.floor_no.cast(Integer),
                                ),
                                else_=None,
                            ).nulls_last(),
                            Room.floor_no,
                        )
                    )
                ).all()
            )
            floor_count = len(visible_floor_rows)
            # 楼层可能是 J、3A、夹层这类非数字值，不能直接 min/max。
            # 只对纯数字楼层求范围，非数字楼层交给前端按字符串排序展示。
            numeric_floors = [
                int(value) for value in visible_floor_rows if is_numeric_floor(value)
            ]
            start_floor = min(numeric_floors) if numeric_floors else 1
            highest_floor = max(numeric_floors) if numeric_floors else 1
            generation = BuildingGenerationData(
                mode="explicit",
                start_floor=start_floor,
                highest_floor=highest_floor,
                default_rooms_per_floor=1,
                numbering_style="floor_dash_sequence",
                skipped_floors=[],
                units=[
                    {
                        "unit_no": unit.unit_no,
                        "name": unit.name,
                        "default_rooms_per_floor": None,
                    }
                    for unit in units
                ],
                floor_overrides=[],
            )
        return BuildingDetailData(
            building_id=building.id,
            tenant_id=building.tenant_id,
            community_id=building.community_id,
            name=building.name,
            status=building.status,
            version=building.version,
            unit_count=len(units),
            floor_count=floor_count or 0,
            room_count=sum(unit.room_count for unit in units),
            generation=generation,
            units=units,
        )

    async def update(
        self,
        *,
        actor: BuildingActorScope,
        building_id: UUID,
        payload: UpdateBuildingRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> BuildingMutationData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            building = await self._locked_building(
                session,
                actor=actor,
                building_id=building_id,
            )
            self._assert_version(building.version, payload.version)
            if building.status != "active":
                raise BuildingStateConflictError(
                    f"building cannot be edited from status {building.status}"
                )
            duplicate = await session.scalar(
                select(Building.id).where(
                    Building.tenant_id == actor.tenant_id,
                    Building.community_id == actor.community_id,
                    Building.name == payload.name,
                    Building.id != building_id,
                    Building.deleted_at.is_(None),
                )
            )
            if duplicate is not None:
                raise BuildingDuplicateError("building name already exists in community")

            before = {
                "name": building.name,
                "status": building.status,
                "version": building.version,
            }
            building.name = payload.name
            building.version += 1
            await session.flush()
            response_data = self._building_mutation_response(building)
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="building",
                resource_id=building.id,
                before=before,
                after={
                    "name": building.name,
                    "status": building.status,
                    "version": building.version,
                },
                event_type="building.updated",
                event_payload={
                    "building_id": str(building.id),
                    "community_id": str(building.community_id),
                    "version": building.version,
                },
                reason="编辑楼栋名称",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="building.update",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_building_action_fingerprint(
                        resource_id=building_id,
                        action="building.update",
                        payload=payload.model_dump(mode="json"),
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            constraint_name = getattr(error.orig, "constraint_name", None)
            if constraint_name == "uq_buildings_scope_name_active":
                raise BuildingDuplicateError("building name already exists in community") from error
            raise
        return BuildingMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def delete(
        self,
        *,
        actor: BuildingActorScope,
        building_id: UUID,
        payload: DeleteBuildingRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> BuildingDeletedData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            building = await self._locked_building(
                session,
                actor=actor,
                building_id=building_id,
            )
            self._assert_version(building.version, payload.version)
            await self._assert_deletable(session, actor=actor, building=building)
            before = {
                "name": building.name,
                "status": building.status,
                "version": building.version,
                "unit_count": building.unit_count,
            }
            cascade = await delete_building_cascade(session, building=building)
            response_data = {"building_id": str(building_id), "deleted": True}
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="building",
                resource_id=building_id,
                before=before,
                after={"deleted": True, "cascade_counts": cascade.deleted_counts},
                event_type="building.deleted",
                event_payload={
                    "building_id": str(building_id),
                    "community_id": str(actor.community_id),
                    "cascade_counts": cascade.deleted_counts,
                },
                reason=payload.reason,
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="building.delete",
                idempotency_key=idempotency_key,
                request_fingerprint=build_building_action_fingerprint(
                    resource_id=building_id,
                    action="building.delete",
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return BuildingDeletedData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def _assert_deletable(
        self,
        session: AsyncSession,
        *,
        actor: BuildingActorScope,
        building: Building,
    ) -> None:
        people_dependency = await session.scalar(
            select(RoomSubjectBinding.id)
            .join(Room, Room.id == RoomSubjectBinding.room_id)
            .where(
                Room.building_id == building.id,
                RoomSubjectBinding.tenant_id == actor.tenant_id,
                RoomSubjectBinding.community_id == actor.community_id,
                RoomSubjectBinding.deleted_at.is_(None),
            )
            .limit(1)
        )
        if people_dependency is not None:
            raise BuildingStateConflictError(
                "building with person relationship history cannot be deleted"
            )
        vehicle_dependency = await session.scalar(
            select(RoomVehicleBinding.id)
            .join(Room, Room.id == RoomVehicleBinding.room_id)
            .where(
                Room.building_id == building.id,
                RoomVehicleBinding.tenant_id == actor.tenant_id,
                RoomVehicleBinding.community_id == actor.community_id,
                RoomVehicleBinding.deleted_at.is_(None),
            )
            .limit(1)
        )
        if vehicle_dependency is not None:
            raise BuildingStateConflictError(
                "building with vehicle relationship history cannot be deleted"
            )
        feature_dependency = await session.scalar(
            select(RoomFeatureRecord.id)
            .join(Room, Room.id == RoomFeatureRecord.room_id)
            .where(
                Room.building_id == building.id,
                RoomFeatureRecord.tenant_id == actor.tenant_id,
                RoomFeatureRecord.community_id == actor.community_id,
            )
            .limit(1)
        )
        if feature_dependency is not None:
            raise BuildingStateConflictError("building with room feature history cannot be deleted")
        billing_dependency = await session.scalar(
            select(PropertyFeeBill.id)
            .join(Room, Room.id == PropertyFeeBill.room_id)
            .where(
                Room.building_id == building.id,
                PropertyFeeBill.tenant_id == actor.tenant_id,
                PropertyFeeBill.community_id == actor.community_id,
            )
            .limit(1)
        )
        if billing_dependency is not None:
            raise BuildingStateConflictError(
                "building with property bill history cannot be deleted"
            )
        utility_dependency = await session.scalar(
            select(UtilityMeter.id)
            .join(Room, Room.id == UtilityMeter.room_id)
            .where(
                Room.building_id == building.id,
                UtilityMeter.tenant_id == actor.tenant_id,
                UtilityMeter.community_id == actor.community_id,
            )
            .limit(1)
        )
        if utility_dependency is not None:
            raise BuildingStateConflictError("building with utility history cannot be deleted")
        shop_dependency = await session.scalar(
            select(Shop.id)
            .where(
                Shop.building_id == building.id,
                Shop.tenant_id == actor.tenant_id,
                Shop.community_id == actor.community_id,
                Shop.deleted_at.is_(None),
            )
            .limit(1)
        )
        if shop_dependency is not None:
            raise BuildingStateConflictError(
                "building with shops cannot be deleted; handle shops first"
            )

    async def get_room(
        self,
        *,
        actor: BuildingActorScope,
        room_id: UUID,
    ) -> RoomDetailData:
        tenant_id = actor.tenant_id
        community_id = actor.community_id
        row = (
            await self.session.execute(
                select(Room, Building, BuildingUnit)
                .join(
                    Building,
                    (Building.id == Room.building_id)
                    & (Building.tenant_id == Room.tenant_id)
                    & (Building.community_id == Room.community_id),
                )
                .join(
                    BuildingUnit,
                    (BuildingUnit.id == Room.unit_id)
                    & (BuildingUnit.building_id == Room.building_id)
                    & (BuildingUnit.tenant_id == Room.tenant_id)
                    & (BuildingUnit.community_id == Room.community_id),
                )
                .where(
                    Room.id == room_id,
                    Room.tenant_id == tenant_id,
                    Room.community_id == community_id,
                    Room.deleted_at.is_(None),
                    Building.deleted_at.is_(None),
                    BuildingUnit.deleted_at.is_(None),
                    room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                )
            )
        ).one_or_none()
        if row is None:
            raise RoomNotFoundError("room is unavailable in current scope")
        room, building, unit = row
        return self._room_detail(room=room, building=building, unit=unit)

    async def list_room_property_fee_years(
        self,
        *,
        actor: BuildingActorScope,
        room_id: UUID,
    ) -> RoomPropertyFeeYearsData:
        await self._scoped_room(actor=actor, room_id=room_id)
        rows = list(
            (
                await self.session.scalars(
                    select(RoomPropertyFeeYear)
                    .where(
                        RoomPropertyFeeYear.tenant_id == actor.tenant_id,
                        RoomPropertyFeeYear.community_id == actor.community_id,
                        RoomPropertyFeeYear.room_id == room_id,
                        RoomPropertyFeeYear.deleted_at.is_(None),
                    )
                    .order_by(RoomPropertyFeeYear.billing_year.desc())
                )
            ).all()
        )
        items = [self._property_fee_year_data(row) for row in rows]
        return RoomPropertyFeeYearsData(
            room_id=room_id,
            items=items,
            total=len(items),
        )

    async def list_room_communications(
        self,
        *,
        actor: BuildingActorScope,
        room_id: UUID,
    ) -> RoomCommunicationLogListData:
        """按时间倒序返回该户全部有效沟通记录。"""

        await self._scoped_room(actor=actor, room_id=room_id)
        rows = list(
            (
                await self.session.scalars(
                    select(RoomCommunicationLog)
                    .where(
                        RoomCommunicationLog.tenant_id == actor.tenant_id,
                        RoomCommunicationLog.community_id == actor.community_id,
                        RoomCommunicationLog.room_id == room_id,
                        RoomCommunicationLog.deleted_at.is_(None),
                    )
                    .order_by(
                        RoomCommunicationLog.occurred_at.desc(),
                        RoomCommunicationLog.created_at.desc(),
                    )
                )
            ).all()
        )
        items = [self._communication_log_data(row) for row in rows]
        return RoomCommunicationLogListData(
            room_id=room_id,
            items=items,
            total=len(items),
        )

    async def create_room_communication_log(
        self,
        *,
        actor: BuildingActorScope,
        room_id: UUID,
        payload: CreateRoomCommunicationLogRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoomCommunicationLogData:
        """新增一条沟通记录：独立落库，不触碰 rooms.owner_voice。

        操作人姓名从 user_profiles.nickname 取；取不到时落「物业」，保证记录可读。
        """

        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await self._locked_room(session, actor=actor, room_id=room_id)
            operator_name = (
                await session.scalar(
                    select(UserProfile.nickname).where(UserProfile.id == actor.user_id)
                )
            ) or "物业"
            log = RoomCommunicationLog(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=room.id,
                content=payload.content,
                operator_member_id=actor.member_id,
                operator_name=operator_name,
                occurred_at=payload.occurred_at or current_time.date(),
            )
            session.add(log)
            await session.flush()
            return GovernedActionOutcome(after=self._communication_log_data(log))

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="room.communication.create",
                idempotency_key=idempotency_key,
                request_fingerprint=build_room_communication_fingerprint(payload),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return RoomCommunicationLogData.model_validate(result.response_data)

    async def delete_room_communication_log(
        self,
        *,
        actor: BuildingActorScope,
        room_id: UUID,
        log_id: UUID,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoomCommunicationLogData:
        """软删一条沟通记录：保留历史可追溯，不物理删除。返回删除前的快照。"""

        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            row = await session.scalar(
                select(RoomCommunicationLog)
                .where(
                    RoomCommunicationLog.id == log_id,
                    RoomCommunicationLog.tenant_id == actor.tenant_id,
                    RoomCommunicationLog.community_id == actor.community_id,
                    RoomCommunicationLog.room_id == room_id,
                    RoomCommunicationLog.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if row is None:
                raise RoomNotFoundError("communication log not found")
            snapshot = self._communication_log_data(row)
            row.deleted_at = current_time
            await session.flush()
            return GovernedActionOutcome(after=snapshot.model_dump(mode="json"))

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="room.communication.delete",
                idempotency_key=idempotency_key,
                request_fingerprint=build_room_communication_delete_fingerprint(
                    room_id=room_id, log_id=log_id
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return RoomCommunicationLogData.model_validate(result.response_data)

    @staticmethod
    def _communication_log_data(row: RoomCommunicationLog) -> RoomCommunicationLogData:
        return RoomCommunicationLogData(
            log_id=row.id,
            room_id=row.room_id,
            content=row.content,
            operator_member_id=row.operator_member_id,
            operator_name=row.operator_name,
            occurred_at=row.occurred_at,
            created_at=row.created_at,
        )

    async def update_room_property_fee_years(
        self,
        *,
        actor: BuildingActorScope,
        room_id: UUID,
        payload: UpdateRoomPropertyFeeYearsRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoomPropertyFeeYearsData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await self._locked_room(session, actor=actor, room_id=room_id)
            existing_rows = list(
                (
                    await session.scalars(
                        select(RoomPropertyFeeYear)
                        .where(
                            RoomPropertyFeeYear.tenant_id == actor.tenant_id,
                            RoomPropertyFeeYear.community_id == actor.community_id,
                            RoomPropertyFeeYear.room_id == room.id,
                            RoomPropertyFeeYear.deleted_at.is_(None),
                        )
                        .with_for_update()
                    )
                ).all()
            )
            before = {str(row.billing_year): row.amount_cents for row in existing_rows}
            by_year = {row.billing_year: row for row in existing_rows}
            requested_years = {item.year for item in payload.years}
            for item in payload.years:
                amount_cents = money_to_cents(item.amount)
                current = by_year.get(item.year)
                if current is None:
                    session.add(
                        RoomPropertyFeeYear(
                            tenant_id=actor.tenant_id,
                            community_id=actor.community_id,
                            room_id=room.id,
                            billing_year=item.year,
                            amount_cents=amount_cents,
                        )
                    )
                    continue
                if current.amount_cents != amount_cents:
                    current.amount_cents = amount_cents
                    current.version += 1
            for year, current in by_year.items():
                if year not in requested_years:
                    current.deleted_at = current_time
                    current.version += 1
            await session.flush()
            remaining = list(
                (
                    await session.scalars(
                        select(RoomPropertyFeeYear)
                        .where(
                            RoomPropertyFeeYear.tenant_id == actor.tenant_id,
                            RoomPropertyFeeYear.community_id == actor.community_id,
                            RoomPropertyFeeYear.room_id == room.id,
                            RoomPropertyFeeYear.deleted_at.is_(None),
                        )
                        .order_by(RoomPropertyFeeYear.billing_year.desc())
                    )
                ).all()
            )
            items = [self._property_fee_year_data(row) for row in remaining]
            response_data = RoomPropertyFeeYearsData(
                room_id=room.id,
                items=items,
                total=len(items),
            ).model_dump(mode="json")
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="room_property_fee_year",
                resource_id=room.id,
                before=before,
                after={str(row.billing_year): row.amount_cents for row in remaining},
                event_type="room.property_fee_years.updated",
                event_payload={
                    "room_id": str(room.id),
                    "building_id": str(room.building_id),
                    "community_id": str(room.community_id),
                    "years": [row.billing_year for row in remaining],
                },
                reason="按自然年更新户号物业费预存",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="room.property_fee_years.update",
                idempotency_key=idempotency_key,
                request_fingerprint=build_building_action_fingerprint(
                    resource_id=room_id,
                    action="room.property_fee_years.update",
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        data = RoomPropertyFeeYearsData.model_validate(result.response_data)
        data.idempotency_replayed = result.idempotency_replayed
        return data

    async def _scoped_room(
        self,
        *,
        actor: BuildingActorScope,
        room_id: UUID,
    ) -> Room:
        room = await self.session.scalar(
            select(Room).where(
                Room.id == room_id,
                Room.tenant_id == actor.tenant_id,
                Room.community_id == actor.community_id,
                Room.deleted_at.is_(None),
                room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
            )
        )
        if room is None:
            raise RoomNotFoundError("room is unavailable in current scope")
        return room

    @staticmethod
    async def _locked_room(
        session: AsyncSession,
        *,
        actor: BuildingActorScope,
        room_id: UUID,
    ) -> Room:
        room = await session.scalar(
            select(Room)
            .where(
                Room.id == room_id,
                Room.tenant_id == actor.tenant_id,
                Room.community_id == actor.community_id,
                Room.deleted_at.is_(None),
                room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
            )
            .with_for_update()
        )
        if room is None:
            raise RoomNotFoundError("room is unavailable in current scope")
        return room

    @staticmethod
    def _property_fee_year_data(row: RoomPropertyFeeYear) -> RoomPropertyFeeYearData:
        return RoomPropertyFeeYearData(
            year_id=row.id,
            room_id=row.room_id,
            year=row.billing_year,
            amount=cents_to_money(row.amount_cents),
            version=row.version,
        )

    async def list_unit_rooms(
        self,
        *,
        actor: BuildingActorScope,
        unit_id: UUID,
        feature_scope: ResourceScope | None = None,
    ) -> UnitRoomListData:
        tenant_id = actor.tenant_id
        community_id = actor.community_id
        unit = await self.session.scalar(
            select(BuildingUnit).where(
                BuildingUnit.id == unit_id,
                BuildingUnit.tenant_id == tenant_id,
                BuildingUnit.community_id == community_id,
                BuildingUnit.deleted_at.is_(None),
                building_scope_condition(actor.resource_scope, BuildingUnit.building_id),
            )
        )
        if unit is None:
            raise RoomNotFoundError("unit is unavailable in current scope")
        rooms = list(
            (
                await self.session.scalars(
                    select(Room)
                    .where(
                        Room.unit_id == unit_id,
                        Room.building_id == unit.building_id,
                        Room.tenant_id == tenant_id,
                        Room.community_id == community_id,
                        Room.deleted_at.is_(None),
                        room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                    )
                    .order_by(
                        # floor_no 是 varchar：纯数字按数值排，字母/中文排在后面。
                        case(
                            (
                                Room.floor_no.op("~")(r"^-?[0-9]+$"),
                                Room.floor_no.cast(Integer),
                            ),
                            else_=None,
                        ).nulls_last(),
                        Room.floor_no,
                        Room.position_order,
                        Room.id,
                    )
                )
            ).all()
        )
        if not rooms:
            return UnitRoomListData(
                unit_id=unit.id,
                unit_no=unit.unit_no,
                unit_name=unit.name,
                building_id=unit.building_id,
                items=[],
                total=0,
            )
        room_ids = [room.id for room in rooms]
        owner_room_ids = set(
            (
                await self.session.scalars(
                    select(RoomSubjectBinding.room_id).where(
                        RoomSubjectBinding.tenant_id == tenant_id,
                        RoomSubjectBinding.community_id == community_id,
                        RoomSubjectBinding.room_id.in_(room_ids),
                        RoomSubjectBinding.relation_type.in_(["primary_owner", "co_owner"]),
                        RoomSubjectBinding.status == "active",
                        RoomSubjectBinding.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        current_date = actor.business_date
        annual_bills = list(
            (
                await self.session.scalars(
                    select(PropertyFeeBill).where(
                        PropertyFeeBill.tenant_id == tenant_id,
                        PropertyFeeBill.community_id == community_id,
                        PropertyFeeBill.room_id.in_(room_ids),
                        PropertyFeeBill.billing_year == current_date.year,
                        PropertyFeeBill.status != "void",
                    )
                )
            ).all()
        )
        bills_by_room: dict[UUID, list[PropertyFeeBill]] = {}
        for bill in annual_bills:
            bills_by_room.setdefault(bill.room_id, []).append(bill)
        feature_rows_by_room: dict[UUID, list[RoomFeatureRecord]] = {}
        if feature_scope is not None:
            feature_room_ids = [
                room.id
                for room in rooms
                if feature_scope.allows_room(
                    building_id=room.building_id,
                    room_id=room.id,
                )
            ]
            grid_feature_codes = [
                code for code, definition in ROOM_FEATURE_BY_CODE.items() if definition.grid_visible
            ]
            if feature_room_ids:
                feature_rows = list(
                    (
                        await self.session.scalars(
                            select(RoomFeatureRecord).where(
                                RoomFeatureRecord.tenant_id == tenant_id,
                                RoomFeatureRecord.community_id == community_id,
                                RoomFeatureRecord.room_id.in_(feature_room_ids),
                                RoomFeatureRecord.presence_state == "present",
                                RoomFeatureRecord.feature_code.in_(grid_feature_codes),
                            )
                        )
                    ).all()
                )
                for feature in feature_rows:
                    feature_rows_by_room.setdefault(feature.room_id, []).append(feature)

        def room_feature_summary(
            room: Room,
        ) -> tuple[list[RoomFeatureGridSummaryItem] | None, int]:
            if feature_scope is None or not feature_scope.allows_room(
                building_id=room.building_id,
                room_id=room.id,
            ):
                return None, 0
            records = sorted(
                feature_rows_by_room.get(room.id, []),
                key=lambda feature: ROOM_FEATURE_BY_CODE[feature.feature_code].display_order,
            )
            items: list[RoomFeatureGridSummaryItem] = []
            for record in records:
                definition = ROOM_FEATURE_BY_CODE[record.feature_code]
                items.append(
                    RoomFeatureGridSummaryItem(
                        code=definition.code,
                        label=definition.label,
                        quantity=record.quantity,
                        unit=definition.unit,
                    )
                )
            return items, 0

        summaries = {room.id: room_feature_summary(room) for room in rooms}
        billing_by_room = {
            room.id: self._summarize_room_billing(
                bills=bills_by_room.get(room.id, []),
                today=current_date,
            )
            for room in rooms
        }
        return UnitRoomListData(
            unit_id=unit.id,
            unit_no=unit.unit_no,
            unit_name=unit.name,
            building_id=unit.building_id,
            items=[
                RoomGridItemData(
                    room_id=room.id,
                    floor_no=room.floor_no,
                    room_no=room.room_no,
                    display_name=room.display_name,
                    status=room.status,
                    living_status=room.living_status,
                    owner_registration_status=(
                        "registered" if room.id in owner_room_ids else "not_registered"
                    ),
                    billing_year=current_date.year,
                    billing_status=billing_by_room[room.id][0],
                    is_overdue=billing_by_room[room.id][1],
                    customer_type=room.customer_type,
                    customer_nature_score=room.customer_nature_score,
                    feature_summary=summaries[room.id][0],
                    feature_extra_count=summaries[room.id][1],
                    version=room.version,
                )
                for room in rooms
            ],
            total=len(rooms),
        )

    async def update_room(
        self,
        *,
        actor: BuildingActorScope,
        room_id: UUID,
        payload: UpdateRoomRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoomDetailData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await session.scalar(
                select(Room)
                .where(
                    Room.id == room_id,
                    Room.tenant_id == actor.tenant_id,
                    Room.community_id == actor.community_id,
                    Room.deleted_at.is_(None),
                    room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                )
                .with_for_update()
            )
            if room is None:
                raise RoomNotFoundError("room is unavailable in current scope")
            building = await session.scalar(
                select(Building).where(
                    Building.id == room.building_id,
                    Building.tenant_id == actor.tenant_id,
                    Building.community_id == actor.community_id,
                    Building.deleted_at.is_(None),
                )
            )
            unit = await session.scalar(
                select(BuildingUnit).where(
                    BuildingUnit.id == room.unit_id,
                    BuildingUnit.building_id == room.building_id,
                    BuildingUnit.tenant_id == actor.tenant_id,
                    BuildingUnit.community_id == actor.community_id,
                    BuildingUnit.deleted_at.is_(None),
                )
            )
            if building is None or unit is None:
                raise RoomNotFoundError("room parent structure is unavailable")
            self._assert_version(room.version, payload.version)
            if building.status != "active":
                raise BuildingStateConflictError(
                    f"room cannot be edited while building is {building.status}"
                )
            before = self._room_audit_snapshot(room)
            changed = payload.model_fields_set - {"version"}
            if "room_no" in changed and payload.room_no is not None:
                duplicate = await session.scalar(
                    select(Room.id).where(
                        Room.unit_id == room.unit_id,
                        Room.floor_no == room.floor_no,
                        Room.room_no == payload.room_no,
                        Room.id != room.id,
                        Room.deleted_at.is_(None),
                    )
                )
                if duplicate is not None:
                    raise RoomDuplicateError("room number already exists on current floor")
                room.room_no = payload.room_no
                # 改房号时：用户没显式给 display_name 才按新号自动拼，否则保留自定义值。
                if "display_name" not in changed:
                    room.display_name = room_display_name(room.floor_no, payload.room_no)
            if "display_name" in changed and payload.display_name is not None:
                room.display_name = payload.display_name
            if "area_sqm" in changed:
                room.area_sqm = payload.area_sqm
            if "living_status" in changed and payload.living_status is not None:
                room.living_status = payload.living_status
            if "room_tags" in changed and payload.room_tags is not None:
                room.room_tags = payload.room_tags
            if "usage_purpose" in changed and payload.usage_purpose is not None:
                room.usage_purpose = payload.usage_purpose
            if "customer_nature_score" in changed:
                room.customer_nature_score = payload.customer_nature_score
            if "customer_type" in changed:
                room.customer_type = payload.customer_type
            if "property_fee_mode" in changed and payload.property_fee_mode is not None:
                room.property_fee_mode = payload.property_fee_mode
            if "property_fee_months" in changed and payload.property_fee_months is not None:
                room.property_fee_months = payload.property_fee_months
            if (
                "property_fee_monthly_fee" in changed
                and payload.property_fee_monthly_fee is not None
            ):
                room.property_fee_monthly_fee_cents = money_to_cents(
                    payload.property_fee_monthly_fee
                )
            if "property_fee_period_start" in changed:
                room.property_fee_period_start = payload.property_fee_period_start
            if "property_fee_period_end" in changed:
                room.property_fee_period_end = payload.property_fee_period_end
            if "move_in_date" in changed:
                room.move_in_date = payload.move_in_date
            if "resident_count" in changed:
                room.resident_count = payload.resident_count
            if "owner_voice" in changed and payload.owner_voice is not None:
                room.owner_voice = payload.owner_voice
            room.version += 1
            await session.flush()
            detail = self._room_detail(room=room, building=building, unit=unit)
            response_data = detail.model_dump(mode="json")
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="room",
                resource_id=room.id,
                before=before,
                after=self._room_audit_snapshot(room),
                event_type="room.updated",
                event_payload={
                    "room_id": str(room.id),
                    "building_id": str(room.building_id),
                    "community_id": str(room.community_id),
                    "version": room.version,
                },
                reason="修改户号业务属性",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="room.update",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_building_action_fingerprint(
                        resource_id=room_id,
                        action="room.update",
                        payload=payload.model_dump(mode="json", exclude_unset=True),
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            constraint_name = getattr(error.orig, "constraint_name", None)
            if constraint_name == "uq_rooms_unit_floor_number_active":
                raise RoomDuplicateError("room number already exists on current floor") from error
            raise
        return RoomDetailData.model_validate(result.response_data)

    async def add_unit(
        self,
        *,
        actor: BuildingActorScope,
        building_id: UUID,
        payload: CreateBuildingUnitRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> BuildingUnitMutationData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            building = await self._locked_building(session, actor=actor, building_id=building_id)
            self._assert_version(building.version, payload.version)
            if building.status != "active":
                raise BuildingStateConflictError(
                    f"building cannot gain a unit from status {building.status}"
                )
            unit_rows = list(
                (
                    await session.scalars(
                        select(BuildingUnit)
                        .where(
                            BuildingUnit.building_id == building.id,
                            BuildingUnit.tenant_id == actor.tenant_id,
                            BuildingUnit.community_id == actor.community_id,
                            BuildingUnit.deleted_at.is_(None),
                        )
                        .order_by(BuildingUnit.unit_no)
                    )
                ).all()
            )
            plan = plan_additional_unit(
                building_name=building.name,
                start_floor=building.start_floor,
                highest_floor=building.highest_floor,
                rooms_per_floor=building.rooms_per_floor,
                generation_config=dict(building.generation_config),
                existing_units=[(unit.unit_no, unit.name) for unit in unit_rows],
                name=payload.name,
            )
            unit_id = uuid4()
            session.add(
                BuildingUnit(
                    id=unit_id,
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    building_id=building.id,
                    unit_no=plan.unit_no,
                    name=plan.name,
                    sort_order=plan.unit_no,
                    status="active",
                )
            )
            await session.flush()
            session.add_all(
                [
                    BuildingFloor(
                        id=uuid4(),
                        tenant_id=actor.tenant_id,
                        community_id=actor.community_id,
                        building_id=building.id,
                        unit_id=unit_id,
                        floor_no=floor.floor_no,
                        floor_label=floor.floor_label,
                        usage=floor.usage,
                        sort_order=index,
                        status="active",
                    )
                    for index, floor in enumerate(plan.generated.floors, start=1)
                ]
            )
            session.add_all(
                [
                    Room(
                        id=uuid4(),
                        tenant_id=actor.tenant_id,
                        community_id=actor.community_id,
                        building_id=building.id,
                        unit_id=unit_id,
                        floor_no=room.floor_no,
                        room_no=room.room_no,
                        display_name=room.display_name,
                        position_order=room.position_order,
                        status="active",
                    )
                    for room in plan.generated.rooms
                ]
            )
            before = {
                "unit_count": building.unit_count,
                "version": building.version,
            }
            building.unit_count = len(unit_rows) + 1
            building.generation_config = plan.generation_config
            building.version += 1
            await session.flush()
            response_data = {
                "building_id": str(building.id),
                "unit_id": str(unit_id),
                "unit_no": plan.unit_no,
                "name": plan.name,
                "version": building.version,
            }
            return GovernedActionOutcome(
                response_status=201,
                response_data=response_data,
                resource_type="building_unit",
                resource_id=unit_id,
                before=before,
                after={
                    "unit_count": building.unit_count,
                    "unit_no": plan.unit_no,
                    "name": plan.name,
                    "version": building.version,
                },
                event_type="building.unit_created",
                event_payload={
                    "building_id": str(building.id),
                    "unit_id": str(unit_id),
                    "community_id": str(building.community_id),
                    "version": building.version,
                },
                reason="补一个单元",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="building.unit.create",
                idempotency_key=idempotency_key,
                request_fingerprint=build_building_action_fingerprint(
                    resource_id=building_id,
                    action="building.unit.create",
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return BuildingUnitMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def rename_unit(
        self,
        *,
        actor: BuildingActorScope,
        unit_id: UUID,
        payload: UpdateBuildingUnitRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> BuildingUnitMutationData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            unit = await self._locked_unit(session, actor=actor, unit_id=unit_id)
            building = await self._locked_building(
                session, actor=actor, building_id=unit.building_id
            )
            self._assert_version(building.version, payload.version)
            if building.status != "active":
                raise BuildingStateConflictError(
                    f"unit cannot be renamed while building is {building.status}"
                )
            duplicate = await session.scalar(
                select(BuildingUnit.id).where(
                    BuildingUnit.building_id == building.id,
                    BuildingUnit.name == payload.name,
                    BuildingUnit.id != unit.id,
                    BuildingUnit.deleted_at.is_(None),
                )
            )
            if duplicate is not None:
                raise UnitNameConflictError("unit name already exists in building")
            before = {"name": unit.name, "unit_no": unit.unit_no, "version": building.version}
            unit.name = payload.name
            unit.version += 1
            building.generation_config = renamed_generation_config(
                dict(building.generation_config),
                unit_no=unit.unit_no,
                name=payload.name,
            )
            building.version += 1
            await session.flush()
            response_data = {
                "building_id": str(building.id),
                "unit_id": str(unit.id),
                "unit_no": unit.unit_no,
                "name": unit.name,
                "version": building.version,
            }
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="building_unit",
                resource_id=unit.id,
                before=before,
                after={"name": unit.name, "unit_no": unit.unit_no, "version": building.version},
                event_type="building.unit_renamed",
                event_payload={
                    "building_id": str(building.id),
                    "unit_id": str(unit.id),
                    "community_id": str(building.community_id),
                    "version": building.version,
                },
                reason="修改单元名称",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="building.unit.rename",
                idempotency_key=idempotency_key,
                request_fingerprint=build_building_action_fingerprint(
                    resource_id=unit_id,
                    action="building.unit.rename",
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return BuildingUnitMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def add_room(
        self,
        *,
        actor: BuildingActorScope,
        unit_id: UUID,
        payload: CreateUnitRoomRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> CreatedRoomData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            unit = await self._locked_unit(session, actor=actor, unit_id=unit_id)
            building = await self._locked_building(
                session, actor=actor, building_id=unit.building_id
            )
            self._assert_version(building.version, payload.version)
            if building.status != "active":
                raise BuildingStateConflictError(
                    f"room cannot be added while building is {building.status}"
                )
            floor = await session.scalar(
                select(BuildingFloor).where(
                    BuildingFloor.unit_id == unit.id,
                    BuildingFloor.floor_no == payload.floor_no,
                    BuildingFloor.tenant_id == actor.tenant_id,
                    BuildingFloor.community_id == actor.community_id,
                    BuildingFloor.deleted_at.is_(None),
                )
            )
            if floor is None:
                raise FloorNotFoundError("floor does not exist on this unit")
            room_no = normalize_manual_room_number(payload.floor_no, payload.room_no)
            duplicate = await session.scalar(
                select(Room.id).where(
                    Room.unit_id == unit.id,
                    Room.floor_no == payload.floor_no,
                    Room.room_no == room_no,
                    Room.deleted_at.is_(None),
                )
            )
            if duplicate is not None:
                raise RoomDuplicateError("room number already exists on current floor")
            used_positions = set(
                (
                    await session.scalars(
                        select(Room.position_order).where(
                            Room.unit_id == unit.id,
                            Room.floor_no == payload.floor_no,
                            Room.deleted_at.is_(None),
                        )
                    )
                ).all()
            )
            position_order = next(
                (position for position in range(1, 51) if position not in used_positions),
                None,
            )
            if position_order is None:
                raise RoomCapacityError("floor already has 50 rooms")
            room_id = uuid4()
            display_name = room_display_name(payload.floor_no, room_no)
            session.add(
                Room(
                    id=room_id,
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    building_id=building.id,
                    unit_id=unit.id,
                    floor_no=payload.floor_no,
                    room_no=room_no,
                    display_name=display_name,
                    position_order=position_order,
                    status="active",
                )
            )
            building.version += 1
            await session.flush()
            response_data = {
                "room_id": str(room_id),
                "building_id": str(building.id),
                "unit_id": str(unit.id),
                "floor_no": payload.floor_no,
                "room_no": room_no,
                "display_name": display_name,
                "building_version": building.version,
            }
            return GovernedActionOutcome(
                response_status=201,
                response_data=response_data,
                resource_type="room",
                resource_id=room_id,
                before={"version": payload.version},
                after={
                    "room_no": room_no,
                    "display_name": display_name,
                    "version": building.version,
                },
                event_type="room.created",
                event_payload={
                    "room_id": str(room_id),
                    "building_id": str(building.id),
                    "unit_id": str(unit.id),
                    "community_id": str(building.community_id),
                    "version": building.version,
                },
                reason="补一个户号",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="room.create",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_building_action_fingerprint(
                        resource_id=unit_id,
                        action="room.create",
                        payload=payload.model_dump(mode="json"),
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            constraint_name = getattr(error.orig, "constraint_name", None)
            if constraint_name == "uq_rooms_unit_floor_number_active":
                raise RoomDuplicateError("room number already exists on current floor") from error
            raise
        return CreatedRoomData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def delete_room(
        self,
        *,
        actor: BuildingActorScope,
        room_id: UUID,
        payload: DeleteRoomRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoomDeletedData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await session.scalar(
                select(Room)
                .where(
                    Room.id == room_id,
                    Room.tenant_id == actor.tenant_id,
                    Room.community_id == actor.community_id,
                    Room.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if room is None:
                raise RoomNotFoundError("room does not exist in current community")
            self._assert_version(room.version, payload.version)
            building = await self._locked_building(
                session, actor=actor, building_id=room.building_id
            )
            if building.status != "active":
                raise BuildingStateConflictError(
                    f"room cannot be deleted while building is {building.status}"
                )
            dependency_labels = await self._room_dependency_labels(session, room=room)
            if dependency_labels:
                raise RoomHasDependenciesError("、".join(dependency_labels))
            before = {
                "room_no": room.room_no,
                "display_name": room.display_name,
                "version": room.version,
            }
            building.version += 1
            await session.delete(room)
            await session.flush()
            response_data = {
                "room_id": str(room_id),
                "building_id": str(building.id),
                "unit_id": str(room.unit_id),
                "building_version": building.version,
            }
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="room",
                resource_id=room_id,
                before=before,
                after={"deleted": True, "building_version": building.version},
                event_type="room.deleted",
                event_payload={
                    "room_id": str(room_id),
                    "building_id": str(building.id),
                    "unit_id": str(room.unit_id),
                    "community_id": str(actor.community_id),
                    "version": building.version,
                },
                reason="删除户号",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="room.delete",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_building_action_fingerprint(
                        resource_id=room_id,
                        action="room.delete",
                        payload=payload.model_dump(mode="json"),
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            raise RoomHasDependenciesError("户号仍有关联数据") from error
        return RoomDeletedData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    @staticmethod
    async def _room_dependency_labels(session: AsyncSession, *, room: Room) -> list[str]:
        checks: tuple[tuple[str, object], ...] = (
            (
                "物业费账单",
                select(PropertyFeeBill.id)
                .where(
                    PropertyFeeBill.room_id == room.id,
                    PropertyFeeBill.tenant_id == room.tenant_id,
                )
                .limit(1),
            ),
            (
                "业主或租户",
                select(RoomSubjectBinding.id)
                .where(
                    RoomSubjectBinding.room_id == room.id,
                    RoomSubjectBinding.tenant_id == room.tenant_id,
                )
                .limit(1),
            ),
            (
                "车辆绑定",
                select(RoomVehicleBinding.id)
                .where(
                    RoomVehicleBinding.room_id == room.id,
                    RoomVehicleBinding.tenant_id == room.tenant_id,
                )
                .limit(1),
            ),
            (
                "户号特征",
                select(RoomFeatureRecord.id)
                .where(
                    RoomFeatureRecord.room_id == room.id,
                    RoomFeatureRecord.tenant_id == room.tenant_id,
                )
                .limit(1),
            ),
            (
                "水电表",
                select(UtilityMeter.id)
                .where(
                    UtilityMeter.room_id == room.id,
                    UtilityMeter.tenant_id == room.tenant_id,
                )
                .limit(1),
            ),
            (
                "物业费预存",
                select(RoomPropertyFeeYear.id)
                .where(
                    RoomPropertyFeeYear.room_id == room.id,
                    RoomPropertyFeeYear.tenant_id == room.tenant_id,
                )
                .limit(1),
            ),
        )
        labels: list[str] = []
        for label, statement in checks:
            if await session.scalar(statement) is not None:
                labels.append(label)
        return labels

    @staticmethod
    async def _locked_unit(
        session: AsyncSession,
        *,
        actor: BuildingActorScope,
        unit_id: UUID,
    ) -> BuildingUnit:
        unit = await session.scalar(
            select(BuildingUnit)
            .where(
                BuildingUnit.id == unit_id,
                BuildingUnit.tenant_id == actor.tenant_id,
                BuildingUnit.community_id == actor.community_id,
                BuildingUnit.deleted_at.is_(None),
                building_scope_condition(
                    actor.resource_scope,
                    BuildingUnit.building_id,
                    require_full=True,
                ),
            )
            .with_for_update()
        )
        if unit is None:
            raise UnitNotFoundError("unit is unavailable in current scope")
        return unit

    @staticmethod
    async def _locked_building(
        session: AsyncSession,
        *,
        actor: BuildingActorScope,
        building_id: UUID,
    ) -> Building:
        building = await session.scalar(
            select(Building)
            .where(
                Building.id == building_id,
                Building.tenant_id == actor.tenant_id,
                Building.community_id == actor.community_id,
                Building.deleted_at.is_(None),
                building_scope_condition(actor.resource_scope, Building.id, require_full=True),
            )
            .with_for_update()
        )
        if building is None:
            raise BuildingNotFoundError("building is unavailable in current scope")
        return building

    @staticmethod
    def _assert_version(current: int, expected: int) -> None:
        if current != expected:
            raise GovernedVersionConflictError(
                f"expected version {expected}, current version is {current}"
            )

    @staticmethod
    def _building_mutation_response(building: Building) -> dict[str, str | int]:
        return {
            "building_id": str(building.id),
            "name": building.name,
            "status": building.status,
            "version": building.version,
        }

    @staticmethod
    def _room_detail(
        *,
        room: Room,
        building: Building,
        unit: BuildingUnit,
    ) -> RoomDetailData:
        return RoomDetailData(
            room_id=room.id,
            tenant_id=room.tenant_id,
            community_id=room.community_id,
            building_id=room.building_id,
            building_name=building.name,
            unit_id=room.unit_id,
            unit_no=unit.unit_no,
            unit_name=unit.name,
            floor_no=room.floor_no,
            room_no=room.room_no,
            display_name=room.display_name,
            status=room.status,
            version=room.version,
            area_sqm=room.area_sqm,
            living_status=room.living_status,
            room_tags=list(room.room_tags),
            usage_purpose=room.usage_purpose,
            customer_nature_score=room.customer_nature_score,
            customer_type=room.customer_type,
            property_fee_mode=room.property_fee_mode,
            property_fee_months=room.property_fee_months,
            property_fee_monthly_fee=cents_to_money(room.property_fee_monthly_fee_cents),
            property_fee_period_start=room.property_fee_period_start,
            property_fee_period_end=room.property_fee_period_end,
            move_in_date=room.move_in_date,
            resident_count=room.resident_count,
            owner_voice=room.owner_voice,
        )

    @staticmethod
    def _room_audit_snapshot(room: Room) -> dict[str, str | int | list[str] | None]:
        return {
            "room_no": room.room_no,
            "display_name": room.display_name,
            "area_sqm": str(room.area_sqm) if room.area_sqm is not None else None,
            "living_status": room.living_status,
            "room_tags": list(room.room_tags),
            "usage_purpose": room.usage_purpose,
            "customer_nature_score": room.customer_nature_score,
            "customer_type": room.customer_type,
            "property_fee_mode": room.property_fee_mode,
            "property_fee_months": room.property_fee_months,
            "property_fee_monthly_fee": str(cents_to_money(room.property_fee_monthly_fee_cents)),
            "property_fee_period_start": (
                room.property_fee_period_start.isoformat()
                if room.property_fee_period_start
                else None
            ),
            "property_fee_period_end": (
                room.property_fee_period_end.isoformat() if room.property_fee_period_end else None
            ),
            "move_in_date": room.move_in_date.isoformat() if room.move_in_date else None,
            "resident_count": room.resident_count,
            "owner_voice": room.owner_voice,
            "status": room.status,
            "version": room.version,
        }

    @staticmethod
    def _room_billing_status(
        *,
        bill: PropertyFeeBill | None,
        today: date,
    ) -> str:
        if bill is None or bill.status == "void":
            return "not_created"
        settlement = property_settlement_status(
            stored_status=bill.status,
            amount_payable_cents=bill.amount_payable_cents,
            amount_paid_cents=bill.amount_paid_cents,
        )
        if settlement == "issued":
            return "unpaid"
        return settlement

    @staticmethod
    def _room_bill_is_overdue(*, bill: PropertyFeeBill, today: date) -> bool:
        return property_bill_is_overdue(
            stored_status=bill.status,
            due_date=bill.due_date,
            amount_payable_cents=bill.amount_payable_cents,
            amount_paid_cents=bill.amount_paid_cents,
            today=today,
        )

    @classmethod
    def _summarize_room_billing(
        cls,
        *,
        bills: list[PropertyFeeBill],
        today: date,
    ) -> tuple[str, bool]:
        active = [bill for bill in bills if bill.status != "void"]
        if not active:
            return "not_created", False
        statuses = [cls._room_billing_status(bill=bill, today=today) for bill in active]
        overdue = any(cls._room_bill_is_overdue(bill=bill, today=today) for bill in active)
        if "partially_paid" in statuses:
            return "partially_paid", overdue
        if "unpaid" in statuses:
            return "unpaid", overdue
        return "paid", overdue
