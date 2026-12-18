import importlib.util
import os
from pathlib import Path

import pytest
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine


def load_revision():
    revision_path = (
        Path(__file__).parents[1] / "alembic" / "versions" / "20260813_0020_shop_billing.py"
    )
    spec = importlib.util.spec_from_file_location("shop_billing_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_shop_billing_revision_extends_schema_linearly() -> None:
    revision = load_revision()
    assert revision.revision == "20260813_0020"
    assert revision.down_revision == "20260813_0019"


@pytest.mark.anyio
async def test_shop_billing_schema_has_typed_payment_targets() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for Night 15 schema checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            tables = await connection.run_sync(
                lambda sync_connection: set(inspect(sync_connection).get_table_names())
            )
            assert "shop_fee_bills" in tables
            payment_columns = await connection.run_sync(
                lambda sync_connection: {
                    item["name"]: item for item in inspect(sync_connection).get_columns("payments")
                }
            )
            assert "bill_id" not in payment_columns
            assert payment_columns["property_fee_bill_id"]["nullable"] is True
            assert payment_columns["shop_fee_bill_id"]["nullable"] is True
            payment_checks = await connection.run_sync(
                lambda sync_connection: {
                    item["name"]
                    for item in inspect(sync_connection).get_check_constraints("payments")
                }
            )
            assert "ck_payments_ck_payments_payment_exactly_one_bill" in payment_checks
            payment_foreign_keys = await connection.run_sync(
                lambda sync_connection: inspect(sync_connection).get_foreign_keys("payments")
            )
            referred_tables = {
                item["referred_table"]
                for item in payment_foreign_keys
                if item["name"]
                in {
                    "fk_payments_scope_property_bill_property_fee_bills",
                    "fk_payments_scope_shop_bill_shop_fee_bills",
                }
            }
            assert referred_tables == {"property_fee_bills", "shop_fee_bills"}
    finally:
        await engine.dispose()
