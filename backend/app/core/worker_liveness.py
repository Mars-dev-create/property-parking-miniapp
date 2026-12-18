from __future__ import annotations

import argparse
import asyncio
import logging
import os
import time
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_WORKER_HEARTBEAT_FILE = Path("/tmp/property-parking-worker.heartbeat")


def get_worker_heartbeat_path() -> Path:
    configured = os.getenv("WORKER_HEARTBEAT_FILE", "").strip()
    return Path(configured).expanduser() if configured else DEFAULT_WORKER_HEARTBEAT_FILE


def touch_worker_heartbeat(
    path: Path | None = None,
    *,
    now_epoch_seconds: float | None = None,
) -> None:
    target = path or get_worker_heartbeat_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.touch(exist_ok=True)
    if now_epoch_seconds is not None:
        os.utime(target, (now_epoch_seconds, now_epoch_seconds))


def worker_heartbeat_is_fresh(
    path: Path | None = None,
    *,
    max_age_seconds: float,
    now_epoch_seconds: float | None = None,
) -> bool:
    target = path or get_worker_heartbeat_path()
    try:
        modified_at = target.stat().st_mtime
    except OSError:
        return False
    checked_at = time.time() if now_epoch_seconds is None else now_epoch_seconds
    return max(0.0, checked_at - modified_at) <= max_age_seconds


async def maintain_worker_heartbeat(
    stop: asyncio.Event,
    *,
    path: Path | None = None,
    interval_seconds: float = 5.0,
) -> None:
    while not stop.is_set():
        try:
            touch_worker_heartbeat(path)
        except OSError:
            logger.exception("worker liveness heartbeat update failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
        except TimeoutError:
            continue


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Worker liveness heartbeat check")
    parser.add_argument("--path", type=Path, default=None)
    parser.add_argument("--max-age-seconds", type=float, default=20.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.max_age_seconds <= 0:
        return 2
    return (
        0
        if worker_heartbeat_is_fresh(
            args.path,
            max_age_seconds=args.max_age_seconds,
        )
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
