from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class OperationalMetric:
    name: str
    outcome: str
    reason: str
    count: int


_COUNTS: Counter[tuple[str, str, str]] = Counter()
_LOCK = Lock()
_LABEL_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,79}$")
_UUID_PATTERN = re.compile(
    r"(?i)(?:[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})"
)


def _validate_low_cardinality_label(value: str, *, field: str) -> str:
    if not _LABEL_PATTERN.fullmatch(value) or _UUID_PATTERN.search(value):
        raise ValueError(f"operational metric {field} must be a fixed low-cardinality label")
    return value


def record_operational_metric(*, name: str, outcome: str, reason: str) -> None:
    metric_key = (
        _validate_low_cardinality_label(name, field="name"),
        _validate_low_cardinality_label(outcome, field="outcome"),
        _validate_low_cardinality_label(reason, field="reason"),
    )
    with _LOCK:
        _COUNTS[metric_key] += 1


def operational_metrics_snapshot() -> tuple[OperationalMetric, ...]:
    with _LOCK:
        items = tuple(sorted(_COUNTS.items()))
    return tuple(
        OperationalMetric(name=name, outcome=outcome, reason=reason, count=count)
        for (name, outcome, reason), count in items
    )


def reset_operational_metrics() -> None:
    with _LOCK:
        _COUNTS.clear()
