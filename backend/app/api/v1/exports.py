from __future__ import annotations

from typing import Annotated, NoReturn
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from pydantic import SecretStr

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.core.config import get_settings
from app.core.cursor_pagination import InvalidCursorError
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.exports.postgres_repository import (
    ExportActorScope,
    ExportDownloadUnavailableError,
    ExportJobNotFoundError,
    ExportQueueLimitExceededError,
    ExportStateConflictError,
    ExportTypeUnavailableError,
    PostgresExportRepository,
)
from app.domains.exports.schemas import (
    CreateExportRequest,
    ExportActionRequest,
    ExportCatalogData,
    ExportDownloadGrantData,
    ExportJobData,
    ExportJobListData,
    ExportMutationData,
)
from app.domains.exports.security import (
    ExportDownloadTokenManager,
    build_export_download_token_manager,
)
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
    GovernedVersionConflictError,
)
from app.domains.identity.security import SecurityConfigurationError
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.infrastructure.export_storage import ExportStorage
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def get_export_storage() -> ExportStorage:
    return ExportStorage(get_settings().export_storage_dir)


def get_download_token_manager() -> ExportDownloadTokenManager:
    try:
        return build_export_download_token_manager(get_settings())
    except SecurityConfigurationError as error:
        raise AppError(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="导出下载安全配置不可用",
        ) from error


ExportStorageDependency = Annotated[ExportStorage, Depends(get_export_storage)]
DownloadTokenManagerDependency = Annotated[
    ExportDownloadTokenManager,
    Depends(get_download_token_manager),
]


def _export_actor(
    context: AuthenticatedSessionDependency,
    *,
    write: bool,
) -> ExportActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission="export.execute",
            operation_name="数据导出",
            entitlement_code="export.enabled",
            write=write,
        ),
    )
    entitlements = (
        {item.code: item.available for item in context.entitlements.entitlements}
        if context.entitlements
        else {}
    )
    role_codes = set(context.grant.role_codes) if context.grant else set()
    return ExportActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
        masking_policy="full" if "OWNER" in role_codes else "masked",
        shop_available=entitlements.get("shop.enabled") is True,
        parking_available=entitlements.get("parking.enabled") is True,
    )


def _raise_export_error(error: Exception) -> NoReturn:
    if isinstance(error, InvalidCursorError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="分页游标无效，请重新加载导出任务",
        ) from error
    if isinstance(error, IdempotencyConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的导出请求",
        ) from error
    if isinstance(error, GovernedActionInProgressError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同导出操作正在处理中",
        ) from error
    if isinstance(error, GovernedVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="导出任务已更新，请刷新后重试",
        ) from error
    if isinstance(error, ExportJobNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前范围中不存在该导出任务",
        ) from error
    if isinstance(error, ExportTypeUnavailableError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="当前套餐或数据范围无法安全执行该类导出",
        ) from error
    if isinstance(error, ExportQueueLimitExceededError):
        raise AppError(
            status_code=429,
            code=ErrorCode.RATE_LIMITED,
            message="当前租户待处理导出任务已达上限，请稍后再试",
        ) from error
    if isinstance(error, (ExportStateConflictError, ExportDownloadUnavailableError)):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="导出任务当前状态或下载凭证不可用",
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话、租户或成员资格已失效",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    raise error


@router.get(
    "/catalog",
    response_model=SuccessResponse[ExportCatalogData],
    summary="查询当前套餐、角色与范围允许的导出目录",
)
async def get_export_catalog(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ExportCatalogData]:
    data = PostgresExportRepository(session).catalog(actor=_export_actor(context, write=False))
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "",
    response_model=SuccessResponse[ExportJobListData],
    summary="查询当前用户的导出任务与历史",
)
async def list_exports(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> SuccessResponse[ExportJobListData]:
    try:
        data = await PostgresExportRepository(session).list(
            actor=_export_actor(context, write=False),
            cursor=cursor,
            page_size=page_size,
        )
    except Exception as error:
        _raise_export_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=SuccessResponse[ExportMutationData],
    summary="创建受控异步脱敏导出任务",
)
async def create_export(
    payload: CreateExportRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ExportMutationData]:
    try:
        data = await PostgresExportRepository(session).create(
            actor=_export_actor(context, write=True),
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            retention_hours=get_settings().export_retention_hours,
            tenant_queue_limit=get_settings().export_tenant_queue_limit,
        )
    except Exception as error:
        _raise_export_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{export_id}",
    response_model=SuccessResponse[ExportJobData],
    summary="查询当前用户的单个导出任务",
)
async def get_export(
    export_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ExportJobData]:
    try:
        data = await PostgresExportRepository(session).get(
            actor=_export_actor(context, write=False),
            export_id=export_id,
        )
    except Exception as error:
        _raise_export_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{export_id}/cancel",
    response_model=SuccessResponse[ExportMutationData],
    summary="取消排队任务或请求运行中任务安全取消",
)
async def cancel_export(
    export_id: UUID,
    payload: ExportActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ExportMutationData]:
    try:
        data = await PostgresExportRepository(session).cancel(
            actor=_export_actor(context, write=True),
            export_id=export_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
        )
    except Exception as error:
        _raise_export_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{export_id}/retry",
    response_model=SuccessResponse[ExportMutationData],
    summary="手动重试失败的导出任务",
)
async def retry_export(
    export_id: UUID,
    payload: ExportActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ExportMutationData]:
    try:
        data = await PostgresExportRepository(session).retry(
            actor=_export_actor(context, write=True),
            export_id=export_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
        )
    except Exception as error:
        _raise_export_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{export_id}/download-grant",
    response_model=SuccessResponse[ExportDownloadGrantData],
    summary="重新鉴权并签发一次性短期下载凭证",
)
async def issue_export_download_grant(
    export_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    token_manager: DownloadTokenManagerDependency,
) -> SuccessResponse[ExportDownloadGrantData]:
    try:
        data = await PostgresExportRepository(session).issue_download_grant(
            actor=_export_actor(context, write=True),
            export_id=export_id,
            token_manager=token_manager,
            token_minutes=get_settings().export_download_token_minutes,
        )
    except Exception as error:
        _raise_export_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{export_id}/content",
    response_class=Response,
    summary="使用请求头中的一次性凭证下载导出文件",
)
async def download_export_content(
    export_id: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    token_manager: DownloadTokenManagerDependency,
    storage: ExportStorageDependency,
    download_token: Annotated[
        str,
        Header(alias="X-Export-Download-Token", min_length=32, max_length=200),
    ],
) -> Response:
    try:
        job = await PostgresExportRepository(session).consume_download_grant(
            actor=_export_actor(context, write=True),
            export_id=export_id,
            raw_token=SecretStr(download_token),
            token_manager=token_manager,
        )
        if not job.object_key or not job.file_name:
            raise ExportDownloadUnavailableError
        content = storage.read(job.object_key)
    except (FileNotFoundError, ValueError) as error:
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="导出文件已清理或存储不可用",
        ) from error
    except Exception as error:
        _raise_export_error(error)
    encoded_name = quote(job.file_name, safe="")
    media_type = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if job.output_format == "xlsx"
        else "text/csv; charset=utf-8"
    )
    fallback_name = f"property-export.{job.output_format}"
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f"attachment; filename={fallback_name}; filename*=UTF-8''{encoded_name}"
            ),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
