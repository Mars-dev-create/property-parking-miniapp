from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from math import ceil
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domains.subscriptions.schemas import (
    CurrentEntitlementsData,
    CurrentSubscriptionData,
    EffectiveEntitlementData,
    PlanData,
    PlanEntitlementData,
    PlanPriceData,
    SubscriptionAccessMode,
    SubscriptionStatus,
)
from app.models.workspace_persistence import Plan, Subscription


class CurrentSubscriptionNotFoundError(LookupError):
    """Raised when the scoped tenant has no current or historical subscription."""


@dataclass(frozen=True)
class EntitlementDefinition:
    code: str
    name: str
    description: str
    kind: Literal["boolean", "limit"]
    default: bool | int


ENTITLEMENT_DEFINITIONS = (
    EntitlementDefinition(
        "building.enabled",
        "楼栋与户号",
        "维护住宅楼栋、户号和基础费用。",
        "boolean",
        True,
    ),
    EntitlementDefinition(
        "statistics.structure",
        "基础统计",
        "查看楼栋、户号和基础结构统计。",
        "boolean",
        False,
    ),
    EntitlementDefinition(
        "statistics.full",
        "完整统计",
        "查看物业费、商铺、车位和水电等完整统计。",
        "boolean",
        False,
    ),
    EntitlementDefinition(
        "shop.enabled",
        "商铺管理",
        "维护商铺资产、经营主体与商铺费用。",
        "boolean",
        False,
    ),
    EntitlementDefinition(
        "parking.enabled",
        "车位管理",
        "维护车位事实、使用关系与车位费用。",
        "boolean",
        False,
    ),
    EntitlementDefinition(
        "export.enabled",
        "数据导出",
        "创建受权限和脱敏策略约束的异步导出。",
        "boolean",
        False,
    ),
    EntitlementDefinition(
        "custom_rbac.enabled",
        "自定义角色权限",
        "创建租户自定义角色并配置细粒度权限。",
        "boolean",
        False,
    ),
    EntitlementDefinition(
        "members.limit",
        "成员上限",
        "当前物业可保有的有效成员数量。",
        "limit",
        0,
    ),
    EntitlementDefinition(
        "data.records.limit",
        "业务数据上限",
        "当前周期允许维护的核心资产和业务记录数量。",
        "limit",
        0,
    ),
)


def _nonnegative_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def normalize_price_config(config: dict[str, object]) -> tuple[int, PlanPriceData]:
    currency_value = config.get("currency")
    currency = (
        currency_value.strip().upper()
        if isinstance(currency_value, str) and len(currency_value.strip()) == 3
        else "CNY"
    )
    normalized_display_order = _nonnegative_int(config.get("display_order"))
    display_order = normalized_display_order if normalized_display_order is not None else 1000
    monthly_cents = _nonnegative_int(config.get("monthly_cents"))
    quarterly_cents = _nonnegative_int(config.get("quarterly_cents"))
    annual_cents = _nonnegative_int(config.get("annual_cents"))
    billing_period = _nonnegative_int(config.get("billing_period_months"))
    billing_period_months = (
        billing_period if billing_period is not None and 1 <= billing_period <= 12 else 1
    )
    return display_order, PlanPriceData(
        currency=currency,
        monthly_cents=monthly_cents,
        quarterly_cents=quarterly_cents,
        annual_cents=annual_cents,
        billing_period_months=billing_period_months,
        purchasable=config.get("purchasable") is True,
    )


def normalize_entitlements(config: dict[str, object]) -> list[PlanEntitlementData]:
    items: list[PlanEntitlementData] = []
    for definition in ENTITLEMENT_DEFINITIONS:
        raw_value = config.get(definition.code, definition.default)
        if definition.kind == "boolean":
            value: bool | int = raw_value if isinstance(raw_value, bool) else definition.default
        else:
            value = _nonnegative_int(raw_value)
            if value is None:
                value = definition.default
        items.append(
            PlanEntitlementData(
                code=definition.code,
                name=definition.name,
                description=definition.description,
                kind=definition.kind,
                value=value,
            )
        )
    return items


def unrestricted_entitlements(
    *,
    tenant_id: UUID,
) -> CurrentEntitlementsData:
    """Phase 1: all plan-gated features are available without a paid subscription."""
    items: list[EffectiveEntitlementData] = []
    for definition in ENTITLEMENT_DEFINITIONS:
        value: bool | int = True if definition.kind == "boolean" else 1_000_000
        items.append(
            EffectiveEntitlementData(
                code=definition.code,
                name=definition.name,
                description=definition.description,
                kind=definition.kind,
                value=value,
                available=True,
                write_allowed=True,
            )
        )
    return CurrentEntitlementsData(
        subscription_id=tenant_id,
        tenant_id=tenant_id,
        plan_code="phase1_all_features",
        subscription_status="active",
        access_mode="full",
        access_ends_at=datetime(2099, 12, 31, tzinfo=UTC),
        entitlements=items,
    )


def effective_subscription_status(
    subscription: Subscription,
    *,
    now: datetime,
) -> SubscriptionStatus:
    if subscription.status == "expired":
        return "expired"
    if subscription.status == "cancelled":
        return "cancelled" if now < subscription.ends_at else "expired"
    if subscription.status == "grace":
        access_end = subscription.grace_ends_at or subscription.ends_at
        return "grace" if now < access_end else "expired"
    if now < subscription.ends_at:
        return "trial" if subscription.status == "trial" else "active"
    if subscription.grace_ends_at is not None and now < subscription.grace_ends_at:
        return "grace"
    return "expired"


def subscription_access_end(subscription: Subscription, status: SubscriptionStatus) -> datetime:
    if status == "grace" and subscription.grace_ends_at is not None:
        return subscription.grace_ends_at
    if (
        status == "expired"
        and subscription.status != "cancelled"
        and subscription.grace_ends_at is not None
    ):
        return subscription.grace_ends_at
    return subscription.ends_at


def subscription_access_mode(status: SubscriptionStatus) -> SubscriptionAccessMode:
    return "read_only" if status == "expired" else "full"


def remaining_days(*, now: datetime, access_ends_at: datetime) -> int:
    remaining_seconds = (access_ends_at - now).total_seconds()
    return max(0, ceil(remaining_seconds / 86400))


def _plan_data(plan: Plan, *, entitlements: dict[str, object] | None = None) -> PlanData:
    _, price = normalize_price_config(plan.price_config_json)
    entitlement_config = plan.entitlements_json if entitlements is None else entitlements
    return PlanData(
        plan_id=plan.id,
        code=plan.code,
        name=plan.name,
        trial_days=plan.trial_days,
        price=price,
        entitlements=normalize_entitlements(entitlement_config),
    )


class SubscriptionQueryService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_plans(self) -> list[PlanData]:
        plans = list(
            await self.session.scalars(
                select(Plan).where(Plan.status == "active", Plan.deleted_at.is_(None))
            )
        )
        plans.sort(key=lambda plan: (normalize_price_config(plan.price_config_json)[0], plan.name))
        return [_plan_data(plan) for plan in plans]

    async def current_subscription(
        self,
        *,
        tenant_id: UUID,
        now: datetime,
    ) -> CurrentSubscriptionData:
        rows = (
            await self.session.execute(
                select(Subscription, Plan)
                .join(Plan, Plan.id == Subscription.plan_id)
                .where(
                    Subscription.tenant_id == tenant_id,
                    Subscription.starts_at <= now,
                    Subscription.deleted_at.is_(None),
                    Plan.deleted_at.is_(None),
                )
                .order_by(Subscription.starts_at.desc(), Subscription.created_at.desc())
            )
        ).all()
        if not rows:
            raise CurrentSubscriptionNotFoundError("tenant subscription is unavailable")

        selected_subscription, selected_plan = rows[0]
        for subscription, plan in rows:
            if effective_subscription_status(subscription, now=now) != "expired":
                selected_subscription, selected_plan = subscription, plan
                break

        status = effective_subscription_status(selected_subscription, now=now)
        access_ends_at = subscription_access_end(selected_subscription, status)
        return CurrentSubscriptionData(
            subscription_id=selected_subscription.id,
            tenant_id=selected_subscription.tenant_id,
            status=status,
            source=selected_subscription.source,
            starts_at=selected_subscription.starts_at,
            ends_at=selected_subscription.ends_at,
            grace_ends_at=selected_subscription.grace_ends_at,
            access_ends_at=access_ends_at,
            remaining_days=remaining_days(now=now, access_ends_at=access_ends_at),
            access_mode=subscription_access_mode(status),
            plan=_plan_data(
                selected_plan,
                entitlements=selected_subscription.entitlement_snapshot_json,
            ),
        )

    async def current_entitlements(
        self,
        *,
        tenant_id: UUID,
        now: datetime,
    ) -> CurrentEntitlementsData:
        if not get_settings().vip_enforcement_enabled:
            return unrestricted_entitlements(tenant_id=tenant_id)
        current = await self.current_subscription(tenant_id=tenant_id, now=now)
        effective_items = []
        for item in current.plan.entitlements:
            available = item.value if isinstance(item.value, bool) else item.value > 0
            effective_items.append(
                EffectiveEntitlementData(
                    **item.model_dump(),
                    available=available,
                    write_allowed=available and current.access_mode == "full",
                )
            )
        return CurrentEntitlementsData(
            subscription_id=current.subscription_id,
            tenant_id=current.tenant_id,
            plan_code=current.plan.code,
            subscription_status=current.status,
            access_mode=current.access_mode,
            access_ends_at=current.access_ends_at,
            entitlements=effective_items,
        )
