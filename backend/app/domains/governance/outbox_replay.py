from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.audit_outbox import OutboxEvent

_REPLAY_REASON_PATTERN = re.compile(r"^[a-z][a-z0-9_.-]{2,63}$")


class OutboxReplayError(RuntimeError):
    error_code = "OUTBOX_REPLAY_ERROR"


class OutboxReplayNotFoundError(OutboxReplayError):
    error_code = "OUTBOX_EVENT_NOT_FOUND"


class OutboxReplayStateError(OutboxReplayError):
    error_code = "OUTBOX_EVENT_NOT_DEAD_LETTER"


class OutboxReplayVersionError(OutboxReplayError):
    error_code = "OUTBOX_EVENT_VERSION_CONFLICT"


class InvalidOutboxReplayReasonError(OutboxReplayError):
    error_code = "INVALID_OUTBOX_REPLAY_REASON"


@dataclass(frozen=True)
class OutboxReplaySnapshot:
    event_id: UUID
    event_type: str
    status: str
    attempt_count: int
    version: int
    available_at: datetime
    replay_count: int
    replay_reason: str | None

    def public_record(self, *, mode: str) -> dict[str, object]:
        return {
            "mode": mode,
            "event_id": str(self.event_id),
            "event_type": self.event_type,
            "status": self.status,
            "attempt_count": self.attempt_count,
            "version": self.version,
            "available_at": self.available_at.isoformat(),
            "replay_count": self.replay_count,
            "replay_reason": self.replay_reason,
        }


def validate_replay_reason(reason: str) -> str:
    normalized = reason.strip()
    if not _REPLAY_REASON_PATTERN.fullmatch(normalized):
        raise InvalidOutboxReplayReasonError(
            "reason must be a 3-64 character lowercase operational code"
        )
    return normalized


def _manual_replay_metadata(event: OutboxEvent) -> dict[str, object]:
    value = event.headers_json.get("manual_replay")
    return value if isinstance(value, dict) else {}


def _snapshot(event: OutboxEvent) -> OutboxReplaySnapshot:
    replay_metadata = _manual_replay_metadata(event)
    replay_count = replay_metadata.get("count")
    replay_reason = replay_metadata.get("reason")
    return OutboxReplaySnapshot(
        event_id=event.id,
        event_type=event.event_type,
        status=event.status,
        attempt_count=event.attempt_count,
        version=event.version,
        available_at=event.available_at,
        replay_count=replay_count if isinstance(replay_count, int) else 0,
        replay_reason=replay_reason if isinstance(replay_reason, str) else None,
    )


def _require_dead_letter(event: OutboxEvent) -> None:
    if event.status != "dead_letter":
        raise OutboxReplayStateError("event is not in dead_letter state")


class PostgresOutboxReplayService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def preview(self, event_id: UUID) -> OutboxReplaySnapshot:
        async with self.session_factory() as session:
            event = await session.get(OutboxEvent, event_id)
            if event is None:
                raise OutboxReplayNotFoundError("event does not exist")
            _require_dead_letter(event)
            return _snapshot(event)

    async def replay(
        self,
        event_id: UUID,
        *,
        expected_version: int,
        reason: str,
        now: datetime | None = None,
    ) -> OutboxReplaySnapshot:
        replay_reason = validate_replay_reason(reason)
        requested_at = now or datetime.now(UTC)
        async with self.session_factory() as session, session.begin():
            event = await session.scalar(
                select(OutboxEvent).where(OutboxEvent.id == event_id).with_for_update()
            )
            if event is None:
                raise OutboxReplayNotFoundError("event does not exist")
            _require_dead_letter(event)
            if event.version != expected_version:
                raise OutboxReplayVersionError("event version changed after operator review")

            previous_metadata = _manual_replay_metadata(event)
            previous_replay_count = previous_metadata.get("count")
            replay_count = (
                previous_replay_count + 1 if isinstance(previous_replay_count, int) else 1
            )
            headers = dict(event.headers_json)
            headers["manual_replay"] = {
                "count": replay_count,
                "reason": replay_reason,
                "requested_at": requested_at.isoformat(),
                "previous_attempt_count": event.attempt_count,
                "previous_error_code": event.last_error_code,
            }
            event.headers_json = headers
            event.status = "pending"
            event.attempt_count = 0
            event.available_at = requested_at
            event.locked_at = None
            event.locked_by = None
            event.published_at = None
            event.last_error_code = None
            event.last_error_summary = None
            event.version += 1
            return _snapshot(event)
