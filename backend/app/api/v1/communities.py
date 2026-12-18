from datetime import UTC, datetime, timedelta
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile, status

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.api.v1.billing import FileStorageDependency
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
from app.domains.organization.community_schemas import (
    CommunityDeletedData,
    CommunityDetailData,
    CommunityListData,
    CommunityLogoData,
    CommunityMutationData,
    CommunityRiskActionRequest,
    CreateCommunityRequest,
    UpdateCommunityRequest,
)
from app.domains.organization.community_security import (
    CommunityCiphertextError,
    CommunityDataProtector,
    build_community_data_protector,
)
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.organization.postgres_community_gateway import (
    CommunityActorScope,
    CommunityDuplicateError,
    CommunityLogoNotAvailableError,
    CommunityNotFoundError,
    CommunityProtectedError,
    CommunityStateConflictError,
    PostgresCommunityGateway,
)
from app.infrastructure.file_storage import MAX_FILE_BYTES, FileValidationError
from app.infrastructure.rate_limit import (
    RateLimiterDependency,
    RateLimitPolicy,
    enforce_rate_limit,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def get_community_data_protector() -> CommunityDataProtector:
    try:
        return build_community_data_protector(get_settings())
    except SecurityConfigurationError as error:
        raise AppError(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="小区资料安全配置不可用",
        ) from error


CommunityProtectorDependency = Annotated[
    CommunityDataProtector,
    Depends(get_community_data_protector),
]


def _community_scope(
    context: AuthenticatedSessionDependency,
    *,
    write: bool,
) -> CommunityActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission="community.manage",
            operation_name="小区管理权限",
            entitlement_code="building.enabled",
            write=write,
            require_all_resources=True,
        ),
    )
    return CommunityActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
    )


def _raise_community_error(error: Exception) -> NoReturn:
    if isinstance(error, IdempotencyConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的小区请求",
        ) from error
    if isinstance(error, GovernedActionInProgressError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同小区操作正在处理中",
        ) from error
    if isinstance(error, CommunityDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="当前物业已存在同名小区",
            details={"conflicts": ["name"]},
        ) from error
    if isinstance(error, CommunityNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前物业中不存在该小区",
        ) from error
    if isinstance(error, CommunityLogoNotAvailableError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区尚未设置商标",
        ) from error
    if isinstance(error, GovernedVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="小区资料已被其他操作更新，请刷新后重试",
        ) from error
    if isinstance(error, CommunityProtectedError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前小区受业务数据或工作范围保护",
            details={"reasons": error.reasons},
        ) from error
    if isinstance(error, CommunityStateConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前小区状态不允许执行该操作",
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话、物业或成员资格已失效",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    if isinstance(error, CommunityCiphertextError):
        raise AppError(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="小区地址资料无法安全读取",
        ) from error
    if isinstance(error, FileValidationError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message=str(error),
        ) from error
    raise error


@router.get(
    "",
    response_model=SuccessResponse[CommunityListData],
    summary="查询当前物业的小区管理列表",
)
async def list_communities(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: CommunityProtectorDependency,
) -> SuccessResponse[CommunityListData]:
    actor = _community_scope(context, write=False)
    try:
        data = await PostgresCommunityGateway(session, protector).list(actor=actor)
    except Exception as error:
        _raise_community_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[CommunityMutationData],
    summary="在当前物业下新增小区",
)
async def create_community(
    payload: CreateCommunityRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: CommunityProtectorDependency,
) -> SuccessResponse[CommunityMutationData]:
    actor = _community_scope(context, write=True)
    try:
        data = await PostgresCommunityGateway(session, protector).create(
            actor=actor,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_community_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{community_id}",
    response_model=SuccessResponse[CommunityDetailData],
    summary="读取小区档案和保护状态",
)
async def get_community(
    community_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: CommunityProtectorDependency,
) -> SuccessResponse[CommunityDetailData]:
    actor = _community_scope(context, write=False)
    try:
        data = await PostgresCommunityGateway(session, protector).get(
            actor=actor,
            community_id=community_id,
        )
    except Exception as error:
        _raise_community_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.patch(
    "/{community_id}",
    response_model=SuccessResponse[CommunityMutationData],
    summary="更新小区基础档案",
)
async def update_community(
    community_id: UUID,
    payload: UpdateCommunityRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: CommunityProtectorDependency,
) -> SuccessResponse[CommunityMutationData]:
    actor = _community_scope(context, write=True)
    try:
        data = await PostgresCommunityGateway(session, protector).update(
            actor=actor,
            community_id=community_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_community_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{community_id}/logo",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[CommunityLogoData],
    summary="上传并切换小区商标",
)
async def upload_community_logo(
    community_id: UUID,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: CommunityProtectorDependency,
    storage: FileStorageDependency,
    limiter: RateLimiterDependency,
    file: Annotated[UploadFile, File()],
) -> SuccessResponse[CommunityLogoData]:
    actor = _community_scope(context, write=True)
    await enforce_rate_limit(
        limiter,
        action="community.logo_upload.member",
        identifier=str(actor.member_id),
        policy=RateLimitPolicy(
            maximum=get_settings().rate_limit_upload_max,
            window=timedelta(minutes=10),
        ),
    )
    content = await file.read(MAX_FILE_BYTES + 1)
    await file.close()
    try:
        data = await PostgresCommunityGateway(session, protector, storage).upload_logo(
            actor=actor,
            community_id=community_id,
            original_name=file.filename or "community-logo",
            content_type=file.content_type or "application/octet-stream",
            content=content,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_community_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{community_id}/logo/content",
    response_class=Response,
    summary="读取小区商标内容",
)
async def get_community_logo_content(
    community_id: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: CommunityProtectorDependency,
    storage: FileStorageDependency,
) -> Response:
    actor = _community_scope(context, write=False)
    try:
        file_record = await PostgresCommunityGateway(session, protector, storage).get_logo(
            actor=actor,
            community_id=community_id,
        )
        content = storage.load(file_record.object_key)
    except Exception as error:
        _raise_community_error(error)
    return Response(content=content, media_type=file_record.content_type)


async def _transition_community(
    *,
    community_id: UUID,
    action: str,
    payload: CommunityRiskActionRequest,
    request: Request,
    idempotency_key: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: CommunityDataProtector,
) -> SuccessResponse[CommunityMutationData]:
    actor = _community_scope(context, write=True)
    try:
        data = await PostgresCommunityGateway(session, protector).transition(
            actor=actor,
            community_id=community_id,
            action=action,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_community_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{community_id}/actions/activate",
    response_model=SuccessResponse[CommunityMutationData],
    summary="重新启用小区",
)
async def activate_community(
    community_id: UUID,
    payload: CommunityRiskActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: CommunityProtectorDependency,
) -> SuccessResponse[CommunityMutationData]:
    return await _transition_community(
        community_id=community_id,
        action="activate",
        payload=payload,
        request=request,
        idempotency_key=idempotency_key,
        context=context,
        session=session,
        protector=protector,
    )


@router.post(
    "/{community_id}/actions/deactivate",
    response_model=SuccessResponse[CommunityMutationData],
    summary="安全停用非当前小区",
)
async def deactivate_community(
    community_id: UUID,
    payload: CommunityRiskActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: CommunityProtectorDependency,
) -> SuccessResponse[CommunityMutationData]:
    return await _transition_community(
        community_id=community_id,
        action="deactivate",
        payload=payload,
        request=request,
        idempotency_key=idempotency_key,
        context=context,
        session=session,
        protector=protector,
    )


@router.delete(
    "/{community_id}",
    response_model=SuccessResponse[CommunityDeletedData],
    summary="删除无业务数据的停用小区",
)
async def delete_community(
    community_id: UUID,
    payload: CommunityRiskActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: CommunityProtectorDependency,
) -> SuccessResponse[CommunityDeletedData]:
    actor = _community_scope(context, write=True)
    try:
        data = await PostgresCommunityGateway(session, protector).delete(
            actor=actor,
            community_id=community_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_community_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
