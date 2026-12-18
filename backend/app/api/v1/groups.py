from datetime import UTC, datetime
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Query, Request, status

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.api.v1.invitations import InvitationCodeManagerDependency
from app.core.cursor_pagination import InvalidCursorError
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
)
from app.domains.organization.group_schemas import (
    CreateGroupRequest,
    GroupActionRequest,
    GroupAssetListData,
    GroupAssetType,
    GroupDeletedData,
    GroupInviteCodeData,
    GroupInviteCodeRevokedData,
    GroupLeaveData,
    GroupLeaveRequest,
    GroupMutationData,
    GroupOverviewData,
    GroupStatus,
    GroupTransferOwnerData,
    GroupTransferOwnerRequest,
    UpdateGroupRequest,
)
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.organization.postgres_group_gateway import (
    GroupActorScope,
    GroupDuplicateNameError,
    GroupLeaveBlockedError,
    GroupNotFoundError,
    GroupPermissionDeniedError,
    GroupProtectedError,
    GroupReferencedError,
    GroupScopeInvalidError,
    GroupVersionConflictError,
    PostgresGroupGateway,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def _group_actor(context: AuthenticatedSessionDependency) -> GroupActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission="member.manage",
            operation_name="群组管理权限",
            entitlement_code="custom_rbac.enabled",
            write=True,
        ),
    )
    return GroupActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
    )


def _session_group_actor(context: AuthenticatedSessionDependency) -> GroupActorScope:
    """退出群组只需要有效会话和可访问小区，不要求成员管理权限。"""
    session_record = context.session_record
    grant = context.grant
    if (
        session_record.tenant_id is None
        or session_record.community_id is None
        or grant is None
        or not grant.member_ids
    ):
        raise GroupPermissionDeniedError("active scope is required")
    return GroupActorScope(
        user_id=session_record.user_id,
        member_id=grant.member_ids[0],
        tenant_id=session_record.tenant_id,
        community_id=session_record.community_id,
    )


def _raise_group_error(error: Exception) -> NoReturn:
    if isinstance(error, IdempotencyConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的群组请求",
        ) from error
    if isinstance(error, GovernedActionInProgressError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同群组请求正在处理中",
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话无效或已过期",
        ) from error
    if isinstance(error, GroupNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该群组",
        ) from error
    if isinstance(error, (GroupPermissionDeniedError, GroupProtectedError)):
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="负责人群组受保护，或当前账号无权执行该操作",
        ) from error
    if isinstance(error, GroupDuplicateNameError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="当前物业已存在同名群组",
        ) from error
    if isinstance(error, GroupVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="群组信息已变化，请刷新后重试",
        ) from error
    if isinstance(error, GroupReferencedError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="群组还有其他成员，不能删除",
        ) from error
    if isinstance(error, GroupLeaveBlockedError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="群内还有停用成员，请先恢复或移除后再退出",
        ) from error
    if isinstance(error, GroupScopeInvalidError):
        raise AppError(
            status_code=400,
            code=ErrorCode.VALIDATION_ERROR,
            message="默认角色或资产范围不可用",
        ) from error
    if isinstance(error, InvalidCursorError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="分页游标无效，请重新加载群组数据",
        ) from error
    raise error


@router.get(
    "",
    response_model=SuccessResponse[GroupOverviewData],
    summary="查看当前小区群组与可分配资产",
)
async def list_groups(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    query: Annotated[str | None, Query(max_length=80)] = None,
    status_filter: Annotated[GroupStatus | None, Query(alias="status")] = None,
) -> SuccessResponse[GroupOverviewData]:
    try:
        data = await PostgresGroupGateway(session, code_manager).overview(
            actor=_group_actor(context),
            cursor=cursor,
            page_size=page_size,
            query=query,
            status=status_filter,
        )
    except Exception as error:
        _raise_group_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{group_id}/assets",
    response_model=SuccessResponse[GroupAssetListData],
    summary="分页搜索群组可分配资产",
)
async def list_group_assets(
    group_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
    asset_type: Annotated[GroupAssetType, Query()],
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    query: Annotated[str | None, Query(max_length=80)] = None,
    selected_only: Annotated[bool, Query()] = False,
) -> SuccessResponse[GroupAssetListData]:
    try:
        data = await PostgresGroupGateway(session, code_manager).list_assets(
            actor=_group_actor(context),
            group_id=group_id,
            asset_type=asset_type,
            cursor=cursor,
            page_size=page_size,
            query=query,
            selected_only=selected_only,
        )
    except Exception as error:
        _raise_group_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[GroupMutationData],
    summary="创建协作群组",
)
async def create_group(
    payload: CreateGroupRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
) -> SuccessResponse[GroupMutationData]:
    try:
        data = await PostgresGroupGateway(session, code_manager).create(
            actor=_group_actor(context),
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_group_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.patch(
    "/{group_id}",
    response_model=SuccessResponse[GroupMutationData],
    summary="更新群组策略与 TEAM_SET 资产映射",
)
async def update_group(
    group_id: UUID,
    payload: UpdateGroupRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
) -> SuccessResponse[GroupMutationData]:
    try:
        data = await PostgresGroupGateway(session, code_manager).update(
            actor=_group_actor(context),
            group_id=group_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_group_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


async def _transition(
    *,
    group_id: UUID,
    action: str,
    payload: GroupActionRequest,
    request: Request,
    idempotency_key: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
) -> SuccessResponse[GroupMutationData]:
    try:
        data = await PostgresGroupGateway(session, code_manager).transition(
            actor=_group_actor(context),
            group_id=group_id,
            action=action,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_group_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{group_id}/actions/deactivate",
    response_model=SuccessResponse[GroupMutationData],
    summary="停用非负责人群组",
)
async def deactivate_group(
    group_id: UUID,
    payload: GroupActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
) -> SuccessResponse[GroupMutationData]:
    return await _transition(
        group_id=group_id,
        action="deactivate",
        payload=payload,
        request=request,
        idempotency_key=idempotency_key,
        context=context,
        session=session,
        code_manager=code_manager,
    )


@router.post(
    "/{group_id}/actions/restore",
    response_model=SuccessResponse[GroupMutationData],
    summary="恢复已停用群组",
)
async def restore_group(
    group_id: UUID,
    payload: GroupActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
) -> SuccessResponse[GroupMutationData]:
    return await _transition(
        group_id=group_id,
        action="restore",
        payload=payload,
        request=request,
        idempotency_key=idempotency_key,
        context=context,
        session=session,
        code_manager=code_manager,
    )


@router.delete(
    "/{group_id}",
    response_model=SuccessResponse[GroupDeletedData],
    summary="删除无历史群组",
)
async def delete_group(
    group_id: UUID,
    payload: GroupActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
) -> SuccessResponse[GroupDeletedData]:
    try:
        data = await PostgresGroupGateway(session, code_manager).delete(
            actor=_group_actor(context),
            group_id=group_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_group_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{group_id}/invite-code/regenerate",
    response_model=SuccessResponse[GroupInviteCodeData],
    summary="重新生成群组限时邀请码",
)
async def regenerate_group_invite_code(
    group_id: UUID,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
) -> SuccessResponse[GroupInviteCodeData]:
    try:
        data = await PostgresGroupGateway(session, code_manager).regenerate_invite_code(
            actor=_group_actor(context),
            group_id=group_id,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_group_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.delete(
    "/{group_id}/invite-code",
    response_model=SuccessResponse[GroupInviteCodeRevokedData],
    summary="停用群组邀请码",
)
async def revoke_group_invite_code(
    group_id: UUID,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
) -> SuccessResponse[GroupInviteCodeRevokedData]:
    try:
        data = await PostgresGroupGateway(session, code_manager).revoke_invite_code(
            actor=_group_actor(context),
            group_id=group_id,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_group_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{group_id}/actions/leave",
    response_model=SuccessResponse[GroupLeaveData],
    summary="退出群组，群主退出时移交或清空群主",
)
async def leave_group(
    group_id: UUID,
    payload: GroupLeaveRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
) -> SuccessResponse[GroupLeaveData]:
    try:
        data = await PostgresGroupGateway(session, code_manager).leave(
            actor=_session_group_actor(context),
            group_id=group_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_group_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{group_id}/actions/transfer-owner",
    response_model=SuccessResponse[GroupTransferOwnerData],
    summary="移交群主",
)
async def transfer_group_owner(
    group_id: UUID,
    payload: GroupTransferOwnerRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    code_manager: InvitationCodeManagerDependency,
) -> SuccessResponse[GroupTransferOwnerData]:
    try:
        data = await PostgresGroupGateway(session, code_manager).transfer_owner(
            actor=_group_actor(context),
            group_id=group_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_group_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
