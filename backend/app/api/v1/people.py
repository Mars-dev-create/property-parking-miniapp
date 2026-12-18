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
from app.domains.people.postgres_repository import (
    PostgresSubjectsRepository,
    SubjectsActorScope,
)
from app.domains.people.schemas import (
    BindRoomSubjectRequest,
    RoomSubjectBindingData,
    RoomSubjectsListData,
    RoomSubjectUnboundData,
    SubjectData,
    SubjectSearchData,
    SubjectSearchRequest,
    UnbindRoomSubjectRequest,
    UpdateRoomSubjectBindingRequest,
    UpdateSubjectRequest,
)
from app.domains.people.security import SubjectDataProtector, build_subject_data_protector
from app.domains.people.service import (
    RoomSubjectBindingNotFoundError,
    RoomSubjectDuplicateError,
    SubjectContactDuplicateError,
    SubjectCreditCodeDuplicateError,
    SubjectNotFoundError,
    SubjectStateConflictError,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

subjects_router = APIRouter()
room_subjects_router = APIRouter()


def get_subject_data_protector() -> SubjectDataProtector:
    try:
        return build_subject_data_protector(get_settings())
    except SecurityConfigurationError as error:
        raise AppError(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="主体数据安全配置不可用",
        ) from error


SubjectProtectorDependency = Annotated[
    SubjectDataProtector,
    Depends(get_subject_data_protector),
]


def _subjects_scope(
    context: AuthenticatedSessionDependency,
    *,
    permission: str,
) -> SubjectsActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission=permission,
            operation_name="主体资料操作权限",
            entitlement_code="building.enabled",
            write=permission != "building.read",
        ),
    )
    return SubjectsActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
    )


def _raise_subjects_error(error: Exception) -> NoReturn:
    if isinstance(error, InvalidCursorError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="搜索游标无效，请重新搜索主体",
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
    if isinstance(error, (SubjectNotFoundError, RoomSubjectBindingNotFoundError)):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该主体或户号关系",
        ) from error
    if isinstance(error, RoomSubjectDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="当前户号已存在冲突的主体关系",
            details={"conflicts": ["subject_id", "relation_type"]},
        ) from error
    if isinstance(error, SubjectContactDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="主体联系方式存在重复或多个主要联系方式",
            details={"conflicts": ["contacts"]},
        ) from error
    if isinstance(error, SubjectCreditCodeDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="该统一社会信用代码已登记",
            details={"conflicts": ["credit_code"]},
        ) from error
    if isinstance(error, GovernedVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="资源已被其他操作更新，请刷新后重试",
        ) from error
    if isinstance(error, SubjectStateConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前主体或户号状态不允许执行该操作",
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话、租户或成员资格已失效",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    raise error


@room_subjects_router.get(
    "/{room_id}/subjects",
    response_model=SuccessResponse[RoomSubjectsListData],
    summary="查询当前户号的有效主体关系",
)
async def list_room_subjects(
    room_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: SubjectProtectorDependency,
    include_sensitive: bool = Query(default=False),
) -> SuccessResponse[RoomSubjectsListData]:
    actor = _subjects_scope(context, permission="building.read")
    if include_sensitive:
        actor = _subjects_scope(context, permission="building.write")
    try:
        data = await PostgresSubjectsRepository(session, protector).list_room_subjects(
            actor=actor,
            room_id=room_id,
            include_sensitive=include_sensitive,
        )
    except Exception as error:
        _raise_subjects_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@room_subjects_router.post(
    "/{room_id}/subjects",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[RoomSubjectBindingData],
    summary="原子创建或绑定户号主体关系",
)
async def bind_room_subject(
    room_id: UUID,
    payload: BindRoomSubjectRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: SubjectProtectorDependency,
) -> SuccessResponse[RoomSubjectBindingData]:
    actor = _subjects_scope(context, permission="building.write")
    try:
        data = await PostgresSubjectsRepository(session, protector).bind_room_subject(
            actor=actor,
            room_id=room_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_subjects_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@room_subjects_router.patch(
    "/{room_id}/subjects/{binding_id}",
    response_model=SuccessResponse[RoomSubjectBindingData],
    summary="修改户号主体角色并原子替换主业主",
)
async def update_room_subject_binding(
    room_id: UUID,
    binding_id: UUID,
    payload: UpdateRoomSubjectBindingRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: SubjectProtectorDependency,
) -> SuccessResponse[RoomSubjectBindingData]:
    actor = _subjects_scope(context, permission="building.write")
    try:
        data = await PostgresSubjectsRepository(session, protector).update_binding(
            actor=actor,
            room_id=room_id,
            binding_id=binding_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_subjects_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@room_subjects_router.delete(
    "/{room_id}/subjects/{binding_id}",
    response_model=SuccessResponse[RoomSubjectUnboundData],
    summary="停用户号主体关系并保留历史",
)
async def unbind_room_subject(
    room_id: UUID,
    binding_id: UUID,
    payload: UnbindRoomSubjectRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: SubjectProtectorDependency,
) -> SuccessResponse[RoomSubjectUnboundData]:
    actor = _subjects_scope(context, permission="building.write")
    try:
        data = await PostgresSubjectsRepository(session, protector).unbind_room_subject(
            actor=actor,
            room_id=room_id,
            binding_id=binding_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_subjects_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@subjects_router.post(
    "/actions/search",
    response_model=SuccessResponse[SubjectSearchData],
    summary="按姓名、企业名或受保护标识搜索当前小区主体",
)
async def search_subjects(
    payload: SubjectSearchRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: SubjectProtectorDependency,
) -> SuccessResponse[SubjectSearchData]:
    actor = _subjects_scope(context, permission="building.read")
    if payload.phone is not None or payload.credit_code is not None:
        actor = _subjects_scope(context, permission="building.write")
    try:
        data = await PostgresSubjectsRepository(session, protector).search_subjects(
            actor=actor,
            name=payload.name,
            phone=payload.phone,
            credit_code=payload.credit_code,
            subject_type=payload.subject_type,
            cursor=payload.cursor,
            page_size=payload.page_size,
        )
    except InvalidCursorError as error:
        _raise_subjects_error(error)
    except ValueError as error:
        raise AppError(
            status_code=400,
            code=ErrorCode.VALIDATION_ERROR,
            message="搜索标识格式不正确",
        ) from error
    except Exception as error:
        _raise_subjects_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@subjects_router.get(
    "/{subject_id}",
    response_model=SuccessResponse[SubjectData],
    summary="查询当前小区可见主体及关联资产",
)
async def get_subject(
    subject_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: SubjectProtectorDependency,
    include_sensitive: bool = Query(default=False),
) -> SuccessResponse[SubjectData]:
    actor = _subjects_scope(context, permission="building.read")
    if include_sensitive:
        actor = _subjects_scope(context, permission="building.write")
    try:
        data = await PostgresSubjectsRepository(session, protector).get_subject(
            actor=actor,
            subject_id=subject_id,
            include_sensitive=include_sensitive,
        )
    except Exception as error:
        _raise_subjects_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@subjects_router.patch(
    "/{subject_id}",
    response_model=SuccessResponse[SubjectData],
    summary="修改当前小区可见主体主数据",
)
async def update_subject(
    subject_id: UUID,
    payload: UpdateSubjectRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: SubjectProtectorDependency,
) -> SuccessResponse[SubjectData]:
    actor = _subjects_scope(context, permission="building.write")
    try:
        data = await PostgresSubjectsRepository(session, protector).update_subject(
            actor=actor,
            subject_id=subject_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_subjects_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
