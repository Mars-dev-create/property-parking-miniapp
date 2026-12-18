from datetime import UTC, datetime

import pytest

from app.core.business_clock import (
    BusinessClock,
    InvalidBusinessTimezoneError,
    validate_business_timezone,
)
from app.models.identity_organization import Community


def test_shanghai_business_date_advances_before_utc_date() -> None:
    clock = BusinessClock(lambda: datetime(2026, 8, 14, 16, 5, tzinfo=UTC))

    snapshot = clock.snapshot("Asia/Shanghai")

    assert snapshot.utc_now == datetime(2026, 8, 14, 16, 5, tzinfo=UTC)
    assert snapshot.local_now.isoformat() == "2026-08-15T00:05:00+08:00"
    assert snapshot.business_date.isoformat() == "2026-08-15"
    assert snapshot.business_year == 2026


def test_business_year_advances_at_community_local_new_year() -> None:
    clock = BusinessClock(lambda: datetime(2026, 12, 31, 16, 5, tzinfo=UTC))

    snapshot = clock.snapshot("Asia/Shanghai")

    assert snapshot.business_date.isoformat() == "2027-01-01"
    assert snapshot.business_year == 2027


def test_dst_timezone_uses_iana_rules_instead_of_a_fixed_offset() -> None:
    winter = BusinessClock(lambda: datetime(2026, 1, 15, 12, 0, tzinfo=UTC)).snapshot(
        "America/New_York"
    )
    summer = BusinessClock(lambda: datetime(2026, 7, 15, 12, 0, tzinfo=UTC)).snapshot(
        "America/New_York"
    )

    assert winter.local_now.utcoffset().total_seconds() == -5 * 60 * 60
    assert summer.local_now.utcoffset().total_seconds() == -4 * 60 * 60


def test_invalid_or_naive_business_clock_inputs_are_rejected() -> None:
    with pytest.raises(InvalidBusinessTimezoneError, match="unknown IANA"):
        validate_business_timezone("Mars/Olympus")
    with pytest.raises(ValueError, match="timezone-aware"):
        BusinessClock(lambda: datetime(2026, 8, 14, 16, 5)).snapshot("Asia/Shanghai")


def test_community_timezone_is_validated_on_model_assignment() -> None:
    community = Community(name="时区测试小区", timezone="Asia/Shanghai")
    assert community.timezone == "Asia/Shanghai"

    with pytest.raises(InvalidBusinessTimezoneError):
        Community(name="非法时区小区", timezone="UTC+8")
