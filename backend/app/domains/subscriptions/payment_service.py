from __future__ import annotations

import calendar
import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domains.identity.security import IdentityProtector
from app.domains.subscriptions.payment_schemas import (
    BillingCycle,
    SubscriptionOrderData,
    SubscriptionRefundData,
)
from app.domains.subscriptions.service import normalize_price_config
from app.infrastructure.huifu import (
    HuifuGateway,
    HuifuRequestError,
    huifu_expiry,
    huifu_request_date,
)
from app.models.identity_organization import UserProfile
from app.models.workspace_persistence import (
    Plan,
    Subscription,
    SubscriptionOrder,
    SubscriptionPaymentEvent,
    SubscriptionRefund,
)

logger = logging.getLogger(__name__)


class SubscriptionOrderNotFoundError(LookupError):
    pass


class SubscriptionPaymentConfigurationError(RuntimeError):
    pass


class SubscriptionPaymentStateError(RuntimeError):
    pass


class SubscriptionPaymentAmountError(RuntimeError):
    pass


class SubscriptionPaymentCallbackError(RuntimeError):
    pass


class PlanChangeRequiresAdminError(RuntimeError):
    pass


_BILLING_MONTHS: dict[BillingCycle, int] = {
    "monthly": 1,
    "quarterly": 3,
    "annual": 12,
}


def _amount_cents(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _plan_amount(plan: Plan, cycle: BillingCycle) -> int:
    _, price = normalize_price_config(plan.price_config_json)
    value = {
        "monthly": price.monthly_cents,
        "quarterly": price.quarterly_cents,
        "annual": price.annual_cents,
    }[cycle]
    amount = _amount_cents(value)
    if amount is None:
        raise SubscriptionPaymentConfigurationError("套餐未配置该计费周期的价格")
    return amount


def _money_to_cents(value: object) -> int | None:
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None
    if amount <= 0:
        return None
    return int(amount * 100)


def _json_digest(value: dict[str, Any]) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _order_data(
    order: SubscriptionOrder,
    *,
    pay_params: dict[str, str] | None = None,
) -> SubscriptionOrderData:
    snapshot = order.plan_snapshot_json or {}
    return SubscriptionOrderData(
        order_id=order.id,
        tenant_id=order.tenant_id,
        plan_id=order.plan_id,
        plan_code=str(snapshot.get("code", "")),
        plan_name=str(snapshot.get("name", "")),
        billing_cycle=order.billing_cycle,  # type: ignore[arg-type]
        amount_cents=order.amount_cents,
        currency=order.currency,
        status=order.status,  # type: ignore[arg-type]
        provider=order.provider,  # type: ignore[arg-type]
        req_seq_id=order.req_seq_id,
        provider_order_id=order.provider_order_id,
        provider_transaction_id=order.provider_transaction_id,
        pay_params=pay_params,
        expires_at=order.expires_at,
        paid_at=order.paid_at,
        failure_message=order.failure_message,
        created_at=order.created_at,
    )


def _new_req_seq_id(now: datetime) -> str:
    return f"HF{now.astimezone(UTC).strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:16]}"


def _new_refund_seq_id(now: datetime) -> str:
    return f"HR{now.astimezone(UTC).strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:16]}"


def _plan_snapshot(plan: Plan) -> dict[str, object]:
    return {
        "code": plan.code,
        "name": plan.name,
        "trial_days": plan.trial_days,
        "price_config": dict(plan.price_config_json),
        "entitlements": dict(plan.entitlements_json),
    }


async def _decrypt_openid(
    session: AsyncSession,
    protector: IdentityProtector,
    *,
    user_id: UUID,
) -> str:
    profile = await session.scalar(select(UserProfile).where(UserProfile.id == user_id))
    if profile is None:
        raise SubscriptionPaymentStateError("当前账号不存在")
    try:
        return protector.decrypt_identifier(profile.wechat_openid_ciphertext)
    except Exception as error:
        raise SubscriptionPaymentConfigurationError("无法读取微信用户标识") from error


async def _active_subscription(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    for_update: bool = True,
) -> Subscription | None:
    statement = (
        select(Subscription)
        .where(
            Subscription.tenant_id == tenant_id,
            Subscription.deleted_at.is_(None),
            Subscription.status.in_(("trial", "active", "grace")),
        )
        .order_by(Subscription.ends_at.desc())
    )
    if for_update:
        statement = statement.with_for_update()
    return await session.scalar(statement)


def _add_months(value: datetime, months: int) -> datetime:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


async def _activate_subscription(
    session: AsyncSession,
    *,
    order: SubscriptionOrder,
    plan: Plan,
    now: datetime,
) -> None:
    months = _BILLING_MONTHS[order.billing_cycle]  # type: ignore[index]
    entitlements = order.plan_snapshot_json.get("entitlements")
    entitlement_snapshot = (
        dict(entitlements) if isinstance(entitlements, dict) else dict(plan.entitlements_json)
    )
    current = await _active_subscription(session, tenant_id=order.tenant_id)
    if current is not None:
        if current.plan_id != plan.id and current.ends_at > now and current.status != "trial":
            raise PlanChangeRequiresAdminError("当前周期内升级或降级套餐请联系平台运营")
        if current.ends_at > now and current.status != "trial":
            starts_at = current.ends_at
            ends_at = _add_months(starts_at, months)
            current.plan_id = plan.id
            current.status = "active"
            current.source = "purchase"
            current.starts_at = starts_at
            current.ends_at = ends_at
            current.grace_ends_at = None
            current.source_order_id = order.id
            current.entitlement_snapshot_json = entitlement_snapshot
            current.version += 1
            return
        current.status = "expired"
        current.version += 1

    subscription = Subscription(
        tenant_id=order.tenant_id,
        plan_id=plan.id,
        status="active",
        source="purchase",
        starts_at=now,
        ends_at=_add_months(now, months),
        grace_ends_at=None,
        source_order_id=order.id,
        entitlement_snapshot_json=entitlement_snapshot,
    )
    session.add(subscription)


async def _activate_paid_order(
    session: AsyncSession,
    *,
    order: SubscriptionOrder,
    payload: dict[str, Any],
    now: datetime,
) -> None:
    plan = await session.scalar(select(Plan).where(Plan.id == order.plan_id))
    if plan is None:
        raise SubscriptionPaymentConfigurationError("订单对应套餐不存在")
    order.status = "paid"
    order.paid_at = now
    order.provider_transaction_id = (
        str(
            payload.get("hf_seq_id")
            or payload.get("out_trans_id")
            or order.provider_transaction_id
            or ""
        )[:128]
        or order.provider_transaction_id
    )
    order.provider_order_id = (
        str(
            payload.get("party_order_id")
            or payload.get("out_trans_id")
            or order.provider_order_id
            or ""
        )[:128]
        or order.provider_order_id
    )
    await _activate_subscription(session, order=order, plan=plan, now=now)


async def create_subscription_order(
    session: AsyncSession,
    *,
    settings: Settings,
    gateway: HuifuGateway,
    protector: IdentityProtector,
    tenant_id: UUID,
    user_id: UUID,
    idempotency_key: UUID,
    plan_code: str,
    billing_cycle: BillingCycle,
    now: datetime | None = None,
) -> SubscriptionOrderData:
    now = now or datetime.now(UTC)
    existing = await session.scalar(
        select(SubscriptionOrder).where(
            SubscriptionOrder.created_by_user_id == user_id,
            SubscriptionOrder.idempotency_key == idempotency_key,
            SubscriptionOrder.deleted_at.is_(None),
        )
    )
    if existing is not None:
        return _order_data(existing, pay_params=existing.pay_params_json or None)

    plan = await session.scalar(
        select(Plan).where(
            Plan.code == plan_code,
            Plan.status == "active",
            Plan.deleted_at.is_(None),
        )
    )
    if plan is None:
        raise SubscriptionPaymentConfigurationError("套餐不存在或已下架")
    _, price = normalize_price_config(plan.price_config_json)
    if not price.purchasable:
        raise SubscriptionPaymentConfigurationError("该套餐暂不支持在线购买")
    amount_cents = _plan_amount(plan, billing_cycle)

    current = await _active_subscription(session, tenant_id=tenant_id, for_update=False)
    if (
        current is not None
        and current.plan_id != plan.id
        and current.ends_at > now
        and current.status != "trial"
    ):
        raise PlanChangeRequiresAdminError("当前周期内升级或降级套餐请联系平台运营")

    request_date = huifu_request_date(now)
    order = SubscriptionOrder(
        tenant_id=tenant_id,
        plan_id=plan.id,
        created_by_user_id=user_id,
        billing_cycle=billing_cycle,
        amount_cents=amount_cents,
        currency=price.currency,
        status="pending",
        provider="huifu",
        req_seq_id=_new_req_seq_id(now),
        request_date=request_date,
        idempotency_key=idempotency_key,
        plan_snapshot_json=_plan_snapshot(plan),
        expires_at=huifu_expiry(now, settings.huifu_order_ttl_minutes),
    )
    session.add(order)
    await session.flush()

    openid = await _decrypt_openid(session, protector, user_id=user_id)
    try:
        result = await gateway.create_jspay(
            req_seq_id=order.req_seq_id,
            amount_cents=amount_cents,
            goods_desc=f"{plan.name}会员-{billing_cycle}",
            openid=openid,
            app_id=settings.wechat_app_id or "",
            request_date=request_date,
            expires_at=order.expires_at,
        )
    except Exception as error:
        order.status = "failed"
        order.failure_code = "HUIFU_PREORDER_FAILED"
        order.failure_message = str(error)[:500]
        await session.commit()
        raise HuifuRequestError("汇付下单失败") from error

    order.provider_order_id = result.provider_order_id
    order.provider_transaction_id = result.provider_transaction_id
    order.pay_params_json = dict(result.pay_params)
    await session.commit()
    await session.refresh(order)
    return _order_data(order, pay_params=result.pay_params)


async def sync_subscription_order(
    session: AsyncSession,
    *,
    gateway: HuifuGateway,
    tenant_id: UUID,
    order_id: UUID,
    now: datetime | None = None,
) -> SubscriptionOrderData:
    """Query Huifu for a pending order when the async callback is delayed or lost."""
    now = now or datetime.now(UTC)
    order = await session.scalar(
        select(SubscriptionOrder)
        .where(
            SubscriptionOrder.id == order_id,
            SubscriptionOrder.tenant_id == tenant_id,
            SubscriptionOrder.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if order is None:
        raise SubscriptionOrderNotFoundError("订阅订单不存在")
    if order.status != "pending":
        return _order_data(order, pay_params=order.pay_params_json or None)

    try:
        result = await gateway.query_payment(
            req_seq_id=order.req_seq_id,
            request_date=order.request_date,
        )
    except Exception:
        logger.warning("Huifu query failed for order %s", order.id, exc_info=True)
        await session.commit()
        await session.refresh(order)
        return _order_data(order, pay_params=order.pay_params_json or None)

    trans_stat = str(result.get("trans_stat") or "")
    if trans_stat == "S":
        raw_amount = _money_to_cents(result.get("trans_amt"))
        if raw_amount is None or raw_amount != order.amount_cents:
            logger.error("Huifu query amount mismatch for order %s", order.id)
            await session.commit()
            await session.refresh(order)
            return _order_data(order, pay_params=order.pay_params_json or None)
        event_key = str(result.get("hf_seq_id") or f"query:{order.req_seq_id}")[:128]
        existing_event = await session.scalar(
            select(SubscriptionPaymentEvent).where(
                SubscriptionPaymentEvent.provider == "huifu",
                SubscriptionPaymentEvent.event_key == event_key,
            )
        )
        if existing_event is None:
            session.add(
                SubscriptionPaymentEvent(
                    tenant_id=order.tenant_id,
                    order_id=order.id,
                    provider="huifu",
                    event_key=event_key,
                    req_seq_id=order.req_seq_id,
                    sign_verified=True,
                    payload_digest=_json_digest(result),
                    trans_stat="S",
                )
            )
        await _activate_paid_order(session, order=order, payload=result, now=now)
        await session.commit()
    elif trans_stat == "F":
        order.status = "failed"
        order.failure_code = str(result.get("resp_code") or "PAYMENT_NOT_SUCCESS")[:64]
        order.failure_message = str(result.get("resp_desc") or "")[:500]
        await session.commit()
    else:
        await session.commit()
    await session.refresh(order)
    return _order_data(order, pay_params=order.pay_params_json or None)


async def handle_huifu_callback(
    session: AsyncSession,
    *,
    gateway: HuifuGateway,
    resp_data: str,
    sign: str,
    now: datetime | None = None,
) -> tuple[str, bool]:
    now = now or datetime.now(UTC)
    if not gateway.verify_callback(resp_data, sign):
        raise SubscriptionPaymentCallbackError("汇付回调签名无效")
    try:
        payload = json.loads(resp_data)
    except json.JSONDecodeError as error:
        raise SubscriptionPaymentCallbackError("汇付回调数据无效") from error
    if not isinstance(payload, dict):
        raise SubscriptionPaymentCallbackError("汇付回调数据不是对象")

    req_seq_id = payload.get("req_seq_id")
    if not isinstance(req_seq_id, str) or not req_seq_id:
        raise SubscriptionPaymentCallbackError("汇付回调缺少请求流水号")
    order = await session.scalar(
        select(SubscriptionOrder)
        .where(
            SubscriptionOrder.req_seq_id == req_seq_id,
            SubscriptionOrder.provider == "huifu",
            SubscriptionOrder.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if order is None:
        raise SubscriptionOrderNotFoundError("订阅订单不存在")

    raw_amount = _money_to_cents(payload.get("trans_amt"))
    if raw_amount is None or raw_amount != order.amount_cents:
        raise SubscriptionPaymentAmountError("汇付回调金额与订单金额不一致")

    event_key = str(payload.get("hf_seq_id") or hashlib.sha256(resp_data.encode()).hexdigest())[
        :128
    ]
    existing_event = await session.scalar(
        select(SubscriptionPaymentEvent).where(
            SubscriptionPaymentEvent.provider == "huifu",
            SubscriptionPaymentEvent.event_key == event_key,
        )
    )
    if existing_event is not None:
        return req_seq_id, True

    event = SubscriptionPaymentEvent(
        tenant_id=order.tenant_id,
        order_id=order.id,
        provider="huifu",
        event_key=event_key[:128],
        req_seq_id=req_seq_id,
        sign_verified=True,
        payload_digest=hashlib.sha256(resp_data.encode()).hexdigest(),
        trans_stat=str(payload.get("trans_stat") or ""),
    )
    session.add(event)

    if order.status == "paid":
        event.processed = True
        event.processed_at = now
        await session.commit()
        return req_seq_id, True

    if str(payload.get("trans_stat") or "") != "S":
        order.status = "failed"
        order.failure_code = str(payload.get("resp_code") or "PAYMENT_NOT_SUCCESS")[:64]
        order.failure_message = str(payload.get("resp_desc") or "")[:500]
        event.processed = True
        event.processed_at = now
        await session.commit()
        return req_seq_id, False

    await _activate_paid_order(session, order=order, payload=payload, now=now)
    event.processed = True
    event.processed_at = now
    await session.commit()
    return req_seq_id, False


async def refund_subscription_order(
    session: AsyncSession,
    *,
    gateway: HuifuGateway,
    tenant_id: UUID,
    user_id: UUID,
    order_id: UUID,
    idempotency_key: UUID,
    amount_cents: int | None,
    reason: str,
    now: datetime | None = None,
) -> SubscriptionRefundData:
    now = now or datetime.now(UTC)
    existing_refund = await session.scalar(
        select(SubscriptionRefund).where(
            SubscriptionRefund.created_by_user_id == user_id,
            SubscriptionRefund.idempotency_key == idempotency_key,
        )
    )
    if existing_refund is not None:
        return SubscriptionRefundData(
            refund_id=existing_refund.id,
            order_id=existing_refund.order_id,
            amount_cents=existing_refund.amount_cents,
            status=existing_refund.status,  # type: ignore[arg-type]
            provider_refund_id=existing_refund.provider_refund_id,
            created_at=existing_refund.created_at,
        )
    order = await session.scalar(
        select(SubscriptionOrder)
        .where(
            SubscriptionOrder.id == order_id,
            SubscriptionOrder.tenant_id == tenant_id,
            SubscriptionOrder.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if order is None:
        raise SubscriptionOrderNotFoundError("订阅订单不存在")
    if order.status != "paid":
        raise SubscriptionPaymentStateError("只有已支付订单可以退款")
    refund_amount = amount_cents if amount_cents is not None else order.amount_cents
    if refund_amount <= 0 or refund_amount > order.amount_cents:
        raise SubscriptionPaymentAmountError("退款金额不合法")
    refund = SubscriptionRefund(
        tenant_id=tenant_id,
        order_id=order.id,
        created_by_user_id=user_id,
        provider="huifu",
        req_seq_id=_new_refund_seq_id(now),
        idempotency_key=idempotency_key,
        amount_cents=refund_amount,
        status="pending",
        reason=reason,
    )
    session.add(refund)
    order.status = "refund_pending"
    await session.flush()
    try:
        result = await gateway.refund(
            req_seq_id=refund.req_seq_id,
            request_date=huifu_request_date(now),
            original_req_seq_id=order.req_seq_id,
            original_request_date=order.request_date,
            amount_cents=refund_amount,
            reason=reason,
        )
    except Exception as error:
        refund.status = "failed"
        refund.failure_message = str(error)[:500]
        order.status = "paid"
        await session.commit()
        raise HuifuRequestError("汇付退款失败") from error
    refund.provider_refund_id = str(result.get("hf_seq_id") or "")[:128] or None
    refund.status = "succeeded" if str(result.get("trans_stat") or "") == "S" else "pending"
    order.status = "refunded" if refund.status == "succeeded" else "refund_pending"
    await session.commit()
    return SubscriptionRefundData(
        refund_id=refund.id,
        order_id=order.id,
        amount_cents=refund.amount_cents,
        status=refund.status,  # type: ignore[arg-type]
        provider_refund_id=refund.provider_refund_id,
        created_at=refund.created_at,
    )
