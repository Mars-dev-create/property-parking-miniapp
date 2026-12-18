from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.core.cursor_pagination import InvalidCursorError
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.governance.audit_repository import (
    AuditActorScope,
    AuditLogNotFoundError,
    PostgresAuditLogRepository,
)
from app.domains.governance.audit_schemas import (
    AuditLogDetailData,
    AuditLogFilters,
    AuditLogListData,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def _audit_actor(context: AuthenticatedSessionDependency) -> AuditActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission="member.manage",
            operation_name="操作记录查看权限",
            entitlement_code="building.enabled",
        ),
    )
    return AuditActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
    )


def _raise_audit_error(error: Exception) -> NoReturn:
    if isinstance(error, InvalidCursorError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="分页游标无效，请重新加载操作记录",
        ) from error
    if isinstance(error, AuditLogNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该操作记录",
        ) from error
    raise error


@router.get("", response_model=SuccessResponse[AuditLogListData])
async def list_audit_logs(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    filters: Annotated[AuditLogFilters, Query()],
) -> SuccessResponse[AuditLogListData]:
    try:
        data = await PostgresAuditLogRepository(session).list(
            actor=_audit_actor(context),
            filters=filters,
        )
    except Exception as error:
        _raise_audit_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get("/{audit_id}", response_model=SuccessResponse[AuditLogDetailData])
async def get_audit_log(
    audit_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[AuditLogDetailData]:
    try:
        data = await PostgresAuditLogRepository(session).get(
            actor=_audit_actor(context),
            audit_id=audit_id,
        )
    except Exception as error:
        _raise_audit_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
