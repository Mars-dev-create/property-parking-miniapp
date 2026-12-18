import logging
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, Query, Request

from app.api.v1.auth import (
    AuthenticatedSessionDependency,
    SessionDependency,
    require_business_time,
)
from app.core.cursor_pagination import InvalidCursorError
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.organization.resource_scope import ResourceScope
from app.domains.room_features.catalog import RoomFeatureCode
from app.domains.statistics.postgres_repository import (
    PostgresStatisticsRepository,
    StatisticsActorScope,
)
from app.domains.statistics.schemas import (
    OccupancyStatisticsData,
    ParkingStatisticsCard,
    ParkingStatisticsDetailData,
    PropertyFeeArrearsData,
    PropertyFeeStatisticsDetailData,
    PropertyFeeTrendsData,
    RoomStatisticsDetailData,
    RoomUtilityTrendsData,
    ShopFeeArrearsData,
    ShopFeeStatisticsDetailData,
    ShopFeeTrendsData,
    ShopStatisticsCard,
    ShopStatisticsDetailData,
    StatisticsDashboardData,
    StatisticsDataType,
    StatisticsExportKey,
    StatisticsFilterOptionsData,
    StatisticsOverviewData,
    StatisticsPaymentType,
    StatisticsRoomFeatureRoomListData,
    StatisticsRoomGroupCode,
    StatisticsRoomGroupRoomListData,
    StatisticsSummaryData,
    StatisticsTrendsData,
    StatisticsTrendType,
    UtilityStatisticsDetailData,
)
from app.domains.subscriptions.schemas import CurrentEntitlementsData
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()
logger = logging.getLogger(__name__)

RoomFeaturePath = Annotated[RoomFeatureCode, Path()]
RoomGroupPath = Annotated[StatisticsRoomGroupCode, Path()]
OptionalCursor = Annotated[str | None, Query(max_length=1024)]
PageSize = Annotated[int, Query(ge=1, le=100)]


@dataclass(frozen=True)
class ResolvedStatisticsEntitlements:
    value: CurrentEntitlementsData

    def allows(self, code: str) -> bool:
        return any(item.code == code and item.available for item in self.value.entitlements)


@router.get(
    "/filter-options",
    response_model=SuccessResponse[StatisticsFilterOptionsData],
    summary="查询统计页可用筛选项",
)
async def get_statistics_filter_options(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[StatisticsFilterOptionsData]:
    actor, entitlements = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.structure",
    )
    full_statistics = entitlements.allows("statistics.full")
    data = await PostgresStatisticsRepository(session).get_filter_options(
        actor=actor,
        include_full_statistics=full_statistics,
        include_shop=full_statistics and entitlements.allows("shop.enabled"),
        include_parking=full_statistics and entitlements.allows("parking.enabled"),
        available_export_keys=available_statistics_export_keys(
            context=context,
            entitlements=entitlements,
            include_full_statistics=full_statistics,
            include_shop=full_statistics and entitlements.allows("shop.enabled"),
            include_parking=full_statistics and entitlements.allows("parking.enabled"),
        ),
    )
    logger.info(
        "statistics.filter_options.completed request_id=%s year_count=%s "
        "building_count=%s ledger_count=%s",
        get_request_id(request),
        len(data.years),
        len(data.buildings),
        len(data.parking_ledgers),
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


def available_statistics_export_keys(
    *,
    context: AuthenticatedSessionDependency,
    entitlements: ResolvedStatisticsEntitlements,
    include_full_statistics: bool,
    include_shop: bool,
    include_parking: bool,
) -> list[StatisticsExportKey]:
    grant = context.grant
    can_export = (
        grant is not None
        and "export.execute" in grant.permissions
        and grant.member_id_for("export.execute") is not None
        and entitlements.allows("export.enabled")
    )
    if not can_export:
        return []

    keys: list[StatisticsExportKey] = ["rooms", "residents", "owners", "vehicles"]
    if include_full_statistics:
        keys.extend(["property_fee_arrears", "property_fee_paid", "room_utilities"])
    if include_shop:
        keys.extend(["shops", "shop_fee_arrears", "shop_fee_paid", "shop_utilities"])
    if include_parking:
        keys.extend(["parking_spaces", "annual_parking_fees", "parking_utilities"])
    return keys


@router.get(
    "/dashboard",
    response_model=SuccessResponse[StatisticsDashboardData],
    summary="查询统计页筛选后的卡片与水电趋势",
)
async def get_statistics_dashboard(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    building_id: UUID | None = None,
    parking_ledger_id: UUID | None = None,
    data_type: StatisticsDataType = "all",
) -> SuccessResponse[StatisticsDashboardData]:
    actor, entitlements = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.structure",
    )
    full_statistics = entitlements.allows("statistics.full")
    data = await PostgresStatisticsRepository(session).get_dashboard(
        actor=actor,
        year=year,
        month=month,
        data_type=data_type,
        include_property_fee=full_statistics,
        include_shop=full_statistics and entitlements.allows("shop.enabled"),
        include_parking=full_statistics and entitlements.allows("parking.enabled"),
        building_id=building_id,
        parking_ledger_id=parking_ledger_id,
    )
    logger.info(
        "statistics.dashboard.completed request_id=%s year=%s month=%s data_type=%s card_count=%s",
        get_request_id(request),
        year,
        month,
        data_type,
        len(data.cards),
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/overview",
    response_model=SuccessResponse[StatisticsOverviewData],
    summary="查询统计页顶部总览指标与缴费分析",
)
async def get_statistics_overview(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
    building_id: UUID | None = None,
    payment_type: StatisticsPaymentType = "property_fee",
) -> SuccessResponse[StatisticsOverviewData]:
    actor, entitlements = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.structure",
    )
    full_statistics = entitlements.allows("statistics.full")
    data = await PostgresStatisticsRepository(session).get_overview(
        actor=actor,
        year=year,
        payment_type=payment_type,
        include_property_fee=full_statistics,
        include_shop=full_statistics and entitlements.allows("shop.enabled"),
        include_parking=full_statistics and entitlements.allows("parking.enabled"),
        building_id=building_id,
    )
    logger.info(
        "statistics.overview.completed request_id=%s year=%s building_id=%s payment_type=%s",
        get_request_id(request),
        year,
        building_id,
        payment_type,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/room-features/{feature_code}/rooms",
    response_model=SuccessResponse[StatisticsRoomFeatureRoomListData],
    summary="游标分页下钻户号特征统计",
)
async def statistics_room_feature_rooms(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    feature_code: RoomFeaturePath,
    building_id: UUID | None = None,
    cursor: OptionalCursor = None,
    page_size: PageSize = 30,
) -> SuccessResponse[StatisticsRoomFeatureRoomListData]:
    # Keep the feature-specific permission contract while reading the business
    # table directly; the returned feature scopes are intersected with the
    # statistics scope so a broader statistics grant cannot widen sensitive
    # household features.
    feature_statistics = authorize_context(
        context,
        AuthorizationRequirement(
            permission="room_feature.statistics",
            operation_name="户号特征统计权限",
            entitlement_code="building.enabled",
        ),
    )
    feature_read = authorize_context(
        context,
        AuthorizationRequirement(
            permission="room_feature.read",
            operation_name="户号特征查看权限",
            entitlement_code="building.enabled",
        ),
    )
    actor, _ = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.structure",
    )
    try:
        data = await PostgresStatisticsRepository(session).room_feature_rooms(
            actor=actor,
            feature_code=feature_code,
            building_id=building_id,
            cursor=cursor,
            page_size=page_size,
            feature_scopes=(
                feature_statistics.resource_scope,
                feature_read.resource_scope,
            ),
        )
    except InvalidCursorError as error:
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="分页游标无效，请重新加载户号特征明细",
        ) from error
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/room-groups/{group_code}/rooms",
    response_model=SuccessResponse[StatisticsRoomGroupRoomListData],
    summary="游标分页下钻统计户号分组",
)
async def statistics_room_group_rooms(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    group_code: RoomGroupPath,
    year: int = Query(ge=2000, le=2100),
    building_id: UUID | None = None,
    cursor: OptionalCursor = None,
    page_size: PageSize = 30,
) -> SuccessResponse[StatisticsRoomGroupRoomListData]:
    actor, _ = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.structure",
    )
    if group_code == "care_households":
        feature_statistics = authorize_context(
            context,
            AuthorizationRequirement(
                permission="room_feature.statistics",
                operation_name="户号特征统计权限",
                entitlement_code="building.enabled",
            ),
        )
        feature_read = authorize_context(
            context,
            AuthorizationRequirement(
                permission="room_feature.read",
                operation_name="户号特征查看权限",
                entitlement_code="building.enabled",
            ),
        )
        feature_scopes: tuple[ResourceScope, ...] = (
            feature_statistics.resource_scope,
            feature_read.resource_scope,
        )
    else:
        feature_scopes = ()
    try:
        data = await PostgresStatisticsRepository(session).room_group_rooms(
            actor=actor,
            group_code=group_code,
            year=year,
            building_id=building_id,
            cursor=cursor,
            page_size=page_size,
            feature_scopes=feature_scopes,
        )
    except InvalidCursorError as error:
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="分页游标无效，请重新加载户号分组明细",
        ) from error
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


async def resolve_statistics_access(
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    *,
    permission: str,
    entitlement: str,
) -> tuple[StatisticsActorScope, ResolvedStatisticsEntitlements]:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission=permission,
            operation_name="统计查看",
            entitlement_code=entitlement,
        ),
    )
    business_time = require_business_time(context)
    entitlements = ResolvedStatisticsEntitlements(context.entitlements)  # type: ignore[arg-type]
    return (
        StatisticsActorScope(
            user_id=authorization.user_id,
            member_id=authorization.member_id,
            tenant_id=authorization.tenant_id,
            community_id=authorization.community_id,
            resource_scope=authorization.resource_scope,
            business_date=business_time.business_date,
        ),
        entitlements,
    )


async def resolve_shop_statistics_access(
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    *,
    permission: str,
    entitlement: str,
) -> tuple[StatisticsActorScope, ResolvedStatisticsEntitlements]:
    actor, entitlements = await resolve_statistics_access(
        context,
        session,
        permission=permission,
        entitlement=entitlement,
    )
    if not entitlements.allows("shop.enabled"):
        raise AppError(
            status_code=403,
            code=ErrorCode.ENTITLEMENT_REQUIRED,
            message="当前套餐不包含商铺统计能力",
        )
    return actor, entitlements


async def resolve_parking_statistics_access(
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    *,
    permission: str,
    entitlement: str,
) -> tuple[StatisticsActorScope, ResolvedStatisticsEntitlements]:
    actor, entitlements = await resolve_statistics_access(
        context,
        session,
        permission=permission,
        entitlement=entitlement,
    )
    if not entitlements.allows("parking.enabled"):
        raise AppError(
            status_code=403,
            code=ErrorCode.ENTITLEMENT_REQUIRED,
            message="当前套餐不包含车位统计能力",
        )
    return actor, entitlements


@router.get(
    "/summary",
    response_model=SuccessResponse[StatisticsSummaryData],
    summary="查询当前授权范围的结构与物业费汇总",
)
async def get_statistics_summary(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
) -> SuccessResponse[StatisticsSummaryData]:
    actor, entitlements = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.structure",
    )
    data = await PostgresStatisticsRepository(session).get_summary(
        actor=actor,
        year=year,
        include_property_fee=entitlements.allows("statistics.full"),
        include_shop=entitlements.allows("statistics.full") and entitlements.allows("shop.enabled"),
        include_parking=entitlements.allows("statistics.full")
        and entitlements.allows("parking.enabled"),
    )
    logger.info(
        "statistics.summary.completed request_id=%s year=%s card_count=%s",
        get_request_id(request),
        year,
        len(data.cards),
    )
    return SuccessResponse(
        data=data,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.get(
    "/arrears",
    response_model=SuccessResponse[PropertyFeeArrearsData],
    summary="查询当前授权范围的物业费欠费明细",
)
async def get_property_fee_arrears(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    building_id: UUID | None = None,
    month: int | None = Query(default=None, ge=1, le=12),
) -> SuccessResponse[PropertyFeeArrearsData]:
    actor, _ = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_property_fee_arrears(
        actor=actor,
        year=year,
        page=page,
        page_size=page_size,
        building_id=building_id,
        month=month,
    )
    logger.info(
        "statistics.arrears.completed request_id=%s year=%s month=%s page=%s "
        "item_count=%s total=%s",
        get_request_id(request),
        year,
        month,
        page,
        len(data.items),
        data.total,
    )
    return SuccessResponse(
        data=data,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.get(
    "/room-details",
    response_model=SuccessResponse[RoomStatisticsDetailData],
    summary="分页查询当前授权范围的户号统计明细",
)
async def get_room_details(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    building_id: UUID | None = None,
    keyword: Annotated[str | None, Query(min_length=1, max_length=80)] = None,
) -> SuccessResponse[RoomStatisticsDetailData]:
    actor, _ = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.structure",
    )
    data = await PostgresStatisticsRepository(session).get_room_details(
        actor=actor,
        page=page,
        page_size=page_size,
        building_id=building_id,
        keyword=keyword.strip() if keyword else None,
    )
    logger.info(
        "statistics.room_details.completed request_id=%s page=%s item_count=%s total=%s",
        get_request_id(request),
        page,
        len(data.items),
        data.total,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/property-fee-details",
    response_model=SuccessResponse[PropertyFeeStatisticsDetailData],
    summary="分页查询当前授权范围的物业费统计明细",
)
async def get_property_fee_details(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    building_id: UUID | None = None,
) -> SuccessResponse[PropertyFeeStatisticsDetailData]:
    actor, _ = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_property_fee_details(
        actor=actor,
        year=year,
        month=month,
        page=page,
        page_size=page_size,
        building_id=building_id,
    )
    logger.info(
        "statistics.property_fee_details.completed request_id=%s year=%s month=%s page=%s "
        "item_count=%s total=%s",
        get_request_id(request),
        year,
        month,
        page,
        len(data.items),
        data.total,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/utility-details",
    response_model=SuccessResponse[UtilityStatisticsDetailData],
    summary="分页查询当前授权范围的水电统计明细",
)
async def get_utility_details(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    building_id: UUID | None = None,
    parking_ledger_id: UUID | None = None,
) -> SuccessResponse[UtilityStatisticsDetailData]:
    actor, entitlements = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_utility_details(
        actor=actor,
        year=year,
        month=month,
        page=page,
        page_size=page_size,
        include_shop=entitlements.allows("shop.enabled"),
        include_parking=entitlements.allows("parking.enabled"),
        building_id=building_id,
        parking_ledger_id=parking_ledger_id,
    )
    logger.info(
        "statistics.utility_details.completed request_id=%s year=%s month=%s page=%s "
        "item_count=%s total=%s",
        get_request_id(request),
        year,
        month,
        page,
        len(data.items),
        data.total,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/fee-trends",
    response_model=SuccessResponse[RoomUtilityTrendsData],
    summary="查询当前授权范围的户号水电月度趋势",
)
async def get_room_utility_trends(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
) -> SuccessResponse[RoomUtilityTrendsData]:
    actor, _ = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_room_utility_trends(
        actor=actor,
        year=year,
    )
    logger.info(
        "statistics.room_utility_trends.completed request_id=%s year=%s month_count=%s",
        get_request_id(request),
        year,
        len(data.items),
    )
    return SuccessResponse(
        data=data,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.get(
    "/trends",
    response_model=SuccessResponse[StatisticsTrendsData],
    summary="查询统计模块月度趋势",
)
async def get_statistics_trends(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    trend_type: StatisticsTrendType,
    year: int = Query(ge=2000, le=2100),
    building_id: UUID | None = None,
    parking_ledger_id: UUID | None = None,
) -> SuccessResponse[StatisticsTrendsData]:
    if trend_type == "structure":
        actor, entitlements = await resolve_statistics_access(
            context,
            session,
            permission="statistics.read",
            entitlement="statistics.structure",
        )
    elif trend_type in {"shop", "shop_fee"}:
        actor, entitlements = await resolve_shop_statistics_access(
            context,
            session,
            permission="statistics.read",
            entitlement="statistics.full",
        )
    elif trend_type == "parking":
        actor, entitlements = await resolve_parking_statistics_access(
            context,
            session,
            permission="statistics.read",
            entitlement="statistics.full",
        )
    else:
        actor, entitlements = await resolve_statistics_access(
            context,
            session,
            permission="statistics.read",
            entitlement="statistics.full",
        )
    data = await PostgresStatisticsRepository(session).get_trends(
        actor=actor,
        trend_type=trend_type,
        year=year,
        building_id=building_id,
        parking_ledger_id=parking_ledger_id,
        include_shop=entitlements.allows("shop.enabled"),
        include_parking=entitlements.allows("parking.enabled"),
    )
    logger.info(
        "statistics.trends.completed request_id=%s trend_type=%s year=%s month_count=%s",
        get_request_id(request),
        trend_type,
        year,
        len(data.items),
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/property-fee-trends",
    response_model=SuccessResponse[PropertyFeeTrendsData],
    summary="查询当前授权范围的物业费月度趋势",
)
async def get_property_fee_trends(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
    building_id: UUID | None = None,
) -> SuccessResponse[PropertyFeeTrendsData]:
    actor, _ = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_property_fee_trends(
        actor=actor,
        year=year,
        building_id=building_id,
    )
    logger.info(
        "statistics.fee_trends.completed request_id=%s year=%s month_count=%s",
        get_request_id(request),
        year,
        len(data.items),
    )
    return SuccessResponse(
        data=data,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.get(
    "/occupancy",
    response_model=SuccessResponse[OccupancyStatisticsData],
    summary="查询当前授权范围的商铺出租率与车位登记率",
)
async def get_occupancy_statistics(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[OccupancyStatisticsData]:
    actor, _ = await resolve_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.structure",
    )
    data = await PostgresStatisticsRepository(session).get_occupancy(actor=actor)
    logger.info(
        "statistics.occupancy.completed request_id=%s shop_total=%s parking_total=%s",
        get_request_id(request),
        data.shop.total_count,
        data.parking_space.total_count,
    )
    return SuccessResponse(
        data=data,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.get(
    "/shop-summary",
    response_model=SuccessResponse[ShopStatisticsCard],
    summary="查询当前授权范围的商铺数量、出租和费用汇总",
)
async def get_shop_statistics(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
) -> SuccessResponse[ShopStatisticsCard]:
    actor, _ = await resolve_shop_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_shop_statistics(
        actor=actor,
        year=year,
    )
    logger.info(
        "statistics.shop_summary.completed request_id=%s year=%s shop_count=%s",
        get_request_id(request),
        year,
        data.total_count,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/shop-details",
    response_model=SuccessResponse[ShopStatisticsDetailData],
    summary="分页查询当前授权范围的商铺统计明细",
)
async def get_shop_details(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    building_id: UUID | None = None,
) -> SuccessResponse[ShopStatisticsDetailData]:
    actor, _ = await resolve_shop_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_shop_details(
        actor=actor,
        page=page,
        page_size=page_size,
        building_id=building_id,
    )
    logger.info(
        "statistics.shop_details.completed request_id=%s page=%s item_count=%s total=%s",
        get_request_id(request),
        page,
        len(data.items),
        data.total,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/parking-summary",
    response_model=SuccessResponse[ParkingStatisticsCard],
    summary="查询当前授权范围的车位数量和登记汇总",
)
async def get_parking_statistics(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
) -> SuccessResponse[ParkingStatisticsCard]:
    actor, _ = await resolve_parking_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_parking_statistics(
        actor=actor,
        year=year,
    )
    logger.info(
        "statistics.parking_summary.completed request_id=%s year=%s parking_count=%s",
        get_request_id(request),
        year,
        data.total_count,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/parking-details",
    response_model=SuccessResponse[ParkingStatisticsDetailData],
    summary="分页查询当前授权范围的车位统计明细",
)
async def get_parking_details(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    parking_ledger_id: UUID | None = None,
) -> SuccessResponse[ParkingStatisticsDetailData]:
    actor, _ = await resolve_parking_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_parking_details(
        actor=actor,
        page=page,
        page_size=page_size,
        parking_ledger_id=parking_ledger_id,
    )
    logger.info(
        "statistics.parking_details.completed request_id=%s page=%s item_count=%s total=%s",
        get_request_id(request),
        page,
        len(data.items),
        data.total,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/shop-arrears",
    response_model=SuccessResponse[ShopFeeArrearsData],
    summary="查询当前授权范围的商铺费欠费明细",
)
async def get_shop_fee_arrears(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    building_id: UUID | None = None,
) -> SuccessResponse[ShopFeeArrearsData]:
    actor, _ = await resolve_shop_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_shop_fee_arrears(
        actor=actor,
        year=year,
        page=page,
        page_size=page_size,
        building_id=building_id,
    )
    logger.info(
        "statistics.shop_arrears.completed request_id=%s year=%s page=%s item_count=%s total=%s",
        get_request_id(request),
        year,
        page,
        len(data.items),
        data.total,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/shop-fee-trends",
    response_model=SuccessResponse[ShopFeeTrendsData],
    summary="查询当前授权范围的商铺费月度趋势",
)
async def get_shop_fee_trends(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
    building_id: UUID | None = None,
) -> SuccessResponse[ShopFeeTrendsData]:
    actor, _ = await resolve_shop_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_shop_fee_trends(
        actor=actor,
        year=year,
        building_id=building_id,
    )
    logger.info(
        "statistics.shop_fee_trends.completed request_id=%s year=%s month_count=%s",
        get_request_id(request),
        year,
        len(data.items),
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/shop-fee-details",
    response_model=SuccessResponse[ShopFeeStatisticsDetailData],
    summary="分页查询当前授权范围的商铺缴费统计明细",
)
async def get_shop_fee_details(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    building_id: UUID | None = None,
) -> SuccessResponse[ShopFeeStatisticsDetailData]:
    actor, _ = await resolve_shop_statistics_access(
        context,
        session,
        permission="statistics.read",
        entitlement="statistics.full",
    )
    data = await PostgresStatisticsRepository(session).get_shop_fee_details(
        actor=actor,
        year=year,
        month=month,
        page=page,
        page_size=page_size,
        building_id=building_id,
    )
    logger.info(
        "statistics.shop_fee_details.completed request_id=%s year=%s month=%s page=%s "
        "item_count=%s total=%s",
        get_request_id(request),
        year,
        month,
        page,
        len(data.items),
        data.total,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
