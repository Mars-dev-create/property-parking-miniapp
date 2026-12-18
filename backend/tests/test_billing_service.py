from datetime import date
from decimal import Decimal

import pytest

from app.domains.billing.service import (
    BillingRuleViolationError,
    area_amount_to_cents,
    cents_to_money,
    money_to_cents,
    property_bill_is_overdue,
    property_settlement_status,
    resolve_effective_bill_status,
    settlement_status,
)


def test_money_uses_integer_cents_and_area_rounds_half_up() -> None:
    assert money_to_cents(Decimal("1200.50")) == 120050
    assert cents_to_money(120050) == Decimal("1200.50")
    assert (
        area_amount_to_cents(
            area_sqm=Decimal("98.55"),
            unit_price=Decimal("2.35"),
        )
        == 23159
    )
    with pytest.raises(BillingRuleViolationError):
        money_to_cents(Decimal("1.001"))


def test_bill_status_is_derived_from_due_date_and_effective_payments() -> None:
    today = date(2026, 8, 11)

    assert (
        resolve_effective_bill_status(
            stored_status="issued",
            due_date=date(2026, 8, 10),
            amount_payable_cents=10000,
            amount_paid_cents=0,
            today=today,
        )
        == "overdue"
    )
    assert (
        resolve_effective_bill_status(
            stored_status="partially_paid",
            due_date=date(2026, 8, 12),
            amount_payable_cents=10000,
            amount_paid_cents=3000,
            today=today,
        )
        == "partially_paid"
    )
    assert (
        resolve_effective_bill_status(
            stored_status="issued",
            due_date=today,
            amount_payable_cents=10000,
            amount_paid_cents=0,
            today=today,
        )
        == "issued"
    )
    assert settlement_status(amount_payable_cents=10000, amount_paid_cents=10000) == "paid"
    assert settlement_status(amount_payable_cents=10000, amount_paid_cents=3000) == (
        "partially_paid"
    )


def test_property_bill_read_keeps_settlement_separate_from_overdue() -> None:
    today = date(2026, 8, 11)

    assert (
        property_settlement_status(
            stored_status="issued",
            amount_payable_cents=10000,
            amount_paid_cents=0,
        )
        == "issued"
    )
    assert (
        property_bill_is_overdue(
            stored_status="issued",
            due_date=date(2026, 8, 10),
            amount_payable_cents=10000,
            amount_paid_cents=0,
            today=today,
        )
        is True
    )
    assert (
        property_settlement_status(
            stored_status="partially_paid",
            amount_payable_cents=10000,
            amount_paid_cents=3000,
        )
        == "partially_paid"
    )
    assert (
        property_bill_is_overdue(
            stored_status="partially_paid",
            due_date=date(2026, 8, 10),
            amount_payable_cents=10000,
            amount_paid_cents=3000,
            today=today,
        )
        is True
    )
    assert (
        property_bill_is_overdue(
            stored_status="issued",
            due_date=today,
            amount_payable_cents=10000,
            amount_paid_cents=0,
            today=today,
        )
        is False
    )
    assert (
        property_bill_is_overdue(
            stored_status="paid",
            due_date=date(2026, 8, 10),
            amount_payable_cents=10000,
            amount_paid_cents=10000,
            today=today,
        )
        is False
    )
    assert (
        property_settlement_status(
            stored_status="void",
            amount_payable_cents=10000,
            amount_paid_cents=0,
        )
        == "void"
    )
    assert (
        property_bill_is_overdue(
            stored_status="void",
            due_date=date(2026, 8, 10),
            amount_payable_cents=10000,
            amount_paid_cents=0,
            today=today,
        )
        is False
    )
