from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from uuid import UUID

from app.domains.governance.outbox_replay import (
    InvalidOutboxReplayReasonError,
    OutboxReplayError,
    PostgresOutboxReplayService,
    validate_replay_reason,
)
from app.infrastructure.database import get_database_runtime


def _event_id(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("event ID must be a UUID") from error


def _reason(value: str) -> str:
    try:
        return validate_replay_reason(value)
    except InvalidOutboxReplayReasonError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Preview or replay one Outbox dead-letter event without exposing its payload"
    )
    parser.add_argument("--event-id", required=True, type=_event_id)
    parser.add_argument("--reason", required=True, type=_reason)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="apply the replay; without this flag the command is read-only",
    )
    parser.add_argument(
        "--expected-version",
        type=int,
        help="version shown by dry-run; required with --execute",
    )
    args = parser.parse_args(argv)
    if args.execute and (args.expected_version is None or args.expected_version < 1):
        parser.error("--expected-version >= 1 is required with --execute")
    return args


def _print_json(value: dict[str, object], *, stream: object = sys.stdout) -> None:
    print(json.dumps(value, ensure_ascii=False, sort_keys=True), file=stream)


async def run(args: argparse.Namespace) -> int:
    runtime = get_database_runtime("outbox")
    service = PostgresOutboxReplayService(runtime.session_factory)
    try:
        if args.execute:
            snapshot = await service.replay(
                args.event_id,
                expected_version=args.expected_version,
                reason=args.reason,
            )
            _print_json({"ok": True, **snapshot.public_record(mode="executed")})
        else:
            snapshot = await service.preview(args.event_id)
            _print_json(
                {
                    "ok": True,
                    **snapshot.public_record(mode="dry_run"),
                    "next_step": "rerun with --execute and this --expected-version",
                }
            )
        return 0
    except OutboxReplayError as error:
        _print_json(
            {"ok": False, "error_code": error.error_code, "message": str(error)},
            stream=sys.stderr,
        )
        return 2
    except Exception:
        _print_json(
            {
                "ok": False,
                "error_code": "OUTBOX_REPLAY_FAILED",
                "message": "operation failed; inspect server-side database and worker logs",
            },
            stream=sys.stderr,
        )
        return 1
    finally:
        await runtime.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    return asyncio.run(run(parse_args(argv)))


if __name__ == "__main__":
    raise SystemExit(main())
