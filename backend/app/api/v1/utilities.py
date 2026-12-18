from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated, NoReturn
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import (
    AuthenticatedSessionDependency,
    SessionDependency,
    require_business_time,
)
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.billing.schemas import (
    PaymentProofData,
    RecordPaymentRequest,
    ReversePaymentRequest,
)
from app.domains.files.postgres_repository import (
    FileActorScope,
    FileNotAvailableError,
    FileStateConflictError,
    PostgresFileRepository,
)
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
    GovernedVersionConflictError,
)
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.utilities.postgres_repository import (
    PostgresUtilityRepository,
    UtilityActorScope,
    UtilityBatchPreviewStaleError,
    UtilityDuplicateError,
    UtilityNotFoundError,
    UtilityPaymentNotFoundError,
)
from app.domains.utilities.schemas import (
    CorrectUtilityRecordRequest,
    CreateUnitUtilityMetersData,
    CreateUnitUtilityMetersRequest,
    CreateUnitUtilityRecordsData,
    CreateUnitUtilityRecordsRequest,
    CreateUtilityMeterRequest,
    CreateUtilityRecordRequest,
    PreviewUnitUtilityMetersRequest,
    PreviewUnitUtilityRecordsRequest,
    ReplaceUtilityMeterRequest,
    SetUtilityMeterKindRequest,
    UnitUtilityMeterBatchPreviewData,
    UnitUtilityRecordBatchPreviewData,
    UtilityMeterListData,
    UtilityMeterMutationData,
    UtilityMeterReplacementData,
    UtilityPaymentMutationData,
    UtilityPaymentsData,
    UtilityRecordListData,
    UtilityRecordMutationData,
    UtilityRiskActionRequest,
)
from app.domains.utilities.service import UtilityRuleViolationError, UtilityStateConflictError
from app.infrastructure.file_storage import MAX_FILE_BYTES, FileStorage, FileValidationError
from app.infrastructure.rate_limit import (
    RateLimiterDependency,
    RateLimitPolicy,
    enforce_rate_limit,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

room_utilities_router = APIRouter()
unit_utilities_router = APIRouter()
shop_utilities_router = APIRouter()
parking_utilities_router = APIRouter()
utility_meters_router = APIRouter()
utility_records_router = APIRouter()
utility_payments_router = APIRouter()
utility_payment_proofs_router = APIRouter()


@lru_cache
def get_utility_file_storage() -> FileStorage:
    return FileStorage(get_settings().file_storage_dir)


UtilityFileStorageDependency = Annotated[FileStorage, Depends(get_utility_file_storage)]


def _utility_scope(
    context: AuthenticatedSessionDependency,
    *,
    permission: str,
    entitlement_code: str = "building.enabled",
    require_all_resources: bool = False,
) -> UtilityActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission=permission,
            operation_name=(
                "水电费操作权限" if permission == "utility_fee.write" else "资产查看权限"
            ),
            entitlement_code=entitlement_code,
            write=permission == "utility_fee.write",
            require_all_resources=require_all_resources,
        ),
    )
    return UtilityActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
        business_date=require_business_time(context).business_date,
    )


async def _asset_scope(
    *,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    permission: str,
    resource_kind: str,
    resource_id: UUID,
) -> UtilityActorScope:
    repository = PostgresUtilityRepository(session)
    tenant_id = context.session_record.tenant_id
    community_id = context.session_record.community_id
    if tenant_id is None or community_id is None:
        return _utility_scope(
            context,
            permission="building.read" if permission == "asset.read" else permission,
        )
    if resource_kind == "meter":
        asset_kind = await repository.meter_asset_kind(
            tenant_id=tenant_id,
            community_id=community_id,
            meter_id=resource_id,
        )
    elif resource_kind == "payment":
        asset_kind = await repository.payment_asset_kind(
            tenant_id=tenant_id,
            community_id=community_id,
            payment_id=resource_id,
        )
    elif resource_kind == "proof":
        asset_kind = await repository.payment_proof_asset_kind(
            tenant_id=tenant_id,
            community_id=community_id,
            proof_file_id=resource_id,
        )
    else:
        asset_kind = await repository.record_asset_kind(
            tenant_id=tenant_id,
            community_id=community_id,
            record_id=resource_id,
        )
    resolved_permission = (
        (
            "parking.read"
            if asset_kind == "parking"
            else "shop.read"
            if asset_kind == "shop"
            else "building.read"
        )
        if permission == "asset.read"
        else permission
    )
    return _utility_scope(
        context,
        permission=resolved_permission,
        entitlement_code=(
            "parking.enabled"
            if asset_kind == "parking"
            else "shop.enabled"
            if asset_kind == "shop"
            else "building.enabled"
        ),
        require_all_resources=False,
    )


def _raise_utility_error(error: Exception) -> NoReturn:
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
            message="相同水电业务请求正在处理中",
        ) from error
    if isinstance(error, UtilityDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="当前户号已存在相同类型的有效表计或相同月份记录",
            details={"conflicts": ["room_id", "utility_type", "billing_period"]},
        ) from error
    if isinstance(
        error,
        (UtilityNotFoundError, UtilityPaymentNotFoundError, FileNotAvailableError),
    ):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前数据范围内不存在该资产、水电表、读数或缴费记录",
        ) from error
    if isinstance(error, GovernedVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="水电数据已被其他操作更新，请刷新后重试",
        ) from error
    if isinstance(error, UtilityBatchPreviewStaleError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="批量范围、表计、读数基线或记录状态已变化，请重新预检后再提交",
        ) from error
    if isinstance(error, (UtilityStateConflictError, FileStateConflictError)):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前水电记录状态不允许执行该操作",
        ) from error
    if isinstance(error, UtilityRuleViolationError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message=str(error),
        ) from error
    if isinstance(error, FileValidationError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message=str(error),
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话、租户或成员资格已失效",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    raise error


@room_utilities_router.get(
    "/{room_id}/utility-meters",
    response_model=SuccessResponse[UtilityMeterListData],
    summary="查询户号水电表计和换表后的历史表计",
)
async def list_room_utility_meters(
    room_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityMeterListData]:
    actor = _utility_scope(context, permission="building.read")
    try:
        data = await PostgresUtilityRepository(session).list_meters(actor=actor, room_id=room_id)
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@room_utilities_router.post(
    "/{room_id}/utility-meters",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[UtilityMeterMutationData],
    summary="为户号登记当前水表或电表",
)
async def create_room_utility_meter(
    room_id: UUID,
    payload: CreateUtilityMeterRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityMeterMutationData]:
    actor = _utility_scope(context, permission="utility_fee.write")
    try:
        data = await PostgresUtilityRepository(session).create_meter(
            actor=actor,
            room_id=room_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@unit_utilities_router.post(
    "/{unit_id}/utility-meters/actions/batch-preview",
    response_model=SuccessResponse[UnitUtilityMeterBatchPreviewData],
    summary="预检单元住宅水电表计批量初始化范围",
)
async def preview_room_utility_meter_batch(
    unit_id: UUID,
    payload: PreviewUnitUtilityMetersRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UnitUtilityMeterBatchPreviewData]:
    actor = _utility_scope(context, permission="utility_fee.write")
    try:
        data = await PostgresUtilityRepository(session).preview_unit_meters(
            actor=actor,
            unit_id=unit_id,
            payload=payload,
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@unit_utilities_router.post(
    "/{unit_id}/utility-meters/actions/batch-create",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[CreateUnitUtilityMetersData],
    summary="按预检范围原子批量初始化住宅水电表计",
)
async def create_room_utility_meter_batch(
    unit_id: UUID,
    payload: CreateUnitUtilityMetersRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[CreateUnitUtilityMetersData]:
    actor = _utility_scope(context, permission="utility_fee.write")
    try:
        data = await PostgresUtilityRepository(session).create_unit_meters(
            actor=actor,
            unit_id=unit_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@room_utilities_router.get(
    "/{room_id}/utility-records",
    response_model=SuccessResponse[UtilityRecordListData],
    summary="查询户号月度水电读数和账单历史",
)
async def list_room_utility_records(
    room_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    billing_year: int | None = Query(default=None, ge=2000, le=2100),
) -> SuccessResponse[UtilityRecordListData]:
    actor = _utility_scope(context, permission="building.read")
    try:
        data = await PostgresUtilityRepository(session).list_records(
            actor=actor, room_id=room_id, billing_year=billing_year
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@room_utilities_router.post(
    "/{room_id}/utility-records",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[UtilityRecordMutationData],
    summary="录入户号月度水电读数并立即生效",
)
async def create_room_utility_record(
    room_id: UUID,
    payload: CreateUtilityRecordRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityRecordMutationData]:
    actor = _utility_scope(context, permission="utility_fee.write")
    try:
        data = await PostgresUtilityRepository(session).create_record(
            actor=actor,
            room_id=room_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@unit_utilities_router.post(
    "/{unit_id}/utility-records/actions/batch-preview",
    response_model=SuccessResponse[UnitUtilityRecordBatchPreviewData],
    summary="预检单元住宅月度批量抄表范围",
)
async def preview_room_utility_record_batch(
    unit_id: UUID,
    payload: PreviewUnitUtilityRecordsRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UnitUtilityRecordBatchPreviewData]:
    actor = _utility_scope(context, permission="utility_fee.write")
    try:
        data = await PostgresUtilityRepository(session).preview_unit_records(
            actor=actor,
            unit_id=unit_id,
            payload=payload,
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@unit_utilities_router.post(
    "/{unit_id}/utility-records/actions/batch-create",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[CreateUnitUtilityRecordsData],
    summary="按预检范围原子批量录入住宅月度水电读数并立即生效",
)
async def create_room_utility_record_batch(
    unit_id: UUID,
    payload: CreateUnitUtilityRecordsRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[CreateUnitUtilityRecordsData]:
    actor = _utility_scope(context, permission="utility_fee.write")
    try:
        data = await PostgresUtilityRepository(session).create_unit_records(
            actor=actor,
            unit_id=unit_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@shop_utilities_router.get(
    "/{shop_id}/utility-meters",
    response_model=SuccessResponse[UtilityMeterListData],
    summary="查询商铺水电表计和换表后的历史表计",
)
async def list_shop_utility_meters(
    shop_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityMeterListData]:
    actor = _utility_scope(
        context,
        permission="shop.read",
        entitlement_code="shop.enabled",
    )
    try:
        data = await PostgresUtilityRepository(session).list_shop_meters(
            actor=actor,
            shop_id=shop_id,
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@shop_utilities_router.post(
    "/{shop_id}/utility-meters",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[UtilityMeterMutationData],
    summary="为商铺登记当前水表或电表",
)
async def create_shop_utility_meter(
    shop_id: UUID,
    payload: CreateUtilityMeterRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityMeterMutationData]:
    actor = _utility_scope(
        context,
        permission="utility_fee.write",
        entitlement_code="shop.enabled",
    )
    try:
        data = await PostgresUtilityRepository(session).create_shop_meter(
            actor=actor,
            shop_id=shop_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@shop_utilities_router.get(
    "/{shop_id}/utility-records",
    response_model=SuccessResponse[UtilityRecordListData],
    summary="查询商铺月度水电读数和账单历史",
)
async def list_shop_utility_records(
    shop_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    billing_year: int | None = Query(default=None, ge=2000, le=2100),
) -> SuccessResponse[UtilityRecordListData]:
    actor = _utility_scope(
        context,
        permission="shop.read",
        entitlement_code="shop.enabled",
    )
    try:
        data = await PostgresUtilityRepository(session).list_shop_records(
            actor=actor,
            shop_id=shop_id,
            billing_year=billing_year,
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@shop_utilities_router.post(
    "/{shop_id}/utility-records",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[UtilityRecordMutationData],
    summary="录入商铺月度水电读数并立即生效",
)
async def create_shop_utility_record(
    shop_id: UUID,
    payload: CreateUtilityRecordRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityRecordMutationData]:
    actor = _utility_scope(
        context,
        permission="utility_fee.write",
        entitlement_code="shop.enabled",
    )
    try:
        data = await PostgresUtilityRepository(session).create_shop_record(
            actor=actor,
            shop_id=shop_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_utilities_router.get(
    "/{parking_space_id}/utility-meters",
    response_model=SuccessResponse[UtilityMeterListData],
    summary="查询车位水电表计和换表后的历史表计",
)
async def list_parking_utility_meters(
    parking_space_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityMeterListData]:
    actor = _utility_scope(
        context,
        permission="parking.read",
        entitlement_code="parking.enabled",
    )
    try:
        data = await PostgresUtilityRepository(session).list_parking_meters(
            actor=actor,
            parking_space_id=parking_space_id,
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_utilities_router.post(
    "/{parking_space_id}/utility-meters",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[UtilityMeterMutationData],
    summary="为车位登记当前水表或电表",
)
async def create_parking_utility_meter(
    parking_space_id: UUID,
    payload: CreateUtilityMeterRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityMeterMutationData]:
    actor = _utility_scope(
        context,
        permission="utility_fee.write",
        entitlement_code="parking.enabled",
    )
    try:
        data = await PostgresUtilityRepository(session).create_parking_meter(
            actor=actor,
            parking_space_id=parking_space_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_utilities_router.get(
    "/{parking_space_id}/utility-records",
    response_model=SuccessResponse[UtilityRecordListData],
    summary="查询车位月度水电读数和账单历史",
)
async def list_parking_utility_records(
    parking_space_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    billing_year: int | None = Query(default=None, ge=2000, le=2100),
) -> SuccessResponse[UtilityRecordListData]:
    actor = _utility_scope(
        context,
        permission="parking.read",
        entitlement_code="parking.enabled",
    )
    try:
        data = await PostgresUtilityRepository(session).list_parking_records(
            actor=actor,
            parking_space_id=parking_space_id,
            billing_year=billing_year,
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_utilities_router.post(
    "/{parking_space_id}/utility-records",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[UtilityRecordMutationData],
    summary="录入车位月度水电读数并立即生效",
)
async def create_parking_utility_record(
    parking_space_id: UUID,
    payload: CreateUtilityRecordRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityRecordMutationData]:
    actor = _utility_scope(
        context,
        permission="utility_fee.write",
        entitlement_code="parking.enabled",
    )
    try:
        data = await PostgresUtilityRepository(session).create_parking_record(
            actor=actor,
            parking_space_id=parking_space_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@utility_records_router.post(
    "/{record_id}/payment-proofs",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[PaymentProofData],
    summary="上传水电人工缴费凭证",
)
async def upload_utility_payment_proof(
    record_id: UUID,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: UtilityFileStorageDependency,
    limiter: RateLimiterDependency,
    file: Annotated[UploadFile, File()],
) -> SuccessResponse[PaymentProofData]:
    try:
        actor = await _asset_scope(
            context=context,
            session=session,
            permission="utility_fee.write",
            resource_kind="record",
            resource_id=record_id,
        )
    except Exception as error:
        _raise_utility_error(error)
    await enforce_rate_limit(
        limiter,
        action="utilities.payment_proof_upload.user",
        identifier=str(context.session_record.user_id),
        policy=RateLimitPolicy(
            maximum=get_settings().rate_limit_upload_max,
            window=timedelta(minutes=10),
        ),
    )
    content = await file.read(MAX_FILE_BYTES + 1)
    await file.close()
    try:
        result = await PostgresFileRepository(session, storage).upload_utility_payment_proof(
            actor=FileActorScope(
                user_id=actor.user_id,
                member_id=actor.member_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                resource_scope=actor.resource_scope,
            ),
            record_id=record_id,
            original_name=file.filename or "utility-payment-proof",
            content_type=file.content_type or "application/octet-stream",
            content=content,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
        data = PaymentProofData.model_validate(
            {
                "proof_file_id": result.file.file_id,
                "original_name": result.file.original_name,
                "content_type": result.file.content_type,
                "size_bytes": result.file.size_bytes,
                "sha256": result.file.sha256,
                "created_at": result.file.created_at,
                "idempotency_replayed": result.idempotency_replayed,
            }
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


async def _authorized_utility_payment_proof(
    *,
    proof_file_id: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorage,
):
    actor = await _asset_scope(
        context=context,
        session=session,
        permission="asset.read",
        resource_kind="proof",
        resource_id=proof_file_id,
    )
    return await PostgresFileRepository(session, storage).get_payment_proof(
        actor=FileActorScope(
            user_id=actor.user_id,
            member_id=actor.member_id,
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            resource_scope=actor.resource_scope,
        ),
        file_id=proof_file_id,
    )


@utility_payment_proofs_router.get(
    "/{proof_file_id}",
    response_model=SuccessResponse[PaymentProofData],
    summary="按水电资产权限查询缴费凭证元数据",
)
async def get_utility_payment_proof(
    proof_file_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: UtilityFileStorageDependency,
) -> SuccessResponse[PaymentProofData]:
    try:
        proof = await _authorized_utility_payment_proof(
            proof_file_id=proof_file_id,
            context=context,
            session=session,
            storage=storage,
        )
        data = PaymentProofData(
            proof_file_id=proof.id,
            original_name=proof.original_name,
            content_type=proof.content_type,
            size_bytes=proof.size_bytes,
            sha256=proof.sha256,
            created_at=proof.created_at,
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@utility_payment_proofs_router.get(
    "/{proof_file_id}/content",
    response_class=Response,
    summary="按水电资产权限读取缴费凭证内容",
)
async def get_utility_payment_proof_content(
    proof_file_id: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: UtilityFileStorageDependency,
) -> Response:
    try:
        proof = await _authorized_utility_payment_proof(
            proof_file_id=proof_file_id,
            context=context,
            session=session,
            storage=storage,
        )
        content = storage.load(proof.object_key)
    except Exception as error:
        _raise_utility_error(error)
    encoded_name = quote(proof.original_name)
    return Response(
        content=content,
        media_type=proof.content_type,
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{encoded_name}"},
    )


@utility_meters_router.post(
    "/{meter_id}/actions/set-kind",
    response_model=SuccessResponse[UtilityMeterMutationData],
    summary="设置在用表计的计费类型",
)
async def set_utility_meter_kind(
    meter_id: UUID,
    payload: SetUtilityMeterKindRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityMeterMutationData]:
    try:
        actor = await _asset_scope(
            context=context,
            session=session,
            permission="utility_fee.write",
            resource_kind="meter",
            resource_id=meter_id,
        )
        data = await PostgresUtilityRepository(session).set_meter_kind(
            actor=actor,
            meter_id=meter_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@utility_meters_router.post(
    "/{meter_id}/actions/replace",
    response_model=SuccessResponse[UtilityMeterReplacementData],
    summary="停用旧表并登记换表历史和新表",
)
async def replace_utility_meter(
    meter_id: UUID,
    payload: ReplaceUtilityMeterRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityMeterReplacementData]:
    try:
        actor = await _asset_scope(
            context=context,
            session=session,
            permission="utility_fee.write",
            resource_kind="meter",
            resource_id=meter_id,
        )
        data = await PostgresUtilityRepository(session).replace_meter(
            actor=actor,
            meter_id=meter_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


async def _record_action(
    *,
    operation: str,
    record_id: UUID,
    payload: UtilityRiskActionRequest,
    request: Request,
    idempotency_key: UUID,
    context,
    session,
) -> SuccessResponse[UtilityRecordMutationData]:
    repository = PostgresUtilityRepository(session)
    try:
        actor = await _asset_scope(
            context=context,
            session=session,
            permission="utility_fee.write",
            resource_kind="record",
            resource_id=record_id,
        )
        data = await getattr(repository, operation)(
            actor=actor,
            record_id=record_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@utility_records_router.post(
    "/{record_id}/actions/void",
    response_model=SuccessResponse[UtilityRecordMutationData],
    summary="作废未缴费的户号水电记录",
)
async def void_utility_record(
    record_id: UUID,
    payload: UtilityRiskActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityRecordMutationData]:
    return await _record_action(
        operation="void_record",
        record_id=record_id,
        payload=payload,
        request=request,
        idempotency_key=idempotency_key,
        context=context,
        session=session,
    )


@utility_records_router.post(
    "/{record_id}/actions/correct",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[UtilityRecordMutationData],
    summary="保留原记录并创建已生效的更正版本",
)
async def correct_utility_record(
    record_id: UUID,
    payload: CorrectUtilityRecordRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityRecordMutationData]:
    try:
        actor = await _asset_scope(
            context=context,
            session=session,
            permission="utility_fee.write",
            resource_kind="record",
            resource_id=record_id,
        )
        data = await PostgresUtilityRepository(session).correct_record(
            actor=actor,
            record_id=record_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@utility_records_router.post(
    "/{record_id}/actions/record-payment",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[UtilityPaymentMutationData],
    summary="为已发布水电记录登记人工缴费",
)
async def record_utility_payment(
    record_id: UUID,
    payload: RecordPaymentRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityPaymentMutationData]:
    try:
        actor = await _asset_scope(
            context=context,
            session=session,
            permission="utility_fee.write",
            resource_kind="record",
            resource_id=record_id,
        )
        data = await PostgresUtilityRepository(session).record_payment(
            actor=actor,
            record_id=record_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@utility_records_router.get(
    "/{record_id}/payments",
    response_model=SuccessResponse[UtilityPaymentsData],
    summary="查询水电缴费和冲正流水",
)
async def list_utility_payments(
    record_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityPaymentsData]:
    try:
        actor = await _asset_scope(
            context=context,
            session=session,
            permission="asset.read",
            resource_kind="record",
            resource_id=record_id,
        )
        data = await PostgresUtilityRepository(session).list_payments(
            actor=actor,
            record_id=record_id,
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@utility_payments_router.post(
    "/{payment_id}/actions/reverse",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[UtilityPaymentMutationData],
    summary="冲正水电缴费并保留原流水",
)
async def reverse_utility_payment(
    payment_id: UUID,
    payload: ReversePaymentRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[UtilityPaymentMutationData]:
    try:
        actor = await _asset_scope(
            context=context,
            session=session,
            permission="utility_fee.write",
            resource_kind="payment",
            resource_id=payment_id,
        )
        data = await PostgresUtilityRepository(session).reverse_payment(
            actor=actor,
            payment_id=payment_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_utility_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
