"""物业费年度生成的 conflict_policy 单元测试。

覆盖请求体校验与三种策略的语义边界，不依赖数据库：
abort = 默认整批回滚、skip = 只跳过冲突月份、overwrite = 作废后重建。
"""

from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.domains.billing.schemas import (
    GeneratePropertyBillsData,
    GeneratePropertyBillsRequest,
)

ROOM_ID = UUID("00000000-0000-4000-8000-000000000101")


def _request(**overrides) -> GeneratePropertyBillsRequest:
    base = {
        "billing_period_start": date(2026, 1, 1),
        "billing_period_end": date(2026, 12, 1),
        "pricing_method": "fixed",
        "fixed_amount": Decimal("300.00"),
    }
    base.update(overrides)
    return GeneratePropertyBillsRequest(**base)


def test_conflict_policy_defaults_to_abort() -> None:
    """不传时保持原有行为：遇到已有账单整批失败，避免静默改账。"""

    assert _request().conflict_policy == "abort"


def test_conflict_policy_accepts_skip() -> None:
    assert _request(conflict_policy="skip").conflict_policy == "skip"


def test_conflict_policy_accepts_overwrite() -> None:
    assert _request(conflict_policy="overwrite").conflict_policy == "overwrite"


def test_conflict_policy_rejects_unknown_value() -> None:
    with pytest.raises(ValidationError):
        _request(conflict_policy="merge")


def test_generate_result_reports_skipped_and_voided() -> None:
    """skip 与 overwrite 的执行结果通过这三个字段回传，前端据此提示用户。"""

    data = GeneratePropertyBillsData(
        batch_id=UUID("00000000-0000-4000-8000-0000000000aa"),
        created_count=6,
        items=[],
        skipped_count=6,
        voided_count=0,
        skipped_periods=["2026-01-01", "2026-02-01"],
    )
    assert data.skipped_count == 6
    assert data.voided_count == 0
    assert data.skipped_periods == ["2026-01-01", "2026-02-01"]


def test_generate_result_defaults_are_zero() -> None:
    """abort 模式成功时不需要额外字段，默认值必须能直接构造。"""

    data = GeneratePropertyBillsData(
        batch_id=UUID("00000000-0000-4000-8000-0000000000bb"),
        created_count=12,
        items=[],
    )
    assert data.skipped_count == 0
    assert data.voided_count == 0
    assert data.skipped_periods == []


def test_period_must_start_and_end_on_first_day() -> None:
    """账期两端都必须是每月 1 号，否则逐月展开会算错。"""

    with pytest.raises(ValidationError, match="first day"):
        _request(
            billing_period_start=date(2026, 1, 5),
            billing_period_end=date(2026, 12, 1),
        )


def test_single_month_period_is_valid() -> None:
    payload = _request(
        billing_period_start=date(2026, 3, 1),
        billing_period_end=date(2026, 3, 1),
        conflict_policy="skip",
    )
    assert payload.billing_period_start == payload.billing_period_end
