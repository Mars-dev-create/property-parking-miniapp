import importlib.util
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.domains.billing.schemas import GeneratePropertyBillsRequest
from app.models.billing import Payment, PropertyFeeBill

ROOM_ID = UUID("00000000-0000-4000-8000-000000000101")


def load_revision():
    revision_path = (
        Path(__file__).parents[1] / "alembic" / "versions" / "20260811_0009_property_billing.py"
    )
    spec = importlib.util.spec_from_file_location("property_billing_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_billing_revision_is_linear_and_models_keep_business_constraints() -> None:
    revision = load_revision()

    assert revision.revision == "20260811_0009"
    assert revision.down_revision == "20260811_0008"
    bill_indexes = {index.name for index in PropertyFeeBill.__table__.indexes}
    payment_indexes = {index.name for index in Payment.__table__.indexes}
    bill_constraints = {constraint.name for constraint in PropertyFeeBill.__table__.constraints}

    assert "uq_property_fee_bills_room_period_active" in bill_indexes
    assert "uq_payments_reverses_payment" in payment_indexes
    assert "ck_property_fee_bills_property_fee_bill_amounts" in bill_constraints


def test_fixed_area_and_custom_generation_contracts_are_explicit() -> None:
    fixed = GeneratePropertyBillsRequest(
        billing_period_start=date(2026, 1, 1),
        billing_period_end=date(2026, 12, 1),
        pricing_method="fixed",
        fixed_amount=Decimal("1200.00"),
        discount_amount=Decimal("100.00"),
        room_id=ROOM_ID,
    )
    area = GeneratePropertyBillsRequest(
        billing_period_start=date(2026, 1, 1),
        billing_period_end=date(2026, 12, 1),
        pricing_method="area",
        unit_price=Decimal("2.50"),
    )
    custom = GeneratePropertyBillsRequest(
        billing_period_start=date(2026, 1, 1),
        billing_period_end=date(2026, 12, 1),
        pricing_method="custom",
        custom_amounts=[
            {
                "room_id": ROOM_ID,
                "amount_due": "980.00",
                "discount_amount": "80.00",
            }
        ],
    )

    assert fixed.fixed_amount == Decimal("1200.00")
    assert area.unit_price == Decimal("2.50")
    assert custom.custom_amounts[0].amount_due == Decimal("980.00")


def test_property_generation_accepts_cross_year_month_periods_only() -> None:
    payload = GeneratePropertyBillsRequest(
        billing_period_start=date(2026, 12, 1),
        billing_period_end=date(2027, 2, 1),
        pricing_method="fixed",
        fixed_amount=Decimal("1200.00"),
        room_id=ROOM_ID,
    )

    assert payload.billing_period_start == date(2026, 12, 1)
    assert payload.billing_period_end == date(2027, 2, 1)

    with pytest.raises(ValidationError, match="first day"):
        GeneratePropertyBillsRequest(
            billing_period_start=date(2026, 12, 2),
            billing_period_end=date(2027, 2, 1),
            pricing_method="fixed",
            fixed_amount=Decimal("1200.00"),
            room_id=ROOM_ID,
        )


@pytest.mark.parametrize(
    "payload",
    [
        {
            "billing_period_start": "2026-01-01",
            "billing_period_end": "2026-12-01",
            "pricing_method": "fixed",
        },
        {
            "billing_period_start": "2026-01-01",
            "billing_period_end": "2026-12-01",
            "pricing_method": "area",
            "fixed_amount": "100.00",
            "unit_price": "2.00",
        },
        {
            "billing_period_start": "2026-01-01",
            "billing_period_end": "2026-12-01",
            "pricing_method": "custom",
            "custom_amounts": [],
        },
        {
            "billing_period_start": "2026-01-01",
            "billing_period_end": "2026-12-01",
            "pricing_method": "fixed",
            "fixed_amount": "100.00",
            "discount_amount": "101.00",
        },
    ],
)
def test_generation_contract_rejects_ambiguous_or_invalid_pricing(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        GeneratePropertyBillsRequest.model_validate(payload)
