from datetime import UTC, datetime
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.core.cursor_pagination import InvalidCursorError
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
)
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.organization.member_schemas import (
    MemberBuildingListData,
    MemberGroupListData,
    MemberListData,
    MemberMetadataData,
    MemberPermissionData,
    MemberStatus,
    UpdateMemberData,
    UpdateMemberPermissionsRequest,
    UpdateMemberRequest,
)
from app.domains.organization.postgres_member_gateway import (
    MemberActorScope,
    MemberNotFoundError,
    MemberPermissionError,
    MemberScopeInvalidError,
    MemberVersionConflictError,
    PostgresMemberGateway,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def _member_actor(context: AuthenticatedSessionDependency) -> MemberActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission="member.manage",
            operation_name="成员管理权限",
            entitlement_code="building.enabled",
            write=True,
        ),
    )
    return MemberActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        permissions=(context.grant.permissions if context.grant is not None else frozenset()),
        resource_scope=authorization.resource_scope,
    )


def _raise_member_error(error: Exception) -> NoReturn:
    if isinstance(error, IdempotencyConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的成员管理请求",
        ) from error
    if isinstance(error, GovernedActionInProgressError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同成员管理请求正在处理中",
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话无效或已过期",
        ) from error
    if isinstance(error, MemberNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该成员",
        ) from error
    if isinstance(error, MemberPermissionError):
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="负责人账号或当前账号不能执行该操作",
        ) from error
    if isinstance(error, MemberScopeInvalidError):
        raise AppError(
            status_code=400,
            code=ErrorCode.VALIDATION_ERROR,
            message="角色或数据范围不可用",
        ) from error
    if isinstance(error, MemberVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="成员信息已变化，请刷新后重试",
        ) from error
    if isinstance(error, InvalidCursorError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="分页游标无效，请重新加载成员数据",
        ) from error
    raise error


@router.get("", response_model=SuccessResponse[MemberListData])
async def list_members(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    query: Annotated[str | None, Query(max_length=80)] = None,
    status_filter: Annotated[MemberStatus | None, Query(alias="status")] = None,
    group_id: Annotated[UUID | None, Query()] = None,
    membership_id: Annotated[UUID | None, Query()] = None,
) -> SuccessResponse[MemberListData]:
    try:
        data = await PostgresMemberGateway(session).list_members(
            actor=_member_actor(context),
            cursor=cursor,
            page_size=page_size,
            query=query,
            status=status_filter,
            group_id=group_id,
            membership_id=membership_id,
        )
    except Exception as error:
        _raise_member_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get("/metadata", response_model=SuccessResponse[MemberMetadataData])
async def member_metadata(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[MemberMetadataData]:
    data = await PostgresMemberGateway(session).metadata(actor=_member_actor(context))
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get("/group-options", response_model=SuccessResponse[MemberGroupListData])
async def list_member_groups(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    query: Annotated[str | None, Query(max_length=80)] = None,
) -> SuccessResponse[MemberGroupListData]:
    try:
        data = await PostgresMemberGateway(session).list_groups(
            actor=_member_actor(context),
            cursor=cursor,
            page_size=page_size,
            query=query,
        )
    except Exception as error:
        _raise_member_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get("/building-options", response_model=SuccessResponse[MemberBuildingListData])
async def list_member_buildings(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    membership_id: Annotated[UUID, Query()],
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    query: Annotated[str | None, Query(max_length=50)] = None,
    selected_only: Annotated[bool, Query()] = False,
) -> SuccessResponse[MemberBuildingListData]:
    try:
        data = await PostgresMemberGateway(session).list_buildings(
            actor=_member_actor(context),
            membership_id=membership_id,
            cursor=cursor,
            page_size=page_size,
            query=query,
            selected_only=selected_only,
        )
    except Exception as error:
        _raise_member_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.patch("/{membership_id}", response_model=SuccessResponse[UpdateMemberData])
async def update_member(
    membership_id: UUID,
    payload: UpdateMemberRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UpdateMemberData]:
    try:
        data = await PostgresMemberGateway(session).update_member(
            actor=_member_actor(context),
            membership_id=membership_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_member_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{membership_id}/permissions",
    response_model=SuccessResponse[MemberPermissionData],
    summary="查看成员的角色权限与自定义覆盖",
)
async def get_member_permissions(
    membership_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[MemberPermissionData]:
    try:
        data = await PostgresMemberGateway(session).get_permissions(
            actor=_member_actor(context),
            membership_id=membership_id,
        )
    except Exception as error:
        _raise_member_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.put(
    "/{membership_id}/permissions",
    response_model=SuccessResponse[MemberPermissionData],
    summary="保存成员的自定义权限覆盖",
)
async def update_member_permissions(
    membership_id: UUID,
    payload: UpdateMemberPermissionsRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[MemberPermissionData]:
    try:
        data = await PostgresMemberGateway(session).update_permissions(
            actor=_member_actor(context),
            membership_id=membership_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_member_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
