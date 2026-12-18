import importlib.util
import os
from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine


def load_revision():
    revision_path = (
        Path(__file__).parents[1] / "alembic" / "versions" / "20260813_0019_shop_subjects_files.py"
    )
    spec = importlib.util.spec_from_file_location("shop_subjects_files_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_shop_subjects_files_revision_extends_schema_linearly() -> None:
    revision = load_revision()
    assert revision.revision == "20260813_0019"
    assert revision.down_revision == "20260813_0018"


@pytest.mark.anyio
async def test_shop_subjects_files_tables_replace_payment_proofs() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for Night 14 schema checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            table_names = await connection.run_sync(
                lambda sync_connection: set(inspect(sync_connection).get_table_names())
            )
            assert {"shops", "shop_subject_bindings", "files", "file_bindings"} <= table_names
            assert "payment_proofs" not in table_names
            payment_foreign_keys = await connection.run_sync(
                lambda sync_connection: inspect(sync_connection).get_foreign_keys("payments")
            )
            proof_foreign_key = next(
                item
                for item in payment_foreign_keys
                if "proof_file_id" in item["constrained_columns"]
            )
            assert proof_foreign_key["referred_table"] == "files"
            assert await connection.scalar(text("SELECT count(*) FROM files")) == 0
    finally:
        await engine.dispose()
