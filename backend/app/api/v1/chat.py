from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from functools import lru_cache
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Query,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import PlainTextResponse

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.core.config import get_settings
from app.core.cursor_pagination import InvalidCursorError
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.chat.hub import chat_hub
from app.domains.chat.moderation import (
    ChatContentRejectedError,
    ChatOpenIdResolver,
    ContentSecurityProvider,
    ContentSecurityUnavailableError,
)
from app.domains.chat.postgres_repository import (
    ChatActorScope,
    ChatConflictError,
    ChatImageTooLargeError,
    ChatNotFoundError,
    ChatPermissionError,
    ChatReadOnlyError,
    ChatValidationError,
    PostgresChatRepository,
)
from app.domains.chat.schemas import (
    MAX_IMAGE_BYTES,
    ChatConversationListData,
    ChatImageUploadData,
    ChatMessageData,
    ChatMessageListData,
    ChatReadData,
    ChatReadRequest,
    ChatReportData,
    ChatReportListData,
    ChatReportRequest,
    ChatReportResolutionData,
    ChatReportResolveRequest,
    ChatReportStatus,
    ChatRoomData,
    ChatStatusData,
    ChatWsTicketData,
    SendChatMessageRequest,
    UpdateMyMembershipRequest,
)
from app.domains.chat.security import (
    ChatTokenError,
    ChatTokenManager,
    build_chat_token_manager,
)
from app.domains.chat.wechat_callback import (
    WechatCallbackConfigurationError,
    WechatCallbackDecryptError,
    WechatCallbackPayloadError,
    WechatCallbackSignatureError,
    WechatCallbackVerifier,
    WechatMediaCheckService,
)
from app.domains.identity.security import (
    IdentityProtector,
    SecurityConfigurationError,
    build_identity_protector,
)
from app.infrastructure.file_storage import FileStorage
from app.infrastructure.rate_limit import (
    RateLimiterDependency,
    RateLimitPolicy,
    enforce_rate_limit,
)
from app.infrastructure.wechat_content_security import build_content_security_provider
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()
group_router = APIRouter()
logger = logging.getLogger(__name__)

MESSAGE_RATE_LIMIT_PER_MINUTE = 120
IMAGE_RATE_LIMIT_WINDOW = timedelta(minutes=10)


class ChatErrorCode(StrEnum):
    """Chat-specific error codes that are not part of the shared ErrorCode enum."""

    CHAT_READ_ONLY = "CHAT_READ_ONLY"


def get_chat_token_manager() -> ChatTokenManager:
    try:
        return build_chat_token_manager(get_settings())
    except SecurityConfigurationError as error:
        raise AppError(
            status_code=503,
            code=ErrorCode.INTERNAL_ERROR,
            message="聊天凭证服务配置不可用",
        ) from error


def get_chat_file_storage() -> FileStorage:
    return FileStorage(get_settings().file_storage_dir)


@lru_cache
def get_chat_content_security_provider() -> ContentSecurityProvider:
    # 单进程共享实例，使 access token 缓存和获取锁跨请求生效。
    return build_content_security_provider(get_settings())


def get_chat_identity_protector() -> IdentityProtector | None:
    try:
        return build_identity_protector(get_settings())
    except SecurityConfigurationError:
        return None


ChatTokenManagerDependency = Annotated[ChatTokenManager, Depends(get_chat_token_manager)]
ChatFileStorageDependency = Annotated[FileStorage, Depends(get_chat_file_storage)]
ChatContentSecurityDependency = Annotated[
    ContentSecurityProvider,
    Depends(get_chat_content_security_provider),
]
ChatIdentityProtectorDependency = Annotated[
    IdentityProtector | None,
    Depends(get_chat_identity_protector),
]


def _chat_actor(context: AuthenticatedSessionDependency) -> ChatActorScope:
    session_record = context.session_record
    if (
        session_record.tenant_id is None
        or session_record.community_id is None
        or context.grant is None
    ):
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="请先选择租户和小区后再使用群聊",
        )
    return ChatActorScope(
        user_id=session_record.user_id,
        tenant_id=session_record.tenant_id,
        community_id=session_record.community_id,
    )


def get_chat_repository(
    session: SessionDependency,
    storage: ChatFileStorageDependency,
    token_manager: ChatTokenManagerDependency,
    content_security: ChatContentSecurityDependency,
    protector: ChatIdentityProtectorDependency,
) -> PostgresChatRepository:
    settings = get_settings()
    media_base = (settings.public_api_base_url or "").strip().rstrip("/")
    return PostgresChatRepository(
        session,
        storage=storage,
        token_manager=token_manager,
        image_url_prefix=f"{settings.api_v1_prefix}/chat/images",
        media_url_prefix=f"{media_base}{settings.api_v1_prefix}/chat/media",
        content_security=content_security,
        openid_resolver=ChatOpenIdResolver(session, protector=protector),
    )


ChatRepositoryDependency = Annotated[PostgresChatRepository, Depends(get_chat_repository)]


def _report_actor(context: AuthenticatedSessionDependency) -> ChatActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission="member.manage",
            operation_name="群聊举报处理权限",
            entitlement_code="custom_rbac.enabled",
            write=True,
        ),
    )
    return ChatActorScope(
        user_id=authorization.user_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
    )


def get_wechat_callback_verifier() -> WechatCallbackVerifier:
    settings = get_settings()
    push_token = settings.wechat_message_push_token
    if push_token is None or not push_token.get_secret_value().strip():
        raise AppError(
            status_code=503,
            code=ErrorCode.INTERNAL_ERROR,
            message="微信消息回调未配置",
        )
    encoding_key = settings.wechat_message_push_encoding_aes_key
    encoding_value = encoding_key.get_secret_value().strip() if encoding_key is not None else ""
    try:
        return WechatCallbackVerifier(
            token=push_token.get_secret_value(),
            encoding_aes_key=encoding_value or None,
            app_id=settings.wechat_app_id,
        )
    except WechatCallbackConfigurationError as error:
        raise AppError(
            status_code=503,
            code=ErrorCode.INTERNAL_ERROR,
            message="微信消息回调配置不可用",
        ) from error


WechatCallbackVerifierDependency = Annotated[
    WechatCallbackVerifier,
    Depends(get_wechat_callback_verifier),
]


def _raise_chat_error(error: Exception) -> NoReturn:
    if isinstance(error, ChatNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message=str(error) or "当前小区中不存在该群聊资源",
        ) from error
    if isinstance(error, ChatReadOnlyError):
        raise AppError(
            status_code=403,
            code=ChatErrorCode.CHAT_READ_ONLY,
            message=str(error) or "群组已停用，只能查看历史消息",
        ) from error
    if isinstance(error, ChatPermissionError):
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message=str(error) or "无权执行该群聊操作",
        ) from error
    if isinstance(error, ChatImageTooLargeError):
        raise AppError(
            status_code=413,
            code=ErrorCode.VALIDATION_ERROR,
            message=str(error) or "聊天图片超过大小限制",
        ) from error
    if isinstance(error, ContentSecurityUnavailableError):
        raise AppError(
            status_code=503,
            code=ErrorCode.CONTENT_SECURITY_UNAVAILABLE,
            message="内容安全审核暂时不可用，请稍后重试",
        ) from error
    if isinstance(error, ChatContentRejectedError):
        raise AppError(
            status_code=422,
            code=ErrorCode.CONTENT_REJECTED,
            message=str(error) or "消息包含违规内容，请修改后重新发送",
        ) from error
    if isinstance(error, ChatValidationError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message=str(error) or "聊天请求不符合业务规则",
        ) from error
    if isinstance(error, InvalidCursorError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="分页游标无效，请重新加载聊天消息",
        ) from error
    if isinstance(error, ChatConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message=str(error) or "幂等键已用于不同的聊天请求",
        ) from error
    if isinstance(error, ChatTokenError):
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message=str(error) or "图片凭证无效或已过期",
        ) from error
    raise error


def _raise_wechat_callback_error(error: Exception) -> NoReturn:
    if isinstance(error, WechatCallbackSignatureError):
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="微信回调验签失败",
        ) from error
    if isinstance(error, WechatCallbackDecryptError):
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="微信回调解密失败",
        ) from error
    if isinstance(error, WechatCallbackPayloadError):
        raise AppError(
            status_code=400,
            code=ErrorCode.VALIDATION_ERROR,
            message="微信回调报文无效",
        ) from error
    if isinstance(error, WechatCallbackConfigurationError):
        raise AppError(
            status_code=503,
            code=ErrorCode.INTERNAL_ERROR,
            message="微信消息回调配置不可用",
        ) from error
    raise error


@router.get(
    "/status",
    response_model=SuccessResponse[ChatStatusData],
    summary="查询本地群聊能力状态",
)
async def get_chat_status(
    request: Request,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
) -> SuccessResponse[ChatStatusData]:
    _chat_actor(context)
    data = await repository.status()
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/conversations",
    response_model=SuccessResponse[ChatConversationListData],
    summary="查询当前用户参与且有消息的群聊会话",
)
async def list_chat_conversations(
    request: Request,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
) -> SuccessResponse[ChatConversationListData]:
    actor = _chat_actor(context)
    data = await repository.list_conversations(actor=actor)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/ws-ticket",
    response_model=SuccessResponse[ChatWsTicketData],
    summary="签发短期 WebSocket 连接票据",
)
async def issue_chat_ws_ticket(
    request: Request,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
) -> SuccessResponse[ChatWsTicketData]:
    actor = _chat_actor(context)
    data = await repository.issue_ws_ticket(actor=actor, now=datetime.now(UTC))
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/images/{file_id}",
    response_class=Response,
    summary="通过短期签名凭证下载聊天图片",
)
async def download_chat_image(
    file_id: UUID,
    token: Annotated[str, Query(min_length=1, max_length=2048)],
    repository: ChatRepositoryDependency,
) -> Response:
    try:
        content_type, content = await repository.image_for_download(
            file_id=file_id,
            token=token,
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_chat_error(error)
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Cache-Control": "private, max-age=600",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/media/{file_id}",
    response_class=Response,
    summary="通过 30 分钟媒体凭证向微信提供待审核图片",
)
async def fetch_chat_media(
    file_id: UUID,
    token: Annotated[str, Query(min_length=1, max_length=2048)],
    repository: ChatRepositoryDependency,
) -> Response:
    try:
        content_type, content = await repository.media_for_fetch(
            file_id=file_id,
            token=token,
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_chat_error(error)
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )


@group_router.get(
    "/{group_id}/chat",
    response_model=SuccessResponse[ChatRoomData],
    summary="查询群聊房间状态、成员数与未读数",
)
async def get_group_chat(
    group_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
) -> SuccessResponse[ChatRoomData]:
    try:
        data = await repository.room(
            actor=_chat_actor(context),
            group_id=group_id,
        )
    except Exception as error:
        _raise_chat_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@group_router.get(
    "/{group_id}/messages",
    response_model=SuccessResponse[ChatMessageListData],
    summary="分页查询群聊历史消息",
)
async def list_chat_messages(
    group_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> SuccessResponse[ChatMessageListData]:
    try:
        data = await repository.list_messages(
            actor=_chat_actor(context),
            group_id=group_id,
            cursor=cursor,
            page_size=page_size,
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_chat_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@group_router.patch(
    "/{group_id}/members/me",
    response_model=SuccessResponse[ChatRoomData],
    summary="修改我在本群的昵称与群备注",
)
async def update_my_group_membership(
    group_id: UUID,
    payload: UpdateMyMembershipRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
) -> SuccessResponse[ChatRoomData]:
    try:
        data = await repository.update_my_membership(
            actor=_chat_actor(context),
            group_id=group_id,
            payload=payload,
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_chat_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@group_router.post(
    "/{group_id}/messages",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ChatMessageData],
    summary="发送文本或图片群聊消息",
)
async def send_chat_message(
    group_id: UUID,
    payload: SendChatMessageRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
    limiter: RateLimiterDependency,
) -> SuccessResponse[ChatMessageData]:
    actor = _chat_actor(context)
    await enforce_rate_limit(
        limiter,
        action="chat.message.send.user",
        identifier=str(actor.user_id),
        policy=RateLimitPolicy(
            maximum=MESSAGE_RATE_LIMIT_PER_MINUTE,
            window=timedelta(minutes=1),
        ),
    )
    try:
        data = await repository.send_message(
            actor=actor,
            group_id=group_id,
            payload=payload,
            idempotency_key=idempotency_key,
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_chat_error(error)
    if data.moderation_status == "approved":
        try:
            member_user_ids = await repository.active_member_user_ids(
                tenant_id=actor.tenant_id,
                group_id=group_id,
            )
            await chat_hub.broadcast_group(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                member_user_ids=member_user_ids,
                payload={
                    "type": "message.created",
                    "data": data.model_dump(mode="json"),
                },
            )
        except Exception:
            # WebSocket fanout is best effort; a failed push must never fail persistence.
            logger.warning("Chat message broadcast failed", exc_info=True)
    # 审核中的图片消息只通过 POST 响应回给发送者，审核通过后由回调广播 message.updated。
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@group_router.post(
    "/{group_id}/images",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ChatImageUploadData],
    summary="上传群聊图片",
)
async def upload_chat_image(
    group_id: UUID,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
    limiter: RateLimiterDependency,
    file: Annotated[UploadFile, File()],
) -> SuccessResponse[ChatImageUploadData]:
    actor = _chat_actor(context)
    await enforce_rate_limit(
        limiter,
        action="chat.image.upload.user",
        identifier=str(actor.user_id),
        policy=RateLimitPolicy(
            maximum=get_settings().rate_limit_upload_max,
            window=IMAGE_RATE_LIMIT_WINDOW,
        ),
    )
    content = await file.read(MAX_IMAGE_BYTES + 1)
    await file.close()
    try:
        data = await repository.upload_image(
            actor=actor,
            group_id=group_id,
            original_name=file.filename or "chat-image",
            content_type=file.content_type or "application/octet-stream",
            content=content,
            idempotency_key=idempotency_key,
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_chat_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@group_router.post(
    "/{group_id}/read",
    response_model=SuccessResponse[ChatReadData],
    summary="标记群聊消息已读并返回剩余未读数",
)
async def mark_chat_read(
    group_id: UUID,
    payload: ChatReadRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
) -> SuccessResponse[ChatReadData]:
    actor = _chat_actor(context)
    try:
        data = await repository.mark_read(
            actor=actor,
            group_id=group_id,
            last_message_id=payload.last_message_id,
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_chat_error(error)
    try:
        await chat_hub.send_to_user(
            user_id=actor.user_id,
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            payload={
                "type": "read.updated",
                "data": {
                    "group_id": str(data.group_id),
                    "last_read_message_id": str(data.last_read_message_id),
                    "unread_count": data.unread_count,
                },
            },
        )
    except Exception:
        logger.warning("Chat read broadcast failed", exc_info=True)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@group_router.post(
    "/{group_id}/messages/{message_id}/report",
    response_model=SuccessResponse[ChatReportData],
    summary="幂等举报群聊消息",
)
async def report_chat_message(
    group_id: UUID,
    message_id: UUID,
    payload: ChatReportRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
) -> SuccessResponse[ChatReportData]:
    try:
        data = await repository.report_message(
            actor=_chat_actor(context),
            group_id=group_id,
            message_id=message_id,
            reason=payload.reason,
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_chat_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@group_router.get(
    "/{group_id}/reports",
    response_model=SuccessResponse[ChatReportListData],
    summary="分页查询群聊举报队列",
)
async def list_group_reports(
    group_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
    status_filter: Annotated[ChatReportStatus | None, Query(alias="status")] = None,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> SuccessResponse[ChatReportListData]:
    try:
        data = await repository.list_reports(
            actor=_report_actor(context),
            group_id=group_id,
            status=status_filter,
            cursor=cursor,
            page_size=page_size,
        )
    except Exception as error:
        _raise_chat_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@group_router.post(
    "/{group_id}/reports/{report_id}/actions/resolve",
    response_model=SuccessResponse[ChatReportResolutionData],
    summary="隐藏被举报消息或忽略举报",
)
async def resolve_group_report(
    group_id: UUID,
    report_id: UUID,
    payload: ChatReportResolveRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    repository: ChatRepositoryDependency,
) -> SuccessResponse[ChatReportResolutionData]:
    try:
        data = await repository.resolve_report(
            actor=_report_actor(context),
            group_id=group_id,
            report_id=report_id,
            action=payload.action,
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_chat_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/wechat/media-check",
    response_class=PlainTextResponse,
    summary="校验微信媒体审核回调 URL",
)
async def wechat_media_check_verify(
    verifier: WechatCallbackVerifierDependency,
    timestamp: Annotated[str, Query(max_length=64)],
    nonce: Annotated[str, Query(max_length=64)],
    echostr: Annotated[str, Query(max_length=8192)],
    signature: Annotated[str | None, Query(max_length=128)] = None,
    msg_signature: Annotated[str | None, Query(max_length=128)] = None,
) -> PlainTextResponse:
    try:
        plaintext = verifier.verify_get(
            signature=signature,
            msg_signature=msg_signature,
            timestamp=timestamp,
            nonce=nonce,
            echostr=echostr,
        )
    except Exception as error:
        _raise_wechat_callback_error(error)
    return PlainTextResponse(plaintext)


@router.post(
    "/wechat/media-check",
    response_class=PlainTextResponse,
    summary="接收微信 wxa_media_check 媒体审核结果",
)
async def wechat_media_check_callback(
    request: Request,
    verifier: WechatCallbackVerifierDependency,
    session: SessionDependency,
    token_manager: ChatTokenManagerDependency,
) -> PlainTextResponse:
    raw_body = await request.body()
    params = request.query_params
    try:
        payload = verifier.verify_post(
            raw_body=raw_body,
            signature=params.get("signature"),
            msg_signature=params.get("msg_signature"),
            timestamp=params.get("timestamp", ""),
            nonce=params.get("nonce", ""),
            content_type=request.headers.get("content-type", ""),
        )
    except Exception as error:
        _raise_wechat_callback_error(error)
    service = WechatMediaCheckService(
        session,
        token_manager=token_manager,
        image_url_prefix=f"{get_settings().api_v1_prefix}/chat/images",
        hub=chat_hub,
    )
    # 未知 trace、重复回调都返回 success；内部异常交给全局处理器返回 500 让微信重试。
    await service.handle(payload)
    return PlainTextResponse("success")


@router.websocket("/ws")
async def chat_websocket(
    websocket: WebSocket,
    ticket: Annotated[str, Query(min_length=1, max_length=2048)],
    token_manager: ChatTokenManagerDependency,
) -> None:
    try:
        claims = token_manager.verify_ws_ticket(ticket, now=datetime.now(UTC))
    except ChatTokenError:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    connection = await chat_hub.register(
        socket=websocket,
        user_id=claims.user_id,
        tenant_id=claims.tenant_id,
        community_id=claims.community_id,
    )
    try:
        await websocket.send_json({"type": "ready", "data": {"user_id": str(claims.user_id)}})
        while True:
            raw = await websocket.receive_text()
            try:
                frame = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(frame, dict) and frame.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        await chat_hub.unregister(connection)


__all__ = ["group_router", "router", "chat_websocket"]
