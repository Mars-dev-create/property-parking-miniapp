from __future__ import annotations

import asyncio
import logging
import os
import signal
import socket

from app.core.config import get_settings
from app.core.observability import initialize_observability, start_span
from app.core.worker_liveness import maintain_worker_heartbeat
from app.domains.exports.worker import ExportWorkerPolicy, PostgresExportWorker
from app.domains.people.security import build_subject_data_protector
from app.domains.vehicles.security import build_vehicle_data_protector
from app.infrastructure.database import get_database_runtime
from app.infrastructure.export_storage import ExportStorage

logger = logging.getLogger(__name__)


def worker_id() -> str:
    configured = os.getenv("EXPORT_WORKER_ID", "").strip()
    if configured:
        return configured[:128]
    return f"{socket.gethostname()}-{os.getpid()}"[:128]


async def run() -> None:
    settings = get_settings()
    runtime = get_database_runtime("export")
    worker = PostgresExportWorker(
        runtime.session_factory,
        worker_id=worker_id(),
        policy=ExportWorkerPolicy(
            batch_size=settings.export_batch_size,
            max_attempts=settings.export_max_attempts,
            retry_base_seconds=settings.export_retry_base_seconds,
            retry_max_seconds=settings.export_retry_max_seconds,
            lock_timeout_seconds=settings.export_lock_timeout_seconds,
            fetch_batch_size=settings.export_fetch_batch_size,
            max_rows=settings.export_max_rows,
            max_size_bytes=settings.export_max_size_bytes,
        ),
        storage=ExportStorage(settings.export_storage_dir),
        subject_protector=build_subject_data_protector(settings),
        vehicle_protector=build_vehicle_data_protector(settings),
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
        name="export-worker-liveness",
    )

    try:
        while not stop.is_set():
            try:
                with start_span(
                    "worker.export.cycle",
                    attributes={"worker.role": "export"},
                ):
                    results = await worker.run_once()
                if results:
                    continue
            except Exception:
                logger.exception("export worker cycle failed")
            try:
                await asyncio.wait_for(
                    stop.wait(),
                    timeout=settings.export_poll_interval_seconds,
                )
            except TimeoutError:
                continue
    finally:
        stop.set()
        await liveness_task
        await runtime.dispose()


if __name__ == "__main__":
    runtime = initialize_observability(get_settings(), service_role="export")
    try:
        asyncio.run(run())
    finally:
        runtime.shutdown()
