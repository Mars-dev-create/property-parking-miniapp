from __future__ import annotations

import hashlib
import json
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from app.domains.billing.schemas import BillStatus, PropertyBillSettlementStatus

CENT = Decimal("0.01")
HUNDRED = Decimal("100")


class BillStateConflictError(RuntimeError):
    pass


class BillingRuleViolationError(RuntimeError):
    pass


def money_to_cents(value: Decimal) -> int:
    normalized = value.quantize(CENT, rounding=ROUND_HALF_UP)
    if normalized != value:
        raise BillingRuleViolationError("money must have at most two decimal places")
    return int(normalized * HUNDRED)


def cents_to_money(value: int) -> Decimal:
    return (Decimal(value) / HUNDRED).quantize(CENT)


def area_amount_to_cents(*, area_sqm: Decimal, unit_price: Decimal) -> int:
    return money_to_cents((area_sqm * unit_price).quantize(CENT, rounding=ROUND_HALF_UP))


def resolve_effective_bill_status(
    *,
    stored_status: str,
    due_date: date,
    amount_payable_cents: int,
    amount_paid_cents: int,
    today: date,
) -> BillStatus:
    if stored_status == "void":
        return "void"
    if amount_paid_cents >= amount_payable_cents:
        return "paid"
    if due_date < today:
        return "overdue"
    if amount_paid_cents > 0:
        return "partially_paid"
    return "issued"


def settlement_status(
    *,
    amount_payable_cents: int,
    amount_paid_cents: int,
) -> PropertyBillSettlementStatus:
    if amount_paid_cents >= amount_payable_cents:
        return "paid"
    if amount_paid_cents > 0:
        return "partially_paid"
    return "issued"


def property_settlement_status(
    *,
    stored_status: str,
    amount_payable_cents: int,
    amount_paid_cents: int,
) -> PropertyBillSettlementStatus:
    if stored_status == "void":
        return "void"
    return settlement_status(
        amount_payable_cents=amount_payable_cents,
        amount_paid_cents=amount_paid_cents,
    )


def property_bill_is_overdue(
    *,
    stored_status: str,
    due_date: date,
    amount_payable_cents: int,
    amount_paid_cents: int,
    today: date,
) -> bool:
    if stored_status == "void" or amount_paid_cents >= amount_payable_cents:
        return False
    return due_date < today


def build_billing_fingerprint(
    *,
    action: str,
    resource_id: UUID | None,
    payload: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "action": action,
            "resource_id": str(resource_id) if resource_id else None,
            "request": payload,
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
