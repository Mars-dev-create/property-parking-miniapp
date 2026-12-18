from datetime import UTC, datetime, timedelta
from typing import Annotated, NoReturn
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.api.v1.people import get_subject_data_protector
from app.api.v1.vehicles import get_vehicle_data_protector
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
)
from app.domains.imports.postgres_gateway import (
    DataImportConflictError,
    DataImportNotFoundError,
    DataImportStateError,
    ImportActorScope,
    PostgresDataImportGateway,
)
from app.domains.imports.schemas import ImportConfirmData, ImportPreflightData
from app.domains.imports.workbook import build_explicit_import_template, build_import_template
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.people.security import SubjectDataProtector
from app.domains.vehicles.security import VehicleDataProtector
from app.infrastructure.import_workbooks import (
    MAX_IMPORT_WORKBOOK_BYTES,
    ImportWorkbookStorage,
    ImportWorkbookValidationError,
)
from app.infrastructure.rate_limit import (
    RateLimiterDependency,
    RateLimitPolicy,
    enforce_rate_limit,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def get_import_workbook_storage() -> ImportWorkbookStorage:
    return ImportWorkbookStorage(get_settings().data_import_storage_dir)


ImportStorageDependency = Annotated[
    ImportWorkbookStorage,
    Depends(get_import_workbook_storage),
]
SubjectProtectorDependency = Annotated[
    SubjectDataProtector,
    Depends(get_subject_data_protector),
]
VehicleProtectorDependency = Annotated[
    VehicleDataProtector,
    Depends(get_vehicle_data_protector),
]


def _import_actor(context: AuthenticatedSessionDependency) -> ImportActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission="building.write",
            operation_name="基础数据导入权限",
            entitlement_code="building.enabled",
            write=True,
            require_all_resources=True,
        ),
    )
    return ImportActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
    )


def _raise_import_error(error: Exception) -> NoReturn:
    if isinstance(error, ImportWorkbookValidationError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message=str(error),
        ) from error
    if isinstance(error, DataImportNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该导入任务",
        ) from error
    if isinstance(error, DataImportStateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message=str(error),
        ) from error
    if isinstance(error, DataImportConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="预检后业务数据已变化，请重新上传预检",
        ) from error
    if isinstance(error, IdempotencyConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的导入请求",
        ) from error
    if isinstance(error, GovernedActionInProgressError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同导入请求正在处理中",
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话或成员资格已失效",
        ) from error
    raise error


def _gateway(
    session: SessionDependency,
    storage: ImportStorageDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
) -> PostgresDataImportGateway:
    return PostgresDataImportGateway(
        session,
        storage,
        subject_protector,
        vehicle_protector,
    )


@router.get("/template", response_class=Response, summary="下载物业基础数据 XLSX 模板")
async def download_import_template(
    context: AuthenticatedSessionDependency,
) -> Response:
    _import_actor(context)
    return Response(
        content=build_import_template(),
        media_type=XLSX_CONTENT_TYPE,
        headers={
            "Content-Disposition": (
                "attachment; filename*=UTF-8''" + quote("物业基础数据导入模板.xlsx")
            )
        },
    )


@router.get(
    "/explicit-template",
    response_class=Response,
    summary="下载逐户明细 XLSX 模板",
)
async def download_explicit_import_template(
    context: AuthenticatedSessionDependency,
) -> Response:
    _import_actor(context)
    return Response(
        content=build_explicit_import_template(),
        media_type=XLSX_CONTENT_TYPE,
        headers={
            "Content-Disposition": (
                "attachment; filename*=UTF-8''" + quote("物业逐户明细导入模板.xlsx")
            )
        },
    )


@router.post(
    "/preflight",
    response_model=SuccessResponse[ImportPreflightData],
    summary="上传 XLSX 并执行逐行预检",
)
async def preflight_import(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: ImportStorageDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
    limiter: RateLimiterDependency,
    file: Annotated[UploadFile, File()],
) -> SuccessResponse[ImportPreflightData]:
    actor = _import_actor(context)
    await enforce_rate_limit(
        limiter,
        action="data_import.preflight.user",
        identifier=str(context.session_record.user_id),
        policy=RateLimitPolicy(
            maximum=get_settings().rate_limit_upload_max,
            window=timedelta(minutes=10),
        ),
    )
    content = await file.read(MAX_IMPORT_WORKBOOK_BYTES + 1)
    await file.close()
    try:
        data = await _gateway(
            session,
            storage,
            subject_protector,
            vehicle_protector,
        ).preflight(
            actor=actor,
            original_name=file.filename or "物业基础数据.xlsx",
            content_type=file.content_type or "application/octet-stream",
            content=content,
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_import_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{import_id}/actions/confirm",
    response_model=SuccessResponse[ImportConfirmData],
    summary="幂等确认并原子导入楼栋、户号、人员和车辆",
)
async def confirm_import(
    import_id: UUID,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: ImportStorageDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
) -> SuccessResponse[ImportConfirmData]:
    try:
        data = await _gateway(
            session,
            storage,
            subject_protector,
            vehicle_protector,
        ).confirm(
            actor=_import_actor(context),
            import_id=import_id,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_import_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{import_id}/errors",
    response_class=Response,
    summary="下载不包含原始敏感值的 XLSX 错误报告",
)
async def download_import_errors(
    import_id: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: ImportStorageDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
) -> Response:
    actor = _import_actor(context)
    try:
        filename, content = await _gateway(
            session,
            storage,
            subject_protector,
            vehicle_protector,
        ).get_error_report(
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            import_id=import_id,
        )
    except Exception as error:
        _raise_import_error(error)
    return Response(
        content=content,
        media_type=XLSX_CONTENT_TYPE,
        headers={"Content-Disposition": ("attachment; filename*=UTF-8''" + quote(filename))},
    )
