from datetime import UTC, datetime, timedelta
from typing import Annotated, NoReturn

from fastapi import APIRouter, File, Request, Response, UploadFile, status

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.api.v1.billing import FileStorageDependency
from app.api.v1.invitations import InvitationCodeManagerDependency
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
    GovernedVersionConflictError,
)
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.profile.postgres_repository import (
    AvatarNotAvailableError,
    PostgresProfileRepository,
    ProfileActor,
    ProfileNotFoundError,
    ProfileScopeInvalidError,
)
from app.domains.profile.query_service import ProfileQueryService
from app.domains.profile.schemas import (
    AvatarData,
    ProfileAccessSummaryData,
    ProfileData,
    ProfileGroupMembershipData,
    SettingsData,
    UpdateProfileRequest,
    UpdateSettingsRequest,
)
from app.domains.subscriptions.service import SubscriptionQueryService
from app.infrastructure.file_storage import MAX_FILE_BYTES, FileValidationError
from app.infrastructure.rate_limit import (
    RateLimiterDependency,
    RateLimitPolicy,
    enforce_rate_limit,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

profile_router = APIRouter()
settings_router = APIRouter()


def _actor(context: AuthenticatedSessionDependency) -> ProfileActor:
    session_record = context.session_record
    if (
        session_record.tenant_id is None
        or session_record.community_id is None
        or context.grant is None
        or not context.grant.member_ids
    ):
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="请先选择当前工作小区",
        )
    return ProfileActor(
        user_id=session_record.user_id,
        member_id=min(context.grant.member_ids, key=str),
        tenant_id=session_record.tenant_id,
        community_id=session_record.community_id,
    )


def _raise_profile_error(error: Exception) -> NoReturn:
    if isinstance(error, (ProfileNotFoundError, AvatarNotAvailableError)):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前用户资料或头像不存在",
        ) from error
    if isinstance(error, GovernedVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="资料已被其他操作更新，请刷新后重试",
        ) from error
    if isinstance(error, (IdempotencyConflictError, GovernedActionInProgressError)):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同业务请求正在处理或已用于不同内容",
        ) from error
    if isinstance(error, ProfileScopeInvalidError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="默认小区不在当前用户的可用范围内",
        ) from error
    if isinstance(error, (FileValidationError, ValueError)):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message=str(error),
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话或成员资格已失效",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    raise error


@profile_router.get("", response_model=SuccessResponse[ProfileData], summary="查询当前用户资料")
async def get_profile(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ProfileData]:
    try:
        data = await PostgresProfileRepository(session).get_profile(
            user_id=context.session_record.user_id
        )
    except Exception as error:
        _raise_profile_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@profile_router.get(
    "/groups",
    response_model=SuccessResponse[list[ProfileGroupMembershipData]],
    summary="查询当前用户在当前小区的有效群组",
)
async def get_profile_groups(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
) -> SuccessResponse[list[ProfileGroupMembershipData]]:
    actor = _actor(context)
    data = await ProfileQueryService(session, code_manager).list_group_memberships(
        user_id=actor.user_id,
        tenant_id=actor.tenant_id,
        community_id=actor.community_id,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@profile_router.get(
    "/access-summary",
    response_model=SuccessResponse[ProfileAccessSummaryData],
    summary="解释当前角色、套餐与权限可用状态",
)
async def get_profile_access_summary(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ProfileAccessSummaryData]:
    actor = _actor(context)
    grant = context.grant
    assert grant is not None
    subscription = None
    if context.entitlements is not None:
        subscription = await SubscriptionQueryService(session).current_subscription(
            tenant_id=actor.tenant_id,
            now=datetime.now(UTC),
        )
    data = await ProfileQueryService(session).access_summary(
        user_id=actor.user_id,
        tenant_id=actor.tenant_id,
        role_codes=grant.role_codes,
        granted_permissions=grant.permissions,
        subscription=subscription,
        entitlements=context.entitlements,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@profile_router.patch("", response_model=SuccessResponse[ProfileData], summary="更新当前用户资料")
async def update_profile(
    payload: UpdateProfileRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ProfileData]:
    try:
        data = await PostgresProfileRepository(session).update_profile(
            actor=_actor(context),
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_profile_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@profile_router.post(
    "/avatar",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[AvatarData],
    summary="上传并切换当前用户头像",
)
async def upload_avatar(
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
    limiter: RateLimiterDependency,
    file: Annotated[UploadFile, File()],
) -> SuccessResponse[AvatarData]:
    await enforce_rate_limit(
        limiter,
        action="profile.avatar_upload.user",
        identifier=str(context.session_record.user_id),
        policy=RateLimitPolicy(
            maximum=get_settings().rate_limit_upload_max,
            window=timedelta(minutes=10),
        ),
    )
    content = await file.read(MAX_FILE_BYTES + 1)
    await file.close()
    try:
        data = await PostgresProfileRepository(session, storage).upload_avatar(
            actor=_actor(context),
            original_name=file.filename or "avatar",
            content_type=file.content_type or "application/octet-stream",
            content=content,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_profile_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@profile_router.get(
    "/avatar/content",
    response_class=Response,
    summary="读取当前用户头像内容",
)
async def get_avatar_content(
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
) -> Response:
    _actor(context)
    try:
        file_record = await PostgresProfileRepository(session, storage).get_avatar(
            user_id=context.session_record.user_id
        )
        content = storage.load(file_record.object_key)
    except Exception as error:
        _raise_profile_error(error)
    return Response(content=content, media_type=file_record.content_type)


@settings_router.get("", response_model=SuccessResponse[SettingsData], summary="查询当前用户设置")
async def get_user_settings(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[SettingsData]:
    _actor(context)
    data = await PostgresProfileRepository(session).get_settings(
        user_id=context.session_record.user_id
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@settings_router.put("", response_model=SuccessResponse[SettingsData], summary="保存当前用户设置")
async def update_settings(
    payload: UpdateSettingsRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[SettingsData]:
    try:
        data = await PostgresProfileRepository(session).update_settings(
            actor=_actor(context),
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_profile_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
