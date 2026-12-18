from decimal import Decimal

import pytest

from app.domains.utilities.service import (
    UtilityRuleViolationError,
    calculate_usage_and_cents,
    reading_value,
    unit_price_value,
)


def test_usage_and_amount_use_decimal_snapshot_and_half_up_cents() -> None:
    usage, amount_cents = calculate_usage_and_cents(
        previous_reading=Decimal("100.125"),
        current_reading=Decimal("112.470"),
        unit_price=Decimal("3.5750"),
    )
    assert usage == Decimal("12.345")
    assert amount_cents == 4413


def test_reading_regression_and_excess_precision_are_rejected() -> None:
    with pytest.raises(UtilityRuleViolationError, match="换表流程"):
        calculate_usage_and_cents(
            previous_reading=Decimal("100.000"),
            current_reading=Decimal("99.999"),
            unit_price=Decimal("3.5000"),
        )
    with pytest.raises(UtilityRuleViolationError):
        reading_value(Decimal("1.0001"))
    with pytest.raises(UtilityRuleViolationError):
        unit_price_value(Decimal("1.00001"))
