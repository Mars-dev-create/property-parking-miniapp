from calendar import monthrange
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Date, and_, case, cast, exists, false, func, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.domains.billing.service import cents_to_money
from app.domains.organization.resource_scope import ResourceScope
from app.domains.people.security import SubjectDataProtector
from app.domains.room_features.catalog import ROOM_FEATURE_CATALOG, room_feature_definition
from app.domains.statistics.excel import MAX_EXPORT_ROWS
from app.domains.statistics.schemas import (
    AnnualParkingFeeExportRow,
    OccupancyStatisticsData,
    OwnerExportRow,
    ParkingFeeStatisticsCard,
    ParkingOccupancyStatistics,
    ParkingSpaceExportRow,
    ParkingStatisticsCard,
    ParkingStatisticsDetailData,
    PropertyFeeArrearsData,
    PropertyFeeArrearsItem,
    PropertyFeeArrearsRow,
    PropertyFeeArrearsSummary,
    PropertyFeeBuildingBreakdown,
    PropertyFeePaidRow,
    PropertyFeeStatisticsCard,
    PropertyFeeStatisticsDetailData,
    PropertyFeeStatisticsDetailItem,
    PropertyFeeTrendPoint,
    PropertyFeeTrendsData,
    ResidentExportRow,
    RoomExportRow,
    RoomStatisticsDetailData,
    RoomUtilityExportRow,
    RoomUtilityTrendPoint,
    RoomUtilityTrendsData,
    ShopExportRow,
    ShopFeeArrearsData,
    ShopFeeArrearsItem,
    ShopFeeArrearsRow,
    ShopFeeArrearsSummary,
    ShopFeePaidRow,
    ShopFeeStatisticsCard,
    ShopFeeStatisticsDetailData,
    ShopFeeStatisticsDetailItem,
    ShopFeeTrendPoint,
    ShopFeeTrendsData,
    ShopOccupancyStatistics,
    ShopStatisticsCard,
    ShopStatisticsDetailData,
    ShopUtilityExportRow,
    StatisticsDashboardData,
    StatisticsDataType,
    StatisticsExportKey,
    StatisticsFilterOptionsData,
    StatisticsNamedOption,
    StatisticsOverviewData,
    StatisticsPaymentAnalysisBucket,
    StatisticsPaymentAnalysisData,
    StatisticsPaymentType,
    StatisticsRoomFeatureMetricData,
    StatisticsRoomFeatureRoomData,
    StatisticsRoomFeatureRoomListData,
    StatisticsRoomFeaturesSection,
    StatisticsRoomGroupRoomData,
    StatisticsRoomGroupRoomListData,
    StatisticsSummaryData,
    StatisticsTrendItem,
    StatisticsTrendsData,
    StatisticsTrendSeries,
    StructureDashboardCard,
    StructureStatisticsCard,
    UnassignedParkingUtilityExportRow,
    UtilityMonthlyTrendPoint,
    UtilityMonthlyTrendsData,
    UtilityStatisticsCard,
    UtilityStatisticsDetailData,
    UtilityStatisticsDetailItem,
    VehicleExportRow,
)
from app.domains.vehicles.security import VehicleDataProtector
from app.models.billing import ParkingFeeBill, PropertyFeeBill, ShopFeeBill
from app.models.buildings import Building, BuildingUnit, Room
from app.models.parking import ParkingLedger, ParkingSpace, ParkingSubjectBinding
from app.models.people import RoomSubjectBinding, Subject, SubjectContact
from app.models.room_features import RoomFeatureRecord
from app.models.shops import Shop
from app.models.statistics_snapshots import StatisticsMonthlySnapshot
from app.models.utilities import UtilityRecord
from app.models.vehicles import RoomVehicleBinding, Vehicle


def _subject_display_name(subject: Subject) -> str:
    return subject.individual_name or subject.organization_name or "未命名主体"


def _legacy_floor_number(label: str) -> int:
    digits = "".join(ch for ch in str(label) if ch.isdigit() or ch == "-")
    try:
        return int(digits)
    except ValueError:
        return 0


@dataclass(frozen=True)
class StatisticsActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope
    business_date: date | None = None


class PostgresStatisticsRepository:
    def __init__(
        self,
        session: AsyncSession,
        person_protector: SubjectDataProtector | None = None,
        vehicle_protector: VehicleDataProtector | None = None,
    ) -> None:
        self.session = session
        self.person_protector = person_protector
        self.vehicle_protector = vehicle_protector

    async def get_summary(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        include_property_fee: bool,
        include_shop: bool = False,
        include_parking: bool = False,
        today: date | None = None,
    ) -> StatisticsSummaryData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )

        structure = (
            await self.session.execute(
                select(
                    func.count(func.distinct(Room.building_id)),
                    func.count(
                        func.distinct(case((Building.status == "active", Building.id), else_=None))
                    ),
                    func.count(Room.id),
                )
                .join(
                    Building,
                    (Building.id == Room.building_id)
                    & (Building.tenant_id == Room.tenant_id)
                    & (Building.community_id == Room.community_id),
                )
                .where(
                    Room.id.in_(allowed_room_ids),
                    Building.deleted_at.is_(None),
                )
            )
        ).one()
        cards: list[
            StructureStatisticsCard
            | PropertyFeeStatisticsCard
            | ShopStatisticsCard
            | ShopFeeStatisticsCard
            | ParkingStatisticsCard
            | ParkingFeeStatisticsCard
        ] = [
            StructureStatisticsCard(
                total_buildings=structure[0] or 0,
                active_buildings=structure[1] or 0,
                total_rooms=structure[2] or 0,
            )
        ]
        if include_property_fee:
            cards.append(
                await self._get_property_fee_card(
                    actor=actor,
                    year=year,
                    month=None,
                    resolved_on=resolved_on,
                    allowed_room_ids=allowed_room_ids,
                )
            )
        if include_shop:
            allowed_shop_ids = self._allowed_shop_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
            shop_card, shop_fee_card = await self._get_shop_statistics_cards(
                actor=actor,
                year=year,
                month=None,
                resolved_on=resolved_on,
                allowed_shop_ids=allowed_shop_ids,
            )
            cards.extend((shop_card, shop_fee_card))
        if include_parking:
            allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
            parking_card, parking_fee_card = await self._get_parking_statistics_cards(
                actor=actor,
                year=year,
                resolved_on=resolved_on,
                allowed_parking_space_ids=allowed_parking_space_ids,
            )
            cards.extend((parking_card, parking_fee_card))
        return StatisticsSummaryData(year=year, cards=cards)

    async def get_filter_options(
        self,
        *,
        actor: StatisticsActorScope,
        include_full_statistics: bool,
        include_shop: bool,
        include_parking: bool,
        available_export_keys: list[StatisticsExportKey],
        today: date | None = None,
    ) -> StatisticsFilterOptionsData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        building_rows = (
            await self.session.execute(
                select(Building.id, Building.name)
                .join(
                    Room,
                    (Room.building_id == Building.id)
                    & (Room.tenant_id == Building.tenant_id)
                    & (Room.community_id == Building.community_id),
                )
                .where(
                    Building.tenant_id == actor.tenant_id,
                    Building.community_id == actor.community_id,
                    Building.deleted_at.is_(None),
                    Room.id.in_(allowed_room_ids),
                )
                .distinct()
                .order_by(Building.name, Building.id)
            )
        ).all()

        years = {datetime.now(UTC).year}
        data_types: list[StatisticsDataType] = ["all", "structure"]
        if include_full_statistics:
            data_types.extend(("property_fee", "utilities"))
            years.update(
                int(value)
                for value in (
                    await self.session.execute(
                        select(PropertyFeeBill.billing_year).where(
                            PropertyFeeBill.tenant_id == actor.tenant_id,
                            PropertyFeeBill.community_id == actor.community_id,
                            PropertyFeeBill.room_id.in_(allowed_room_ids),
                            PropertyFeeBill.status != "void",
                        )
                    )
                ).scalars()
            )
            years.update(
                int(value)
                for value in (
                    await self.session.execute(
                        select(UtilityRecord.billing_year).where(
                            UtilityRecord.tenant_id == actor.tenant_id,
                            UtilityRecord.community_id == actor.community_id,
                            UtilityRecord.room_id.in_(allowed_room_ids),
                            UtilityRecord.reading_status == "issued",
                        )
                    )
                ).scalars()
            )

        parking_ledgers: list[StatisticsNamedOption] = []
        if include_shop:
            data_types.extend(("shop", "shop_fee"))
            allowed_shop_ids = self._allowed_shop_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
            years.update(
                int(value)
                for value in (
                    await self.session.execute(
                        select(ShopFeeBill.billing_year).where(
                            ShopFeeBill.tenant_id == actor.tenant_id,
                            ShopFeeBill.community_id == actor.community_id,
                            ShopFeeBill.shop_id.in_(allowed_shop_ids),
                            ShopFeeBill.status != "void",
                        )
                    )
                ).scalars()
            )
            years.update(
                int(value)
                for value in (
                    await self.session.execute(
                        select(UtilityRecord.billing_year).where(
                            UtilityRecord.tenant_id == actor.tenant_id,
                            UtilityRecord.community_id == actor.community_id,
                            UtilityRecord.shop_id.in_(allowed_shop_ids),
                            UtilityRecord.reading_status == "issued",
                        )
                    )
                ).scalars()
            )

        if include_parking:
            data_types.append("parking")
            allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
            ledger_rows = (
                await self.session.execute(
                    select(ParkingLedger.id, ParkingLedger.name)
                    .join(
                        ParkingSpace,
                        (ParkingSpace.ledger_id == ParkingLedger.id)
                        & (ParkingSpace.tenant_id == ParkingLedger.tenant_id)
                        & (ParkingSpace.community_id == ParkingLedger.community_id),
                    )
                    .where(
                        ParkingLedger.tenant_id == actor.tenant_id,
                        ParkingLedger.community_id == actor.community_id,
                        ParkingLedger.deleted_at.is_(None),
                        ParkingSpace.id.in_(allowed_parking_space_ids),
                    )
                    .distinct()
                    .order_by(ParkingLedger.name, ParkingLedger.id)
                )
            ).all()
            parking_ledgers = [
                StatisticsNamedOption(id=ledger_id, label=name) for ledger_id, name in ledger_rows
            ]
            years.update(
                int(value)
                for value in (
                    await self.session.execute(
                        select(ParkingFeeBill.billing_year).where(
                            ParkingFeeBill.tenant_id == actor.tenant_id,
                            ParkingFeeBill.community_id == actor.community_id,
                            ParkingFeeBill.space_id.in_(allowed_parking_space_ids),
                            ParkingFeeBill.status != "void",
                        )
                    )
                ).scalars()
            )
            years.update(
                int(value)
                for value in (
                    await self.session.execute(
                        select(UtilityRecord.billing_year).where(
                            UtilityRecord.tenant_id == actor.tenant_id,
                            UtilityRecord.community_id == actor.community_id,
                            UtilityRecord.parking_space_id.in_(allowed_parking_space_ids),
                            UtilityRecord.reading_status == "issued",
                        )
                    )
                ).scalars()
            )

        return StatisticsFilterOptionsData(
            years=sorted(years, reverse=True),
            buildings=[
                StatisticsNamedOption(id=building_id, label=name)
                for building_id, name in building_rows
            ],
            parking_ledgers=parking_ledgers,
            data_types=data_types,
            available_export_keys=available_export_keys,
        )

    async def get_dashboard(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        month: int | None,
        data_type: StatisticsDataType,
        include_property_fee: bool,
        include_shop: bool,
        include_parking: bool,
        building_id: UUID | None = None,
        parking_ledger_id: UUID | None = None,
        today: date | None = None,
    ) -> StatisticsDashboardData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )

        allowed_shop_ids = None
        if include_shop:
            allowed_shop_ids = self._allowed_shop_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
            if building_id is not None:
                allowed_shop_ids = self._filter_shop_ids_by_building(
                    allowed_shop_ids=allowed_shop_ids,
                    building_id=building_id,
                )

        allowed_parking_space_ids = None
        if include_parking:
            allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
            if parking_ledger_id is not None:
                allowed_parking_space_ids = self._filter_parking_space_ids_by_ledger(
                    allowed_parking_space_ids=allowed_parking_space_ids,
                    parking_ledger_id=parking_ledger_id,
                )

        cards: list[
            StructureDashboardCard
            | PropertyFeeStatisticsCard
            | ShopStatisticsCard
            | ShopFeeStatisticsCard
            | ParkingStatisticsCard
            | UtilityStatisticsCard
        ] = []
        if data_type in ("all", "structure"):
            cards.append(
                await self._get_structure_dashboard_card(
                    actor=actor,
                    allowed_room_ids=allowed_room_ids,
                    resolved_on=resolved_on,
                )
            )
        if include_property_fee and data_type in ("all", "property_fee"):
            cards.append(
                await self._get_property_fee_card(
                    actor=actor,
                    year=year,
                    month=month,
                    resolved_on=resolved_on,
                    allowed_room_ids=allowed_room_ids,
                )
            )
        if (
            include_shop
            and allowed_shop_ids is not None
            and data_type in ("all", "shop", "shop_fee")
        ):
            shop_card, shop_fee_card = await self._get_shop_statistics_cards(
                actor=actor,
                year=year,
                month=month,
                resolved_on=resolved_on,
                allowed_shop_ids=allowed_shop_ids,
            )
            if data_type in ("all", "shop"):
                cards.append(shop_card)
            if data_type in ("all", "shop_fee"):
                cards.append(shop_fee_card)
        if (
            include_parking
            and allowed_parking_space_ids is not None
            and data_type in ("all", "parking")
        ):
            parking_card, _ = await self._get_parking_statistics_cards(
                actor=actor,
                year=year,
                resolved_on=resolved_on,
                allowed_parking_space_ids=allowed_parking_space_ids,
            )
            cards.append(parking_card)

        utility_trends: UtilityMonthlyTrendsData | None = None
        utility_source_labels: list[str] = []
        if include_property_fee and data_type in ("all", "utilities"):
            utility_card, utility_trends = await self._get_utility_dashboard_data(
                actor=actor,
                year=year,
                month=month,
                resolved_on=resolved_on,
                allowed_room_ids=allowed_room_ids,
                allowed_shop_ids=allowed_shop_ids,
                allowed_parking_space_ids=allowed_parking_space_ids,
            )
            cards.append(utility_card)
            if building_id is None:
                utility_source_labels.append("当前授权楼栋与商铺")
            else:
                utility_source_labels.append("所选楼栋与关联商铺")
            if include_parking:
                utility_source_labels.append(
                    "所选车位台账" if parking_ledger_id is not None else "当前授权车位台账"
                )

        return StatisticsDashboardData(
            year=year,
            selected_month=month,
            data_type=data_type,
            selected_building_id=building_id,
            selected_parking_ledger_id=parking_ledger_id,
            cards=cards,
            utility_trends=utility_trends,
            utility_source_labels=utility_source_labels,
        )

    async def get_room_feature_statistics(
        self,
        *,
        actor: StatisticsActorScope,
        building_id: UUID | None = None,
    ) -> StatisticsRoomFeaturesSection:
        """Read household features directly from the business table.

        The statistics projection table was retired; feature rows remain owned by
        the room-features domain and are filtered through the same room scope.
        """
        resolved_on = actor.business_date or datetime.now(UTC).date()
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=actor.resource_scope,
            resolved_on=resolved_on,
        )
        room_conditions = [Room.id.in_(allowed_room_ids)]
        if building_id is not None:
            room_conditions.append(Room.building_id == building_id)
        items: list[StatisticsRoomFeatureMetricData] = []
        for definition in ROOM_FEATURE_CATALOG:
            base_conditions = [
                RoomFeatureRecord.tenant_id == actor.tenant_id,
                RoomFeatureRecord.community_id == actor.community_id,
                RoomFeatureRecord.feature_code == definition.code,
                RoomFeatureRecord.room_id.in_(select(Room.id).where(*room_conditions)),
            ]
            affected_room_count = int(
                await self.session.scalar(
                    select(func.count(func.distinct(RoomFeatureRecord.room_id))).where(
                        *base_conditions,
                        RoomFeatureRecord.presence_state == "present",
                    )
                )
                or 0
            )
            verified_room_count = int(
                await self.session.scalar(
                    select(func.count(func.distinct(RoomFeatureRecord.room_id))).where(
                        *base_conditions,
                        RoomFeatureRecord.presence_state.in_(("none", "present")),
                    )
                )
                or 0
            )
            unregistered_room_count = int(
                await self.session.scalar(
                    select(func.count(func.distinct(RoomFeatureRecord.room_id))).where(
                        *base_conditions,
                        RoomFeatureRecord.presence_state == "unregistered",
                    )
                )
                or 0
            )
            object_count = (
                int(
                    await self.session.scalar(
                        select(func.coalesce(func.sum(RoomFeatureRecord.quantity), 0)).where(
                            *base_conditions,
                            RoomFeatureRecord.presence_state == "present",
                        )
                    )
                    or 0
                )
                if definition.value_kind == "quantity"
                else affected_room_count
            )
            items.append(
                StatisticsRoomFeatureMetricData(
                    code=definition.code,
                    label=definition.label,
                    value_kind=definition.value_kind,
                    unit=definition.unit,
                    state="ready" if affected_room_count else "empty",
                    affected_room_count=affected_room_count,
                    object_count=object_count,
                    verified_room_count=verified_room_count,
                    unregistered_room_count=unregistered_room_count,
                    definition=definition.definition,
                )
            )
        return StatisticsRoomFeaturesSection(items=items)

    @staticmethod
    def _cursor_condition(
        *,
        building_name: str,
        unit_sort_order: int,
        floor_no: int,
        position_order: int,
        room_id: UUID,
    ):
        return or_(
            Building.name > building_name,
            and_(Building.name == building_name, BuildingUnit.sort_order > unit_sort_order),
            and_(
                Building.name == building_name,
                BuildingUnit.sort_order == unit_sort_order,
                Room.floor_no < floor_no,
            ),
            and_(
                Building.name == building_name,
                BuildingUnit.sort_order == unit_sort_order,
                Room.floor_no == floor_no,
                Room.position_order > position_order,
            ),
            and_(
                Building.name == building_name,
                BuildingUnit.sort_order == unit_sort_order,
                Room.floor_no == floor_no,
                Room.position_order == position_order,
                Room.id > room_id,
            ),
        )

    async def room_feature_rooms(
        self,
        *,
        actor: StatisticsActorScope,
        feature_code: str,
        building_id: UUID | None,
        cursor: str | None,
        page_size: int,
        feature_scopes: tuple[ResourceScope, ...] = (),
    ) -> StatisticsRoomFeatureRoomListData:
        definition = room_feature_definition(feature_code)
        resolved_on = actor.business_date or datetime.now(UTC).date()
        allowed_room_ids = self._allowed_room_ids_for_scopes(
            actor=actor,
            scopes=(actor.resource_scope, *feature_scopes),
            resolved_on=resolved_on,
        )
        filter_signature = f"{definition.code}:{building_id or ''}"
        cursor_condition = None
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_filter = str(payload["filter"])
                cursor_condition = self._cursor_condition(
                    building_name=str(payload["building_name"]),
                    unit_sort_order=int(payload["unit_sort_order"]),
                    floor_no=int(payload["floor_no"]),
                    position_order=int(payload["position_order"]),
                    room_id=UUID(str(payload["room_id"])),
                )
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("room feature cursor is invalid") from error
            if cursor_filter != filter_signature:
                raise InvalidCursorError("room feature cursor does not match current filters")
        if definition.code == "pet":
            matching_rooms = (
                select(
                    RoomFeatureRecord.room_id.label("room_id"),
                    func.max(RoomFeatureRecord.verified_at).label("verified_at"),
                )
                .where(
                    RoomFeatureRecord.tenant_id == actor.tenant_id,
                    RoomFeatureRecord.community_id == actor.community_id,
                    RoomFeatureRecord.feature_code.in_(("pet", "pet_cat", "pet_dog", "pet_other")),
                    RoomFeatureRecord.presence_state == "present",
                    RoomFeatureRecord.room_id.in_(allowed_room_ids),
                )
                .group_by(RoomFeatureRecord.room_id)
                .subquery()
            )
            conditions = [
                Room.deleted_at.is_(None),
                BuildingUnit.deleted_at.is_(None),
                Building.deleted_at.is_(None),
            ]
            if building_id is not None:
                conditions.append(Room.building_id == building_id)
            if cursor_condition is not None:
                conditions.append(cursor_condition)
            page = list(
                (
                    await self.session.execute(
                        select(Room, BuildingUnit, Building, matching_rooms.c.verified_at)
                        .join(matching_rooms, matching_rooms.c.room_id == Room.id)
                        .join(
                            BuildingUnit,
                            and_(
                                BuildingUnit.id == Room.unit_id,
                                BuildingUnit.tenant_id == Room.tenant_id,
                                BuildingUnit.community_id == Room.community_id,
                            ),
                        )
                        .join(
                            Building,
                            and_(
                                Building.id == Room.building_id,
                                Building.tenant_id == Room.tenant_id,
                                Building.community_id == Room.community_id,
                            ),
                        )
                        .where(*conditions)
                        .order_by(
                            Building.name,
                            BuildingUnit.sort_order,
                            Room.floor_no.desc(),
                            Room.position_order,
                            Room.id,
                        )
                        .limit(page_size + 1)
                    )
                ).all()
            )
            has_more = len(page) > page_size
            rows = page[:page_size]
            next_cursor = None
            if has_more and rows:
                room, unit, building, _verified_at = rows[-1]
                next_cursor = encode_cursor(
                    {
                        "building_name": building.name,
                        "unit_sort_order": unit.sort_order,
                        "floor_no": room.floor_no,
                        "position_order": room.position_order,
                        "room_id": str(room.id),
                        "filter": filter_signature,
                    }
                )
            return StatisticsRoomFeatureRoomListData(
                feature_code=definition.code,
                feature_label=definition.label,
                value_kind=definition.value_kind,
                unit=definition.unit,
                definition=definition.definition,
                items=[
                    StatisticsRoomFeatureRoomData(
                        room_id=room.id,
                        building_id=room.building_id,
                        building_name=building.name,
                        unit_id=unit.id,
                        unit_name=unit.name,
                        room_no=room.room_no,
                        room_display_name=room.display_name,
                        floor_no=room.floor_no,
                        quantity=None,
                        flag_value=True,
                        verified_at=verified_at,
                    )
                    for room, unit, building, verified_at in rows
                ],
                next_cursor=next_cursor,
                has_more=has_more,
            )
        conditions = [
            RoomFeatureRecord.tenant_id == actor.tenant_id,
            RoomFeatureRecord.community_id == actor.community_id,
            RoomFeatureRecord.feature_code == definition.code,
            RoomFeatureRecord.presence_state == "present",
            RoomFeatureRecord.room_id.in_(allowed_room_ids),
            Room.deleted_at.is_(None),
            BuildingUnit.deleted_at.is_(None),
            Building.deleted_at.is_(None),
        ]
        if building_id is not None:
            conditions.append(Room.building_id == building_id)
        if cursor_condition is not None:
            conditions.append(cursor_condition)
        page = list(
            (
                await self.session.execute(
                    select(
                        RoomFeatureRecord,
                        Room,
                        BuildingUnit,
                        Building,
                    )
                    .join(
                        Room,
                        and_(
                            Room.id == RoomFeatureRecord.room_id,
                            Room.tenant_id == RoomFeatureRecord.tenant_id,
                            Room.community_id == RoomFeatureRecord.community_id,
                        ),
                    )
                    .join(
                        BuildingUnit,
                        and_(
                            BuildingUnit.id == Room.unit_id,
                            BuildingUnit.tenant_id == Room.tenant_id,
                            BuildingUnit.community_id == Room.community_id,
                        ),
                    )
                    .join(
                        Building,
                        and_(
                            Building.id == Room.building_id,
                            Building.tenant_id == Room.tenant_id,
                            Building.community_id == Room.community_id,
                        ),
                    )
                    .where(*conditions)
                    .order_by(
                        Building.name,
                        BuildingUnit.sort_order,
                        Room.floor_no.desc(),
                        Room.position_order,
                        Room.id,
                    )
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(page) > page_size
        rows = page[:page_size]
        next_cursor = None
        if has_more and rows:
            record, room, unit, building = rows[-1]
            next_cursor = encode_cursor(
                {
                    "building_name": building.name,
                    "unit_sort_order": unit.sort_order,
                    "floor_no": room.floor_no,
                    "position_order": room.position_order,
                    "room_id": str(room.id),
                    "filter": filter_signature,
                }
            )
        return StatisticsRoomFeatureRoomListData(
            feature_code=definition.code,
            feature_label=definition.label,
            value_kind=definition.value_kind,
            unit=definition.unit,
            definition=definition.definition,
            items=[
                StatisticsRoomFeatureRoomData(
                    room_id=room.id,
                    building_id=room.building_id,
                    building_name=building.name,
                    unit_id=unit.id,
                    unit_name=unit.name,
                    room_no=room.room_no,
                    room_display_name=room.display_name,
                    floor_no=room.floor_no,
                    quantity=record.quantity,
                    flag_value=record.flag_value,
                    verified_at=record.verified_at,
                )
                for record, room, unit, building in rows
            ],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def room_group_rooms(
        self,
        *,
        actor: StatisticsActorScope,
        group_code: str,
        year: int,
        building_id: UUID | None,
        cursor: str | None,
        page_size: int,
        feature_scopes: tuple[ResourceScope, ...] = (),
    ) -> StatisticsRoomGroupRoomListData:
        group_labels = {
            "property_unbilled": "未出账户号",
            "property_due": "待缴户号",
            "property_partial": "部分缴户号",
            "property_overdue": "物业费逾期户号",
            "property_paid": "已结清户号",
            "room_status_pending": "居住状态待核验户号",
            "care_households": "重点关怀户号",
        }
        group_definitions = {
            "property_unbilled": "当前年度没有已发布且未作废的物业费账单。",
            "property_due": "已有有效物业费账单，尚未缴清且尚未逾期。",
            "property_partial": "已有有效物业费账单，已缴部分金额但仍有余额。",
            "property_overdue": "账单已到期且仍有未缴金额。",
            "property_paid": "当前年度有效物业费账单已全部结清。",
            "room_status_pending": "居住状态仍为未登记的有效户号。",
            "care_households": "至少登记一项老人、儿童、残障人士或低保家庭特征。",
        }
        if group_code not in group_labels:
            raise ValueError(f"unsupported room group code: {group_code}")
        resolved_on = actor.business_date or datetime.now(UTC).date()
        allowed_room_ids = self._allowed_room_ids_for_scopes(
            actor=actor,
            scopes=(actor.resource_scope, *feature_scopes),
            resolved_on=resolved_on,
        )
        conditions = [
            Room.tenant_id == actor.tenant_id,
            Room.community_id == actor.community_id,
            Room.id.in_(allowed_room_ids),
            Room.deleted_at.is_(None),
            BuildingUnit.deleted_at.is_(None),
            Building.deleted_at.is_(None),
        ]
        if building_id is not None:
            conditions.append(Room.building_id == building_id)
        # 年度账单汇总用于应收/已收与缴费状态；逾期口径跨年累计，避免往年欠费消失。
        overdue_room_ids = (
            select(PropertyFeeBill.room_id)
            .where(
                PropertyFeeBill.tenant_id == actor.tenant_id,
                PropertyFeeBill.community_id == actor.community_id,
                PropertyFeeBill.status != "void",
                PropertyFeeBill.due_date < resolved_on,
                PropertyFeeBill.amount_paid_cents < PropertyFeeBill.amount_payable_cents,
            )
            .distinct()
        )
        is_overdue = Room.id.in_(overdue_room_ids)
        bill_totals = (
            select(
                PropertyFeeBill.room_id.label("room_id"),
                func.sum(PropertyFeeBill.amount_payable_cents).label("payable"),
                func.sum(PropertyFeeBill.amount_paid_cents).label("paid"),
            )
            .where(
                PropertyFeeBill.tenant_id == actor.tenant_id,
                PropertyFeeBill.community_id == actor.community_id,
                PropertyFeeBill.billing_year == year,
                PropertyFeeBill.status != "void",
            )
            .group_by(PropertyFeeBill.room_id)
            .subquery()
        )
        payable = bill_totals.c.payable
        paid = bill_totals.c.paid
        payment_status = case(
            (payable.is_(None), "unbilled"),
            (paid >= payable, "paid"),
            (and_(paid > 0, paid < payable), "partial"),
            else_="due",
        ).label("payment_status")
        if group_code == "property_unbilled":
            conditions.append(payable.is_(None))
        elif group_code == "property_paid":
            conditions.append(and_(payable.is_not(None), paid >= payable))
        elif group_code == "property_partial":
            conditions.append(and_(paid > 0, paid < payable))
        elif group_code == "property_due":
            conditions.append(
                and_(payable.is_not(None), or_(paid.is_(None), paid <= 0), ~is_overdue)
            )
        elif group_code == "property_overdue":
            conditions.append(is_overdue)
        elif group_code == "room_status_pending":
            conditions.append(Room.living_status == "unknown")
        else:
            conditions.append(
                exists(
                    select(1).where(
                        RoomFeatureRecord.tenant_id == Room.tenant_id,
                        RoomFeatureRecord.community_id == Room.community_id,
                        RoomFeatureRecord.room_id == Room.id,
                        RoomFeatureRecord.feature_code.in_(
                            ("elderly", "child", "disabled", "low_income_household")
                        ),
                        RoomFeatureRecord.presence_state == "present",
                    )
                )
            )
        filter_signature = f"{group_code}:{year}:{building_id or ''}"
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                if str(payload["filter"]) != filter_signature:
                    raise InvalidCursorError("room group cursor does not match current filters")
                conditions.append(
                    self._cursor_condition(
                        building_name=str(payload["building_name"]),
                        unit_sort_order=int(payload["unit_sort_order"]),
                        floor_no=int(payload["floor_no"]),
                        position_order=int(payload["position_order"]),
                        room_id=UUID(str(payload["room_id"])),
                    )
                )
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("room group cursor is invalid") from error
        rows = list(
            (
                await self.session.execute(
                    select(Room, BuildingUnit, Building, payment_status, is_overdue)
                    .join(
                        BuildingUnit,
                        and_(
                            BuildingUnit.id == Room.unit_id,
                            BuildingUnit.tenant_id == Room.tenant_id,
                            BuildingUnit.community_id == Room.community_id,
                        ),
                    )
                    .join(
                        Building,
                        and_(
                            Building.id == Room.building_id,
                            Building.tenant_id == Room.tenant_id,
                            Building.community_id == Room.community_id,
                        ),
                    )
                    .outerjoin(bill_totals, bill_totals.c.room_id == Room.id)
                    .where(*conditions)
                    .order_by(
                        Building.name,
                        BuildingUnit.sort_order,
                        Room.floor_no.desc(),
                        Room.position_order,
                        Room.id,
                    )
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(rows) > page_size
        rows = rows[:page_size]
        next_cursor = None
        if has_more and rows:
            room, unit, building, _, _ = rows[-1]
            next_cursor = encode_cursor(
                {
                    "building_name": building.name,
                    "unit_sort_order": unit.sort_order,
                    "floor_no": room.floor_no,
                    "position_order": room.position_order,
                    "room_id": str(room.id),
                    "filter": filter_signature,
                }
            )
        return StatisticsRoomGroupRoomListData(
            group_code=group_code,
            group_label=group_labels[group_code],
            definition=group_definitions[group_code],
            items=[
                StatisticsRoomGroupRoomData(
                    room_id=room.id,
                    building_id=room.building_id,
                    building_name=building.name,
                    unit_id=unit.id,
                    unit_name=unit.name,
                    room_no=room.room_no,
                    room_display_name=room.display_name,
                    floor_no=room.floor_no,
                    reason=group_definitions[group_code],
                    payment_status=str(status) if status is not None else None,
                    is_overdue=bool(overdue),
                    usage_status=room.living_status,
                )
                for room, unit, building, status, overdue in rows
            ],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get_overview(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        payment_type: StatisticsPaymentType,
        include_property_fee: bool,
        include_shop: bool,
        include_parking: bool,
        building_id: UUID | None = None,
        today: date | None = None,
    ) -> StatisticsOverviewData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )

        structure_card = await self._get_structure_dashboard_card(
            actor=actor,
            allowed_room_ids=allowed_room_ids,
            resolved_on=resolved_on,
        )

        property_fee_collection_rate: Decimal | None = None
        if include_property_fee:
            payable_cents, paid_cents = (
                await self.session.execute(
                    select(
                        func.coalesce(func.sum(PropertyFeeBill.amount_payable_cents), 0),
                        func.coalesce(func.sum(PropertyFeeBill.amount_paid_cents), 0),
                    ).where(
                        PropertyFeeBill.tenant_id == actor.tenant_id,
                        PropertyFeeBill.community_id == actor.community_id,
                        PropertyFeeBill.billing_year == year,
                        PropertyFeeBill.status != "void",
                        PropertyFeeBill.room_id.in_(allowed_room_ids),
                    )
                )
            ).one()
            property_fee_collection_rate = self._percentage_or_none(
                numerator=int(paid_cents or 0),
                denominator=int(payable_cents or 0),
            )

        registered_parking_spaces: int | None = None
        parking_scope_note: str | None = None
        if include_parking:
            allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
            _, registered_count = (
                await self.session.execute(
                    self._parking_occupancy_statement(
                        actor=actor,
                        allowed_parking_space_ids=allowed_parking_space_ids,
                    )
                )
            ).one()
            registered_parking_spaces = int(registered_count or 0)
            parking_scope_note = "楼栋条件不适用于车位，按当前授权车位范围统计"

        payment_analysis: StatisticsPaymentAnalysisData | None = None
        if (
            (payment_type == "property_fee" and include_property_fee)
            or (payment_type == "shop_fee" and include_shop)
            or (payment_type == "parking_fee" and include_parking)
            or (payment_type == "utilities" and include_property_fee)
        ):
            payment_analysis = await self._get_payment_analysis(
                actor=actor,
                year=year,
                payment_type=payment_type,
                include_shop=include_shop,
                include_parking=include_parking,
                building_id=building_id,
                today=resolved_on,
            )

        return StatisticsOverviewData(
            year=year,
            selected_building_id=building_id,
            total_rooms=structure_card.total_rooms,
            property_fee_collection_rate=property_fee_collection_rate,
            registered_parking_spaces=registered_parking_spaces,
            occupied_rooms=structure_card.completed_rooms,
            room_occupancy_rate=self._percentage_or_none(
                numerator=structure_card.completed_rooms,
                denominator=structure_card.total_rooms,
            ),
            parking_scope_note=parking_scope_note,
            payment_analysis=payment_analysis,
        )

    async def _get_payment_analysis(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        payment_type: StatisticsPaymentType,
        include_shop: bool,
        include_parking: bool,
        building_id: UUID | None = None,
        today: date | None = None,
    ) -> StatisticsPaymentAnalysisData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )

        allowed_shop_ids = None
        if include_shop:
            allowed_shop_ids = self._allowed_shop_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
            if building_id is not None:
                allowed_shop_ids = self._filter_shop_ids_by_building(
                    allowed_shop_ids=allowed_shop_ids,
                    building_id=building_id,
                )

        allowed_parking_space_ids = None
        if include_parking:
            allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )

        if payment_type == "property_fee":
            statement = self._payment_analysis_statement(
                record_model=PropertyFeeBill,
                resolved_on=resolved_on,
                conditions=(
                    PropertyFeeBill.tenant_id == actor.tenant_id,
                    PropertyFeeBill.community_id == actor.community_id,
                    PropertyFeeBill.billing_year == year,
                    PropertyFeeBill.status != "void",
                    PropertyFeeBill.room_id.in_(allowed_room_ids),
                ),
            )
            scope_note = "已按当前授权楼栋范围统计" if building_id is None else "已按所选楼栋统计"
        elif payment_type == "shop_fee":
            if allowed_shop_ids is None:
                raise ValueError("商铺缴费统计需要商铺授权范围")
            statement = self._payment_analysis_statement(
                record_model=ShopFeeBill,
                resolved_on=resolved_on,
                conditions=(
                    ShopFeeBill.tenant_id == actor.tenant_id,
                    ShopFeeBill.community_id == actor.community_id,
                    ShopFeeBill.billing_year == year,
                    ShopFeeBill.status != "void",
                    ShopFeeBill.shop_id.in_(allowed_shop_ids),
                ),
            )
            scope_note = (
                "已按当前授权商铺范围统计" if building_id is None else "已按所选楼栋商铺统计"
            )
        elif payment_type == "parking_fee":
            if allowed_parking_space_ids is None:
                raise ValueError("车位费统计需要车位授权范围")
            statement = self._payment_analysis_statement(
                record_model=ParkingFeeBill,
                resolved_on=resolved_on,
                conditions=(
                    ParkingFeeBill.tenant_id == actor.tenant_id,
                    ParkingFeeBill.community_id == actor.community_id,
                    ParkingFeeBill.billing_year == year,
                    ParkingFeeBill.status != "void",
                    ParkingFeeBill.space_id.in_(allowed_parking_space_ids),
                    ParkingSpace.status == "active",
                    ParkingSpace.deleted_at.is_(None),
                ),
                joins=(
                    (
                        ParkingSpace,
                        (ParkingSpace.id == ParkingFeeBill.space_id)
                        & (ParkingSpace.tenant_id == ParkingFeeBill.tenant_id)
                        & (ParkingSpace.community_id == ParkingFeeBill.community_id),
                    ),
                ),
            )
            scope_note = "楼栋条件不适用于车位费，按当前授权车位范围统计"
        else:
            source_conditions = [
                and_(
                    UtilityRecord.room_id.is_not(None),
                    UtilityRecord.room_id.in_(allowed_room_ids),
                )
            ]
            if allowed_shop_ids is not None:
                source_conditions.append(
                    and_(
                        UtilityRecord.shop_id.is_not(None),
                        UtilityRecord.shop_id.in_(allowed_shop_ids),
                    )
                )
            if allowed_parking_space_ids is not None:
                source_conditions.append(
                    and_(
                        UtilityRecord.parking_space_id.is_not(None),
                        UtilityRecord.parking_space_id.in_(allowed_parking_space_ids),
                    )
                )
            statement = self._payment_analysis_statement(
                record_model=UtilityRecord,
                resolved_on=resolved_on,
                conditions=(
                    UtilityRecord.tenant_id == actor.tenant_id,
                    UtilityRecord.community_id == actor.community_id,
                    UtilityRecord.billing_year == year,
                    UtilityRecord.reading_status == "issued",
                    or_(*source_conditions),
                ),
            )
            scope_note = (
                "已按当前授权资产范围统计" if building_id is None else "已按所选楼栋资产范围统计"
            )
            if allowed_parking_space_ids is not None:
                scope_note = f"{scope_note}；车位水电不适用楼栋条件"

        values = (await self.session.execute(statement)).one()
        return self._payment_analysis_data(
            year=year,
            payment_type=payment_type,
            building_id=building_id,
            values=values,
            scope_note=scope_note,
        )

    @staticmethod
    def _payment_analysis_statement(*, record_model, resolved_on: date, conditions, joins=()):
        paid = record_model.amount_paid_cents >= record_model.amount_payable_cents
        overdue = and_(
            record_model.amount_paid_cents < record_model.amount_payable_cents,
            record_model.due_date < resolved_on,
        )
        pending = and_(
            record_model.amount_paid_cents < record_model.amount_payable_cents,
            record_model.due_date >= resolved_on,
        )
        statement = select(
            func.count(case((paid, record_model.id), else_=None)),
            func.coalesce(func.sum(case((paid, record_model.amount_payable_cents), else_=0)), 0),
            func.count(case((overdue, record_model.id), else_=None)),
            func.coalesce(
                func.sum(case((overdue, record_model.amount_payable_cents), else_=0)),
                0,
            ),
            func.count(case((pending, record_model.id), else_=None)),
            func.coalesce(
                func.sum(case((pending, record_model.amount_payable_cents), else_=0)),
                0,
            ),
        )
        for model, join_condition in joins:
            statement = statement.join(model, join_condition)
        return statement.where(*conditions)

    @staticmethod
    def _payment_analysis_data(
        *,
        year: int,
        payment_type: StatisticsPaymentType,
        building_id: UUID | None,
        values,
        scope_note: str,
    ) -> StatisticsPaymentAnalysisData:
        paid_count, paid_amount, overdue_count, overdue_amount, pending_count, pending_amount = (
            values
        )
        items = [
            StatisticsPaymentAnalysisBucket(
                status="paid",
                count=int(paid_count or 0),
                amount=cents_to_money(int(paid_amount or 0)),
            ),
            StatisticsPaymentAnalysisBucket(
                status="overdue",
                count=int(overdue_count or 0),
                amount=cents_to_money(int(overdue_amount or 0)),
            ),
            StatisticsPaymentAnalysisBucket(
                status="pending",
                count=int(pending_count or 0),
                amount=cents_to_money(int(pending_amount or 0)),
            ),
        ]
        return StatisticsPaymentAnalysisData(
            year=year,
            payment_type=payment_type,
            selected_building_id=building_id,
            has_data=any(item.count > 0 for item in items),
            total_count=sum(item.count for item in items),
            total_amount=sum((item.amount for item in items), Decimal("0")),
            items=items,
            scope_note=scope_note,
        )

    @staticmethod
    def _percentage_or_none(*, numerator: int, denominator: int) -> Decimal | None:
        if denominator == 0:
            return None
        return (Decimal(numerator) * Decimal("100") / Decimal(denominator)).quantize(
            Decimal("0.01")
        )

    async def get_shop_statistics(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        today: date | None = None,
    ) -> ShopStatisticsCard:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_shop_ids = self._allowed_shop_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        shop_card, _ = await self._get_shop_statistics_cards(
            actor=actor,
            year=year,
            month=None,
            resolved_on=resolved_on,
            allowed_shop_ids=allowed_shop_ids,
        )
        return shop_card

    async def get_parking_statistics(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        today: date | None = None,
    ) -> ParkingStatisticsCard:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        parking_card, _ = await self._get_parking_statistics_cards(
            actor=actor,
            year=year,
            resolved_on=resolved_on,
            allowed_parking_space_ids=allowed_parking_space_ids,
        )
        return parking_card

    async def list_property_fee_arrears(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        building_id: UUID | None = None,
        today: date | None = None,
    ) -> list[PropertyFeeArrearsRow]:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
        rows = await self.session.execute(
            self._property_fee_arrears_statement(
                actor=actor,
                year=year,
                resolved_on=resolved_on,
                allowed_room_ids=allowed_room_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._arrears_row(bill=bill, room=room, unit=unit, building=building)
            for bill, room, unit, building in rows
        ]

    async def list_property_fee_paid(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        building_id: UUID | None = None,
    ) -> list[PropertyFeePaidRow]:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
        rows = await self.session.execute(
            self._property_fee_paid_statement(
                actor=actor,
                year=year,
                allowed_room_ids=allowed_room_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._paid_row(bill=bill, room=room, unit=unit, building=building)
            for bill, room, unit, building in rows
        ]

    async def list_shops(
        self, *, actor: StatisticsActorScope, building_id: UUID | None = None
    ) -> list[ShopExportRow]:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_shop_ids = self._allowed_shop_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_shop_ids = self._filter_shop_ids_by_building(
                allowed_shop_ids=allowed_shop_ids,
                building_id=building_id,
            )
        rows = await self.session.execute(
            self._shops_export_statement(
                actor=actor,
                allowed_shop_ids=allowed_shop_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [self._shop_export_row(shop=shop, building=building) for shop, building in rows]

    async def list_shop_fee_arrears(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        building_id: UUID | None = None,
        today: date | None = None,
    ) -> list[ShopFeeArrearsRow]:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_shop_ids = self._allowed_shop_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_shop_ids = self._filter_shop_ids_by_building(
                allowed_shop_ids=allowed_shop_ids,
                building_id=building_id,
            )
        rows = await self.session.execute(
            self._shop_fee_arrears_statement(
                actor=actor,
                year=year,
                resolved_on=resolved_on,
                allowed_shop_ids=allowed_shop_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._shop_fee_arrears_row(bill=bill, shop=shop, building=building)
            for bill, shop, building in rows
        ]

    async def list_shop_fee_paid(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        building_id: UUID | None = None,
    ) -> list[ShopFeePaidRow]:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_shop_ids = self._allowed_shop_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_shop_ids = self._filter_shop_ids_by_building(
                allowed_shop_ids=allowed_shop_ids,
                building_id=building_id,
            )
        rows = await self.session.execute(
            self._shop_fee_paid_statement(
                actor=actor,
                year=year,
                allowed_shop_ids=allowed_shop_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._shop_fee_paid_row(bill=bill, shop=shop, building=building)
            for bill, shop, building in rows
        ]

    async def list_shop_utilities(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        building_id: UUID | None = None,
    ) -> list[ShopUtilityExportRow]:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_shop_ids = self._allowed_shop_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_shop_ids = self._filter_shop_ids_by_building(
                allowed_shop_ids=allowed_shop_ids,
                building_id=building_id,
            )
        rows = await self.session.execute(
            self._shop_utilities_export_statement(
                actor=actor,
                year=year,
                allowed_shop_ids=allowed_shop_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._shop_utility_export_row(record=record, shop=shop, building=building)
            for record, shop, building in rows
        ]

    async def list_parking_spaces(
        self, *, actor: StatisticsActorScope, parking_ledger_id: UUID | None = None
    ) -> list[ParkingSpaceExportRow]:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if parking_ledger_id is not None:
            allowed_parking_space_ids = self._filter_parking_space_ids_by_ledger(
                allowed_parking_space_ids=allowed_parking_space_ids,
                parking_ledger_id=parking_ledger_id,
            )
        rows = await self.session.execute(
            self._parking_spaces_export_statement(
                actor=actor,
                allowed_parking_space_ids=allowed_parking_space_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._parking_space_export_row(space=space, ledger=ledger) for space, ledger in rows
        ]

    async def list_vehicles(
        self, *, actor: StatisticsActorScope, building_id: UUID | None = None
    ) -> list[VehicleExportRow]:
        if self.vehicle_protector is None:
            raise RuntimeError("vehicle data protector is required for vehicles export")
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
        rows = await self.session.execute(
            self._vehicles_export_statement(
                actor=actor,
                allowed_room_ids=allowed_room_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._vehicle_export_row(
                room=room,
                unit=unit,
                building=building,
                vehicle=vehicle,
                binding=binding,
            )
            for room, unit, building, vehicle, binding in rows
        ]

    async def list_annual_parking_fees(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        parking_ledger_id: UUID | None = None,
        today: date | None = None,
    ) -> list[AnnualParkingFeeExportRow]:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if parking_ledger_id is not None:
            allowed_parking_space_ids = self._filter_parking_space_ids_by_ledger(
                allowed_parking_space_ids=allowed_parking_space_ids,
                parking_ledger_id=parking_ledger_id,
            )
        rows = await self.session.execute(
            self._annual_parking_fees_export_statement(
                actor=actor,
                year=year,
                allowed_parking_space_ids=allowed_parking_space_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._annual_parking_fee_export_row(
                space=space,
                ledger=ledger,
                billing_year=billing_year,
                amount_payable_cents=amount_payable_cents,
                amount_paid_cents=amount_paid_cents,
                due_date=due_date,
                today=resolved_on,
            )
            for (
                space,
                ledger,
                billing_year,
                amount_payable_cents,
                amount_paid_cents,
                due_date,
            ) in rows
        ]

    async def list_unassigned_parking_utilities(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        parking_ledger_id: UUID | None = None,
    ) -> list[UnassignedParkingUtilityExportRow]:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if parking_ledger_id is not None:
            allowed_parking_space_ids = self._filter_parking_space_ids_by_ledger(
                allowed_parking_space_ids=allowed_parking_space_ids,
                parking_ledger_id=parking_ledger_id,
            )
        rows = await self.session.execute(
            self._unassigned_parking_utilities_export_statement(
                actor=actor,
                year=year,
                allowed_parking_space_ids=allowed_parking_space_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._unassigned_parking_utility_export_row(
                record=record,
                space=space,
                ledger=ledger,
            )
            for record, space, ledger in rows
        ]

    async def list_rooms(
        self, *, actor: StatisticsActorScope, building_id: UUID | None = None
    ) -> list[RoomExportRow]:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
        rows = await self.session.execute(
            self._rooms_export_statement(
                actor=actor,
                allowed_room_ids=allowed_room_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._room_export_row(
                room=room,
                unit=unit,
                building=building,
                customer_type=customer_type,
            )
            for room, unit, building, customer_type in rows
        ]

    async def list_room_utilities(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        building_id: UUID | None = None,
    ) -> list[RoomUtilityExportRow]:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
        rows = await self.session.execute(
            self._room_utilities_export_statement(
                actor=actor,
                year=year,
                allowed_room_ids=allowed_room_ids,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._room_utility_export_row(
                record=record,
                room=room,
                unit=unit,
                building=building,
            )
            for record, room, unit, building in rows
        ]

    async def list_residents(
        self, *, actor: StatisticsActorScope, building_id: UUID | None = None
    ) -> list[ResidentExportRow]:
        if self.person_protector is None:
            raise RuntimeError("person data protector is required for residents export")
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
        rows = await self.session.execute(
            self._residents_export_statement(
                actor=actor,
                allowed_room_ids=allowed_room_ids,
                resolved_on=resolved_on,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._resident_export_row(
                room=room,
                unit=unit,
                building=building,
                binding=binding,
                person=person,
                primary_phone=primary_phone,
            )
            for room, unit, building, binding, person, primary_phone in rows
        ]

    async def list_owners(
        self, *, actor: StatisticsActorScope, building_id: UUID | None = None
    ) -> list[OwnerExportRow]:
        if self.person_protector is None:
            raise RuntimeError("person data protector is required for owners export")
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
        rows = await self.session.execute(
            self._owners_export_statement(
                actor=actor,
                allowed_room_ids=allowed_room_ids,
                resolved_on=resolved_on,
            ).limit(MAX_EXPORT_ROWS + 1)
        )
        return [
            self._owner_export_row(
                room=room,
                unit=unit,
                building=building,
                binding=binding,
                person=person,
                primary_phone=primary_phone,
            )
            for room, unit, building, binding, person, primary_phone in rows
        ]

    async def get_property_fee_arrears(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        page: int,
        page_size: int,
        building_id: UUID | None = None,
        month: int | None = None,
        today: date | None = None,
    ) -> PropertyFeeArrearsData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
        statement = self._property_fee_arrears_statement(
            actor=actor,
            year=year,
            resolved_on=resolved_on,
            allowed_room_ids=allowed_room_ids,
            month=month,
            outstanding_only=True,
        )
        count_statement = statement.with_only_columns(
            func.count(), maintain_column_froms=True
        ).order_by(None)
        household_statement = statement.with_only_columns(
            func.count(func.distinct(PropertyFeeBill.room_id)),
            maintain_column_froms=True,
        ).order_by(None)
        amount_statement = statement.with_only_columns(
            func.coalesce(
                func.sum(PropertyFeeBill.amount_payable_cents - PropertyFeeBill.amount_paid_cents),
                0,
            ),
            maintain_column_froms=True,
        ).order_by(None)
        total = await self.session.scalar(count_statement) or 0
        households = await self.session.scalar(household_statement) or 0
        amount_cents = await self.session.scalar(amount_statement) or 0
        rows = await self.session.execute(statement.offset((page - 1) * page_size).limit(page_size))
        items = [
            self._arrears_item(
                bill=bill,
                room=room,
                unit=unit,
                building=building,
                today=resolved_on,
            )
            for bill, room, unit, building in rows
        ]
        return PropertyFeeArrearsData(
            year=year,
            summary=PropertyFeeArrearsSummary(
                households=households,
                amount=cents_to_money(amount_cents),
            ),
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )

    async def get_shop_fee_arrears(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        page: int,
        page_size: int,
        building_id: UUID | None = None,
        today: date | None = None,
    ) -> ShopFeeArrearsData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_shop_ids = self._allowed_shop_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_shop_ids = self._filter_shop_ids_by_building(
                allowed_shop_ids=allowed_shop_ids,
                building_id=building_id,
            )
        statement = self._shop_fee_arrears_statement(
            actor=actor,
            year=year,
            resolved_on=resolved_on,
            allowed_shop_ids=allowed_shop_ids,
        )
        count_statement = statement.with_only_columns(
            func.count(), maintain_column_froms=True
        ).order_by(None)
        amount_statement = statement.with_only_columns(
            func.coalesce(
                func.sum(ShopFeeBill.amount_payable_cents - ShopFeeBill.amount_paid_cents),
                0,
            ),
            maintain_column_froms=True,
        ).order_by(None)
        total = await self.session.scalar(count_statement) or 0
        amount_cents = await self.session.scalar(amount_statement) or 0
        rows = await self.session.execute(statement.offset((page - 1) * page_size).limit(page_size))
        items = [
            self._shop_fee_arrears_item(bill=bill, shop=shop, building=building)
            for bill, shop, building in rows
        ]
        return ShopFeeArrearsData(
            year=year,
            summary=ShopFeeArrearsSummary(
                shops=total,
                amount=cents_to_money(amount_cents),
            ),
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )

    async def get_shop_details(
        self,
        *,
        actor: StatisticsActorScope,
        page: int,
        page_size: int,
        building_id: UUID | None = None,
    ) -> ShopStatisticsDetailData:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_shop_ids = self._allowed_shop_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_shop_ids = self._filter_shop_ids_by_building(
                allowed_shop_ids=allowed_shop_ids,
                building_id=building_id,
            )
        statement = self._shops_export_statement(actor=actor, allowed_shop_ids=allowed_shop_ids)
        total = (
            await self.session.scalar(
                statement.with_only_columns(func.count(), maintain_column_froms=True).order_by(None)
            )
            or 0
        )
        rows = await self.session.execute(statement.offset((page - 1) * page_size).limit(page_size))
        return ShopStatisticsDetailData(
            items=[self._shop_export_row(shop=shop, building=building) for shop, building in rows],
            total=int(total),
            page=page,
            page_size=page_size,
        )

    async def get_parking_details(
        self,
        *,
        actor: StatisticsActorScope,
        page: int,
        page_size: int,
        parking_ledger_id: UUID | None = None,
    ) -> ParkingStatisticsDetailData:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if parking_ledger_id is not None:
            allowed_parking_space_ids = self._filter_parking_space_ids_by_ledger(
                allowed_parking_space_ids=allowed_parking_space_ids,
                parking_ledger_id=parking_ledger_id,
            )
        statement = self._parking_spaces_export_statement(
            actor=actor,
            allowed_parking_space_ids=allowed_parking_space_ids,
        )
        total = (
            await self.session.scalar(
                statement.with_only_columns(func.count(), maintain_column_froms=True).order_by(None)
            )
            or 0
        )
        rows = await self.session.execute(statement.offset((page - 1) * page_size).limit(page_size))
        return ParkingStatisticsDetailData(
            items=[
                self._parking_space_export_row(space=space, ledger=ledger) for space, ledger in rows
            ],
            total=int(total),
            page=page,
            page_size=page_size,
        )

    async def get_room_details(
        self,
        *,
        actor: StatisticsActorScope,
        page: int,
        page_size: int,
        building_id: UUID | None = None,
        keyword: str | None = None,
    ) -> RoomStatisticsDetailData:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
        statement = self._rooms_export_statement(
            actor=actor,
            allowed_room_ids=allowed_room_ids,
            keyword=keyword,
        )
        total = (
            await self.session.scalar(
                statement.with_only_columns(func.count(), maintain_column_froms=True).order_by(None)
            )
            or 0
        )
        rows = await self.session.execute(statement.offset((page - 1) * page_size).limit(page_size))
        return RoomStatisticsDetailData(
            items=[
                self._room_export_row(
                    room=room,
                    unit=unit,
                    building=building,
                    customer_type=customer_type,
                )
                for room, unit, building, customer_type in rows
            ],
            total=int(total),
            page=page,
            page_size=page_size,
        )

    async def get_property_fee_details(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        month: int,
        page: int,
        page_size: int,
        building_id: UUID | None = None,
        today: date | None = None,
    ) -> PropertyFeeStatisticsDetailData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
        statement = self._property_fee_details_statement(
            actor=actor,
            year=year,
            month=month,
            allowed_room_ids=allowed_room_ids,
        )
        total = (
            await self.session.scalar(
                statement.with_only_columns(func.count(), maintain_column_froms=True).order_by(None)
            )
            or 0
        )
        rows = await self.session.execute(statement.offset((page - 1) * page_size).limit(page_size))
        return PropertyFeeStatisticsDetailData(
            items=[
                self._property_fee_detail_item(
                    bill=bill,
                    room=room,
                    unit=unit,
                    building=building,
                    today=resolved_on,
                )
                for bill, room, unit, building in rows
            ],
            total=int(total),
            page=page,
            page_size=page_size,
        )

    async def get_shop_fee_details(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        month: int,
        page: int,
        page_size: int,
        building_id: UUID | None = None,
        today: date | None = None,
    ) -> ShopFeeStatisticsDetailData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_shop_ids = self._allowed_shop_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_shop_ids = self._filter_shop_ids_by_building(
                allowed_shop_ids=allowed_shop_ids,
                building_id=building_id,
            )
        statement = self._shop_fee_details_statement(
            actor=actor,
            year=year,
            month=month,
            allowed_shop_ids=allowed_shop_ids,
        )
        total = (
            await self.session.scalar(
                statement.with_only_columns(func.count(), maintain_column_froms=True).order_by(None)
            )
            or 0
        )
        rows = await self.session.execute(statement.offset((page - 1) * page_size).limit(page_size))
        return ShopFeeStatisticsDetailData(
            items=[
                self._shop_fee_detail_item(
                    bill=bill,
                    shop=shop,
                    building=building,
                    today=resolved_on,
                )
                for bill, shop, building in rows
            ],
            total=int(total),
            page=page,
            page_size=page_size,
        )

    async def get_utility_details(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        month: int,
        page: int,
        page_size: int,
        include_shop: bool,
        include_parking: bool,
        building_id: UUID | None = None,
        parking_ledger_id: UUID | None = None,
        today: date | None = None,
    ) -> UtilityStatisticsDetailData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )

        allowed_shop_ids = None
        if include_shop:
            allowed_shop_ids = self._allowed_shop_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
            if building_id is not None:
                allowed_shop_ids = self._filter_shop_ids_by_building(
                    allowed_shop_ids=allowed_shop_ids,
                    building_id=building_id,
                )

        allowed_parking_space_ids = None
        if include_parking:
            allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
            if parking_ledger_id is not None:
                allowed_parking_space_ids = self._filter_parking_space_ids_by_ledger(
                    allowed_parking_space_ids=allowed_parking_space_ids,
                    parking_ledger_id=parking_ledger_id,
                )

        statement = self._utility_details_statement(
            actor=actor,
            year=year,
            month=month,
            allowed_room_ids=allowed_room_ids,
            allowed_shop_ids=allowed_shop_ids,
            allowed_parking_space_ids=allowed_parking_space_ids,
        )
        total = (
            await self.session.scalar(
                select(func.count()).select_from(statement.order_by(None).subquery())
            )
            or 0
        )
        rows = (
            await self.session.execute(statement.offset((page - 1) * page_size).limit(page_size))
        ).mappings()
        return UtilityStatisticsDetailData(
            items=[self._utility_detail_item(row=row) for row in rows],
            total=int(total),
            page=page,
            page_size=page_size,
        )

    async def get_property_fee_trends(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        building_id: UUID | None = None,
        today: date | None = None,
    ) -> PropertyFeeTrendsData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
        rows = (
            await self.session.execute(
                self._property_fee_trends_statement(
                    actor=actor,
                    year=year,
                    allowed_room_ids=allowed_room_ids,
                )
            )
        ).all()
        return PropertyFeeTrendsData(
            year=year,
            has_data=bool(rows),
            items=[
                PropertyFeeTrendPoint(
                    month=int(month),
                    amount_payable=cents_to_money(amount_payable or 0),
                    amount_paid=cents_to_money(amount_paid or 0),
                    arrears_amount=cents_to_money(arrears_amount or 0),
                )
                for month, amount_payable, amount_paid, arrears_amount in rows
            ],
            scope_note=None,
        )

    async def get_trends(
        self,
        *,
        actor: StatisticsActorScope,
        trend_type: str,
        year: int,
        building_id: UUID | None = None,
        parking_ledger_id: UUID | None = None,
        include_shop: bool = True,
        include_parking: bool = True,
        today: date | None = None,
    ) -> StatisticsTrendsData:
        resolved_on = today or datetime.now(UTC).date()
        if trend_type == "property_fee":
            data = await self.get_property_fee_trends(
                actor=actor,
                year=year,
                building_id=building_id,
                today=resolved_on,
            )
            return StatisticsTrendsData(
                trend_type=trend_type,
                year=year,
                has_data=bool(data.items),
                series=[
                    StatisticsTrendSeries(key="amount_payable", label="应缴"),
                    StatisticsTrendSeries(key="amount_paid", label="已缴"),
                    StatisticsTrendSeries(key="arrears_amount", label="欠费"),
                ],
                items=[
                    StatisticsTrendItem(
                        month=item.month,
                        values={
                            "amount_payable": item.amount_payable,
                            "amount_paid": item.amount_paid,
                            "arrears_amount": item.arrears_amount,
                        },
                    )
                    for item in data.items
                ],
            )
        if trend_type == "shop_fee":
            data = await self.get_shop_fee_trends(
                actor=actor,
                year=year,
                building_id=building_id,
            )
            return StatisticsTrendsData(
                trend_type=trend_type,
                year=year,
                has_data=bool(data.items),
                series=[
                    StatisticsTrendSeries(key="amount_payable", label="应缴"),
                    StatisticsTrendSeries(key="amount_paid", label="已缴"),
                    StatisticsTrendSeries(key="arrears_amount", label="欠费"),
                ],
                items=[
                    StatisticsTrendItem(
                        month=item.month,
                        values={
                            "amount_payable": item.amount_payable,
                            "amount_paid": item.amount_paid,
                            "arrears_amount": item.arrears_amount,
                        },
                    )
                    for item in data.items
                ],
            )
        if trend_type == "utilities":
            data = await self.get_utility_trends(
                actor=actor,
                year=year,
                include_shop=include_shop,
                include_parking=include_parking,
                building_id=building_id,
                parking_ledger_id=parking_ledger_id,
                today=resolved_on,
            )
            return StatisticsTrendsData(
                trend_type=trend_type,
                year=year,
                has_data=data.has_data,
                series=[
                    StatisticsTrendSeries(key="water_amount", label="应缴水费"),
                    StatisticsTrendSeries(key="electricity_amount", label="应缴电费"),
                ],
                items=[
                    StatisticsTrendItem(
                        month=item.month,
                        values={
                            "water_amount": item.water_amount,
                            "electricity_amount": item.electricity_amount,
                        },
                    )
                    for item in data.items
                ],
            )

        asset_type = "structure" if trend_type == "structure" else trend_type
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        if asset_type == "structure":
            allowed = self._allowed_room_ids_statement(
                actor=actor, asset_scope=asset_scope, resolved_on=resolved_on
            )
            allowed_scopes = select(Room.building_id).where(Room.id.in_(allowed))
            scope_column = StatisticsMonthlySnapshot.scope_id
        elif asset_type == "shop":
            allowed = self._allowed_shop_ids_statement(
                actor=actor, asset_scope=asset_scope, resolved_on=resolved_on
            )
            allowed_scopes = select(Shop.building_id).where(
                Shop.id.in_(allowed), Shop.building_id.is_not(None)
            )
            scope_column = StatisticsMonthlySnapshot.scope_id
        elif asset_type == "parking":
            allowed = self._allowed_parking_space_ids_statement(
                actor=actor, asset_scope=asset_scope, resolved_on=resolved_on
            )
            allowed_scopes = select(ParkingSpace.ledger_id).where(ParkingSpace.id.in_(allowed))
            scope_column = StatisticsMonthlySnapshot.scope_id
        else:
            raise ValueError(f"unsupported trend type: {trend_type}")
        scope_filter = scope_column.in_(allowed_scopes)
        if asset_type == "shop" and building_id is None and asset_scope.all_resources:
            scope_filter = or_(scope_filter, StatisticsMonthlySnapshot.scope_id.is_(None))
        statement = select(
            func.extract("month", StatisticsMonthlySnapshot.snapshot_month).label("month"),
            func.sum(StatisticsMonthlySnapshot.total_count),
            func.sum(StatisticsMonthlySnapshot.primary_count),
            func.sum(StatisticsMonthlySnapshot.secondary_count),
        ).where(
            StatisticsMonthlySnapshot.tenant_id == actor.tenant_id,
            StatisticsMonthlySnapshot.community_id == actor.community_id,
            StatisticsMonthlySnapshot.asset_type == asset_type,
            func.extract("year", StatisticsMonthlySnapshot.snapshot_month) == year,
            scope_filter,
        )
        if building_id is not None and asset_type in {"structure", "shop"}:
            statement = statement.where(StatisticsMonthlySnapshot.scope_id == building_id)
        if parking_ledger_id is not None and asset_type == "parking":
            statement = statement.where(StatisticsMonthlySnapshot.scope_id == parking_ledger_id)
        rows = (await self.session.execute(statement.group_by("month").order_by("month"))).all()
        labels = {
            "structure": ("户号总数", "已完善户号", "未完善户号"),
            "shop": ("有效商铺", "已出租", "未出租"),
            "parking": ("有效车位", "已登记", "已占用"),
        }[asset_type]
        return StatisticsTrendsData(
            trend_type=trend_type,
            year=year,
            has_data=bool(rows),
            series=[
                StatisticsTrendSeries(key="total_count", label=labels[0]),
                StatisticsTrendSeries(key="primary_count", label=labels[1]),
                StatisticsTrendSeries(key="secondary_count", label=labels[2]),
            ],
            scope_note=(
                "楼栋条件不适用；当前趋势按授权车位台账范围统计"
                if asset_type == "parking"
                else None
            ),
            items=[
                StatisticsTrendItem(
                    month=int(month),
                    values={
                        "total_count": Decimal(str(total_count or 0)),
                        "primary_count": Decimal(str(primary_count or 0)),
                        "secondary_count": Decimal(str(secondary_count or 0)),
                    },
                )
                for month, total_count, primary_count, secondary_count in rows
            ],
        )

    async def get_room_utility_trends(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
    ) -> RoomUtilityTrendsData:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        rows = (
            await self.session.execute(
                self._room_utility_trends_statement(
                    actor=actor,
                    year=year,
                    allowed_room_ids=allowed_room_ids,
                )
            )
        ).all()
        return RoomUtilityTrendsData(
            year=year,
            items=[
                RoomUtilityTrendPoint(
                    month=int(month),
                    amount_payable=cents_to_money(amount_payable or 0),
                    amount_paid=cents_to_money(amount_paid or 0),
                    arrears_amount=cents_to_money(arrears_amount or 0),
                )
                for month, amount_payable, amount_paid, arrears_amount in rows
            ],
        )

    async def get_shop_fee_trends(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        building_id: UUID | None = None,
    ) -> ShopFeeTrendsData:
        resolved_on = datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_shop_ids = self._allowed_shop_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        if building_id is not None:
            allowed_shop_ids = self._filter_shop_ids_by_building(
                allowed_shop_ids=allowed_shop_ids,
                building_id=building_id,
            )
        rows = (
            await self.session.execute(
                self._shop_fee_trends_statement(
                    actor=actor,
                    year=year,
                    allowed_shop_ids=allowed_shop_ids,
                )
            )
        ).all()
        return ShopFeeTrendsData(
            year=year,
            has_data=bool(rows),
            items=[
                ShopFeeTrendPoint(
                    month=int(month),
                    amount_payable=cents_to_money(amount_payable or 0),
                    amount_paid=cents_to_money(amount_paid or 0),
                    arrears_amount=cents_to_money(arrears_amount or 0),
                )
                for month, amount_payable, amount_paid, arrears_amount in rows
            ],
        )

    async def get_utility_trends(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        include_shop: bool,
        include_parking: bool,
        building_id: UUID | None = None,
        parking_ledger_id: UUID | None = None,
        today: date | None = None,
    ) -> UtilityMonthlyTrendsData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_room_ids = self._allowed_room_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        allowed_shop_ids = None
        if include_shop:
            allowed_shop_ids = self._allowed_shop_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
        allowed_parking_ids = None
        if include_parking:
            allowed_parking_ids = self._allowed_parking_space_ids_statement(
                actor=actor,
                asset_scope=asset_scope,
                resolved_on=resolved_on,
            )
        if building_id is not None:
            allowed_room_ids = self._filter_room_ids_by_building(
                allowed_room_ids=allowed_room_ids,
                building_id=building_id,
            )
            if allowed_shop_ids is not None:
                allowed_shop_ids = self._filter_shop_ids_by_building(
                    allowed_shop_ids=allowed_shop_ids,
                    building_id=building_id,
                )
        if parking_ledger_id is not None and allowed_parking_ids is not None:
            allowed_parking_ids = self._filter_parking_space_ids_by_ledger(
                allowed_parking_space_ids=allowed_parking_ids,
                parking_ledger_id=parking_ledger_id,
            )
        source_conditions = [
            and_(UtilityRecord.room_id.is_not(None), UtilityRecord.room_id.in_(allowed_room_ids))
        ]
        if allowed_shop_ids is not None:
            source_conditions.append(
                and_(
                    UtilityRecord.shop_id.is_not(None), UtilityRecord.shop_id.in_(allowed_shop_ids)
                )
            )
        if allowed_parking_ids is not None:
            source_conditions.append(
                and_(
                    UtilityRecord.parking_space_id.is_not(None),
                    UtilityRecord.parking_space_id.in_(allowed_parking_ids),
                )
            )
        rows = (
            await self.session.execute(
                select(
                    UtilityRecord.billing_month,
                    func.sum(
                        case(
                            (
                                UtilityRecord.utility_type == "water",
                                UtilityRecord.amount_payable_cents,
                            ),
                            else_=0,
                        )
                    ),
                    func.sum(
                        case(
                            (
                                UtilityRecord.utility_type == "electricity",
                                UtilityRecord.amount_payable_cents,
                            ),
                            else_=0,
                        )
                    ),
                )
                .where(
                    UtilityRecord.tenant_id == actor.tenant_id,
                    UtilityRecord.community_id == actor.community_id,
                    UtilityRecord.billing_year == year,
                    UtilityRecord.reading_status == "issued",
                    or_(*source_conditions),
                )
                .group_by(UtilityRecord.billing_month)
                .order_by(UtilityRecord.billing_month)
            )
        ).all()
        return UtilityMonthlyTrendsData(
            year=year,
            has_data=bool(rows),
            items=[
                UtilityMonthlyTrendPoint(
                    month=int(month),
                    water_amount=cents_to_money(water_amount or 0),
                    electricity_amount=cents_to_money(electricity_amount or 0),
                )
                for month, water_amount, electricity_amount in rows
            ],
        )

    async def get_occupancy(
        self,
        *,
        actor: StatisticsActorScope,
        today: date | None = None,
    ) -> OccupancyStatisticsData:
        resolved_on = today or datetime.now(UTC).date()
        asset_scope = await self._resolve_asset_scope(actor=actor, resolved_on=resolved_on)
        allowed_shop_ids = self._allowed_shop_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        allowed_parking_space_ids = self._allowed_parking_space_ids_statement(
            actor=actor,
            asset_scope=asset_scope,
            resolved_on=resolved_on,
        )
        shop_total, leased_shops = (
            await self.session.execute(
                self._shop_occupancy_statement(
                    actor=actor,
                    allowed_shop_ids=allowed_shop_ids,
                )
            )
        ).one()
        parking_total, registered_parking_spaces = (
            await self.session.execute(
                self._parking_occupancy_statement(
                    actor=actor,
                    allowed_parking_space_ids=allowed_parking_space_ids,
                )
            )
        ).one()
        shop_total_count = int(shop_total or 0)
        leased_count = int(leased_shops or 0)
        parking_total_count = int(parking_total or 0)
        registered_count = int(registered_parking_spaces or 0)
        return OccupancyStatisticsData(
            shop=ShopOccupancyStatistics(
                total_count=shop_total_count,
                leased_count=leased_count,
                rate=self._occupancy_rate(leased_count, shop_total_count),
            ),
            parking_space=ParkingOccupancyStatistics(
                total_count=parking_total_count,
                registered_count=registered_count,
                rate=self._occupancy_rate(registered_count, parking_total_count),
            ),
        )

    async def _get_structure_dashboard_card(
        self,
        *,
        actor: StatisticsActorScope,
        allowed_room_ids,
        resolved_on: date,
    ) -> StructureDashboardCard:
        completed_room_ids = select(RoomSubjectBinding.room_id).where(
            RoomSubjectBinding.tenant_id == actor.tenant_id,
            RoomSubjectBinding.community_id == actor.community_id,
            RoomSubjectBinding.relation_type.in_(("primary_owner", "co_owner", "tenant")),
            RoomSubjectBinding.status == "active",
            RoomSubjectBinding.deleted_at.is_(None),
            cast(RoomSubjectBinding.started_at, Date) <= resolved_on,
            (
                RoomSubjectBinding.ended_at.is_(None)
                | (cast(RoomSubjectBinding.ended_at, Date) >= resolved_on)
            ),
        )
        total_buildings, active_buildings, total_rooms, completed_rooms = (
            await self.session.execute(
                select(
                    func.count(func.distinct(Room.building_id)),
                    func.count(
                        func.distinct(case((Building.status == "active", Building.id), else_=None))
                    ),
                    func.count(Room.id),
                    func.count(case((Room.id.in_(completed_room_ids), Room.id), else_=None)),
                )
                .join(
                    Building,
                    (Building.id == Room.building_id)
                    & (Building.tenant_id == Room.tenant_id)
                    & (Building.community_id == Room.community_id),
                )
                .where(
                    Room.id.in_(allowed_room_ids),
                    Building.deleted_at.is_(None),
                )
            )
        ).one()
        total_room_count = int(total_rooms or 0)
        completed_room_count = int(completed_rooms or 0)
        return StructureDashboardCard(
            total_buildings=int(total_buildings or 0),
            active_buildings=int(active_buildings or 0),
            total_rooms=total_room_count,
            completed_rooms=completed_room_count,
            uncompleted_rooms=max(0, total_room_count - completed_room_count),
        )

    async def _get_utility_dashboard_data(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        month: int | None,
        resolved_on: date,
        allowed_room_ids,
        allowed_shop_ids,
        allowed_parking_space_ids,
    ) -> tuple[UtilityStatisticsCard, UtilityMonthlyTrendsData]:
        source_conditions = [
            and_(
                UtilityRecord.room_id.is_not(None),
                UtilityRecord.room_id.in_(allowed_room_ids),
            )
        ]
        if allowed_shop_ids is not None:
            source_conditions.append(
                and_(
                    UtilityRecord.shop_id.is_not(None),
                    UtilityRecord.shop_id.in_(allowed_shop_ids),
                )
            )
        if allowed_parking_space_ids is not None:
            source_conditions.append(
                and_(
                    UtilityRecord.parking_space_id.is_not(None),
                    UtilityRecord.parking_space_id.in_(allowed_parking_space_ids),
                )
            )
        outstanding = case(
            (
                UtilityRecord.amount_payable_cents > UtilityRecord.amount_paid_cents,
                UtilityRecord.amount_payable_cents - UtilityRecord.amount_paid_cents,
            ),
            else_=0,
        )
        overdue = and_(
            UtilityRecord.amount_payable_cents > UtilityRecord.amount_paid_cents,
            UtilityRecord.due_date < resolved_on,
        )
        base_conditions = [
            UtilityRecord.tenant_id == actor.tenant_id,
            UtilityRecord.community_id == actor.community_id,
            UtilityRecord.billing_year == year,
            UtilityRecord.reading_status == "issued",
            or_(*source_conditions),
        ]
        if month is not None:
            base_conditions.append(UtilityRecord.billing_month == month)
        utility_rows = (
            await self.session.execute(
                select(
                    UtilityRecord.billing_month,
                    func.coalesce(func.sum(UtilityRecord.amount_payable_cents), 0),
                    func.coalesce(func.sum(UtilityRecord.amount_paid_cents), 0),
                    func.coalesce(func.sum(outstanding), 0),
                    func.coalesce(
                        func.sum(
                            case(
                                (
                                    UtilityRecord.utility_type == "water",
                                    UtilityRecord.amount_payable_cents,
                                ),
                                else_=0,
                            )
                        ),
                        0,
                    ),
                    func.coalesce(
                        func.sum(
                            case(
                                (
                                    UtilityRecord.utility_type == "electricity",
                                    UtilityRecord.amount_payable_cents,
                                ),
                                else_=0,
                            )
                        ),
                        0,
                    ),
                    func.count(
                        case(
                            (
                                UtilityRecord.amount_paid_cents
                                >= UtilityRecord.amount_payable_cents,
                                UtilityRecord.id,
                            ),
                            else_=None,
                        )
                    ),
                    func.count(case((overdue, UtilityRecord.id), else_=None)),
                )
                .where(*base_conditions)
                .group_by(UtilityRecord.billing_month)
                .order_by(UtilityRecord.billing_month)
            )
        ).all()
        values = [0] * 7
        trend_values: dict[int, tuple[object, object]] = {}
        for row in utility_rows:
            month_number = int(row[0])
            trend_values[month_number] = (row[4], row[5])
            for index in range(1, 8):
                values[index - 1] += int(row[index] or 0)
        return (
            UtilityStatisticsCard(
                amount_payable=cents_to_money(values[0] or 0),
                amount_paid=cents_to_money(values[1] or 0),
                arrears_amount=cents_to_money(values[2] or 0),
                water_amount=cents_to_money(values[3] or 0),
                electricity_amount=cents_to_money(values[4] or 0),
                paid_records=int(values[5] or 0),
                overdue_records=int(values[6] or 0),
            ),
            UtilityMonthlyTrendsData(
                year=year,
                has_data=bool(utility_rows),
                items=[
                    UtilityMonthlyTrendPoint(
                        month=month,
                        water_amount=cents_to_money(trend_values.get(month, (0, 0))[0] or 0),
                        electricity_amount=cents_to_money(trend_values.get(month, (0, 0))[1] or 0),
                    )
                    for month in range(1, 13)
                ],
            ),
        )

    @staticmethod
    def _filter_room_ids_by_building(*, allowed_room_ids, building_id: UUID):
        return select(Room.id).where(
            Room.id.in_(allowed_room_ids),
            Room.building_id == building_id,
        )

    @staticmethod
    def _filter_shop_ids_by_building(*, allowed_shop_ids, building_id: UUID):
        return select(Shop.id).where(
            Shop.id.in_(allowed_shop_ids),
            Shop.building_id == building_id,
        )

    @staticmethod
    def _filter_parking_space_ids_by_ledger(*, allowed_parking_space_ids, parking_ledger_id: UUID):
        return select(ParkingSpace.id).where(
            ParkingSpace.id.in_(allowed_parking_space_ids),
            ParkingSpace.ledger_id == parking_ledger_id,
        )

    @staticmethod
    def _occupancy_rate(numerator: int, denominator: int) -> Decimal:
        if denominator == 0:
            return Decimal("0.00")
        return (Decimal(numerator) * Decimal("100") / Decimal(denominator)).quantize(
            Decimal("0.01")
        )

    @staticmethod
    def _shop_occupancy_statement(*, actor: StatisticsActorScope, allowed_shop_ids):
        return select(
            func.count(Shop.id),
            func.count(case((Shop.operation_status == "leased", Shop.id), else_=None)),
        ).where(
            Shop.id.in_(allowed_shop_ids),
            Shop.tenant_id == actor.tenant_id,
            Shop.community_id == actor.community_id,
            Shop.status == "active",
            Shop.operation_status != "closed",
            Shop.deleted_at.is_(None),
        )

    async def _get_shop_statistics_cards(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        month: int | None,
        resolved_on: date,
        allowed_shop_ids,
    ) -> tuple[ShopStatisticsCard, ShopFeeStatisticsCard]:
        total_count, leased_count = (
            await self.session.execute(
                self._shop_occupancy_statement(
                    actor=actor,
                    allowed_shop_ids=allowed_shop_ids,
                )
            )
        ).one()
        outstanding = ShopFeeBill.amount_payable_cents - ShopFeeBill.amount_paid_cents
        unpaid = outstanding > 0
        overdue = and_(unpaid, ShopFeeBill.due_date < resolved_on)
        fee_conditions = [
            ShopFeeBill.tenant_id == actor.tenant_id,
            ShopFeeBill.community_id == actor.community_id,
            ShopFeeBill.billing_year == year,
            ShopFeeBill.status != "void",
            ShopFeeBill.shop_id.in_(allowed_shop_ids),
            Shop.deleted_at.is_(None),
        ]
        if month is not None:
            month_start = date(year, month, 1)
            fee_conditions.extend(
                [
                    ShopFeeBill.billing_period_start <= month_start,
                    ShopFeeBill.billing_period_end >= month_start,
                ]
            )
        fee_values = (
            await self.session.execute(
                select(
                    func.count(func.distinct(ShopFeeBill.shop_id)),
                    func.count(
                        func.distinct(case((outstanding <= 0, ShopFeeBill.shop_id), else_=None))
                    ),
                    func.count(func.distinct(case((unpaid, ShopFeeBill.shop_id), else_=None))),
                    func.count(func.distinct(case((overdue, ShopFeeBill.shop_id), else_=None))),
                    func.coalesce(func.sum(case((overdue, outstanding), else_=0)), 0),
                )
                .join(
                    Shop,
                    (Shop.id == ShopFeeBill.shop_id)
                    & (Shop.tenant_id == ShopFeeBill.tenant_id)
                    & (Shop.community_id == ShopFeeBill.community_id),
                )
                .where(*fee_conditions)
            )
        ).one()
        total = int(total_count or 0)
        leased = int(leased_count or 0)
        return (
            ShopStatisticsCard(
                total_count=total,
                leased_count=leased,
                rate=self._occupancy_rate(leased, total),
            ),
            ShopFeeStatisticsCard(
                billed_shops=int(fee_values[0] or 0),
                paid_shops=int(fee_values[1] or 0),
                unpaid_shops=int(fee_values[2] or 0),
                overdue_shops=int(fee_values[3] or 0),
                overdue_amount=cents_to_money(fee_values[4] or 0),
            ),
        )

    async def _get_parking_statistics_cards(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        resolved_on: date,
        allowed_parking_space_ids,
    ) -> tuple[ParkingStatisticsCard, ParkingFeeStatisticsCard]:
        total_count, registered_count = (
            await self.session.execute(
                self._parking_occupancy_statement(
                    actor=actor,
                    allowed_parking_space_ids=allowed_parking_space_ids,
                )
            )
        ).one()
        outstanding = ParkingFeeBill.amount_payable_cents - ParkingFeeBill.amount_paid_cents
        unpaid = outstanding > 0
        overdue = and_(unpaid, ParkingFeeBill.due_date < resolved_on)
        fee_values = (
            await self.session.execute(
                select(
                    func.count(func.distinct(ParkingFeeBill.space_id)),
                    func.count(
                        func.distinct(case((outstanding <= 0, ParkingFeeBill.space_id), else_=None))
                    ),
                    func.count(func.distinct(case((unpaid, ParkingFeeBill.space_id), else_=None))),
                    func.count(func.distinct(case((overdue, ParkingFeeBill.space_id), else_=None))),
                    func.coalesce(func.sum(case((overdue, outstanding), else_=0)), 0),
                )
                .join(
                    ParkingSpace,
                    (ParkingSpace.id == ParkingFeeBill.space_id)
                    & (ParkingSpace.tenant_id == ParkingFeeBill.tenant_id)
                    & (ParkingSpace.community_id == ParkingFeeBill.community_id),
                )
                .where(
                    ParkingFeeBill.tenant_id == actor.tenant_id,
                    ParkingFeeBill.community_id == actor.community_id,
                    ParkingFeeBill.billing_year == year,
                    ParkingFeeBill.status != "void",
                    ParkingFeeBill.space_id.in_(allowed_parking_space_ids),
                    ParkingSpace.status == "active",
                    ParkingSpace.deleted_at.is_(None),
                )
            )
        ).one()
        total = int(total_count or 0)
        registered = int(registered_count or 0)
        return (
            ParkingStatisticsCard(
                total_count=total,
                registered_count=registered,
                rate=self._occupancy_rate(registered, total),
            ),
            ParkingFeeStatisticsCard(
                billed_spaces=int(fee_values[0] or 0),
                paid_spaces=int(fee_values[1] or 0),
                unpaid_spaces=int(fee_values[2] or 0),
                overdue_spaces=int(fee_values[3] or 0),
                overdue_amount=cents_to_money(fee_values[4] or 0),
            ),
        )

    @staticmethod
    def _parking_occupancy_statement(
        *,
        actor: StatisticsActorScope,
        allowed_parking_space_ids,
    ):
        return (
            select(
                func.count(func.distinct(ParkingSpace.id)),
                func.count(func.distinct(ParkingSubjectBinding.space_id)),
            )
            .select_from(ParkingSpace)
            .outerjoin(
                ParkingSubjectBinding,
                (ParkingSubjectBinding.space_id == ParkingSpace.id)
                & (ParkingSubjectBinding.tenant_id == ParkingSpace.tenant_id)
                & (ParkingSubjectBinding.community_id == ParkingSpace.community_id)
                & (ParkingSubjectBinding.status == "active")
                & (ParkingSubjectBinding.deleted_at.is_(None)),
            )
            .where(
                ParkingSpace.id.in_(allowed_parking_space_ids),
                ParkingSpace.tenant_id == actor.tenant_id,
                ParkingSpace.community_id == actor.community_id,
                ParkingSpace.status == "active",
                ParkingSpace.deleted_at.is_(None),
            )
        )

    @staticmethod
    def _parking_spaces_export_statement(*, actor: StatisticsActorScope, allowed_parking_space_ids):
        return (
            select(ParkingSpace, ParkingLedger)
            .join(
                ParkingLedger,
                (ParkingLedger.id == ParkingSpace.ledger_id)
                & (ParkingLedger.tenant_id == ParkingSpace.tenant_id)
                & (ParkingLedger.community_id == ParkingSpace.community_id),
            )
            .where(
                ParkingSpace.tenant_id == actor.tenant_id,
                ParkingSpace.community_id == actor.community_id,
                ParkingSpace.id.in_(allowed_parking_space_ids),
                ParkingSpace.status == "active",
                ParkingSpace.deleted_at.is_(None),
                ParkingLedger.status == "active",
                ParkingLedger.deleted_at.is_(None),
            )
            .order_by(
                ParkingLedger.name,
                ParkingSpace.floor_label,
                ParkingSpace.zone_name.nulls_last(),
                ParkingSpace.position_order,
                ParkingSpace.id,
            )
        )

    @staticmethod
    def _vehicles_export_statement(*, actor: StatisticsActorScope, allowed_room_ids):
        return (
            select(Room, BuildingUnit, Building, Vehicle, RoomVehicleBinding)
            .join(
                BuildingUnit,
                (BuildingUnit.id == Room.unit_id)
                & (BuildingUnit.tenant_id == Room.tenant_id)
                & (BuildingUnit.community_id == Room.community_id),
            )
            .join(
                Building,
                (Building.id == Room.building_id)
                & (Building.tenant_id == Room.tenant_id)
                & (Building.community_id == Room.community_id),
            )
            .join(
                RoomVehicleBinding,
                (RoomVehicleBinding.room_id == Room.id)
                & (RoomVehicleBinding.tenant_id == Room.tenant_id)
                & (RoomVehicleBinding.community_id == Room.community_id),
            )
            .join(
                Vehicle,
                (Vehicle.id == RoomVehicleBinding.vehicle_id)
                & (Vehicle.tenant_id == RoomVehicleBinding.tenant_id),
            )
            .where(
                Room.tenant_id == actor.tenant_id,
                Room.community_id == actor.community_id,
                Room.id.in_(allowed_room_ids),
                Room.deleted_at.is_(None),
                BuildingUnit.deleted_at.is_(None),
                Building.deleted_at.is_(None),
                RoomVehicleBinding.status == "active",
                RoomVehicleBinding.deleted_at.is_(None),
                Vehicle.status == "active",
                Vehicle.deleted_at.is_(None),
            )
            .order_by(
                Building.name,
                BuildingUnit.sort_order,
                Room.floor_no,
                Room.position_order,
                Room.id,
                RoomVehicleBinding.started_at,
                RoomVehicleBinding.id,
            )
        )

    @staticmethod
    def _annual_parking_fees_export_statement(
        *,
        actor: StatisticsActorScope,
        year: int,
        allowed_parking_space_ids,
    ):
        return (
            select(
                ParkingSpace,
                ParkingLedger,
                ParkingFeeBill.billing_year,
                func.sum(ParkingFeeBill.amount_payable_cents),
                func.sum(ParkingFeeBill.amount_paid_cents),
                func.max(ParkingFeeBill.due_date),
            )
            .join(
                ParkingLedger,
                (ParkingLedger.id == ParkingSpace.ledger_id)
                & (ParkingLedger.tenant_id == ParkingSpace.tenant_id)
                & (ParkingLedger.community_id == ParkingSpace.community_id),
            )
            .join(
                ParkingFeeBill,
                (ParkingFeeBill.space_id == ParkingSpace.id)
                & (ParkingFeeBill.tenant_id == ParkingSpace.tenant_id)
                & (ParkingFeeBill.community_id == ParkingSpace.community_id),
            )
            .where(
                ParkingSpace.tenant_id == actor.tenant_id,
                ParkingSpace.community_id == actor.community_id,
                ParkingSpace.id.in_(allowed_parking_space_ids),
                ParkingSpace.status == "active",
                ParkingSpace.deleted_at.is_(None),
                ParkingLedger.status == "active",
                ParkingLedger.deleted_at.is_(None),
                ParkingFeeBill.billing_year == year,
                ParkingFeeBill.status != "void",
            )
            .group_by(
                ParkingSpace.id,
                ParkingLedger.id,
                ParkingFeeBill.billing_year,
            )
            .order_by(
                ParkingLedger.name,
                ParkingSpace.floor_label,
                ParkingSpace.zone_name.nulls_last(),
                ParkingSpace.position_order,
                ParkingSpace.id,
            )
        )

    @staticmethod
    def _unassigned_parking_utilities_export_statement(
        *,
        actor: StatisticsActorScope,
        year: int,
        allowed_parking_space_ids,
    ):
        return (
            select(UtilityRecord, ParkingSpace, ParkingLedger)
            .join(
                ParkingSpace,
                (ParkingSpace.id == UtilityRecord.parking_space_id)
                & (ParkingSpace.tenant_id == UtilityRecord.tenant_id)
                & (ParkingSpace.community_id == UtilityRecord.community_id),
            )
            .join(
                ParkingLedger,
                (ParkingLedger.id == ParkingSpace.ledger_id)
                & (ParkingLedger.tenant_id == ParkingSpace.tenant_id)
                & (ParkingLedger.community_id == ParkingSpace.community_id),
            )
            .where(
                UtilityRecord.tenant_id == actor.tenant_id,
                UtilityRecord.community_id == actor.community_id,
                UtilityRecord.parking_space_id.in_(allowed_parking_space_ids),
                UtilityRecord.billing_year == year,
                UtilityRecord.parking_space_id.is_not(None),
                UtilityRecord.reading_status == "issued",
                ParkingSpace.status == "active",
                ParkingSpace.deleted_at.is_(None),
                ParkingLedger.status == "active",
                ParkingLedger.deleted_at.is_(None),
            )
            .order_by(
                ParkingLedger.name,
                ParkingSpace.floor_label,
                ParkingSpace.zone_name.nulls_last(),
                ParkingSpace.position_order,
                UtilityRecord.billing_month,
                UtilityRecord.utility_type,
                UtilityRecord.id,
            )
        )

    @staticmethod
    def _shops_export_statement(*, actor: StatisticsActorScope, allowed_shop_ids):
        return (
            select(Shop, Building)
            .outerjoin(
                Building,
                (Building.id == Shop.building_id)
                & (Building.tenant_id == Shop.tenant_id)
                & (Building.community_id == Shop.community_id)
                & Building.deleted_at.is_(None),
            )
            .where(
                Shop.tenant_id == actor.tenant_id,
                Shop.community_id == actor.community_id,
                Shop.id.in_(allowed_shop_ids),
                Shop.deleted_at.is_(None),
            )
            .order_by(
                Building.name.nulls_last(),
                Shop.floor_no.nulls_last(),
                Shop.shop_no,
                Shop.id,
            )
        )

    @staticmethod
    def _shop_fee_arrears_statement(
        *,
        actor: StatisticsActorScope,
        year: int,
        resolved_on: date,
        allowed_shop_ids,
    ):
        return (
            select(ShopFeeBill, Shop, Building)
            .join(
                Shop,
                (Shop.id == ShopFeeBill.shop_id)
                & (Shop.tenant_id == ShopFeeBill.tenant_id)
                & (Shop.community_id == ShopFeeBill.community_id),
            )
            .outerjoin(
                Building,
                (Building.id == Shop.building_id)
                & (Building.tenant_id == Shop.tenant_id)
                & (Building.community_id == Shop.community_id)
                & Building.deleted_at.is_(None),
            )
            .where(
                ShopFeeBill.tenant_id == actor.tenant_id,
                ShopFeeBill.community_id == actor.community_id,
                ShopFeeBill.billing_year == year,
                ShopFeeBill.status != "void",
                ShopFeeBill.due_date < resolved_on,
                ShopFeeBill.amount_paid_cents < ShopFeeBill.amount_payable_cents,
                ShopFeeBill.shop_id.in_(allowed_shop_ids),
                Shop.deleted_at.is_(None),
            )
            .order_by(
                Building.name.nulls_last(),
                Shop.floor_no.nulls_last(),
                Shop.shop_no,
                Shop.id,
            )
        )

    @staticmethod
    def _shop_fee_details_statement(
        *, actor: StatisticsActorScope, year: int, month: int, allowed_shop_ids
    ):
        month_start = date(year, month, 1)
        month_end = date(year, month, monthrange(year, month)[1])
        return (
            select(ShopFeeBill, Shop, Building)
            .join(
                Shop,
                (Shop.id == ShopFeeBill.shop_id)
                & (Shop.tenant_id == ShopFeeBill.tenant_id)
                & (Shop.community_id == ShopFeeBill.community_id),
            )
            .outerjoin(
                Building,
                (Building.id == Shop.building_id)
                & (Building.tenant_id == Shop.tenant_id)
                & (Building.community_id == Shop.community_id)
                & Building.deleted_at.is_(None),
            )
            .where(
                ShopFeeBill.tenant_id == actor.tenant_id,
                ShopFeeBill.community_id == actor.community_id,
                ShopFeeBill.billing_year == year,
                ShopFeeBill.billing_period_start <= month_end,
                ShopFeeBill.billing_period_end >= month_start,
                ShopFeeBill.status != "void",
                ShopFeeBill.shop_id.in_(allowed_shop_ids),
                Shop.deleted_at.is_(None),
            )
            .order_by(
                Building.name.nulls_last(),
                Shop.floor_no.nulls_last(),
                Shop.shop_no,
                Shop.id,
            )
        )

    @staticmethod
    def _shop_fee_paid_statement(*, actor: StatisticsActorScope, year: int, allowed_shop_ids):
        return (
            select(ShopFeeBill, Shop, Building)
            .join(
                Shop,
                (Shop.id == ShopFeeBill.shop_id)
                & (Shop.tenant_id == ShopFeeBill.tenant_id)
                & (Shop.community_id == ShopFeeBill.community_id),
            )
            .outerjoin(
                Building,
                (Building.id == Shop.building_id)
                & (Building.tenant_id == Shop.tenant_id)
                & (Building.community_id == Shop.community_id)
                & Building.deleted_at.is_(None),
            )
            .where(
                ShopFeeBill.tenant_id == actor.tenant_id,
                ShopFeeBill.community_id == actor.community_id,
                ShopFeeBill.billing_year == year,
                ShopFeeBill.status != "void",
                ShopFeeBill.amount_paid_cents >= ShopFeeBill.amount_payable_cents,
                ShopFeeBill.shop_id.in_(allowed_shop_ids),
                Shop.deleted_at.is_(None),
            )
            .order_by(
                Building.name.nulls_last(),
                Shop.floor_no.nulls_last(),
                Shop.shop_no,
                Shop.id,
            )
        )

    @staticmethod
    def _shop_fee_trends_statement(*, actor: StatisticsActorScope, year: int, allowed_shop_ids):
        month_expression = func.extract("month", ShopFeeBill.due_date)
        outstanding = ShopFeeBill.amount_payable_cents - ShopFeeBill.amount_paid_cents
        return (
            select(
                month_expression.label("month"),
                func.sum(ShopFeeBill.amount_payable_cents),
                func.sum(ShopFeeBill.amount_paid_cents),
                func.sum(outstanding),
            )
            .join(
                Shop,
                (Shop.id == ShopFeeBill.shop_id)
                & (Shop.tenant_id == ShopFeeBill.tenant_id)
                & (Shop.community_id == ShopFeeBill.community_id),
            )
            .where(
                ShopFeeBill.tenant_id == actor.tenant_id,
                ShopFeeBill.community_id == actor.community_id,
                ShopFeeBill.billing_year == year,
                ShopFeeBill.status != "void",
                ShopFeeBill.shop_id.in_(allowed_shop_ids),
                Shop.deleted_at.is_(None),
            )
            .group_by(month_expression)
            .order_by(month_expression)
        )

    @staticmethod
    def _shop_utilities_export_statement(
        *,
        actor: StatisticsActorScope,
        year: int,
        allowed_shop_ids,
    ):
        return (
            select(UtilityRecord, Shop, Building)
            .join(
                Shop,
                (Shop.id == UtilityRecord.shop_id)
                & (Shop.tenant_id == UtilityRecord.tenant_id)
                & (Shop.community_id == UtilityRecord.community_id),
            )
            .outerjoin(
                Building,
                (Building.id == Shop.building_id)
                & (Building.tenant_id == Shop.tenant_id)
                & (Building.community_id == Shop.community_id)
                & Building.deleted_at.is_(None),
            )
            .where(
                UtilityRecord.tenant_id == actor.tenant_id,
                UtilityRecord.community_id == actor.community_id,
                UtilityRecord.billing_year == year,
                UtilityRecord.shop_id.in_(allowed_shop_ids),
                UtilityRecord.reading_status == "issued",
                Shop.deleted_at.is_(None),
            )
            .order_by(
                Building.name.nulls_last(),
                Shop.floor_no.nulls_last(),
                Shop.shop_no,
                UtilityRecord.billing_month,
                UtilityRecord.utility_type,
                UtilityRecord.id,
            )
        )

    @staticmethod
    def _room_utilities_export_statement(
        *,
        actor: StatisticsActorScope,
        year: int,
        allowed_room_ids,
    ):
        return (
            select(UtilityRecord, Room, BuildingUnit, Building)
            .join(
                Room,
                (Room.id == UtilityRecord.room_id)
                & (Room.tenant_id == UtilityRecord.tenant_id)
                & (Room.community_id == UtilityRecord.community_id),
            )
            .join(
                BuildingUnit,
                (BuildingUnit.id == Room.unit_id)
                & (BuildingUnit.tenant_id == Room.tenant_id)
                & (BuildingUnit.community_id == Room.community_id),
            )
            .join(
                Building,
                (Building.id == Room.building_id)
                & (Building.tenant_id == Room.tenant_id)
                & (Building.community_id == Room.community_id),
            )
            .where(
                UtilityRecord.tenant_id == actor.tenant_id,
                UtilityRecord.community_id == actor.community_id,
                UtilityRecord.room_id.is_not(None),
                UtilityRecord.billing_year == year,
                UtilityRecord.room_id.in_(allowed_room_ids),
                UtilityRecord.reading_status == "issued",
                Room.deleted_at.is_(None),
                BuildingUnit.deleted_at.is_(None),
                Building.deleted_at.is_(None),
            )
            .order_by(
                Building.name,
                BuildingUnit.sort_order,
                Room.floor_no,
                Room.position_order,
                Room.room_no,
                UtilityRecord.billing_month,
                UtilityRecord.utility_type,
                UtilityRecord.id,
            )
        )

    @staticmethod
    def _utility_details_statement(
        *,
        actor: StatisticsActorScope,
        year: int,
        month: int,
        allowed_room_ids,
        allowed_shop_ids,
        allowed_parking_space_ids,
    ):
        statements = [
            (
                select(
                    UtilityRecord.id.label("record_id"),
                    literal("room").label("asset_type"),
                    func.concat_ws(
                        " · ", Building.name, BuildingUnit.name, Room.display_name
                    ).label("asset_name"),
                    UtilityRecord.billing_month,
                    UtilityRecord.utility_type,
                    UtilityRecord.amount_payable_cents,
                    UtilityRecord.amount_paid_cents,
                    UtilityRecord.due_date,
                )
                .join(
                    Room,
                    (Room.id == UtilityRecord.room_id)
                    & (Room.tenant_id == UtilityRecord.tenant_id)
                    & (Room.community_id == UtilityRecord.community_id),
                )
                .join(
                    BuildingUnit,
                    (BuildingUnit.id == Room.unit_id)
                    & (BuildingUnit.tenant_id == Room.tenant_id)
                    & (BuildingUnit.community_id == Room.community_id),
                )
                .join(
                    Building,
                    (Building.id == Room.building_id)
                    & (Building.tenant_id == Room.tenant_id)
                    & (Building.community_id == Room.community_id),
                )
                .where(
                    UtilityRecord.tenant_id == actor.tenant_id,
                    UtilityRecord.community_id == actor.community_id,
                    UtilityRecord.billing_year == year,
                    UtilityRecord.billing_month == month,
                    UtilityRecord.room_id.in_(allowed_room_ids),
                    UtilityRecord.reading_status == "issued",
                    Room.deleted_at.is_(None),
                    BuildingUnit.deleted_at.is_(None),
                    Building.deleted_at.is_(None),
                )
            )
        ]
        if allowed_shop_ids is not None:
            statements.append(
                select(
                    UtilityRecord.id.label("record_id"),
                    literal("shop").label("asset_type"),
                    func.concat_ws(" · ", Building.name, Shop.shop_no).label("asset_name"),
                    UtilityRecord.billing_month,
                    UtilityRecord.utility_type,
                    UtilityRecord.amount_payable_cents,
                    UtilityRecord.amount_paid_cents,
                    UtilityRecord.due_date,
                )
                .join(
                    Shop,
                    (Shop.id == UtilityRecord.shop_id)
                    & (Shop.tenant_id == UtilityRecord.tenant_id)
                    & (Shop.community_id == UtilityRecord.community_id),
                )
                .outerjoin(
                    Building,
                    (Building.id == Shop.building_id)
                    & (Building.tenant_id == Shop.tenant_id)
                    & (Building.community_id == Shop.community_id)
                    & Building.deleted_at.is_(None),
                )
                .where(
                    UtilityRecord.tenant_id == actor.tenant_id,
                    UtilityRecord.community_id == actor.community_id,
                    UtilityRecord.billing_year == year,
                    UtilityRecord.billing_month == month,
                    UtilityRecord.shop_id.in_(allowed_shop_ids),
                    UtilityRecord.reading_status == "issued",
                    Shop.deleted_at.is_(None),
                )
            )
        if allowed_parking_space_ids is not None:
            statements.append(
                select(
                    UtilityRecord.id.label("record_id"),
                    literal("parking").label("asset_type"),
                    func.concat_ws(" · ", ParkingLedger.name, ParkingSpace.space_no).label(
                        "asset_name"
                    ),
                    UtilityRecord.billing_month,
                    UtilityRecord.utility_type,
                    UtilityRecord.amount_payable_cents,
                    UtilityRecord.amount_paid_cents,
                    UtilityRecord.due_date,
                )
                .join(
                    ParkingSpace,
                    (ParkingSpace.id == UtilityRecord.parking_space_id)
                    & (ParkingSpace.tenant_id == UtilityRecord.tenant_id)
                    & (ParkingSpace.community_id == UtilityRecord.community_id),
                )
                .join(
                    ParkingLedger,
                    (ParkingLedger.id == ParkingSpace.ledger_id)
                    & (ParkingLedger.tenant_id == ParkingSpace.tenant_id)
                    & (ParkingLedger.community_id == ParkingSpace.community_id),
                )
                .where(
                    UtilityRecord.tenant_id == actor.tenant_id,
                    UtilityRecord.community_id == actor.community_id,
                    UtilityRecord.billing_year == year,
                    UtilityRecord.billing_month == month,
                    UtilityRecord.parking_space_id.in_(allowed_parking_space_ids),
                    UtilityRecord.reading_status == "issued",
                    ParkingSpace.status == "active",
                    ParkingSpace.deleted_at.is_(None),
                    ParkingLedger.status == "active",
                    ParkingLedger.deleted_at.is_(None),
                )
            )
        detail_rows = union_all(*statements).subquery()
        return select(detail_rows).order_by(
            detail_rows.c.billing_month,
            detail_rows.c.asset_type,
            detail_rows.c.asset_name,
            detail_rows.c.utility_type,
            detail_rows.c.record_id,
        )

    @staticmethod
    def _allowed_shop_ids_statement(
        *,
        actor: StatisticsActorScope,
        asset_scope: ResourceScope,
        resolved_on: date,
    ):
        statement = select(Shop.id).where(
            Shop.tenant_id == actor.tenant_id,
            Shop.community_id == actor.community_id,
            Shop.deleted_at.is_(None),
        )
        if asset_scope.all_resources:
            return statement

        conditions = []
        if asset_scope.shop_building_ids:
            conditions.append(Shop.building_id.in_(asset_scope.shop_building_ids))
        if asset_scope.building_ids:
            conditions.append(Shop.building_id.in_(asset_scope.building_ids))
        if asset_scope.shop_ids:
            conditions.append(Shop.id.in_(asset_scope.shop_ids))
        return statement.where(or_(*conditions) if conditions else false())

    @staticmethod
    def _allowed_parking_space_ids_statement(
        *,
        actor: StatisticsActorScope,
        asset_scope: ResourceScope,
        resolved_on: date,
    ):
        statement = select(ParkingSpace.id).where(
            ParkingSpace.tenant_id == actor.tenant_id,
            ParkingSpace.community_id == actor.community_id,
            ParkingSpace.deleted_at.is_(None),
        )
        if asset_scope.all_resources:
            return statement

        conditions = []
        if asset_scope.parking_ledger_ids:
            conditions.append(ParkingSpace.ledger_id.in_(asset_scope.parking_ledger_ids))
        return statement.where(or_(*conditions) if conditions else false())

    @staticmethod
    def _property_fee_trends_statement(
        *,
        actor: StatisticsActorScope,
        year: int,
        allowed_room_ids,
    ):
        month_expression = func.extract("month", PropertyFeeBill.due_date)
        outstanding = PropertyFeeBill.amount_payable_cents - PropertyFeeBill.amount_paid_cents
        return (
            select(
                month_expression.label("month"),
                func.sum(PropertyFeeBill.amount_payable_cents),
                func.sum(PropertyFeeBill.amount_paid_cents),
                func.sum(outstanding),
            )
            .join(
                Room,
                (Room.id == PropertyFeeBill.room_id)
                & (Room.tenant_id == PropertyFeeBill.tenant_id)
                & (Room.community_id == PropertyFeeBill.community_id),
            )
            .where(
                PropertyFeeBill.tenant_id == actor.tenant_id,
                PropertyFeeBill.community_id == actor.community_id,
                PropertyFeeBill.billing_year == year,
                PropertyFeeBill.status != "void",
                Room.id.in_(allowed_room_ids),
                Room.deleted_at.is_(None),
            )
            .group_by(month_expression)
            .order_by(month_expression)
        )

    @staticmethod
    def _room_utility_trends_statement(
        *,
        actor: StatisticsActorScope,
        year: int,
        allowed_room_ids,
    ):
        outstanding = case(
            (
                UtilityRecord.amount_payable_cents > UtilityRecord.amount_paid_cents,
                UtilityRecord.amount_payable_cents - UtilityRecord.amount_paid_cents,
            ),
            else_=0,
        )
        return (
            select(
                UtilityRecord.billing_month.label("month"),
                func.sum(UtilityRecord.amount_payable_cents),
                func.sum(UtilityRecord.amount_paid_cents),
                func.sum(outstanding),
            )
            .join(
                Room,
                (Room.id == UtilityRecord.room_id)
                & (Room.tenant_id == UtilityRecord.tenant_id)
                & (Room.community_id == UtilityRecord.community_id),
            )
            .where(
                UtilityRecord.tenant_id == actor.tenant_id,
                UtilityRecord.community_id == actor.community_id,
                UtilityRecord.room_id.is_not(None),
                UtilityRecord.billing_year == year,
                UtilityRecord.room_id.in_(allowed_room_ids),
                UtilityRecord.reading_status == "issued",
                Room.deleted_at.is_(None),
            )
            .group_by(UtilityRecord.billing_month)
            .order_by(UtilityRecord.billing_month)
        )

    @staticmethod
    def _property_fee_arrears_statement(
        *,
        actor: StatisticsActorScope,
        year: int,
        resolved_on: date,
        allowed_room_ids,
        month: int | None = None,
        outstanding_only: bool = False,
    ):
        conditions = [
            PropertyFeeBill.tenant_id == actor.tenant_id,
            PropertyFeeBill.community_id == actor.community_id,
            PropertyFeeBill.billing_year == year,
            PropertyFeeBill.status != "void",
            PropertyFeeBill.amount_paid_cents < PropertyFeeBill.amount_payable_cents,
            Room.id.in_(allowed_room_ids),
            Room.deleted_at.is_(None),
            BuildingUnit.deleted_at.is_(None),
            Building.deleted_at.is_(None),
        ]
        if not outstanding_only:
            conditions.append(PropertyFeeBill.due_date < resolved_on)
        if month is not None:
            month_start = date(year, month, 1)
            conditions.extend(
                [
                    PropertyFeeBill.billing_period_start <= month_start,
                    PropertyFeeBill.billing_period_end >= month_start,
                ]
            )
        return (
            select(PropertyFeeBill, Room, BuildingUnit, Building)
            .join(
                Room,
                (Room.id == PropertyFeeBill.room_id)
                & (Room.tenant_id == PropertyFeeBill.tenant_id)
                & (Room.community_id == PropertyFeeBill.community_id),
            )
            .join(
                BuildingUnit,
                (BuildingUnit.id == Room.unit_id)
                & (BuildingUnit.tenant_id == Room.tenant_id)
                & (BuildingUnit.community_id == Room.community_id),
            )
            .join(
                Building,
                (Building.id == Room.building_id)
                & (Building.tenant_id == Room.tenant_id)
                & (Building.community_id == Room.community_id),
            )
            .where(*conditions)
            .order_by(
                case((PropertyFeeBill.due_date < resolved_on, 0), else_=1),
                Building.name,
                BuildingUnit.sort_order,
                Room.floor_no,
                Room.position_order,
                Room.id,
            )
        )

    @staticmethod
    def _property_fee_details_statement(
        *, actor: StatisticsActorScope, year: int, month: int, allowed_room_ids
    ):
        month_start = date(year, month, 1)
        month_end = date(year, month, monthrange(year, month)[1])
        return (
            select(PropertyFeeBill, Room, BuildingUnit, Building)
            .join(
                Room,
                (Room.id == PropertyFeeBill.room_id)
                & (Room.tenant_id == PropertyFeeBill.tenant_id)
                & (Room.community_id == PropertyFeeBill.community_id),
            )
            .join(
                BuildingUnit,
                (BuildingUnit.id == Room.unit_id)
                & (BuildingUnit.tenant_id == Room.tenant_id)
                & (BuildingUnit.community_id == Room.community_id),
            )
            .join(
                Building,
                (Building.id == Room.building_id)
                & (Building.tenant_id == Room.tenant_id)
                & (Building.community_id == Room.community_id),
            )
            .where(
                PropertyFeeBill.tenant_id == actor.tenant_id,
                PropertyFeeBill.community_id == actor.community_id,
                PropertyFeeBill.billing_year == year,
                PropertyFeeBill.billing_period_start <= month_end,
                PropertyFeeBill.billing_period_end >= month_start,
                PropertyFeeBill.status != "void",
                PropertyFeeBill.room_id.in_(allowed_room_ids),
                Room.deleted_at.is_(None),
                BuildingUnit.deleted_at.is_(None),
                Building.deleted_at.is_(None),
            )
            .order_by(
                Building.name,
                BuildingUnit.sort_order,
                Room.floor_no,
                Room.position_order,
                Room.id,
            )
        )

    @staticmethod
    def _property_fee_paid_statement(
        *,
        actor: StatisticsActorScope,
        year: int,
        allowed_room_ids,
    ):
        return (
            select(PropertyFeeBill, Room, BuildingUnit, Building)
            .join(
                Room,
                (Room.id == PropertyFeeBill.room_id)
                & (Room.tenant_id == PropertyFeeBill.tenant_id)
                & (Room.community_id == PropertyFeeBill.community_id),
            )
            .join(
                BuildingUnit,
                (BuildingUnit.id == Room.unit_id)
                & (BuildingUnit.tenant_id == Room.tenant_id)
                & (BuildingUnit.community_id == Room.community_id),
            )
            .join(
                Building,
                (Building.id == Room.building_id)
                & (Building.tenant_id == Room.tenant_id)
                & (Building.community_id == Room.community_id),
            )
            .where(
                PropertyFeeBill.tenant_id == actor.tenant_id,
                PropertyFeeBill.community_id == actor.community_id,
                PropertyFeeBill.billing_year == year,
                PropertyFeeBill.status != "void",
                PropertyFeeBill.amount_paid_cents >= PropertyFeeBill.amount_payable_cents,
                Room.id.in_(allowed_room_ids),
                Room.deleted_at.is_(None),
                BuildingUnit.deleted_at.is_(None),
                Building.deleted_at.is_(None),
            )
            .order_by(
                Building.name,
                BuildingUnit.sort_order,
                Room.floor_no,
                Room.position_order,
                Room.id,
            )
        )

    @staticmethod
    def _rooms_export_statement(
        *,
        actor: StatisticsActorScope,
        allowed_room_ids,
        keyword: str | None = None,
    ):
        customer_type = (
            select(Subject.subject_type)
            .join(
                RoomSubjectBinding,
                and_(
                    RoomSubjectBinding.subject_id == Subject.id,
                    RoomSubjectBinding.tenant_id == Subject.tenant_id,
                    RoomSubjectBinding.community_id == actor.community_id,
                    RoomSubjectBinding.room_id == Room.id,
                ),
            )
            .where(
                Subject.tenant_id == actor.tenant_id,
                Subject.status == "active",
                Subject.deleted_at.is_(None),
                RoomSubjectBinding.relation_type == "primary_owner",
                RoomSubjectBinding.status == "active",
                RoomSubjectBinding.deleted_at.is_(None),
            )
            .order_by(RoomSubjectBinding.started_at.desc(), RoomSubjectBinding.id)
            .limit(1)
            .scalar_subquery()
        )
        return (
            select(Room, BuildingUnit, Building, customer_type.label("customer_type"))
            .join(
                BuildingUnit,
                (BuildingUnit.id == Room.unit_id)
                & (BuildingUnit.tenant_id == Room.tenant_id)
                & (BuildingUnit.community_id == Room.community_id),
            )
            .join(
                Building,
                (Building.id == Room.building_id)
                & (Building.tenant_id == Room.tenant_id)
                & (Building.community_id == Room.community_id),
            )
            .where(
                *PostgresStatisticsRepository._rooms_export_conditions(
                    actor=actor,
                    allowed_room_ids=allowed_room_ids,
                    keyword=keyword,
                )
            )
            .order_by(
                Building.name,
                BuildingUnit.sort_order,
                Room.floor_no,
                Room.position_order,
                Room.id,
            )
        )

    @staticmethod
    def _rooms_export_conditions(
        *, actor: StatisticsActorScope, allowed_room_ids, keyword: str | None = None
    ):
        conditions = [
            Room.tenant_id == actor.tenant_id,
            Room.community_id == actor.community_id,
            Room.id.in_(allowed_room_ids),
            Room.deleted_at.is_(None),
            BuildingUnit.deleted_at.is_(None),
            Building.deleted_at.is_(None),
        ]
        normalized_keyword = keyword.strip() if keyword else ""
        if normalized_keyword:
            keyword_pattern = f"%{normalized_keyword}%"
            tag_text = func.array_to_string(Room.room_tags, "、")
            conditions.append(
                or_(
                    tag_text.ilike(keyword_pattern),
                    Room.display_name.ilike(keyword_pattern),
                    Room.room_no.ilike(keyword_pattern),
                    Building.name.ilike(keyword_pattern),
                )
            )
        return conditions

    @staticmethod
    def _residents_export_statement(
        *,
        actor: StatisticsActorScope,
        allowed_room_ids,
        resolved_on: date,
    ):
        return (
            select(Room, BuildingUnit, Building, RoomSubjectBinding, Subject, SubjectContact)
            .join(
                BuildingUnit,
                (BuildingUnit.id == Room.unit_id)
                & (BuildingUnit.tenant_id == Room.tenant_id)
                & (BuildingUnit.community_id == Room.community_id),
            )
            .join(
                Building,
                (Building.id == Room.building_id)
                & (Building.tenant_id == Room.tenant_id)
                & (Building.community_id == Room.community_id),
            )
            .join(
                RoomSubjectBinding,
                (RoomSubjectBinding.room_id == Room.id)
                & (RoomSubjectBinding.tenant_id == Room.tenant_id)
                & (RoomSubjectBinding.community_id == Room.community_id),
            )
            .join(
                Subject,
                (Subject.id == RoomSubjectBinding.subject_id)
                & (Subject.tenant_id == RoomSubjectBinding.tenant_id),
            )
            .outerjoin(
                SubjectContact,
                (SubjectContact.subject_id == Subject.id)
                & (SubjectContact.tenant_id == Subject.tenant_id)
                & (SubjectContact.is_primary.is_(True))
                & (SubjectContact.status == "active")
                & (SubjectContact.deleted_at.is_(None)),
            )
            .where(
                Room.tenant_id == actor.tenant_id,
                Room.community_id == actor.community_id,
                Room.id.in_(allowed_room_ids),
                Room.deleted_at.is_(None),
                BuildingUnit.deleted_at.is_(None),
                Building.deleted_at.is_(None),
                RoomSubjectBinding.relation_type.in_(("primary_owner", "co_owner", "tenant")),
                RoomSubjectBinding.status == "active",
                RoomSubjectBinding.deleted_at.is_(None),
                cast(RoomSubjectBinding.started_at, Date) <= resolved_on,
                (
                    RoomSubjectBinding.ended_at.is_(None)
                    | (cast(RoomSubjectBinding.ended_at, Date) >= resolved_on)
                ),
                Subject.tenant_id == actor.tenant_id,
                Subject.subject_type.in_("individual", "organization"),
                Subject.status == "active",
                Subject.deleted_at.is_(None),
            )
            .order_by(
                Building.name,
                BuildingUnit.sort_order,
                Room.floor_no,
                Room.position_order,
                Room.id,
                case(
                    (RoomSubjectBinding.relation_type == "primary_owner", 0),
                    (RoomSubjectBinding.relation_type == "co_owner", 1),
                    else_=2,
                ),
                RoomSubjectBinding.id,
            )
        )

    @staticmethod
    def _owners_export_statement(
        *,
        actor: StatisticsActorScope,
        allowed_room_ids,
        resolved_on: date,
    ):
        return (
            select(Room, BuildingUnit, Building, RoomSubjectBinding, Subject, SubjectContact)
            .join(
                BuildingUnit,
                (BuildingUnit.id == Room.unit_id)
                & (BuildingUnit.tenant_id == Room.tenant_id)
                & (BuildingUnit.community_id == Room.community_id),
            )
            .join(
                Building,
                (Building.id == Room.building_id)
                & (Building.tenant_id == Room.tenant_id)
                & (Building.community_id == Room.community_id),
            )
            .join(
                RoomSubjectBinding,
                (RoomSubjectBinding.room_id == Room.id)
                & (RoomSubjectBinding.tenant_id == Room.tenant_id)
                & (RoomSubjectBinding.community_id == Room.community_id),
            )
            .join(
                Subject,
                (Subject.id == RoomSubjectBinding.subject_id)
                & (Subject.tenant_id == RoomSubjectBinding.tenant_id),
            )
            .outerjoin(
                SubjectContact,
                (SubjectContact.subject_id == Subject.id)
                & (SubjectContact.tenant_id == Subject.tenant_id)
                & (SubjectContact.is_primary.is_(True))
                & (SubjectContact.status == "active")
                & (SubjectContact.deleted_at.is_(None)),
            )
            .where(
                Room.tenant_id == actor.tenant_id,
                Room.community_id == actor.community_id,
                Room.id.in_(allowed_room_ids),
                Room.deleted_at.is_(None),
                BuildingUnit.deleted_at.is_(None),
                Building.deleted_at.is_(None),
                RoomSubjectBinding.relation_type.in_(("primary_owner", "co_owner")),
                RoomSubjectBinding.status == "active",
                RoomSubjectBinding.deleted_at.is_(None),
                cast(RoomSubjectBinding.started_at, Date) <= resolved_on,
                (
                    RoomSubjectBinding.ended_at.is_(None)
                    | (cast(RoomSubjectBinding.ended_at, Date) >= resolved_on)
                ),
                Subject.tenant_id == actor.tenant_id,
                Subject.subject_type.in_("individual", "organization"),
                Subject.status == "active",
                Subject.deleted_at.is_(None),
            )
            .order_by(
                Building.name,
                BuildingUnit.sort_order,
                Room.floor_no,
                Room.position_order,
                Room.id,
                case(
                    (RoomSubjectBinding.relation_type == "primary_owner", 0),
                    (RoomSubjectBinding.relation_type == "co_owner", 1),
                    else_=2,
                ),
                RoomSubjectBinding.id,
            )
        )

    @staticmethod
    def _arrears_row(*, bill, room, unit, building) -> PropertyFeeArrearsRow:
        return PropertyFeeArrearsRow(
            building_name=building.name,
            unit_name=unit.name,
            room_name=room.display_name,
            billing_year=bill.billing_year,
            amount_payable=cents_to_money(bill.amount_payable_cents),
            amount_paid=cents_to_money(bill.amount_paid_cents),
            arrears_amount=cents_to_money(bill.amount_payable_cents - bill.amount_paid_cents),
            due_date=bill.due_date,
        )

    @staticmethod
    def _paid_row(*, bill, room, unit, building) -> PropertyFeePaidRow:
        return PropertyFeePaidRow(
            building_name=building.name,
            unit_name=unit.name,
            room_name=room.display_name,
            billing_year=bill.billing_year,
            amount_payable=cents_to_money(bill.amount_payable_cents),
            amount_paid=cents_to_money(bill.amount_paid_cents),
            arrears_amount=cents_to_money(bill.amount_payable_cents - bill.amount_paid_cents),
            due_date=bill.due_date,
        )

    @staticmethod
    def _room_export_row(
        *, room, unit, building, customer_type: str | None = None
    ) -> RoomExportRow:
        customer_nature = {
            "self_use": "自住",
            "investment": "投资",
            "tenant_use": "租住",
            "unknown": "未知",
        }.get(room.usage_purpose, room.usage_purpose)
        customer_type_label = {
            "individual": "个人",
            "organization": "单位",
        }.get(customer_type or "", "未知")
        return RoomExportRow(
            building_name=building.name,
            unit_name=unit.name,
            floor_no=room.floor_no,
            room_no=room.room_no,
            display_name=room.display_name,
            area_sqm=room.area_sqm,
            status=room.status,
            living_status=room.living_status,
            customer_nature=customer_nature,
            customer_type=customer_type_label,
            room_tags=list(room.room_tags or []),
        )

    @staticmethod
    def _room_utility_export_row(*, record, room, unit, building) -> RoomUtilityExportRow:
        return RoomUtilityExportRow(
            building_name=building.name,
            unit_name=unit.name,
            floor_no=room.floor_no,
            room_no=room.room_no,
            billing_year=record.billing_year,
            billing_month=record.billing_month,
            utility_type=record.utility_type,
            previous_reading=record.previous_reading,
            current_reading=record.current_reading,
            usage_amount=record.usage_amount,
            unit_price=record.unit_price,
            amount_payable=cents_to_money(record.amount_payable_cents),
            amount_paid=cents_to_money(record.amount_paid_cents),
            outstanding_amount=cents_to_money(
                max(0, record.amount_payable_cents - record.amount_paid_cents)
            ),
            due_date=record.due_date,
            payment_status=PostgresStatisticsRepository._utility_payment_status(record),
        )

    @staticmethod
    def _shop_export_row(*, shop, building) -> ShopExportRow:
        return ShopExportRow(
            building_name=building.name if building is not None else "",
            shop_no=shop.shop_no,
            floor_no=shop.floor_no,
            area_sqm=shop.area_sqm,
            business_type=shop.business_type or "",
            operation_status=shop.operation_status,
            status=shop.status,
        )

    @staticmethod
    def _shop_fee_arrears_row(*, bill, shop, building) -> ShopFeeArrearsRow:
        return ShopFeeArrearsRow(
            building_name=building.name if building is not None else "",
            shop_no=shop.shop_no,
            floor_no=shop.floor_no,
            billing_year=bill.billing_year,
            amount_payable=cents_to_money(bill.amount_payable_cents),
            amount_paid=cents_to_money(bill.amount_paid_cents),
            arrears_amount=cents_to_money(bill.amount_payable_cents - bill.amount_paid_cents),
            due_date=bill.due_date,
        )

    @staticmethod
    def _shop_fee_paid_row(*, bill, shop, building) -> ShopFeePaidRow:
        return ShopFeePaidRow(
            building_name=building.name if building is not None else "",
            shop_no=shop.shop_no,
            floor_no=shop.floor_no,
            billing_year=bill.billing_year,
            amount_payable=cents_to_money(bill.amount_payable_cents),
            amount_paid=cents_to_money(bill.amount_paid_cents),
            arrears_amount=cents_to_money(bill.amount_payable_cents - bill.amount_paid_cents),
            due_date=bill.due_date,
        )

    @staticmethod
    def _shop_fee_arrears_item(*, bill, shop, building) -> ShopFeeArrearsItem:
        return ShopFeeArrearsItem(
            bill_id=bill.id,
            shop_id=shop.id,
            **PostgresStatisticsRepository._shop_fee_arrears_row(
                bill=bill,
                shop=shop,
                building=building,
            ).model_dump(),
        )

    @staticmethod
    def _shop_fee_detail_item(*, bill, shop, building, today: date) -> ShopFeeStatisticsDetailItem:
        return ShopFeeStatisticsDetailItem(
            bill_id=bill.id,
            shop_id=shop.id,
            building_name=building.name if building is not None else "",
            shop_no=shop.shop_no,
            floor_no=shop.floor_no,
            billing_year=bill.billing_year,
            amount_payable=cents_to_money(bill.amount_payable_cents),
            amount_paid=cents_to_money(bill.amount_paid_cents),
            arrears_amount=cents_to_money(bill.amount_payable_cents - bill.amount_paid_cents),
            due_date=bill.due_date,
            status=PostgresStatisticsRepository._payment_status(
                amount_payable_cents=bill.amount_payable_cents,
                amount_paid_cents=bill.amount_paid_cents,
                due_date=bill.due_date,
                today=today,
            ),
        )

    @staticmethod
    def _shop_utility_export_row(*, record, shop, building) -> ShopUtilityExportRow:
        return ShopUtilityExportRow(
            building_name=building.name if building is not None else "",
            shop_no=shop.shop_no,
            floor_no=shop.floor_no,
            billing_year=record.billing_year,
            billing_month=record.billing_month,
            utility_type=record.utility_type,
            previous_reading=record.previous_reading,
            current_reading=record.current_reading,
            usage_amount=record.usage_amount,
            unit_price=record.unit_price,
            amount_payable=cents_to_money(record.amount_payable_cents),
            amount_paid=cents_to_money(record.amount_paid_cents),
            outstanding_amount=cents_to_money(
                max(0, record.amount_payable_cents - record.amount_paid_cents)
            ),
            due_date=record.due_date,
            payment_status=PostgresStatisticsRepository._utility_payment_status(record),
        )

    @staticmethod
    def _parking_space_export_row(*, space, ledger) -> ParkingSpaceExportRow:
        return ParkingSpaceExportRow(
            ledger_name=ledger.name,
            location_type="parking",
            space_no=space.space_no,
            floor_no=_legacy_floor_number(space.floor_label),
            zone_code=space.zone_name,
            space_type=space.space_type,
            charging_capability="enabled" if space.charging_enabled else "disabled",
            occupancy_status="registered",
            status=space.status,
        )

    def _vehicle_export_row(self, *, room, unit, building, vehicle, binding) -> VehicleExportRow:
        if self.vehicle_protector is None:
            raise RuntimeError("vehicle data protector is required for vehicles export")
        plate = self.vehicle_protector.decrypt_plate_number(vehicle.plate_number_ciphertext)
        return VehicleExportRow(
            building_name=building.name,
            unit_name=unit.name,
            floor_no=room.floor_no,
            room_no=room.room_no,
            display_name=room.display_name,
            plate_number=self.vehicle_protector.mask_plate_number(plate),
            plate_color=vehicle.plate_color,
            vehicle_type=vehicle.vehicle_type,
            brand=vehicle.brand,
            relation_type=binding.relation_type,
            source=binding.source,
            started_at=binding.started_at,
        )

    @staticmethod
    def _annual_parking_fee_export_row(
        *,
        space,
        ledger,
        billing_year,
        amount_payable_cents,
        amount_paid_cents,
        due_date,
        today: date,
    ) -> AnnualParkingFeeExportRow:
        arrears_cents = max(0, int(amount_payable_cents or 0) - int(amount_paid_cents or 0))
        status = "paid" if arrears_cents == 0 else "overdue" if due_date < today else "unpaid"
        return AnnualParkingFeeExportRow(
            ledger_name=ledger.name,
            space_no=space.space_no,
            floor_no=_legacy_floor_number(space.floor_label),
            zone_code=space.zone_name,
            billing_year=int(billing_year),
            amount_payable=cents_to_money(int(amount_payable_cents or 0)),
            amount_paid=cents_to_money(int(amount_paid_cents or 0)),
            arrears_amount=cents_to_money(arrears_cents),
            due_date=due_date,
            status=status,
        )

    @staticmethod
    def _unassigned_parking_utility_export_row(
        *,
        record,
        space,
        ledger,
    ) -> UnassignedParkingUtilityExportRow:
        return UnassignedParkingUtilityExportRow(
            ledger_name=ledger.name,
            space_no=space.space_no,
            floor_no=_legacy_floor_number(space.floor_label),
            zone_code=space.zone_name,
            billing_year=record.billing_year,
            billing_month=record.billing_month,
            utility_type=record.utility_type,
            previous_reading=record.previous_reading,
            current_reading=record.current_reading,
            usage_amount=record.usage_amount,
            unit_price=record.unit_price,
            amount_payable=cents_to_money(record.amount_payable_cents),
            amount_paid=cents_to_money(record.amount_paid_cents),
            outstanding_amount=cents_to_money(
                max(0, record.amount_payable_cents - record.amount_paid_cents)
            ),
            due_date=record.due_date,
            payment_status=PostgresStatisticsRepository._utility_payment_status(record),
        )

    def _resident_export_row(
        self,
        *,
        room,
        unit,
        building,
        binding,
        person,
        primary_phone,
    ) -> ResidentExportRow:
        phone_number = ""
        if primary_phone is not None:
            if self.person_protector is None:
                raise RuntimeError("person data protector is required for residents export")
            phone_number = self.person_protector.mask_phone(
                self.person_protector.decrypt_phone(primary_phone.value_ciphertext)
            )
        return ResidentExportRow(
            building_name=building.name,
            unit_name=unit.name,
            floor_no=room.floor_no,
            room_no=room.room_no,
            display_name=room.display_name,
            resident_name=_subject_display_name(person),
            relation_type=binding.relation_type,
            phone_number=phone_number,
            person_status=person.status,
            source=binding.source,
            started_at=binding.started_at,
        )

    def _owner_export_row(
        self,
        *,
        room,
        unit,
        building,
        binding,
        person,
        primary_phone,
    ) -> OwnerExportRow:
        phone_number = ""
        if primary_phone is not None:
            if self.person_protector is None:
                raise RuntimeError("person data protector is required for owners export")
            phone_number = self.person_protector.mask_phone(
                self.person_protector.decrypt_phone(primary_phone.value_ciphertext)
            )
        return OwnerExportRow(
            building_name=building.name,
            unit_name=unit.name,
            floor_no=room.floor_no,
            room_no=room.room_no,
            display_name=room.display_name,
            resident_name=_subject_display_name(person),
            relation_type=binding.relation_type,
            phone_number=phone_number,
            person_status=person.status,
            source=binding.source,
            started_at=binding.started_at,
        )

    @staticmethod
    def _arrears_item(*, bill, room, unit, building, today: date) -> PropertyFeeArrearsItem:
        status = PostgresStatisticsRepository._payment_status(
            amount_payable_cents=bill.amount_payable_cents,
            amount_paid_cents=bill.amount_paid_cents,
            due_date=bill.due_date,
            today=today,
        )
        return PropertyFeeArrearsItem(
            bill_id=bill.id,
            room_id=room.id,
            **PostgresStatisticsRepository._arrears_row(
                bill=bill,
                room=room,
                unit=unit,
                building=building,
            ).model_dump(exclude={"status"}),
            status="overdue" if status == "overdue" else "unpaid",
        )

    @staticmethod
    def _property_fee_detail_item(
        *, bill, room, unit, building, today: date
    ) -> PropertyFeeStatisticsDetailItem:
        return PropertyFeeStatisticsDetailItem(
            bill_id=bill.id,
            room_id=room.id,
            building_name=building.name,
            unit_name=unit.name,
            room_name=room.display_name,
            billing_year=bill.billing_year,
            amount_payable=cents_to_money(bill.amount_payable_cents),
            amount_paid=cents_to_money(bill.amount_paid_cents),
            arrears_amount=cents_to_money(bill.amount_payable_cents - bill.amount_paid_cents),
            due_date=bill.due_date,
            status=PostgresStatisticsRepository._payment_status(
                amount_payable_cents=bill.amount_payable_cents,
                amount_paid_cents=bill.amount_paid_cents,
                due_date=bill.due_date,
                today=today,
            ),
        )

    @staticmethod
    def _utility_detail_item(*, row) -> UtilityStatisticsDetailItem:
        amount_payable_cents = int(row.amount_payable_cents)
        amount_paid_cents = int(row.amount_paid_cents)
        return UtilityStatisticsDetailItem(
            record_id=row.record_id,
            asset_type=row.asset_type,
            asset_name=row.asset_name,
            billing_month=int(row.billing_month),
            utility_type=row.utility_type,
            amount_payable=cents_to_money(amount_payable_cents),
            amount_paid=cents_to_money(amount_paid_cents),
            arrears_amount=cents_to_money(max(0, amount_payable_cents - amount_paid_cents)),
            due_date=row.due_date,
            status=PostgresStatisticsRepository._utility_status(
                amount_payable_cents=amount_payable_cents,
                amount_paid_cents=amount_paid_cents,
            ),
        )

    @staticmethod
    def _payment_status(
        *, amount_payable_cents: int, amount_paid_cents: int, due_date: date, today: date
    ) -> str:
        if amount_paid_cents >= amount_payable_cents:
            return "paid"
        if due_date < today:
            return "overdue"
        return "unpaid"

    @staticmethod
    def _utility_status(*, amount_payable_cents: int, amount_paid_cents: int) -> str:
        if amount_payable_cents > 0 and amount_paid_cents >= amount_payable_cents:
            return "paid"
        if amount_paid_cents > 0:
            return "partially_paid"
        return "unpaid"

    @staticmethod
    def _utility_payment_status(record) -> str:
        return PostgresStatisticsRepository._utility_status(
            amount_payable_cents=int(record.amount_payable_cents or 0),
            amount_paid_cents=int(record.amount_paid_cents or 0),
        )

    async def _get_property_fee_card(
        self,
        *,
        actor: StatisticsActorScope,
        year: int,
        month: int | None,
        resolved_on: date,
        allowed_room_ids,
    ) -> PropertyFeeStatisticsCard:
        outstanding = PropertyFeeBill.amount_payable_cents - PropertyFeeBill.amount_paid_cents
        unpaid = outstanding > 0
        overdue = and_(unpaid, PropertyFeeBill.due_date < resolved_on)
        bill_conditions = [
            PropertyFeeBill.tenant_id == actor.tenant_id,
            PropertyFeeBill.community_id == actor.community_id,
            PropertyFeeBill.billing_year == year,
            PropertyFeeBill.status != "void",
            Room.id.in_(allowed_room_ids),
            Room.deleted_at.is_(None),
        ]
        if month is not None:
            month_start = date(year, month, 1)
            bill_conditions.extend(
                [
                    PropertyFeeBill.billing_period_start <= month_start,
                    PropertyFeeBill.billing_period_end >= month_start,
                ]
            )
        values = (
            await self.session.execute(
                select(
                    func.count(func.distinct(PropertyFeeBill.room_id)),
                    func.count(
                        func.distinct(case((outstanding <= 0, PropertyFeeBill.room_id), else_=None))
                    ),
                    func.count(func.distinct(case((unpaid, PropertyFeeBill.room_id), else_=None))),
                    func.count(func.distinct(case((overdue, PropertyFeeBill.room_id), else_=None))),
                    func.coalesce(
                        func.sum(case((overdue, outstanding), else_=0)),
                        0,
                    ),
                )
                .join(
                    Room,
                    (Room.id == PropertyFeeBill.room_id)
                    & (Room.tenant_id == PropertyFeeBill.tenant_id)
                    & (Room.community_id == PropertyFeeBill.community_id),
                )
                .where(*bill_conditions)
            )
        ).one()
        breakdown_rows = (
            await self.session.execute(
                self._property_fee_building_breakdown_statement(
                    actor=actor,
                    year=year,
                    month=month,
                    resolved_on=resolved_on,
                    allowed_room_ids=allowed_room_ids,
                )
            )
        ).all()
        return PropertyFeeStatisticsCard(
            billed_households=values[0] or 0,
            paid_households=values[1] or 0,
            unpaid_households=values[2] or 0,
            overdue_households=values[3] or 0,
            overdue_amount=cents_to_money(values[4] or 0),
            building_breakdown=[
                PropertyFeeBuildingBreakdown(
                    building_id=building_id,
                    building_name=building_name,
                    room_count=room_count,
                    overdue_households=overdue_households,
                )
                for building_id, building_name, room_count, overdue_households in breakdown_rows
            ],
        )

    @staticmethod
    def _property_fee_building_breakdown_statement(
        *,
        actor: StatisticsActorScope,
        year: int,
        month: int | None,
        resolved_on: date,
        allowed_room_ids,
    ):
        overdue = and_(
            PropertyFeeBill.amount_paid_cents < PropertyFeeBill.amount_payable_cents,
            PropertyFeeBill.due_date < resolved_on,
        )
        bill_join_conditions = [
            PropertyFeeBill.room_id == Room.id,
            PropertyFeeBill.tenant_id == Room.tenant_id,
            PropertyFeeBill.community_id == Room.community_id,
            PropertyFeeBill.billing_year == year,
            PropertyFeeBill.status != "void",
        ]
        if month is not None:
            month_start = date(year, month, 1)
            bill_join_conditions.extend(
                [
                    PropertyFeeBill.billing_period_start <= month_start,
                    PropertyFeeBill.billing_period_end >= month_start,
                ]
            )
        return (
            select(
                Building.id,
                Building.name,
                func.count(func.distinct(Room.id)),
                func.count(func.distinct(case((overdue, PropertyFeeBill.room_id), else_=None))),
            )
            .select_from(Room)
            .join(
                Building,
                (Building.id == Room.building_id)
                & (Building.tenant_id == Room.tenant_id)
                & (Building.community_id == Room.community_id),
            )
            .outerjoin(
                PropertyFeeBill,
                and_(*bill_join_conditions),
            )
            .where(
                Room.id.in_(allowed_room_ids),
                Building.tenant_id == actor.tenant_id,
                Building.community_id == actor.community_id,
                Building.deleted_at.is_(None),
            )
            .group_by(Building.id, Building.name)
            .order_by(Building.name, Building.id)
        )

    async def _resolve_asset_scope(
        self,
        *,
        actor: StatisticsActorScope,
        resolved_on: date,
    ) -> ResourceScope:
        # Authorization has already resolved the active member resource scope.
        return actor.resource_scope

    def _allowed_room_ids_for_scopes(
        self,
        *,
        actor: StatisticsActorScope,
        scopes: tuple[ResourceScope, ...],
        resolved_on: date,
    ):
        statements = [
            self._allowed_room_ids_statement(
                actor=actor,
                asset_scope=scope,
                resolved_on=resolved_on,
            )
            for scope in scopes
        ]
        if len(statements) == 1:
            return statements[0]
        return select(Room.id).where(*(Room.id.in_(statement) for statement in statements))

    @staticmethod
    def _allowed_room_ids_statement(
        *,
        actor: StatisticsActorScope,
        asset_scope: ResourceScope,
        resolved_on: date,
    ):
        statement = select(Room.id).where(
            Room.tenant_id == actor.tenant_id,
            Room.community_id == actor.community_id,
            Room.deleted_at.is_(None),
        )
        if asset_scope.all_resources:
            return statement

        conditions = []
        if asset_scope.building_ids:
            conditions.append(Room.building_id.in_(asset_scope.building_ids))
        if asset_scope.room_building_ids:
            conditions.append(Room.building_id.in_(asset_scope.room_building_ids))
        if asset_scope.room_ids:
            conditions.append(Room.id.in_(asset_scope.room_ids))
        return statement.where(or_(*conditions) if conditions else false())
