from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.domains.subscriptions.service import (
    _plan_data,
    effective_subscription_status,
    normalize_entitlements,
    normalize_price_config,
    remaining_days,
    subscription_access_end,
    subscription_access_mode,
)
from app.models.workspace_persistence import Plan, Subscription


def build_subscription(
    *,
    status: str,
    now: datetime,
    ends_at: datetime,
    grace_ends_at: datetime | None = None,
) -> Subscription:
    return Subscription(
        tenant_id=uuid4(),
        plan_id=uuid4(),
        status=status,
        source="admin",
        starts_at=now - timedelta(days=30),
        ends_at=ends_at,
        grace_ends_at=grace_ends_at,
        entitlement_snapshot_json={},
    )


def test_price_and_entitlement_normalization_rejects_ambiguous_values() -> None:
    display_order, price = normalize_price_config(
        {
            "currency": " cny ",
            "monthly_cents": 9900,
            "annual_cents": True,
            "purchasable": True,
            "display_order": 0,
        }
    )
    assert display_order == 0
    assert price.currency == "CNY"
    assert price.monthly_cents == 9900
    assert price.annual_cents is None
    assert price.purchasable is True

    entitlements = {
        item.code: item
        for item in normalize_entitlements(
            {
                "shop.enabled": "yes",
                "parking.enabled": True,
                "members.limit": True,
                "data.records.limit": 25,
            }
        )
    }
    assert entitlements["shop.enabled"].value is False
    assert entitlements["parking.enabled"].value is True
    assert entitlements["members.limit"].value == 0
    assert entitlements["data.records.limit"].value == 25


def test_statistics_entitlements_are_explicit_and_default_to_denied() -> None:
    enabled = {
        item.code: item
        for item in normalize_entitlements(
            {
                "statistics.structure": True,
                "statistics.full": True,
            }
        )
    }
    assert enabled["statistics.structure"].name == "基础统计"
    assert enabled["statistics.structure"].value is True
    assert enabled["statistics.full"].value is True

    missing = {item.code: item for item in normalize_entitlements({})}
    assert missing["statistics.structure"].value is False
    assert missing["statistics.full"].value is False


def test_empty_subscription_snapshot_does_not_fall_back_to_latest_plan_entitlements() -> None:
    plan = Plan(
        id=uuid4(),
        code="SNAPSHOT_TEST",
        name="快照测试",
        status="active",
        trial_days=0,
        price_config_json={},
        entitlements_json={"shop.enabled": True, "custom_rbac.enabled": True},
    )
    snapshot = {item.code: item.value for item in _plan_data(plan, entitlements={}).entitlements}
    assert snapshot["shop.enabled"] is False
    assert snapshot["custom_rbac.enabled"] is False


@pytest.mark.parametrize(
    ("stored_status", "ends_offset", "grace_offset", "expected"),
    [
        ("trial", 1, None, "trial"),
        ("active", 1, None, "active"),
        ("active", -1, 1, "grace"),
        ("grace", -1, 1, "grace"),
        ("cancelled", 1, 2, "cancelled"),
        ("cancelled", 0, 2, "expired"),
        ("active", 0, None, "expired"),
        ("expired", 1, 2, "expired"),
    ],
)
def test_effective_subscription_status_respects_period_boundaries(
    stored_status: str,
    ends_offset: int,
    grace_offset: int | None,
    expected: str,
) -> None:
    now = datetime(2026, 8, 13, 12, tzinfo=UTC)
    subscription = build_subscription(
        status=stored_status,
        now=now,
        ends_at=now + timedelta(days=ends_offset),
        grace_ends_at=(now + timedelta(days=grace_offset) if grace_offset is not None else None),
    )
    effective = effective_subscription_status(subscription, now=now)
    assert effective == expected
    assert subscription_access_mode(effective) == ("read_only" if expected == "expired" else "full")


def test_cancelled_subscription_never_extends_access_to_grace_end() -> None:
    now = datetime(2026, 8, 13, 12, tzinfo=UTC)
    ends_at = now - timedelta(minutes=1)
    subscription = build_subscription(
        status="cancelled",
        now=now,
        ends_at=ends_at,
        grace_ends_at=now + timedelta(days=7),
    )
    assert subscription_access_end(subscription, "expired") == ends_at
    assert remaining_days(now=now, access_ends_at=ends_at) == 0
    assert remaining_days(now=now, access_ends_at=now + timedelta(seconds=1)) == 1
