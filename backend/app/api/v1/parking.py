from datetime import UTC, datetime, timedelta
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile, status

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import (
    AuthenticatedSessionDependency,
    SessionDependency,
    require_business_time,
)
from app.api.v1.billing import FileStorageDependency
from app.api.v1.people import SubjectProtectorDependency
from app.api.v1.vehicles import VehicleProtectorDependency
from app.core.config import get_settings
from app.core.cursor_pagination import InvalidCursorError
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.assets.cascade import AssetCascadeBlockedError
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.files.postgres_repository import (
    FileActorScope,
    FileNotAvailableError,
    FileStateConflictError,
    PostgresFileRepository,
)
from app.domains.files.schemas import (
    FileUnboundData,
    ResourceFilesData,
    UnbindFileRequest,
    UploadedFileData,
)
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
    GovernedVersionConflictError,
)
from app.domains.identity.security import SecurityConfigurationError
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.parking.postgres_repository import (
    ParkingActorScope,
    ParkingLedgerDeletionBlockedError,
    ParkingLedgerDuplicateError,
    ParkingLedgerLayoutConflictError,
    ParkingLedgerNotFoundError,
    ParkingSpaceDuplicateError,
    PostgresParkingRepository,
)
from app.domains.parking.relationships_repository import (
    PostgresParkingRelationshipsRepository,
)
from app.domains.parking.reservations_repository import (
    ParkingReservationConflictError,
    ParkingReservationNotFoundError,
    PostgresParkingReservationRepository,
)
from app.domains.parking.schemas import (
    BindParkingSubjectRequest,
    BindParkingVehicleRequest,
    CreateParkingLedgerData,
    CreateParkingLedgerRequest,
    DeleteParkingLedgerRequest,
    ParkingFeeFilter,
    ParkingLedgerDeletedData,
    ParkingLedgerDetailData,
    ParkingLedgerLayoutData,
    ParkingLedgerListData,
    ParkingLedgerMutationData,
    ParkingLedgerPreviewData,
    ParkingOccupancy,
    ParkingRelationshipUnboundData,
    ParkingReservationCancelRequest,
    ParkingReservationCreateRequest,
    ParkingReservationData,
    ParkingSpaceDetailData,
    ParkingSpaceMutationData,
    ParkingSubjectBindingData,
    ParkingSubjectsListData,
    ParkingVehicleBindingData,
    ParkingVehiclesListData,
    PreviewParkingLedgerRequest,
    UnbindParkingRelationshipRequest,
    UpdateParkingLedgerRequest,
    UpdateParkingSpaceRequest,
)
from app.domains.parking.service import (
    ParkingPreviewConflictError,
    ParkingPreviewInvalidError,
    ParkingPrimaryRelationshipConflictError,
    ParkingRelationshipDuplicateError,
    ParkingRelationshipNotFoundError,
    ParkingSpaceNotFoundError,
    ParkingStateConflictError,
    preview_parking_ledger,
)
from app.infrastructure.file_storage import MAX_FILE_BYTES, FileValidationError
from app.infrastructure.rate_limit import (
    RateLimiterDependency,
    RateLimitPolicy,
    enforce_rate_limit,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()
parking_reservations_router = APIRouter()
parking_reservation_actions_router = APIRouter()


def _parking_scope(
    context: AuthenticatedSessionDependency,
    *,
    permission: str,
    require_all_resources: bool = False,
) -> ParkingActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission=permission,
            operation_name="车位台账操作权限",
            entitlement_code="parking.enabled",
            write=permission != "parking.read",
            require_all_resources=require_all_resources or permission != "parking.read",
        ),
    )
    return ParkingActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
        business_date=require_business_time(context).business_date,
    )


def _file_actor(actor: ParkingActorScope) -> FileActorScope:
    return FileActorScope(
        user_id=actor.user_id,
        member_id=actor.member_id,
        tenant_id=actor.tenant_id,
        community_id=actor.community_id,
        resource_scope=actor.resource_scope,
    )


def _raise_parking_error(error: Exception) -> NoReturn:
    if isinstance(error, InvalidCursorError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="分页游标无效，请重新加载车位台账",
        ) from error
    if isinstance(error, IdempotencyConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的业务请求",
        ) from error
    if isinstance(error, GovernedActionInProgressError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同业务请求正在处理中",
        ) from error
    if isinstance(error, ParkingLedgerDeletionBlockedError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message=str(error),
        ) from error
    if isinstance(error, ParkingSpaceDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="车位编号重复，请改用其他编号",
            details={"conflicts": ["space_no"]},
        ) from error
    if isinstance(error, ParkingLedgerDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="当前小区已存在同名车位台账",
            details={"conflicts": ["name"]},
        ) from error
    if isinstance(error, ParkingLedgerLayoutConflictError):
        segments: list[str] = []
        if error.floors:
            segments.append(f"楼层 {'、'.join(error.floors)}")
        if error.zones:
            segments.append(f"区域代号 {'、'.join(error.zones)}")
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message=f"当前小区{'、'.join(segments)}已设置，请改用其他编号",
            details={"conflicts": [*error.floors, *error.zones]},
        ) from error
    if isinstance(
        error,
        (
            ParkingLedgerNotFoundError,
            ParkingSpaceNotFoundError,
            ParkingRelationshipNotFoundError,
            FileNotAvailableError,
        ),
    ):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该车位台账、车位或关系",
        ) from error
    if isinstance(error, ParkingReservationNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message=str(error),
        ) from error
    if isinstance(error, ParkingReservationConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message=str(error),
        ) from error
    if isinstance(error, AssetCascadeBlockedError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="目标资产的主体或车辆仍被其他资产引用，请先处理这些引用",
        ) from error
    if isinstance(error, GovernedVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="车位台账已被其他操作更新，请刷新后重试",
        ) from error
    if isinstance(error, ParkingPreviewConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="车位结构已变化，请重新预览后再提交",
        ) from error
    if isinstance(error, ParkingRelationshipDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="当前车位已存在相同主体或车辆关系",
        ) from error
    if isinstance(error, ParkingPrimaryRelationshipConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="主要使用关系的有效期与现有关系冲突",
        ) from error
    if isinstance(error, ParkingPreviewInvalidError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="车位预览仍有冲突，请修正后重新预览",
        ) from error
    if isinstance(error, (ParkingStateConflictError, FileStateConflictError)):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前状态或业务历史不允许执行该操作",
        ) from error
    if isinstance(error, FileValidationError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message=str(error),
        ) from error
    if isinstance(error, SecurityConfigurationError):
        raise AppError(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="敏感数据安全配置不可用",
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
    "",
    response_model=SuccessResponse[ParkingLedgerListData],
    summary="查看当前小区车位台账",
)
async def list_parking_ledgers(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> SuccessResponse[ParkingLedgerListData]:
    actor = _parking_scope(context, permission="parking.read")
    try:
        data = await PostgresParkingRepository(session).list_ledgers(
            actor=actor,
            cursor=cursor,
            page_size=page_size,
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/actions/preview",
    response_model=SuccessResponse[ParkingLedgerPreviewData],
    status_code=status.HTTP_200_OK,
    summary="预览逐车位最终事实与 fingerprint",
)
async def preview_parking_ledger_action(
    payload: PreviewParkingLedgerRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
) -> SuccessResponse[ParkingLedgerPreviewData]:
    _parking_scope(context, permission="parking.write", require_all_resources=True)
    data = preview_parking_ledger(payload)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "",
    response_model=SuccessResponse[CreateParkingLedgerData],
    status_code=status.HTTP_201_CREATED,
    summary="按已确认预览原子创建车位台账",
)
async def create_parking_ledger(
    payload: CreateParkingLedgerRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[CreateParkingLedgerData]:
    actor = _parking_scope(context, permission="parking.write", require_all_resources=True)
    try:
        data = await PostgresParkingRepository(session).create(
            actor=actor,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{ledger_id}",
    response_model=SuccessResponse[ParkingLedgerDetailData],
    summary="查询车位台账元数据与保护状态",
)
async def get_parking_ledger(
    ledger_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingLedgerDetailData]:
    actor = _parking_scope(context, permission="parking.read")
    try:
        data = await PostgresParkingRepository(session).get(actor=actor, ledger_id=ledger_id)
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{ledger_id}/layout",
    response_model=SuccessResponse[ParkingLedgerLayoutData],
    summary="分页搜索车位布局与实时业务摘要",
)
async def get_parking_layout(
    ledger_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    search: Annotated[str | None, Query(max_length=80)] = None,
    occupancy: Annotated[ParkingOccupancy | None, Query()] = None,
    fee_status: Annotated[ParkingFeeFilter | None, Query()] = None,
) -> SuccessResponse[ParkingLedgerLayoutData]:
    actor = _parking_scope(context, permission="parking.read")
    try:
        data = await PostgresParkingRepository(session).layout(
            actor=actor,
            ledger_id=ledger_id,
            cursor=cursor,
            page_size=page_size,
            search=search,
            occupancy=occupancy,
            fee_status=fee_status,
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_reservations_router.post(
    "/{space_id}/reservations",
    response_model=SuccessResponse[ParkingReservationData],
    status_code=status.HTTP_201_CREATED,
    summary="创建车位预留",
)
async def create_parking_reservation(
    space_id: UUID,
    payload: ParkingReservationCreateRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingReservationData]:
    actor = _parking_scope(context, permission="parking.write")
    try:
        data = await PostgresParkingReservationRepository(session).create(
            actor=actor,
            space_id=space_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_reservations_router.get(
    "/{space_id}/reservations",
    response_model=SuccessResponse[list[ParkingReservationData]],
    summary="查询车位预留",
)
async def list_parking_reservations(
    space_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[list[ParkingReservationData]]:
    actor = _parking_scope(context, permission="parking.read")
    try:
        data = await PostgresParkingReservationRepository(session).list(
            actor=actor,
            space_id=space_id,
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_reservation_actions_router.post(
    "/{reservation_id}/actions/cancel",
    response_model=SuccessResponse[ParkingReservationData],
    summary="取消车位预留",
)
async def cancel_parking_reservation(
    reservation_id: UUID,
    payload: ParkingReservationCancelRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingReservationData]:
    actor = _parking_scope(context, permission="parking.write")
    try:
        data = await PostgresParkingReservationRepository(session).cancel(
            actor=actor,
            reservation_id=reservation_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{ledger_id}/spaces/{space_id}",
    response_model=SuccessResponse[ParkingSpaceDetailData],
    summary="查询车位聚合详情且敏感字段默认脱敏",
)
async def get_parking_space(
    ledger_id: UUID,
    space_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
    include_sensitive: bool = Query(default=False),
) -> SuccessResponse[ParkingSpaceDetailData]:
    permission = "parking.write" if include_sensitive else "parking.read"
    actor = _parking_scope(context, permission=permission)
    relationships = PostgresParkingRelationshipsRepository(
        session,
        subject_protector,
        vehicle_protector,
    )
    try:
        files = await PostgresFileRepository(session, storage).list_parking_files(
            actor=_file_actor(actor),
            space_id=space_id,
        )
        data = await PostgresParkingRepository(session).get_space(
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            relationships=relationships,
            files=files.items,
            include_sensitive=include_sensitive,
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.patch(
    "/{ledger_id}/spaces/{space_id}",
    response_model=SuccessResponse[ParkingSpaceMutationData],
    summary="调整单个车位属性并保护规则重生成",
)
async def update_parking_space(
    ledger_id: UUID,
    space_id: UUID,
    payload: UpdateParkingSpaceRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingSpaceMutationData]:
    actor = _parking_scope(context, permission="parking.write")
    try:
        data = await PostgresParkingRepository(session).update_space(
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


def _relationships(
    session: SessionDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
) -> PostgresParkingRelationshipsRepository:
    return PostgresParkingRelationshipsRepository(
        session,
        subject_protector,
        vehicle_protector,
    )


@router.get(
    "/{ledger_id}/spaces/{space_id}/subjects",
    response_model=SuccessResponse[ParkingSubjectsListData],
    summary="查询车位有效主体关系",
)
async def list_parking_subjects(
    ledger_id: UUID,
    space_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
    include_sensitive: bool = Query(default=False),
) -> SuccessResponse[ParkingSubjectsListData]:
    actor = _parking_scope(
        context,
        permission="parking.write" if include_sensitive else "parking.read",
    )
    try:
        data = await _relationships(
            session,
            subject_protector,
            vehicle_protector,
        ).list_subjects(
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            include_sensitive=include_sensitive,
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{ledger_id}/spaces/{space_id}/subjects",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ParkingSubjectBindingData],
    summary="原子创建或复用车位主体关系",
)
async def bind_parking_subject(
    ledger_id: UUID,
    space_id: UUID,
    payload: BindParkingSubjectRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
) -> SuccessResponse[ParkingSubjectBindingData]:
    actor = _parking_scope(context, permission="parking.write")
    try:
        data = await _relationships(
            session,
            subject_protector,
            vehicle_protector,
        ).bind_subject(
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.delete(
    "/{ledger_id}/spaces/{space_id}/subjects/{binding_id}",
    response_model=SuccessResponse[ParkingRelationshipUnboundData],
    summary="停用车位主体关系并保留历史",
)
async def unbind_parking_subject(
    ledger_id: UUID,
    space_id: UUID,
    binding_id: UUID,
    payload: UnbindParkingRelationshipRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
) -> SuccessResponse[ParkingRelationshipUnboundData]:
    actor = _parking_scope(context, permission="parking.write")
    try:
        data = await _relationships(
            session,
            subject_protector,
            vehicle_protector,
        ).unbind_subject(
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            binding_id=binding_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{ledger_id}/spaces/{space_id}/vehicles",
    response_model=SuccessResponse[ParkingVehiclesListData],
    summary="查询车位有效车辆关系且默认脱敏",
)
async def list_parking_vehicles(
    ledger_id: UUID,
    space_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
    include_sensitive: bool = Query(default=False),
) -> SuccessResponse[ParkingVehiclesListData]:
    actor = _parking_scope(
        context,
        permission="parking.write" if include_sensitive else "parking.read",
    )
    try:
        data = await _relationships(
            session,
            subject_protector,
            vehicle_protector,
        ).list_vehicles(
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            include_sensitive=include_sensitive,
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{ledger_id}/spaces/{space_id}/vehicles",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ParkingVehicleBindingData],
    summary="原子创建或复用车位车辆关系",
)
async def bind_parking_vehicle(
    ledger_id: UUID,
    space_id: UUID,
    payload: BindParkingVehicleRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
) -> SuccessResponse[ParkingVehicleBindingData]:
    actor = _parking_scope(context, permission="parking.write")
    try:
        data = await _relationships(
            session,
            subject_protector,
            vehicle_protector,
        ).bind_vehicle(
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.delete(
    "/{ledger_id}/spaces/{space_id}/vehicles/{binding_id}",
    response_model=SuccessResponse[ParkingRelationshipUnboundData],
    summary="停用车位车辆关系并保留历史",
)
async def unbind_parking_vehicle(
    ledger_id: UUID,
    space_id: UUID,
    binding_id: UUID,
    payload: UnbindParkingRelationshipRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    subject_protector: SubjectProtectorDependency,
    vehicle_protector: VehicleProtectorDependency,
) -> SuccessResponse[ParkingRelationshipUnboundData]:
    actor = _parking_scope(context, permission="parking.write")
    try:
        data = await _relationships(
            session,
            subject_protector,
            vehicle_protector,
        ).unbind_vehicle(
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            binding_id=binding_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{ledger_id}/spaces/{space_id}/files",
    response_model=SuccessResponse[ResourceFilesData],
    summary="查询车位附件",
)
async def list_parking_files(
    ledger_id: UUID,
    space_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
) -> SuccessResponse[ResourceFilesData]:
    actor = _parking_scope(context, permission="parking.read")
    try:
        await PostgresParkingRepository(session)._visible_space(  # noqa: SLF001
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
        )
        data = await PostgresFileRepository(session, storage).list_parking_files(
            actor=_file_actor(actor),
            space_id=space_id,
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{ledger_id}/spaces/{space_id}/files",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[UploadedFileData],
    summary="上传并绑定车位附件",
)
async def upload_parking_file(
    ledger_id: UUID,
    space_id: UUID,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
    limiter: RateLimiterDependency,
    file: Annotated[UploadFile, File()],
    sort_order: Annotated[int, Form(ge=0, le=999)] = 0,
) -> SuccessResponse[UploadedFileData]:
    actor = _parking_scope(context, permission="parking.write")
    await enforce_rate_limit(
        limiter,
        action="parking.file_upload.user",
        identifier=str(context.session_record.user_id),
        policy=RateLimitPolicy(
            maximum=get_settings().rate_limit_upload_max,
            window=timedelta(minutes=10),
        ),
    )
    content = await file.read(MAX_FILE_BYTES + 1)
    await file.close()
    try:
        await PostgresParkingRepository(session)._visible_space(  # noqa: SLF001
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
        )
        data = await PostgresFileRepository(session, storage).upload_parking_document(
            actor=_file_actor(actor),
            space_id=space_id,
            original_name=file.filename or "parking-document",
            content_type=file.content_type or "application/octet-stream",
            content=content,
            sort_order=sort_order,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{ledger_id}/spaces/{space_id}/files/{file_id}/content",
    response_class=Response,
    summary="授权读取车位附件内容",
)
async def get_parking_file_content(
    ledger_id: UUID,
    space_id: UUID,
    file_id: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
) -> Response:
    actor = _parking_scope(context, permission="parking.read")
    try:
        await PostgresParkingRepository(session)._visible_space(  # noqa: SLF001
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
        )
        file_record = await PostgresFileRepository(session, storage).get_parking_file(
            actor=_file_actor(actor),
            space_id=space_id,
            file_id=file_id,
        )
        content = storage.load(file_record.object_key)
    except Exception as error:
        _raise_parking_error(error)
    return Response(content=content, media_type=file_record.content_type)


@router.delete(
    "/{ledger_id}/spaces/{space_id}/files/{binding_id}",
    response_model=SuccessResponse[FileUnboundData],
    summary="解绑车位附件并保留历史",
)
async def unbind_parking_file(
    ledger_id: UUID,
    space_id: UUID,
    binding_id: UUID,
    payload: UnbindFileRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
) -> SuccessResponse[FileUnboundData]:
    actor = _parking_scope(context, permission="parking.write")
    try:
        await PostgresParkingRepository(session)._visible_space(  # noqa: SLF001
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
        )
        data = await PostgresFileRepository(session, storage).unbind_parking_file(
            actor=_file_actor(actor),
            space_id=space_id,
            binding_id=binding_id,
            version=payload.version,
            reason=payload.reason,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.patch(
    "/{ledger_id}",
    response_model=SuccessResponse[ParkingLedgerMutationData],
    summary="编辑车位台账名称",
)
async def update_parking_ledger(
    ledger_id: UUID,
    payload: UpdateParkingLedgerRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingLedgerMutationData]:
    actor = _parking_scope(context, permission="parking.write")
    try:
        data = await PostgresParkingRepository(session).update_name(
            actor=actor,
            ledger_id=ledger_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.delete(
    "/{ledger_id}",
    response_model=SuccessResponse[ParkingLedgerDeletedData],
    summary="删除车位台账并级联清除关联业务数据",
)
async def delete_parking_ledger(
    ledger_id: UUID,
    payload: DeleteParkingLedgerRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingLedgerDeletedData]:
    actor = _parking_scope(context, permission="parking.delete")
    try:
        data = await PostgresParkingRepository(session).delete(
            actor=actor,
            ledger_id=ledger_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_parking_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
