from datetime import UTC, datetime, timedelta
from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, Request
from pydantic import SecretStr

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.identity.security import SecurityConfigurationError
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.organization.invitation_schemas import (
    AcceptInvitationData,
    AcceptInvitationRequest,
)
from app.domains.organization.invitation_security import (
    InvitationCodeManager,
    build_invitation_code_manager,
)
from app.domains.organization.invitation_service import (
    AcceptInvitationCommand,
    InvitationService,
)
from app.domains.organization.postgres_invitation_gateway import (
    InvitationActorUnavailableError,
    InvitationAlreadyMemberError,
    InvitationCommunityUnavailableError,
    InvitationConsumedError,
    InvitationExpiredError,
    InvitationIdempotencyInProgressError,
    InvitationInvalidError,
    InvitationPermissionDeniedError,
    InvitationPersistenceConfigurationError,
    InvitationRevokedError,
    InvitationTargetUnavailableError,
    PostgresInvitationGateway,
)
from app.infrastructure.rate_limit import (
    RateLimiterDependency,
    RateLimitPolicy,
    enforce_rate_limit,
    request_network_identifier,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def get_invitation_code_manager() -> InvitationCodeManager:
    try:
        return build_invitation_code_manager(get_settings())
    except SecurityConfigurationError as error:
        raise AppError(
            status_code=503,
            code=ErrorCode.INTERNAL_ERROR,
            message="邀请码安全配置暂时不可用",
        ) from error


InvitationCodeManagerDependency = Annotated[
    InvitationCodeManager,
    Depends(get_invitation_code_manager),
]


def _raise_invitation_error(error: Exception) -> NoReturn:
    if isinstance(error, IdempotencyConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的邀请码请求",
        ) from error
    if isinstance(error, InvitationIdempotencyInProgressError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同邀请码请求正在处理中",
        ) from error
    if isinstance(error, InvitationActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话无效或已过期",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    if isinstance(error, InvitationPermissionDeniedError):
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="当前角色没有成员管理权限",
        ) from error
    if isinstance(error, (InvitationInvalidError, InvitationTargetUnavailableError)):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="邀请码或目标群组不可用",
        ) from error
    if isinstance(error, InvitationCommunityUnavailableError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="无法确定该邀请码要加入的小区，请先绑定可访问小区后重试",
        ) from error
    if isinstance(error, InvitationExpiredError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="邀请码已过期",
        ) from error
    if isinstance(error, InvitationRevokedError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="邀请码已撤销",
        ) from error
    if isinstance(error, InvitationConsumedError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="邀请码使用次数已达上限",
        ) from error
    if isinstance(error, InvitationAlreadyMemberError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前用户已经加入该物业群组",
        ) from error
    if isinstance(error, InvitationPersistenceConfigurationError):
        raise AppError(
            status_code=503,
            code=ErrorCode.INTERNAL_ERROR,
            message="邀请码服务暂时不可用",
        ) from error
    raise error


@router.post(
    "/actions/accept",
    response_model=SuccessResponse[AcceptInvitationData],
    summary="使用 6 位邀请码原子加入物业群组",
)
async def accept_invitation(
    payload: AcceptInvitationRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
    limiter: RateLimiterDependency,
) -> SuccessResponse[AcceptInvitationData]:
    settings = get_settings()
    await enforce_rate_limit(
        limiter,
        action="invitation.accept.ip",
        identifier=request_network_identifier(request),
        policy=RateLimitPolicy(
            maximum=settings.rate_limit_invitation_max,
            window=timedelta(minutes=1),
        ),
    )
    await enforce_rate_limit(
        limiter,
        action="invitation.accept.code",
        identifier=payload.code,
        policy=RateLimitPolicy(
            maximum=min(6, settings.rate_limit_invitation_max),
            window=timedelta(minutes=1),
        ),
    )
    service = InvitationService(PostgresInvitationGateway(session, code_manager), code_manager)
    try:
        result = await service.accept(
            AcceptInvitationCommand(
                user_id=context.session_record.user_id,
                session_id=context.session_record.id,
                idempotency_key=idempotency_key,
                code=SecretStr(payload.code),
                request_id=get_request_id(request),
            ),
            now=datetime.now(UTC),
        )
    except ValueError as error:
        raise AppError(
            status_code=400,
            code=ErrorCode.VALIDATION_ERROR,
            message="邀请码格式不正确",
        ) from error
    except Exception as error:
        _raise_invitation_error(error)

    return SuccessResponse(
        data=AcceptInvitationData(
            invitation_id=result.invitation_id,
            membership_id=result.membership_id,
            tenant_id=result.tenant_id,
            community_id=result.community_id,
            group_id=result.group_id,
            role_code=result.role_code,
            used_count=result.used_count,
            max_uses=result.max_uses,
            invitation_status=result.invitation_status,
            idempotency_replayed=result.idempotency_replayed,
        ),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )
