from __future__ import annotations

import asyncio
import logging
import os
import signal
import socket
from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.observability import initialize_observability, start_span
from app.core.worker_liveness import maintain_worker_heartbeat
from app.domains.governance.outbox_worker import OutboxWorkerPolicy, PostgresOutboxWorker
from app.infrastructure.database import get_database_runtime

logger = logging.getLogger(__name__)


def worker_id() -> str:
    configured = os.getenv("OUTBOX_WORKER_ID", "").strip()
    if configured:
        return configured[:128]
    return f"{socket.gethostname()}-{os.getpid()}"[:128]


async def run() -> None:
    settings = get_settings()
    runtime = get_database_runtime("outbox")
    policy = OutboxWorkerPolicy(
        batch_size=settings.outbox_batch_size,
        max_attempts=settings.outbox_max_attempts,
        retry_base_seconds=settings.outbox_retry_base_seconds,
        retry_max_seconds=settings.outbox_retry_max_seconds,
        lock_timeout_seconds=settings.outbox_lock_timeout_seconds,
        heartbeat_stale_seconds=settings.outbox_heartbeat_stale_seconds,
    )
    worker = PostgresOutboxWorker(
        runtime.session_factory,
        worker_id=worker_id(),
        policy=policy,
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(signum, stop.set)
        except NotImplementedError:
            # Windows asyncio cannot install signal handlers; the loop stops on process exit.
            break
    liveness_task = asyncio.create_task(
        maintain_worker_heartbeat(stop),
        name="outbox-worker-liveness",
    )

    started_at = datetime.now(UTC)
    last_success_at: datetime | None = None
    try:
        await worker.heartbeat(status="running", started_at=started_at)
        while not stop.is_set():
            try:
                with start_span(
                    "worker.outbox.cycle",
                    attributes={"worker.role": "outbox"},
                ):
                    results = await worker.run_once()
                if not results:
                    await worker.heartbeat(
                        status="idle",
                        started_at=started_at,
                        last_success_at=last_success_at,
                    )
                    try:
                        await asyncio.wait_for(
                            stop.wait(),
                            timeout=settings.outbox_poll_interval_seconds,
                        )
                    except TimeoutError:
                        continue
                    continue

                for result in results:
                    if result.status == "published":
                        last_success_at = datetime.now(UTC)
                await worker.heartbeat(
                    status="running",
                    started_at=started_at,
                    last_success_at=last_success_at,
                )
            except Exception:
                logger.exception("outbox worker cycle failed")
                await worker.heartbeat(
                    status="error",
                    started_at=started_at,
                    last_success_at=last_success_at,
                    last_error_code="WORKER_CYCLE_FAILED",
                )
                try:
                    await asyncio.wait_for(
                        stop.wait(),
                        timeout=settings.outbox_poll_interval_seconds,
                    )
                except TimeoutError:
                    continue
    finally:
        stop.set()
        await liveness_task
        try:
            await worker.heartbeat(
                status="stopped",
                started_at=started_at,
                last_success_at=last_success_at,
            )
        finally:
            await runtime.dispose()


if __name__ == "__main__":
    runtime = initialize_observability(get_settings(), service_role="outbox")
    try:
        asyncio.run(run())
    finally:
        runtime.shutdown()
