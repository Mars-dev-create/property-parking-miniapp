from datetime import UTC, datetime
from typing import NoReturn
from uuid import UUID

from fastapi import APIRouter, Request, status

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
)
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.organization.postgres_role_gateway import (
    PostgresRoleGateway,
    RoleActorScope,
    RoleDuplicateNameError,
    RoleEntitlementRequiredError,
    RoleNotFoundError,
    RolePermissionCatalogError,
    RolePermissionDeniedError,
    RoleProtectedError,
    RoleReferencedError,
    RoleVersionConflictError,
)
from app.domains.organization.role_schemas import (
    CopyRoleRequest,
    CreateRoleRequest,
    DeactivatedRoleData,
    DeactivateRoleRequest,
    RoleMutationData,
    RoleOverviewData,
    UpdateRoleRequest,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def _role_actor(context: AuthenticatedSessionDependency) -> RoleActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission="member.manage",
            operation_name="成员管理权限",
            entitlement_code="custom_rbac.enabled",
            write=True,
        ),
    )
    return RoleActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
    )


def _raise_role_error(error: Exception) -> NoReturn:
    if isinstance(error, IdempotencyConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的角色管理请求",
        ) from error
    if isinstance(error, GovernedActionInProgressError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同角色管理请求正在处理中",
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话无效或已过期",
        ) from error
    if isinstance(error, RoleNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前物业中不存在该角色",
        ) from error
    if isinstance(error, RoleEntitlementRequiredError):
        raise AppError(
            status_code=403,
            code=ErrorCode.ENTITLEMENT_REQUIRED,
            message="当前套餐未包含自定义角色能力",
        ) from error
    if isinstance(error, (RolePermissionDeniedError, RoleProtectedError)):
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="只有负责人可以管理自定义角色，系统角色不可修改",
        ) from error
    if isinstance(error, RoleDuplicateNameError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="当前物业已有同名角色",
        ) from error
    if isinstance(error, RoleVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="角色信息已变化，请刷新最新版本后重试",
        ) from error
    if isinstance(error, RoleReferencedError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="角色仍被有效成员使用，请先调整成员角色",
        ) from error
    if isinstance(error, RolePermissionCatalogError):
        raise AppError(
            status_code=400,
            code=ErrorCode.VALIDATION_ERROR,
            message="必须提交服务端定义的完整权限目录",
        ) from error
    raise error


@router.get("", response_model=SuccessResponse[RoleOverviewData])
async def role_overview(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoleOverviewData]:
    try:
        data = await PostgresRoleGateway(session).overview(
            actor=_role_actor(context),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_role_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[RoleMutationData],
)
async def create_role(
    payload: CreateRoleRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoleMutationData]:
    try:
        data = await PostgresRoleGateway(session).create(
            actor=_role_actor(context),
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_role_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{role_id}/actions/copy",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[RoleMutationData],
)
async def copy_role(
    role_id: UUID,
    payload: CopyRoleRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoleMutationData]:
    try:
        data = await PostgresRoleGateway(session).copy(
            actor=_role_actor(context),
            source_role_id=role_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_role_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.patch("/{role_id}", response_model=SuccessResponse[RoleMutationData])
async def update_role(
    role_id: UUID,
    payload: UpdateRoleRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[RoleMutationData]:
    try:
        data = await PostgresRoleGateway(session).update(
            actor=_role_actor(context),
            role_id=role_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_role_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{role_id}/actions/deactivate",
    response_model=SuccessResponse[DeactivatedRoleData],
)
async def deactivate_role(
    role_id: UUID,
    payload: DeactivateRoleRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[DeactivatedRoleData]:
    try:
        data = await PostgresRoleGateway(session).deactivate(
            actor=_role_actor(context),
            role_id=role_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_role_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
