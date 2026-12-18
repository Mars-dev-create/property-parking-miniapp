import pytest

from app.api.v1.shops import _raise_shop_error
from app.core.errors import AppError, ErrorCode
from app.domains.shops.service import ShopStateConflictError


@pytest.mark.parametrize(
    ("reason", "message", "reason_code"),
    [
        (
            "self-operated shop requires an owner or operator",
            "自营商铺需先绑定业主或经营者",
            "self_operated_subject_required",
        ),
    ],
)
def test_shop_state_conflict_exposes_actionable_reason(
    reason: str,
    message: str,
    reason_code: str,
) -> None:
    with pytest.raises(AppError) as raised:
        _raise_shop_error(ShopStateConflictError(reason))

    error = raised.value
    assert error.status_code == 409
    assert error.code == ErrorCode.STATE_CONFLICT
    assert message in error.message
    assert error.details == {"reason": reason_code}
