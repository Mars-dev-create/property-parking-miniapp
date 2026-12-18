import importlib.util
import os
from pathlib import Path

import pytest
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

from app.models.audit_outbox import OutboxEvent
from app.models.notifications import Notification, OutboxWorkerHeartbeat


def load_revision():
    revision_path = (
        Path(__file__).parents[1] / "alembic" / "versions" / "20260813_0014_outbox_runtime.py"
    )
    spec = importlib.util.spec_from_file_location("outbox_runtime_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_outbox_runtime_revision_and_models_are_explicit() -> None:
    revision = load_revision()
    assert revision.revision == "20260813_0014"
    assert revision.down_revision == "20260812_0013"
    assert "last_error_summary" in OutboxEvent.__table__.columns
    assert {
        "uq_notifications_source_event_user",
        "ck_notifications_notification_type",
    } <= {constraint.name for constraint in Notification.__table__.constraints}
    assert "ck_outbox_worker_heartbeats_outbox_worker_heartbeat_status" in {
        constraint.name for constraint in OutboxWorkerHeartbeat.__table__.constraints
    }


@pytest.mark.anyio
async def test_migrated_outbox_runtime_tables_exist() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for Outbox runtime schema checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            table_names = set(
                await connection.run_sync(lambda sync: inspect(sync).get_table_names())
            )
            assert {"notifications", "outbox_worker_heartbeats"} <= table_names
            outbox_columns = {
                column["name"]
                for column in await connection.run_sync(
                    lambda sync: inspect(sync).get_columns("outbox_events")
                )
            }
            assert "last_error_summary" in outbox_columns
    finally:
        await engine.dispose()
