from datetime import UTC, datetime
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.core.config import get_settings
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
from app.domains.people.security import SubjectDataProtector, build_subject_data_protector
from app.domains.room_features.postgres_repository import (
    PostgresRoomFeaturesRepository,
    RoomFeaturesActorScope,
)
from app.domains.room_features.schemas import (
    RoomFeaturesListData,
    RoomFeaturesUpdatedData,
    UpdateRoomFeaturesRequest,
)
from app.domains.room_features.service import (
    RoomFeatureRoomNotFoundError,
    RoomFeatureStateConflictError,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def get_room_feature_data_protector() -> SubjectDataProtector:
    try:
        return build_subject_data_protector(get_settings())
    except SecurityConfigurationError as error:
        raise AppError(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="户号特征数据安全配置不可用",
        ) from error


RoomFeatureProtectorDependency = Annotated[
    SubjectDataProtector,
    Depends(get_room_feature_data_protector),
]


def _room_feature_scope(
    context: AuthenticatedSessionDependency,
    *,
    permission: str,
    write: bool,
) -> RoomFeaturesActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission=permission,
            operation_name="户号居住特征操作权限",
            entitlement_code="building.enabled",
            write=write,
        ),
    )
    return RoomFeaturesActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
    )


def _raise_room_feature_error(error: Exception) -> NoReturn:
    if isinstance(error, IdempotencyConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的户号特征请求",
        ) from error
    if isinstance(error, GovernedActionInProgressError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同户号特征请求正在处理中",
        ) from error
    if isinstance(error, RoomFeatureRoomNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该户号",
        ) from error
    if isinstance(error, GovernedVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="户号特征已被其他操作更新，请刷新后重试",
        ) from error
    if isinstance(error, RoomFeatureStateConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前户号或楼栋状态不允许修改居住特征",
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话、租户或成员资格已失效",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    raise error


@router.get(
    "/{room_id}/features",
    response_model=SuccessResponse[RoomFeaturesListData],
    summary="查询当前户号的结构化居住特征",
)
async def list_room_features(
    room_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: RoomFeatureProtectorDependency,
    include_sensitive: bool = Query(default=False),
) -> SuccessResponse[RoomFeaturesListData]:
    actor = _room_feature_scope(
        context,
        permission="room_feature.write" if include_sensitive else "room_feature.read",
        write=include_sensitive,
    )
    try:
        data = await PostgresRoomFeaturesRepository(session, protector).list_room_features(
            actor=actor,
            room_id=room_id,
            include_sensitive=include_sensitive,
        )
    except Exception as error:
        _raise_room_feature_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.patch(
    "/{room_id}/features",
    response_model=SuccessResponse[RoomFeaturesUpdatedData],
    summary="原子更新当前户号的结构化居住特征",
)
async def update_room_features(
    room_id: UUID,
    payload: UpdateRoomFeaturesRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: RoomFeatureProtectorDependency,
) -> SuccessResponse[RoomFeaturesUpdatedData]:
    actor = _room_feature_scope(context, permission="room_feature.write", write=True)
    try:
        data = await PostgresRoomFeaturesRepository(session, protector).update_room_features(
            actor=actor,
            room_id=room_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_room_feature_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


__all__ = ["router"]
