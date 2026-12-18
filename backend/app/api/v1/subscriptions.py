import json
from datetime import UTC, datetime
from typing import Annotated, NoReturn
from urllib.parse import parse_qs
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import PlainTextResponse

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import (
    AuthenticatedSessionDependency,
    ProtectorDependency,
    SessionDependency,
)
from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.subscriptions.payment_schemas import (
    CreateSubscriptionOrderRequest,
    SubscriptionOrderData,
    SubscriptionRefundData,
    SubscriptionRefundRequest,
)
from app.domains.subscriptions.payment_service import (
    PlanChangeRequiresAdminError,
    SubscriptionOrderNotFoundError,
    SubscriptionPaymentAmountError,
    SubscriptionPaymentCallbackError,
    SubscriptionPaymentConfigurationError,
    SubscriptionPaymentStateError,
    create_subscription_order,
    handle_huifu_callback,
    refund_subscription_order,
    sync_subscription_order,
)
from app.domains.subscriptions.schemas import (
    CurrentEntitlementsData,
    CurrentSubscriptionData,
    PlanData,
)
from app.domains.subscriptions.service import (
    CurrentSubscriptionNotFoundError,
    SubscriptionQueryService,
)
from app.infrastructure.huifu import HuifuConfigurationError, HuifuGateway, HuifuRequestError
from app.schemas.envelope import ResponseMeta, SuccessResponse

plans_router = APIRouter()
subscription_router = APIRouter()
entitlements_router = APIRouter()
orders_router = APIRouter()
huifu_callback_router = APIRouter()


def get_huifu_gateway(settings: Annotated[Settings, Depends(get_settings)]) -> HuifuGateway:
    try:
        return HuifuGateway(settings)
    except HuifuConfigurationError as error:
        raise AppError(
            status_code=503,
            code=ErrorCode.INTERNAL_ERROR,
            message="会员在线支付暂未开通",
        ) from error


HuifuGatewayDependency = Annotated[HuifuGateway, Depends(get_huifu_gateway)]


def _require_owner(context: AuthenticatedSessionDependency) -> UUID:
    if context.grant is None or "OWNER" not in context.grant.role_codes:
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="只有物业负责人可以开通或续费套餐",
        )
    return _scoped_tenant_id(context)


def _raise_payment_error(error: Exception) -> NoReturn:
    if isinstance(error, SubscriptionOrderNotFoundError):
        raise AppError(
            status_code=404, code=ErrorCode.RESOURCE_NOT_FOUND, message=str(error)
        ) from error
    if isinstance(error, PlanChangeRequiresAdminError):
        raise AppError(
            status_code=409, code=ErrorCode.STATE_CONFLICT, message=str(error)
        ) from error
    if isinstance(error, SubscriptionPaymentAmountError):
        raise AppError(
            status_code=400, code=ErrorCode.VALIDATION_ERROR, message=str(error)
        ) from error
    if isinstance(error, SubscriptionPaymentStateError):
        raise AppError(
            status_code=409, code=ErrorCode.STATE_CONFLICT, message=str(error)
        ) from error
    if isinstance(error, SubscriptionPaymentConfigurationError):
        raise AppError(
            status_code=503, code=ErrorCode.INTERNAL_ERROR, message=str(error)
        ) from error
    if isinstance(error, HuifuRequestError):
        raise AppError(
            status_code=502,
            code=ErrorCode.UPSTREAM_UNAVAILABLE,
            message="支付服务暂时不可用，请稍后重试",
        ) from error
    if isinstance(error, HuifuConfigurationError):
        raise AppError(
            status_code=503, code=ErrorCode.INTERNAL_ERROR, message="会员在线支付暂未开通"
        ) from error
    raise error


def _scoped_tenant_id(context: AuthenticatedSessionDependency) -> UUID:
    tenant_id = context.session_record.tenant_id
    if tenant_id is None or context.session_record.community_id is None or context.grant is None:
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="请先选择当前工作小区",
        )
    return tenant_id


def _raise_subscription_error(error: Exception) -> NoReturn:
    if isinstance(error, CurrentSubscriptionNotFoundError):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前物业尚未配置有效套餐",
        ) from error
    raise error


@plans_router.get(
    "",
    response_model=SuccessResponse[list[PlanData]],
    summary="查询服务端配置的可用套餐目录",
)
async def list_plans(
    request: Request,
    _: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[list[PlanData]]:
    plans = await SubscriptionQueryService(session).list_plans()
    return SuccessResponse(
        data=plans,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@subscription_router.get(
    "/current",
    response_model=SuccessResponse[CurrentSubscriptionData],
    summary="查询当前租户订阅、周期和访问模式",
)
async def current_subscription(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[CurrentSubscriptionData]:
    try:
        current = await SubscriptionQueryService(session).current_subscription(
            tenant_id=_scoped_tenant_id(context),
            now=datetime.now(UTC),
        )
    except CurrentSubscriptionNotFoundError as error:
        _raise_subscription_error(error)
    return SuccessResponse(
        data=current,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@entitlements_router.get(
    "/current",
    response_model=SuccessResponse[CurrentEntitlementsData],
    summary="查询当前租户的权益快照和写入可用性",
)
async def current_entitlements(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[CurrentEntitlementsData]:
    try:
        current = await SubscriptionQueryService(session).current_entitlements(
            tenant_id=_scoped_tenant_id(context),
            now=datetime.now(UTC),
        )
    except CurrentSubscriptionNotFoundError as error:
        _raise_subscription_error(error)
    return SuccessResponse(
        data=current,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@orders_router.post(
    "",
    status_code=201,
    response_model=SuccessResponse[SubscriptionOrderData],
    summary="创建会员套餐支付订单",
)
async def create_subscription_order_endpoint(
    request: Request,
    payload: CreateSubscriptionOrderRequest,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    gateway: HuifuGatewayDependency,
    protector: ProtectorDependency,
    settings: Annotated[Settings, Depends(get_settings)],
) -> SuccessResponse[SubscriptionOrderData]:
    tenant_id = _require_owner(context)
    try:
        order = await create_subscription_order(
            session,
            settings=settings,
            gateway=gateway,
            protector=protector,
            tenant_id=tenant_id,
            user_id=context.session_record.user_id,
            idempotency_key=idempotency_key,
            plan_code=payload.plan_code,
            billing_cycle=payload.billing_cycle,
        )
    except Exception as error:
        _raise_payment_error(error)
    return SuccessResponse(
        data=order,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@orders_router.get(
    "/{order_id}",
    response_model=SuccessResponse[SubscriptionOrderData],
    summary="查询会员套餐支付订单",
)
async def get_subscription_order_endpoint(
    request: Request,
    order_id: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    gateway: HuifuGatewayDependency,
) -> SuccessResponse[SubscriptionOrderData]:
    tenant_id = _require_owner(context)
    try:
        order = await sync_subscription_order(
            session,
            gateway=gateway,
            tenant_id=tenant_id,
            order_id=order_id,
        )
    except Exception as error:
        _raise_payment_error(error)
    return SuccessResponse(
        data=order,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@orders_router.post(
    "/{order_id}/actions/refund",
    response_model=SuccessResponse[SubscriptionRefundData],
    summary="申请会员订单退款",
)
async def refund_subscription_order_endpoint(
    request: Request,
    order_id: UUID,
    payload: SubscriptionRefundRequest,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    gateway: HuifuGatewayDependency,
) -> SuccessResponse[SubscriptionRefundData]:
    tenant_id = _require_owner(context)
    try:
        refund = await refund_subscription_order(
            session,
            gateway=gateway,
            tenant_id=tenant_id,
            user_id=context.session_record.user_id,
            order_id=order_id,
            idempotency_key=idempotency_key,
            amount_cents=payload.amount_cents,
            reason=payload.reason,
        )
    except Exception as error:
        _raise_payment_error(error)
    return SuccessResponse(
        data=refund,
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@huifu_callback_router.post(
    "/notify",
    response_class=PlainTextResponse,
    summary="接收汇付天下支付异步通知",
)
async def huifu_payment_notify(
    request: Request,
    session: SessionDependency,
    gateway: HuifuGatewayDependency,
) -> Response:
    body = await request.body()
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            return PlainTextResponse("FAIL", status_code=400)
        resp_data = payload.get("resp_data") if isinstance(payload, dict) else None
        sign = payload.get("sign") if isinstance(payload, dict) else None
    else:
        fields = parse_qs(body.decode("utf-8", errors="replace"))
        resp_data = (fields.get("resp_data") or [None])[0]
        sign = (fields.get("sign") or [None])[0]
    if not isinstance(resp_data, str) or not isinstance(sign, str):
        return PlainTextResponse("FAIL", status_code=400)
    try:
        req_seq_id, _duplicate = await handle_huifu_callback(
            session,
            gateway=gateway,
            resp_data=resp_data,
            sign=sign,
        )
    except SubscriptionPaymentCallbackError:
        return PlainTextResponse("FAIL", status_code=400)
    except SubscriptionOrderNotFoundError:
        return PlainTextResponse("FAIL", status_code=404)
    except SubscriptionPaymentAmountError:
        return PlainTextResponse("FAIL", status_code=400)
    except Exception:
        return PlainTextResponse("FAIL", status_code=500)
    return PlainTextResponse(f"RECV_ORD_ID_{req_seq_id}")
