from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domains.billing.schemas import GenerateShopBillRequest
from app.domains.billing.service import (
    BillingRuleViolationError,
    area_amount_to_cents,
    money_to_cents,
    resolve_effective_bill_status,
)
from app.domains.billing.shop_postgres_repository import PostgresShopBillingRepository


def test_shop_bill_request_requires_one_pricing_contract() -> None:
    fixed = GenerateShopBillRequest(
        shop_id="11111111-1111-1111-1111-111111111111",
        billing_year=2026,
        pricing_method="fixed",
        fixed_amount="1200.00",
        discount_amount="100.00",
        due_date="2026-12-31",
    )
    assert fixed.fixed_amount == Decimal("1200.00")

    with pytest.raises(ValidationError):
        GenerateShopBillRequest(
            shop_id="11111111-1111-1111-1111-111111111111",
            billing_year=2026,
            pricing_method="area",
            unit_price="2.50",
            fixed_amount="1200.00",
            due_date="2026-12-31",
        )


def test_shop_bill_period_can_cross_year() -> None:
    request = GenerateShopBillRequest(
        shop_id="11111111-1111-1111-1111-111111111111",
        billing_year=2026,
        start_month=11,
        end_year=2027,
        end_month=2,
        pricing_method="fixed",
        fixed_amount="1200.00",
        due_date="2027-02-28",
    )
    assert request.end_year == 2027
    assert PostgresShopBillingRepository._month_count(request) == 4

    defaulted = GenerateShopBillRequest(
        shop_id="11111111-1111-1111-1111-111111111111",
        billing_year=2026,
        pricing_method="fixed",
        fixed_amount="1200.00",
        due_date="2026-12-31",
    )
    assert defaulted.end_year == 2026

    with pytest.raises(ValidationError):
        GenerateShopBillRequest(
            shop_id="11111111-1111-1111-1111-111111111111",
            billing_year=2026,
            start_month=3,
            end_year=2026,
            end_month=2,
            pricing_method="fixed",
            fixed_amount="1200.00",
            due_date="2026-12-31",
        )


def test_shop_bill_uses_shared_money_and_status_rules() -> None:
    assert (
        area_amount_to_cents(
            area_sqm=Decimal("86.50"),
            unit_price=Decimal("2.50"),
        )
        == 21625
    )
    assert (
        resolve_effective_bill_status(
            stored_status="issued",
            due_date=date(2026, 1, 31),
            amount_payable_cents=10000,
            amount_paid_cents=4000,
            today=date(2026, 2, 1),
        )
        == "overdue"
    )
    with pytest.raises(BillingRuleViolationError):
        money_to_cents(Decimal("1.001"))
