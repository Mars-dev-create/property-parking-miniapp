from datetime import UTC, datetime
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.core.cursor_pagination import InvalidCursorError
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.notifications.postgres_repository import (
    NotificationNotFoundError,
    PostgresNotificationRepository,
)
from app.domains.notifications.schemas import (
    NotificationListData,
    NotificationReadAllData,
    NotificationReadData,
    NotificationType,
    NotificationUnreadCountData,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def _raise_notification_error(error: Exception) -> NoReturn:
    if isinstance(error, InvalidCursorError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="分页游标无效，请重新加载消息",
        ) from error
    if isinstance(error, NotificationNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前用户不存在该消息",
        ) from error
    raise error


@router.get("", response_model=SuccessResponse[NotificationListData], summary="查询当前用户消息")
async def list_notifications(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    notification_type: Annotated[NotificationType | None, Query(alias="type")] = None,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> SuccessResponse[NotificationListData]:
    try:
        data = await PostgresNotificationRepository(session).list(
            user_id=context.session_record.user_id,
            notification_type=notification_type,
            cursor=cursor,
            page_size=page_size,
        )
    except Exception as error:
        _raise_notification_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/unread-count",
    response_model=SuccessResponse[NotificationUnreadCountData],
    summary="查询当前用户未读消息数",
)
async def get_unread_count(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    notification_type: Annotated[NotificationType | None, Query(alias="type")] = None,
) -> SuccessResponse[NotificationUnreadCountData]:
    data = await PostgresNotificationRepository(session).unread_count(
        user_id=context.session_record.user_id,
        notification_type=notification_type,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/read-all",
    response_model=SuccessResponse[NotificationReadAllData],
    summary="幂等标记当前用户全部消息已读",
)
async def mark_all_notifications_read(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    notification_type: Annotated[NotificationType | None, Query(alias="type")] = None,
) -> SuccessResponse[NotificationReadAllData]:
    data = await PostgresNotificationRepository(session).mark_all_read(
        user_id=context.session_record.user_id,
        notification_type=notification_type,
        now=datetime.now(UTC),
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{notification_id}/read",
    response_model=SuccessResponse[NotificationReadData],
    summary="幂等标记当前用户单条消息已读",
)
async def mark_notification_read(
    notification_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[NotificationReadData]:
    try:
        data = await PostgresNotificationRepository(session).mark_read(
            user_id=context.session_record.user_id,
            notification_id=notification_id,
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_notification_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
