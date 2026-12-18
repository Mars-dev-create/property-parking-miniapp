from datetime import UTC, datetime
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.core.config import get_settings
from app.core.cursor_pagination import InvalidCursorError
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
    GovernedVersionConflictError,
)
from app.domains.identity.security import SecurityConfigurationError
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.vehicles.postgres_repository import (
    PostgresVehicleRepository,
    VehicleActorScope,
)
from app.domains.vehicles.schemas import (
    BindRoomVehicleRequest,
    RoomVehicleBindingData,
    RoomVehiclesListData,
    RoomVehicleUnboundData,
    UnbindRoomVehicleRequest,
    VehicleSearchData,
    VehicleSearchRequest,
)
from app.domains.vehicles.security import (
    VehicleDataProtector,
    build_vehicle_data_protector,
)
from app.domains.vehicles.service import (
    RoomVehicleBindingNotFoundError,
    RoomVehicleDuplicateError,
    VehicleDuplicateError,
    VehicleMetadataConflictError,
    VehicleNotFoundError,
    VehicleStateConflictError,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

vehicles_router = APIRouter()
room_vehicles_router = APIRouter()


def get_vehicle_data_protector() -> VehicleDataProtector:
    try:
        return build_vehicle_data_protector(get_settings())
    except SecurityConfigurationError as error:
        raise AppError(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="车辆数据安全配置不可用",
        ) from error


VehicleProtectorDependency = Annotated[
    VehicleDataProtector,
    Depends(get_vehicle_data_protector),
]


def _vehicle_scope(
    context: AuthenticatedSessionDependency,
    *,
    permission: str,
) -> VehicleActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission=permission,
            operation_name="车辆资料操作权限",
            entitlement_code="building.enabled",
            write=permission != "building.read",
        ),
    )
    return VehicleActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
    )


def _raise_vehicle_error(error: Exception) -> NoReturn:
    if isinstance(error, InvalidCursorError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="搜索游标无效，请重新搜索车辆",
        ) from error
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
    if isinstance(
        error,
        (VehicleNotFoundError, RoomVehicleBindingNotFoundError),
    ):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该车辆或户号关系",
        ) from error
    if isinstance(error, RoomVehicleDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="当前户号已绑定该车辆",
            details={"conflicts": ["vehicle_id"]},
        ) from error
    if isinstance(error, (VehicleDuplicateError, VehicleMetadataConflictError)):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="车牌已存在且不能在当前作用域直接复用",
            details={"conflicts": ["plate_number"]},
        ) from error
    if isinstance(error, GovernedVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="资源已被其他操作更新，请刷新后重试",
        ) from error
    if isinstance(error, VehicleStateConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前车辆、关系或户号状态不允许执行该操作",
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话、租户或成员资格已失效",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    raise error


@vehicles_router.post(
    "/actions/search",
    response_model=SuccessResponse[VehicleSearchData],
    summary="按受保护车牌或品牌搜索当前小区车辆且不暴露查询参数",
)
async def search_vehicles(
    payload: VehicleSearchRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: VehicleProtectorDependency,
) -> SuccessResponse[VehicleSearchData]:
    actor = _vehicle_scope(context, permission="building.read")
    if payload.plate_number is not None:
        actor = _vehicle_scope(context, permission="building.write")
    try:
        data = await PostgresVehicleRepository(session, protector).search_vehicles(
            actor=actor,
            plate_number=payload.plate_number,
            brand=payload.brand,
            cursor=payload.cursor,
            page_size=payload.page_size,
        )
    except InvalidCursorError as error:
        _raise_vehicle_error(error)
    except ValueError as error:
        raise AppError(
            status_code=400,
            code=ErrorCode.VALIDATION_ERROR,
            message="车牌格式不正确",
        ) from error
    except Exception as error:
        _raise_vehicle_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@room_vehicles_router.get(
    "/{room_id}/vehicles",
    response_model=SuccessResponse[RoomVehiclesListData],
    summary="查询当前户号的有效车辆关系",
)
async def list_room_vehicles(
    room_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: VehicleProtectorDependency,
    include_sensitive: bool = Query(default=False),
) -> SuccessResponse[RoomVehiclesListData]:
    actor = _vehicle_scope(context, permission="building.read")
    if include_sensitive:
        actor = _vehicle_scope(context, permission="building.write")
    try:
        data = await PostgresVehicleRepository(session, protector).list_room_vehicles(
            actor=actor,
            room_id=room_id,
            include_sensitive=include_sensitive,
        )
    except Exception as error:
        _raise_vehicle_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@room_vehicles_router.post(
    "/{room_id}/vehicles",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[RoomVehicleBindingData],
    summary="原子创建或复用户号车辆关系",
)
async def bind_room_vehicle(
    room_id: UUID,
    payload: BindRoomVehicleRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: VehicleProtectorDependency,
) -> SuccessResponse[RoomVehicleBindingData]:
    actor = _vehicle_scope(context, permission="building.write")
    try:
        data = await PostgresVehicleRepository(session, protector).bind_room_vehicle(
            actor=actor,
            room_id=room_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_vehicle_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@room_vehicles_router.delete(
    "/{room_id}/vehicles/{binding_id}",
    response_model=SuccessResponse[RoomVehicleUnboundData],
    summary="停用户号车辆关系并保留历史",
)
async def unbind_room_vehicle(
    room_id: UUID,
    binding_id: UUID,
    payload: UnbindRoomVehicleRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: VehicleProtectorDependency,
) -> SuccessResponse[RoomVehicleUnboundData]:
    actor = _vehicle_scope(context, permission="building.write")
    try:
        data = await PostgresVehicleRepository(session, protector).unbind_room_vehicle(
            actor=actor,
            room_id=room_id,
            binding_id=binding_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_vehicle_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
