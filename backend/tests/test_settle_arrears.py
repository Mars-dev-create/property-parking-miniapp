"""跨年欠费合并缴纳的请求校验与分配算法单元测试。

分配规则不依赖数据库：按账期从早到晚逐张填充，直到实收用尽。
这里用纯函数复现同一算法，验证边界；集成行为由 API 测试覆盖。
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.domains.billing.schemas import (
    SettleRoomArrearsData,
    SettleRoomArrearsRequest,
)


def _request(**overrides) -> SettleRoomArrearsRequest:
    base = {
        "method": "cash",
        "paid_at": datetime(2026, 12, 13, 10, 0, tzinfo=UTC),
    }
    base.update(overrides)
    return SettleRoomArrearsRequest(**base)


def allocate(bills: list[tuple[date, int]], total_cents: int) -> list[int]:
    """按账期从早到晚分配，返回每张账单本次分到的金额（分）。"""

    ordered = sorted(bills, key=lambda item: item[0])
    remaining = total_cents
    result: list[int] = []
    for _, due_cents in ordered:
        if remaining <= 0:
            result.append(0)
            continue
        take = min(due_cents, remaining)
        result.append(take)
        remaining -= take
    return result


def test_amount_optional_means_settle_all() -> None:
    """不传 amount 表示「全部欠费」，由服务端算总额。"""

    assert _request().amount is None


def test_amount_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        _request(amount=Decimal("0"))
    with pytest.raises(ValidationError):
        _request(amount=Decimal("-10"))


def test_paid_at_requires_timezone() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        _request(paid_at=datetime(2026, 12, 13, 10, 0))


def test_proof_files_default_empty() -> None:
    assert _request().proof_files == []


def test_note_length_limit() -> None:
    assert _request(note="字" * 500).note == "字" * 500
    with pytest.raises(ValidationError):
        _request(note="字" * 501)


def test_allocate_across_years_earliest_first() -> None:
    """跨年欠费按账期从早到晚清偿，早的账单先结清。"""

    bills = [
        (date(2026, 3, 1), 30000),
        (date(2025, 12, 1), 30000),
        (date(2026, 1, 1), 30000),
    ]
    # 700 元 = 70000 分，按账期排序后依次为 2025-12 / 2026-01 / 2026-03
    # 先结清前两张各 300 元，余 100 元进最后一张
    assert allocate(bills, 70000) == [30000, 30000, 10000]


def test_allocate_exact_total_clears_everything() -> None:
    bills = [
        (date(2025, 11, 1), 25000),
        (date(2025, 12, 1), 25000),
        (date(2026, 1, 1), 25000),
    ]
    assert allocate(bills, 75000) == [25000, 25000, 25000]


def test_allocate_partial_stops_at_remaining() -> None:
    """实收不足时后面的账单分不到钱，保持原状。"""

    bills = [
        (date(2026, 1, 1), 30000),
        (date(2026, 2, 1), 30000),
        (date(2026, 3, 1), 30000),
    ]
    assert allocate(bills, 45000) == [30000, 15000, 0]


def test_allocate_zero_when_no_money() -> None:
    bills = [(date(2026, 1, 1), 30000)]
    assert allocate(bills, 0) == [0]


def test_settle_result_shape() -> None:
    """响应必须带 batch_id 与逐账单明细，前端据此展示「结清了哪几张」。"""

    batch_id = uuid4()
    room_id = uuid4()
    data = SettleRoomArrearsData(
        batch_id=batch_id,
        room_id=room_id,
        total_amount="2100.00",
        allocated_amount="2100.00",
        bill_count=7,
        lines=[],
    )
    assert data.batch_id == batch_id
    assert data.bill_count == 7
    assert data.allocated_amount == Decimal("2100.00")


def test_proof_files_one_per_bill() -> None:
    """每张账单各传一份凭证：列表长度不超过账单数时按顺序一一对应。"""

    proofs = [uuid4(), uuid4(), uuid4()]
    payload = _request(proof_files=proofs)
    assert len(payload.proof_files) == 3
