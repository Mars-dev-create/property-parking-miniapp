from datetime import UTC, datetime
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Query, Request, status

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import (
    AuthenticatedSessionDependency,
    SessionDependency,
    require_business_time,
)
from app.core.cursor_pagination import InvalidCursorError
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.assets.cascade import AssetCascadeBlockedError
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.billing.service import BillingRuleViolationError
from app.domains.buildings.postgres_repository import (
    BuildingActorScope,
    BuildingDuplicateError,
    BuildingNotFoundError,
    FloorNotFoundError,
    PostgresBuildingRepository,
    RoomCapacityError,
    RoomDuplicateError,
    RoomHasDependenciesError,
    RoomNotFoundError,
    UnitNotFoundError,
)
from app.domains.buildings.schemas import (
    BuildingDeletedData,
    BuildingDetailData,
    BuildingListData,
    BuildingMutationData,
    BuildingPreviewData,
    BuildingStatus,
    BuildingUnitMutationData,
    CreateBuildingData,
    CreateBuildingRequest,
    CreateBuildingUnitRequest,
    CreatedRoomData,
    CreateRoomCommunicationLogRequest,
    CreateUnitRoomRequest,
    DeleteBuildingRequest,
    DeleteRoomRequest,
    PreviewBuildingRequest,
    RoomCommunicationLogData,
    RoomCommunicationLogListData,
    RoomDeletedData,
    RoomDetailData,
    RoomPropertyFeeYearsData,
    UnitRoomListData,
    UpdateBuildingRequest,
    UpdateBuildingUnitRequest,
    UpdateRoomPropertyFeeYearsRequest,
    UpdateRoomRequest,
)
from app.domains.buildings.service import (
    AdditionalUnitEmptyError,
    BuildingGenerationLimitError,
    BuildingGenerationUnavailableError,
    BuildingPreviewConflictError,
    BuildingStateConflictError,
    ManualRoomNumberError,
    UnitLimitError,
    UnitNameConflictError,
    build_building_preview,
)
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
    GovernedVersionConflictError,
)
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()
rooms_router = APIRouter()
units_router = APIRouter()


def _building_scope(
    context: AuthenticatedSessionDependency,
    *,
    permission: str,
    require_all_resources: bool = False,
) -> BuildingActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission=permission,
            operation_name="楼栋操作权限",
            entitlement_code="building.enabled",
            write=permission != "building.read",
            require_all_resources=require_all_resources,
        ),
    )
    return BuildingActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
        business_date=require_business_time(context).business_date,
    )


def _raise_building_error(error: Exception) -> NoReturn:
    if isinstance(error, IdempotencyConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的业务请求",
        ) from error
    if isinstance(error, GovernedActionInProgressError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同业务请求正在处理中",
        ) from error
    if isinstance(error, BuildingDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="当前小区已存在同名楼栋",
            details={"conflicts": ["name"]},
        ) from error
    if isinstance(error, BuildingNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该楼栋",
        ) from error
    if isinstance(error, RoomNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该户号",
        ) from error
    if isinstance(error, RoomHasDependenciesError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message=f"户号仍有关联数据（{error}），请先处理后再删除",
        ) from error
    if isinstance(error, RoomDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="当前单元楼层已存在相同户号",
            details={"conflicts": ["room_no"]},
        ) from error
    if isinstance(error, UnitNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前楼栋中不存在该单元",
        ) from error
    if isinstance(error, FloorNotFoundError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="该楼层不存在",
        ) from error
    if isinstance(error, UnitNameConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="当前楼栋已存在同名单元",
            details={"conflicts": ["name"]},
        ) from error
    if isinstance(error, UnitLimitError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="单元数不能超过 99",
        ) from error
    if isinstance(error, AdditionalUnitEmptyError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="按当前楼栋规则，新单元不会生成户号",
        ) from error
    if isinstance(error, BuildingGenerationUnavailableError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="这栋楼没有可沿用的生成规则",
        ) from error
    if isinstance(error, RoomCapacityError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="该楼层户数不能超过 50",
        ) from error
    if isinstance(error, ManualRoomNumberError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="请填写 1 到 16 位房号",
        ) from error
    if isinstance(error, GovernedVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="资源已被其他操作更新，请刷新后重试",
        ) from error
    if isinstance(error, BuildingStateConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前状态不允许执行该操作",
        ) from error
    if isinstance(error, BuildingPreviewConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="楼栋结构已变化，请重新预览后再提交",
        ) from error
    if isinstance(error, BuildingGenerationLimitError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="楼栋必须生成 1–10000 个房屋或空间",
        ) from error
    if isinstance(error, InvalidCursorError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="分页游标无效，请重新加载列表",
        ) from error
    if isinstance(error, BillingRuleViolationError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="金额最多保留两位小数",
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话、租户或成员资格已失效",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    raise error
    if isinstance(error, AssetCascadeBlockedError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="目标资产的主体或车辆仍被其他资产引用，请先处理这些引用",
        ) from error


@router.get(
    "",
    response_model=SuccessResponse[BuildingListData],
    summary="查询当前小区楼栋卡片列表",
)
async def list_buildings(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    query: Annotated[str | None, Query(max_length=50)] = None,
    status_filter: Annotated[BuildingStatus | None, Query(alias="status")] = None,
    overdue_only: bool = False,
    building_id: UUID | None = None,
) -> SuccessResponse[BuildingListData]:
    actor = _building_scope(context, permission="building.read")
    try:
        data = await PostgresBuildingRepository(session).list(
            actor=actor,
            cursor=cursor,
            page_size=page_size,
            query=query,
            status=status_filter,
            overdue_only=overdue_only,
            building_id=building_id,
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(
        data=data,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.post(
    "/actions/preview",
    response_model=SuccessResponse[BuildingPreviewData],
    summary="预览楼栋最终单元、楼层和房号结构",
)
async def preview_building(
    payload: PreviewBuildingRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
) -> SuccessResponse[BuildingPreviewData]:
    _building_scope(context, permission="building.write")
    try:
        data = build_building_preview(payload)
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[CreateBuildingData],
    summary="原子创建楼栋并按模板生成单元和户号",
)
async def create_building(
    payload: CreateBuildingRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[CreateBuildingData]:
    actor = _building_scope(context, permission="building.write", require_all_resources=True)
    try:
        data = await PostgresBuildingRepository(session).create(
            actor=actor,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(
        data=data,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.get(
    "/{building_id}",
    response_model=SuccessResponse[BuildingDetailData],
    summary="查询当前小区楼栋生成配置与单元摘要",
)
async def get_building(
    building_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[BuildingDetailData]:
    actor = _building_scope(context, permission="building.read")
    try:
        data = await PostgresBuildingRepository(session).get(
            actor=actor,
            building_id=building_id,
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(
        data=data,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.patch(
    "/{building_id}",
    response_model=SuccessResponse[BuildingMutationData],
    summary="编辑当前小区楼栋名称",
)
async def update_building(
    building_id: UUID,
    payload: UpdateBuildingRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[BuildingMutationData]:
    actor = _building_scope(context, permission="building.write")
    try:
        data = await PostgresBuildingRepository(session).update(
            actor=actor,
            building_id=building_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.delete(
    "/{building_id}",
    response_model=SuccessResponse[BuildingDeletedData],
    summary="物理删除楼栋及其结构",
)
async def delete_building(
    building_id: UUID,
    payload: DeleteBuildingRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[BuildingDeletedData]:
    actor = _building_scope(context, permission="building.delete")
    try:
        data = await PostgresBuildingRepository(session).delete(
            actor=actor,
            building_id=building_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{building_id}/units",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[BuildingUnitMutationData],
    summary="按原生成规则为楼栋补一个单元",
)
async def create_building_unit(
    building_id: UUID,
    payload: CreateBuildingUnitRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[BuildingUnitMutationData]:
    actor = _building_scope(context, permission="building.write")
    try:
        data = await PostgresBuildingRepository(session).add_unit(
            actor=actor,
            building_id=building_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@rooms_router.get(
    "/{room_id}",
    response_model=SuccessResponse[RoomDetailData],
    summary="查询当前小区户号业务详情",
)
async def get_room(
    room_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoomDetailData]:
    actor = _building_scope(context, permission="building.read")
    try:
        data = await PostgresBuildingRepository(session).get_room(
            actor=actor,
            room_id=room_id,
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@units_router.get(
    "/{unit_id}/rooms",
    response_model=SuccessResponse[UnitRoomListData],
    summary="查询当前小区单元的真实户号网格数据",
)
async def list_unit_rooms(
    unit_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    include_features: bool = Query(default=False),
) -> SuccessResponse[UnitRoomListData]:
    actor = _building_scope(context, permission="building.read")
    feature_scope = None
    if include_features:
        feature_authorization = authorize_context(
            context,
            AuthorizationRequirement(
                permission="room_feature.read",
                operation_name="户号特征网格摘要权限",
                entitlement_code="building.enabled",
            ),
        )
        feature_scope = feature_authorization.resource_scope
    try:
        data = await PostgresBuildingRepository(session).list_unit_rooms(
            actor=actor,
            unit_id=unit_id,
            feature_scope=feature_scope,
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@units_router.patch(
    "/{unit_id}",
    response_model=SuccessResponse[BuildingUnitMutationData],
    summary="修改单元名称",
)
async def update_building_unit(
    unit_id: UUID,
    payload: UpdateBuildingUnitRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[BuildingUnitMutationData]:
    actor = _building_scope(context, permission="building.write")
    try:
        data = await PostgresBuildingRepository(session).rename_unit(
            actor=actor,
            unit_id=unit_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@units_router.post(
    "/{unit_id}/rooms",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[CreatedRoomData],
    summary="在已有楼层上补一个户号",
)
async def create_unit_room(
    unit_id: UUID,
    payload: CreateUnitRoomRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[CreatedRoomData]:
    actor = _building_scope(context, permission="building.write")
    try:
        data = await PostgresBuildingRepository(session).add_room(
            actor=actor,
            unit_id=unit_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@rooms_router.delete(
    "/{room_id}",
    response_model=SuccessResponse[RoomDeletedData],
    summary="删除当前小区户号（存在业务数据时拒绝）",
)
async def delete_room(
    room_id: UUID,
    payload: DeleteRoomRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoomDeletedData]:
    actor = _building_scope(context, permission="building.delete")
    try:
        data = await PostgresBuildingRepository(session).delete_room(
            actor=actor,
            room_id=room_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@rooms_router.patch(
    "/{room_id}",
    response_model=SuccessResponse[RoomDetailData],
    summary="修改当前小区户号正式业务属性",
)
async def update_room(
    room_id: UUID,
    payload: UpdateRoomRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoomDetailData]:
    actor = _building_scope(context, permission="building.write")
    try:
        data = await PostgresBuildingRepository(session).update_room(
            actor=actor,
            room_id=room_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@rooms_router.get(
    "/{room_id}/property-fee-years",
    response_model=SuccessResponse[RoomPropertyFeeYearsData],
    summary="查询当前户号按自然年登记的物业费预存",
)
async def list_room_property_fee_years(
    room_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoomPropertyFeeYearsData]:
    actor = _building_scope(context, permission="building.read")
    try:
        data = await PostgresBuildingRepository(session).list_room_property_fee_years(
            actor=actor,
            room_id=room_id,
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@rooms_router.put(
    "/{room_id}/property-fee-years",
    response_model=SuccessResponse[RoomPropertyFeeYearsData],
    summary="按自然年覆盖当前户号的物业费预存",
)
async def update_room_property_fee_years(
    room_id: UUID,
    payload: UpdateRoomPropertyFeeYearsRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoomPropertyFeeYearsData]:
    actor = _building_scope(context, permission="property_fee.record")
    try:
        data = await PostgresBuildingRepository(session).update_room_property_fee_years(
            actor=actor,
            room_id=room_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@rooms_router.get(
    "/{room_id}/communications",
    response_model=SuccessResponse[RoomCommunicationLogListData],
    summary="查询当前户号的沟通记录",
)
async def list_room_communications(
    room_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoomCommunicationLogListData]:
    actor = _building_scope(context, permission="building.read")
    try:
        data = await PostgresBuildingRepository(session).list_room_communications(
            actor=actor,
            room_id=room_id,
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@rooms_router.post(
    "/{room_id}/communications",
    response_model=SuccessResponse[RoomCommunicationLogData],
    summary="为当前户号新增一条沟通记录",
)
async def create_room_communication_log(
    room_id: UUID,
    payload: CreateRoomCommunicationLogRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoomCommunicationLogData]:
    # 沟通记录写的是住户事实，与住户资料编辑同权：building.write。
    actor = _building_scope(context, permission="building.write")
    try:
        data = await PostgresBuildingRepository(session).create_room_communication_log(
            actor=actor,
            room_id=room_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@rooms_router.delete(
    "/{room_id}/communications/{log_id}",
    response_model=SuccessResponse[RoomCommunicationLogData],
    summary="软删当前户号的一条沟通记录",
)
async def delete_room_communication_log(
    room_id: UUID,
    log_id: UUID,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoomCommunicationLogData]:
    actor = _building_scope(context, permission="building.write")
    try:
        data = await PostgresBuildingRepository(session).delete_room_communication_log(
            actor=actor,
            room_id=room_id,
            log_id=log_id,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_building_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
