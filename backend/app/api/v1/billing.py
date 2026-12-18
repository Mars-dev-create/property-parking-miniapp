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
from app.domains.billing.fee_rules import (
    PostgresPropertyFeeRuleRepository,
    PropertyFeeRuleNotFoundError,
    PropertyFeeRuleScopeError,
)
from app.domains.billing.parking_postgres_repository import (
    ParkingBillingActorScope,
    ParkingBillPeriodConflictError,
    PostgresParkingBillingRepository,
)
from app.domains.billing.postgres_repository import (
    BillBatchPreviewStaleError,
    BillDuplicateError,
    BillingActorScope,
    BillNotFoundError,
    PaymentNotFoundError,
    PostgresBillingRepository,
)
from app.domains.billing.schemas import (
    BillPaymentsData,
    BillRiskActionRequest,
    CreatePropertyFeeRuleRequest,
    DeletePropertyFeeRuleRequest,
    GenerateParkingBillsData,
    GenerateParkingBillsRequest,
    GeneratePropertyBillsData,
    GeneratePropertyBillsRequest,
    GenerateShopBillData,
    GenerateShopBillRequest,
    ParkingBillData,
    ParkingBillsData,
    ParkingPaymentMutationData,
    PaymentMutationData,
    PaymentProofData,
    PreviewParkingBillsData,
    PreviewPropertyBillsData,
    PreviewPropertyFeeRuleData,
    PreviewPropertyFeeRuleRequest,
    PropertyBillData,
    PropertyFeeRuleData,
    PropertyFeeRuleListData,
    RecordPaymentRequest,
    ReversePaymentRequest,
    RoomBillsData,
    SettleRoomArrearsData,
    SettleRoomArrearsRequest,
    ShopBillData,
    ShopBillsData,
    ShopPaymentMutationData,
    UpdatePropertyFeeRuleRequest,
)
from app.domains.billing.service import BillingRuleViolationError, BillStateConflictError
from app.domains.billing.shop_postgres_repository import (
    PostgresShopBillingRepository,
    ShopBillingActorScope,
)
from app.domains.files.postgres_repository import FileNotAvailableError
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
    GovernedVersionConflictError,
)
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.infrastructure.file_storage import MAX_FILE_BYTES, FileStorage, FileValidationError
from app.infrastructure.rate_limit import (
    RateLimiterDependency,
    RateLimitPolicy,
    enforce_rate_limit,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

billing_router = APIRouter()
bills_router = APIRouter()
payments_router = APIRouter()
room_bills_router = APIRouter()
shop_bills_router = APIRouter()
shop_fee_bills_router = APIRouter()
shop_payments_router = APIRouter()
parking_space_bills_router = APIRouter()
parking_fee_bills_router = APIRouter()
parking_payments_router = APIRouter()
parking_payment_proofs_router = APIRouter()


@lru_cache
def get_file_storage() -> FileStorage:
    return FileStorage(get_settings().file_storage_dir)


FileStorageDependency = Annotated[
    FileStorage,
    Depends(get_file_storage),
]


def _billing_scope(
    context: AuthenticatedSessionDependency,
    *,
    permission: str,
) -> BillingActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission=permission,
            operation_name="物业费操作权限",
            entitlement_code="building.enabled",
            write=permission == "property_fee.record",
        ),
    )
    return BillingActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
        business_date=require_business_time(context).business_date,
    )


def _shop_billing_scope(
    context: AuthenticatedSessionDependency,
    *,
    permission: str,
) -> ShopBillingActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission=permission,
            operation_name="商铺费操作权限",
            entitlement_code="shop.enabled",
            write=permission == "shop_fee.record",
        ),
    )
    return ShopBillingActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
        business_date=require_business_time(context).business_date,
    )


def _parking_billing_scope(
    context: AuthenticatedSessionDependency,
    *,
    permission: str,
) -> ParkingBillingActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission=permission,
            operation_name="车位费操作权限",
            entitlement_code="parking.enabled",
            write=permission == "parking_fee.record",
        ),
    )
    return ParkingBillingActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
        business_date=require_business_time(context).business_date,
    )


def _raise_billing_error(error: Exception) -> NoReturn:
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
    if isinstance(error, ParkingBillPeriodConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="该车位在所选账期内已有有效账单",
            details={"conflicts": ["space_id", "billing_period"]},
        ) from error
    if isinstance(error, BillDuplicateError):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="所选资产已存在相同计费周期的有效账单",
            details={"conflicts": ["asset_id", "billing_period"]},
        ) from error
    if isinstance(
        error,
        (BillNotFoundError, PaymentNotFoundError, FileNotAvailableError, FileNotFoundError),
    ):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该账单或缴费记录",
        ) from error
    if isinstance(error, PropertyFeeRuleNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该计费公式",
        ) from error
    if isinstance(error, PropertyFeeRuleScopeError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="计费公式所属楼栋或户号不在当前小区",
        ) from error
    if isinstance(error, GovernedVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="账单已被其他操作更新，请刷新后重试",
        ) from error
    if isinstance(error, BillBatchPreviewStaleError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="计费范围已发生变化，请重新预检后再生成",
        ) from error
    if isinstance(error, BillStateConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前账单状态不允许执行该操作",
        ) from error
    if isinstance(error, BillingRuleViolationError):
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


@billing_router.post(
    "/parking-bills/actions/preview",
    response_model=SuccessResponse[PreviewParkingBillsData],
    summary="预检按台账批量生成车位费账单",
)
async def preview_parking_bills(
    payload: GenerateParkingBillsRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[PreviewParkingBillsData]:
    actor = _parking_billing_scope(context, permission="parking_fee.record")
    try:
        data = await PostgresParkingBillingRepository(session).preview_bills(
            actor=actor,
            payload=payload,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@billing_router.post(
    "/parking-bills/actions/generate",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[GenerateParkingBillsData],
    summary="按台账批量生成车位费账单并立即生效",
)
async def generate_parking_bills(
    payload: GenerateParkingBillsRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[GenerateParkingBillsData]:
    actor = _parking_billing_scope(context, permission="parking_fee.record")
    try:
        data = await PostgresParkingBillingRepository(session).generate_bills(
            actor=actor,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_payment_proofs_router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[PaymentProofData],
    summary="上传车位费人工缴费凭证",
)
async def upload_parking_payment_proof(
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
    limiter: RateLimiterDependency,
    file: Annotated[UploadFile, File()],
) -> SuccessResponse[PaymentProofData]:
    actor = _parking_billing_scope(context, permission="parking_fee.record")
    await enforce_rate_limit(
        limiter,
        action="parking.payment_proof_upload.user",
        identifier=str(context.session_record.user_id),
        policy=RateLimitPolicy(
            maximum=get_settings().rate_limit_upload_max,
            window=timedelta(minutes=10),
        ),
    )
    content = await file.read(MAX_FILE_BYTES + 1)
    await file.close()
    try:
        data = await PostgresBillingRepository(session).upload_payment_proof(
            actor=actor,
            original_name=file.filename or "parking-payment-proof",
            content_type=file.content_type or "application/octet-stream",
            content=content,
            storage=storage,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_payment_proofs_router.get(
    "/{proof_file_id}",
    response_model=SuccessResponse[PaymentProofData],
    summary="查询车位费缴费凭证元数据",
)
async def get_parking_payment_proof(
    proof_file_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
) -> SuccessResponse[PaymentProofData]:
    actor = _parking_billing_scope(context, permission="parking.read")
    try:
        proof = await PostgresBillingRepository(session).get_payment_proof(
            actor=actor,
            proof_file_id=proof_file_id,
            storage=storage,
        )
        data = PostgresBillingRepository._proof_data(proof)
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_payment_proofs_router.get(
    "/{proof_file_id}/content",
    response_class=Response,
    summary="授权读取车位费缴费凭证内容",
)
async def get_parking_payment_proof_content(
    proof_file_id: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
) -> Response:
    actor = _parking_billing_scope(context, permission="parking.read")
    try:
        proof = await PostgresBillingRepository(session).get_payment_proof(
            actor=actor,
            proof_file_id=proof_file_id,
            storage=storage,
        )
        content = storage.load(proof.object_key)
    except Exception as error:
        _raise_billing_error(error)
    encoded_name = quote(proof.original_name)
    return Response(
        content=content,
        media_type=proof.content_type,
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{encoded_name}"},
    )


@parking_space_bills_router.get(
    "/{space_id}/bills",
    response_model=SuccessResponse[ParkingBillsData],
    summary="查询当前车位的周期车位费账单",
)
async def list_parking_bills(
    space_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    billing_year: int | None = Query(default=None, ge=2000, le=2100),
) -> SuccessResponse[ParkingBillsData]:
    actor = _parking_billing_scope(context, permission="parking.read")
    try:
        data = await PostgresParkingBillingRepository(session).list_bills(
            actor=actor,
            space_id=space_id,
            billing_year=billing_year,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_fee_bills_router.get(
    "/{bill_id}",
    response_model=SuccessResponse[ParkingBillData],
    summary="查询车位费账单详情",
)
async def get_parking_bill(
    bill_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingBillData]:
    actor = _parking_billing_scope(context, permission="parking.read")
    try:
        data = await PostgresParkingBillingRepository(session).get_bill(
            actor=actor,
            bill_id=bill_id,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_fee_bills_router.post(
    "/{bill_id}/actions/record-payment",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ParkingPaymentMutationData],
    summary="人工登记车位费缴费",
)
async def record_parking_payment(
    bill_id: UUID,
    payload: RecordPaymentRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingPaymentMutationData]:
    actor = _parking_billing_scope(context, permission="parking_fee.record")
    try:
        data = await PostgresParkingBillingRepository(session).record_payment(
            actor=actor,
            bill_id=bill_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_fee_bills_router.post(
    "/{bill_id}/actions/void",
    response_model=SuccessResponse[ParkingBillData],
    summary="作废未缴车位费账单",
)
async def void_parking_bill(
    bill_id: UUID,
    payload: BillRiskActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingBillData]:
    actor = _parking_billing_scope(context, permission="parking_fee.record")
    try:
        data = await PostgresParkingBillingRepository(session).void_bill(
            actor=actor,
            bill_id=bill_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_fee_bills_router.get(
    "/{bill_id}/payments",
    response_model=SuccessResponse[BillPaymentsData],
    summary="查询车位费缴费与冲正流水",
)
async def list_parking_payments(
    bill_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[BillPaymentsData]:
    actor = _parking_billing_scope(context, permission="parking.read")
    try:
        data = await PostgresParkingBillingRepository(session).list_payments(
            actor=actor,
            bill_id=bill_id,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@parking_payments_router.post(
    "/{payment_id}/actions/reverse",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ParkingPaymentMutationData],
    summary="撤销车位费人工缴费并创建冲正流水",
)
async def reverse_parking_payment(
    payment_id: UUID,
    payload: ReversePaymentRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingPaymentMutationData]:
    actor = _parking_billing_scope(context, permission="parking_fee.record")
    try:
        data = await PostgresParkingBillingRepository(session).reverse_payment(
            actor=actor,
            payment_id=payment_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@billing_router.post(
    "/shop-bills/actions/generate",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[GenerateShopBillData],
    summary="为单个商铺生成年度商铺费账单并立即生效",
)
async def generate_shop_bill(
    payload: GenerateShopBillRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[GenerateShopBillData]:
    actor = _shop_billing_scope(context, permission="shop_fee.record")
    try:
        data = await PostgresShopBillingRepository(session).generate_shop_bill(
            actor=actor,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@shop_bills_router.get(
    "/{shop_id}/bills",
    response_model=SuccessResponse[ShopBillsData],
    summary="查询当前商铺年度商铺费账单",
)
async def list_shop_bills(
    shop_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    billing_year: int | None = Query(default=None, ge=2000, le=2100),
) -> SuccessResponse[ShopBillsData]:
    actor = _shop_billing_scope(context, permission="shop.read")
    try:
        data = await PostgresShopBillingRepository(session).list_shop_bills(
            actor=actor,
            shop_id=shop_id,
            billing_year=billing_year,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@shop_fee_bills_router.get(
    "/{bill_id}",
    response_model=SuccessResponse[ShopBillData],
    summary="查询商铺费账单详情",
)
async def get_shop_bill(
    bill_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ShopBillData]:
    actor = _shop_billing_scope(context, permission="shop.read")
    try:
        data = await PostgresShopBillingRepository(session).get_bill(
            actor=actor,
            bill_id=bill_id,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@shop_fee_bills_router.post(
    "/{bill_id}/actions/record-payment",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ShopPaymentMutationData],
    summary="人工登记商铺费缴费",
)
async def record_shop_payment(
    bill_id: UUID,
    payload: RecordPaymentRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ShopPaymentMutationData]:
    actor = _shop_billing_scope(context, permission="shop_fee.record")
    try:
        data = await PostgresShopBillingRepository(session).record_payment(
            actor=actor,
            bill_id=bill_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@shop_fee_bills_router.post(
    "/{bill_id}/actions/void",
    response_model=SuccessResponse[ShopBillData],
    summary="作废未缴商铺费账单",
)
async def void_shop_bill(
    bill_id: UUID,
    payload: BillRiskActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ShopBillData]:
    actor = _shop_billing_scope(context, permission="shop_fee.record")
    try:
        data = await PostgresShopBillingRepository(session).void_bill(
            actor=actor,
            bill_id=bill_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@shop_fee_bills_router.get(
    "/{bill_id}/payments",
    response_model=SuccessResponse[BillPaymentsData],
    summary="查询商铺费缴费与冲正流水",
)
async def list_shop_payments(
    bill_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[BillPaymentsData]:
    actor = _shop_billing_scope(context, permission="shop.read")
    try:
        data = await PostgresShopBillingRepository(session).list_payments(
            actor=actor,
            bill_id=bill_id,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@shop_payments_router.post(
    "/{payment_id}/actions/reverse",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ShopPaymentMutationData],
    summary="撤销商铺费人工缴费并创建冲正流水",
)
async def reverse_shop_payment(
    payment_id: UUID,
    payload: ReversePaymentRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ShopPaymentMutationData]:
    actor = _shop_billing_scope(context, permission="shop_fee.record")
    try:
        data = await PostgresShopBillingRepository(session).reverse_payment(
            actor=actor,
            payment_id=payment_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@billing_router.post(
    "/property-bills/actions/preview",
    response_model=SuccessResponse[PreviewPropertyBillsData],
    summary="预检物业费账期生成范围与冲突",
)
async def preview_property_bills(
    payload: GeneratePropertyBillsRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[PreviewPropertyBillsData]:
    actor = _billing_scope(context, permission="property_fee.record")
    try:
        data = await PostgresBillingRepository(session).preview_property_bills(
            actor=actor,
            payload=payload,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@billing_router.post(
    "/property-bills/actions/generate",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[GeneratePropertyBillsData],
    summary="按账期和户号范围原子生成物业费账单并立即生效",
)
async def generate_property_bills(
    payload: GeneratePropertyBillsRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[GeneratePropertyBillsData]:
    actor = _billing_scope(context, permission="property_fee.record")
    try:
        data = await PostgresBillingRepository(session).generate_property_bills(
            actor=actor,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@billing_router.post(
    "/payment-proofs",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[PaymentProofData],
    summary="上传人工缴费凭证",
)
async def upload_payment_proof(
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
    limiter: RateLimiterDependency,
    file: Annotated[UploadFile, File()],
) -> SuccessResponse[PaymentProofData]:
    actor = _billing_scope(context, permission="property_fee.record")
    await enforce_rate_limit(
        limiter,
        action="billing.payment_proof_upload.user",
        identifier=str(context.session_record.user_id),
        policy=RateLimitPolicy(
            maximum=get_settings().rate_limit_upload_max,
            window=timedelta(minutes=10),
        ),
    )
    content = await file.read(MAX_FILE_BYTES + 1)
    await file.close()
    try:
        data = await PostgresBillingRepository(session).upload_payment_proof(
            actor=actor,
            original_name=file.filename or "payment-proof",
            content_type=file.content_type or "application/octet-stream",
            content=content,
            storage=storage,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@billing_router.get(
    "/payment-proofs/{proof_file_id}",
    response_model=SuccessResponse[PaymentProofData],
    summary="查询当前小区缴费凭证元数据",
)
async def get_payment_proof(
    proof_file_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
) -> SuccessResponse[PaymentProofData]:
    actor = _billing_scope(context, permission="building.read")
    try:
        proof = await PostgresBillingRepository(session).get_payment_proof(
            actor=actor,
            proof_file_id=proof_file_id,
            storage=storage,
        )
        data = PostgresBillingRepository._proof_data(proof)
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@billing_router.get(
    "/payment-proofs/{proof_file_id}/content",
    response_class=Response,
    summary="授权读取缴费凭证文件内容",
)
async def get_payment_proof_content(
    proof_file_id: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
) -> Response:
    actor = _billing_scope(context, permission="building.read")
    try:
        proof = await PostgresBillingRepository(session).get_payment_proof(
            actor=actor,
            proof_file_id=proof_file_id,
            storage=storage,
        )
        content = storage.load(proof.object_key)
    except Exception as error:
        _raise_billing_error(error)
    encoded_name = quote(proof.original_name)
    return Response(
        content=content,
        media_type=proof.content_type,
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{encoded_name}"},
    )


@room_bills_router.get(
    "/{room_id}/bills",
    response_model=SuccessResponse[RoomBillsData],
    summary="查询当前小区户号物业费账单",
)
async def list_room_bills(
    room_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    billing_year: int | None = Query(default=None, ge=2000, le=2100),
) -> SuccessResponse[RoomBillsData]:
    actor = _billing_scope(context, permission="building.read")
    try:
        data = await PostgresBillingRepository(session).list_room_bills(
            actor=actor,
            room_id=room_id,
            billing_year=billing_year,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@room_bills_router.post(
    "/{room_id}/actions/settle-arrears",
    response_model=SuccessResponse[SettleRoomArrearsData],
    summary="按户号一次性结清全部欠费（可跨年）",
)
async def settle_room_arrears(
    room_id: UUID,
    payload: SettleRoomArrearsRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[SettleRoomArrearsData]:
    actor = _billing_scope(context, permission="property_fee.record")
    try:
        data = await PostgresBillingRepository(session).settle_room_arrears(
            actor=actor,
            room_id=room_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@bills_router.get(
    "/{bill_id}",
    response_model=SuccessResponse[PropertyBillData],
    summary="查询物业费账单详情",
)
async def get_bill(
    bill_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[PropertyBillData]:
    actor = _billing_scope(context, permission="building.read")
    try:
        data = await PostgresBillingRepository(session).get_bill(
            actor=actor,
            bill_id=bill_id,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@bills_router.post(
    "/{bill_id}/actions/record-payment",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[PaymentMutationData],
    summary="人工登记物业费缴费",
)
async def record_payment(
    bill_id: UUID,
    payload: RecordPaymentRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[PaymentMutationData]:
    actor = _billing_scope(context, permission="property_fee.record")
    try:
        data = await PostgresBillingRepository(session).record_payment(
            actor=actor,
            bill_id=bill_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@bills_router.post(
    "/{bill_id}/actions/void",
    response_model=SuccessResponse[PropertyBillData],
    summary="作废无缴费记录的物业费账单",
)
async def void_bill(
    bill_id: UUID,
    payload: BillRiskActionRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[PropertyBillData]:
    actor = _billing_scope(context, permission="property_fee.record")
    try:
        data = await PostgresBillingRepository(session).void_bill(
            actor=actor,
            bill_id=bill_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@bills_router.get(
    "/{bill_id}/payments",
    response_model=SuccessResponse[BillPaymentsData],
    summary="查询物业费账单人工缴费与冲正流水",
)
async def list_payments(
    bill_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[BillPaymentsData]:
    actor = _billing_scope(context, permission="building.read")
    try:
        data = await PostgresBillingRepository(session).list_payments(
            actor=actor,
            bill_id=bill_id,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@payments_router.post(
    "/{payment_id}/actions/reverse",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[PaymentMutationData],
    summary="撤销人工缴费并创建冲正流水",
)
async def reverse_payment(
    payment_id: UUID,
    payload: ReversePaymentRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[PaymentMutationData]:
    actor = _billing_scope(context, permission="property_fee.record")
    try:
        data = await PostgresBillingRepository(session).reverse_payment(
            actor=actor,
            payment_id=payment_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@billing_router.get(
    "/property-fee-rules",
    response_model=SuccessResponse[PropertyFeeRuleListData],
    summary="查询当前小区物业费计费公式",
)
async def list_property_fee_rules(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[PropertyFeeRuleListData]:
    actor = _billing_scope(context, permission="property_fee.record")
    data = await PostgresPropertyFeeRuleRepository(session).list_rules(actor=actor)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@billing_router.post(
    "/property-fee-rules",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[PropertyFeeRuleData],
    summary="新增物业费计费公式",
)
async def create_property_fee_rule(
    payload: CreatePropertyFeeRuleRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[PropertyFeeRuleData]:
    actor = _billing_scope(context, permission="property_fee.record")
    try:
        data = await PostgresPropertyFeeRuleRepository(session).create_rule(
            actor=actor,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@billing_router.patch(
    "/property-fee-rules/{rule_id}",
    response_model=SuccessResponse[PropertyFeeRuleData],
    summary="修改物业费计费公式",
)
async def update_property_fee_rule(
    rule_id: UUID,
    payload: UpdatePropertyFeeRuleRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[PropertyFeeRuleData]:
    actor = _billing_scope(context, permission="property_fee.record")
    try:
        data = await PostgresPropertyFeeRuleRepository(session).update_rule(
            actor=actor,
            rule_id=rule_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@billing_router.delete(
    "/property-fee-rules/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除物业费计费公式",
)
async def delete_property_fee_rule(
    rule_id: UUID,
    payload: DeletePropertyFeeRuleRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> Response:
    actor = _billing_scope(context, permission="property_fee.record")
    try:
        await PostgresPropertyFeeRuleRepository(session).delete_rule(
            actor=actor,
            rule_id=rule_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_billing_error(error)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@billing_router.post(
    "/property-fee-rules/preview",
    response_model=SuccessResponse[PreviewPropertyFeeRuleData],
    summary="按公式试算物业费金额",
)
async def preview_property_fee_rule(
    payload: PreviewPropertyFeeRuleRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[PreviewPropertyFeeRuleData]:
    actor = _billing_scope(context, permission="property_fee.record")
    try:
        data = await PostgresPropertyFeeRuleRepository(session).preview(
            actor=actor,
            payload=payload,
        )
    except Exception as error:
        _raise_billing_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
