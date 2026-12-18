from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_BUSINESS_TIMEZONE = "Asia/Shanghai"


class InvalidBusinessTimezoneError(ValueError):
    pass


def validate_business_timezone(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise InvalidBusinessTimezoneError("business timezone must not be blank")
    try:
        zone = ZoneInfo(normalized)
    except ZoneInfoNotFoundError as error:
        raise InvalidBusinessTimezoneError(
            f"unknown IANA business timezone: {normalized}"
        ) from error
    return zone.key


@dataclass(frozen=True)
class BusinessClockSnapshot:
    timezone_name: str
    utc_now: datetime
    local_now: datetime
    business_date: date
    business_year: int


class BusinessClock:
    def __init__(self, now_provider: Callable[[], datetime] | None = None) -> None:
        self._now_provider = now_provider or (lambda: datetime.now(UTC))

    def snapshot(self, timezone_name: str) -> BusinessClockSnapshot:
        normalized_timezone = validate_business_timezone(timezone_name)
        now = self._now_provider()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("business clock provider must return a timezone-aware datetime")
        utc_now = now.astimezone(UTC)
        local_now = utc_now.astimezone(ZoneInfo(normalized_timezone))
        return BusinessClockSnapshot(
            timezone_name=normalized_timezone,
            utc_now=utc_now,
            local_now=local_now,
            business_date=local_now.date(),
            business_year=local_now.year,
        )


@lru_cache
def get_business_clock() -> BusinessClock:
    return BusinessClock()


__all__ = [
    "BusinessClock",
    "BusinessClockSnapshot",
    "DEFAULT_BUSINESS_TIMEZONE",
    "InvalidBusinessTimezoneError",
    "get_business_clock",
    "validate_business_timezone",
]
