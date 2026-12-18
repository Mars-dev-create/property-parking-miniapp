from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

SubscriptionOrderStatus = Literal[
    "pending",
    "paid",
    "failed",
    "expired",
    "cancelled",
    "refund_pending",
    "refunded",
]
BillingCycle = Literal["monthly", "quarterly", "annual"]
PaymentProvider = Literal["huifu"]


class CreateSubscriptionOrderRequest(BaseModel):
    plan_code: str = Field(min_length=2, max_length=64)
    billing_cycle: BillingCycle


class SubscriptionOrderData(BaseModel):
    order_id: UUID
    tenant_id: UUID
    plan_id: UUID
    plan_code: str
    plan_name: str
    billing_cycle: BillingCycle
    amount_cents: int = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3)
    status: SubscriptionOrderStatus
    provider: PaymentProvider
    req_seq_id: str
    provider_order_id: str | None = None
    provider_transaction_id: str | None = None
    pay_params: dict[str, str] | None = None
    expires_at: datetime
    paid_at: datetime | None = None
    failure_message: str | None = None
    created_at: datetime


class HuifuCallbackAck(BaseModel):
    accepted: bool
    req_seq_id: str | None = None
    duplicate: bool = False


class SubscriptionRefundRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=200)
    amount_cents: int | None = Field(default=None, gt=0)


class SubscriptionRefundData(BaseModel):
    refund_id: UUID
    order_id: UUID
    amount_cents: int = Field(gt=0)
    status: Literal["pending", "succeeded", "failed"]
    provider_refund_id: str | None = None
    created_at: datetime
