from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

SubscriptionStatus = Literal["trial", "active", "grace", "cancelled", "expired"]
SubscriptionAccessMode = Literal["full", "read_only"]
EntitlementKind = Literal["boolean", "limit"]
EntitlementValue = bool | int


class PlanPriceData(BaseModel):
    currency: str = Field(min_length=3, max_length=3)
    monthly_cents: int | None = Field(default=None, ge=0)
    quarterly_cents: int | None = Field(default=None, ge=0)
    annual_cents: int | None = Field(default=None, ge=0)
    billing_period_months: int = Field(default=1, ge=1, le=12)
    purchasable: bool


class PlanEntitlementData(BaseModel):
    code: str
    name: str
    description: str
    kind: EntitlementKind
    value: EntitlementValue


class PlanData(BaseModel):
    plan_id: UUID
    code: str
    name: str
    trial_days: int = Field(ge=0)
    price: PlanPriceData
    entitlements: list[PlanEntitlementData]


class CurrentSubscriptionData(BaseModel):
    subscription_id: UUID
    tenant_id: UUID
    status: SubscriptionStatus
    source: Literal["trial", "admin", "purchase"]
    starts_at: datetime
    ends_at: datetime
    grace_ends_at: datetime | None
    access_ends_at: datetime
    remaining_days: int = Field(ge=0)
    access_mode: SubscriptionAccessMode
    plan: PlanData


class EffectiveEntitlementData(PlanEntitlementData):
    available: bool
    write_allowed: bool


class CurrentEntitlementsData(BaseModel):
    subscription_id: UUID
    tenant_id: UUID
    plan_code: str
    subscription_status: SubscriptionStatus
    access_mode: SubscriptionAccessMode
    access_ends_at: datetime
    entitlements: list[EffectiveEntitlementData]
