from __future__ import annotations

import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID


class UtilityRuleViolationError(RuntimeError):
    pass


class UtilityStateConflictError(RuntimeError):
    pass


def reading_value(value: Decimal) -> Decimal:
    normalized = value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    if normalized < 0 or normalized != value:
        raise UtilityRuleViolationError("读数必须大于等于 0，最多保留 3 位小数")
    return normalized


def unit_price_value(value: Decimal) -> Decimal:
    normalized = value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    if normalized <= 0 or normalized != value:
        raise UtilityRuleViolationError("单价必须大于 0，最多保留 4 位小数")
    return normalized


def calculate_usage_and_cents(
    *, previous_reading: Decimal, current_reading: Decimal, unit_price: Decimal
) -> tuple[Decimal, int]:
    previous = reading_value(previous_reading)
    current = reading_value(current_reading)
    price = unit_price_value(unit_price)
    if current < previous:
        raise UtilityRuleViolationError("本期读数不能小于上期读数；如已换表，请使用换表流程")
    usage = current - previous
    amount = (usage * price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return usage, int(amount * 100)


def cents_to_money(value: int) -> Decimal:
    return (Decimal(value) / Decimal(100)).quantize(Decimal("0.01"))


def utility_fingerprint(
    *, action: str, resource_id: UUID | None, payload: dict[str, object]
) -> str:
    encoded = json.dumps(
        {
            "action": action,
            "resource_id": str(resource_id) if resource_id else None,
            "payload": payload,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode()
    return hashlib.sha256(encoded).hexdigest()
