import importlib.util
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

from app.domains.utilities.schemas import (
    CreateUnitUtilityMetersRequest,
    CreateUnitUtilityRecordsRequest,
    CreateUtilityMeterRequest,
    CreateUtilityRecordRequest,
    ReplaceUtilityMeterRequest,
    SetUtilityMeterKindRequest,
)
from app.models.utilities import UtilityMeter, UtilityRecord


def load_revision():
    revision_path = (
        Path(__file__).parents[1] / "alembic" / "versions" / "20260812_0013_room_utilities.py"
    )
    spec = importlib.util.spec_from_file_location("room_utilities_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def load_shop_revision():
    revision_path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "20260813_0021_shop_utilities_payments.py"
    )
    spec = importlib.util.spec_from_file_location("shop_utilities_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_utilities_revision_is_linear_and_models_keep_current_uniqueness() -> None:
    revision = load_revision()
    assert revision.revision == "20260812_0013"
    assert revision.down_revision == "20260812_0012"
    assert "uq_utility_meters_room_type_active" in {
        index.name for index in UtilityMeter.__table__.indexes
    }
    assert "ck_utility_meters_utility_meter_kind" in {
        constraint.name for constraint in UtilityMeter.__table__.constraints
    }
    assert UtilityMeter.__table__.c.meter_number.nullable is True
    assert UtilityMeter.__table__.c.installed_on.nullable is True
    assert "uq_utility_records_room_type_period_current" in {
        index.name for index in UtilityRecord.__table__.indexes
    }


def test_shop_utilities_revision_extends_schema_linearly() -> None:
    revision = load_shop_revision()
    assert revision.revision == "20260813_0021"
    assert revision.down_revision == "20260813_0020"
    assert "uq_utility_meters_shop_type_active" in {
        index.name for index in UtilityMeter.__table__.indexes
    }
    assert "uq_utility_records_shop_type_period_current" in {
        index.name for index in UtilityRecord.__table__.indexes
    }


@pytest.mark.anyio
async def test_shop_utilities_schema_has_strong_asset_and_payment_targets() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for Night 16 schema checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            utility_columns = await connection.run_sync(
                lambda sync_connection: {
                    item["name"]: item
                    for item in inspect(sync_connection).get_columns("utility_records")
                }
            )
            assert utility_columns["room_id"]["nullable"] is True
            assert utility_columns["shop_id"]["nullable"] is True
            assert "payment_status" not in utility_columns
            assert utility_columns["amount_paid_cents"]["nullable"] is False
            utility_foreign_keys = await connection.run_sync(
                lambda sync_connection: inspect(sync_connection).get_foreign_keys("utility_records")
            )
            assert {
                item["referred_table"]
                for item in utility_foreign_keys
                if item["name"]
                in {
                    "fk_utility_records_scope_room_rooms",
                    "fk_utility_records_scope_shop_shops",
                }
            } == {"rooms", "shops"}
            payment_columns = await connection.run_sync(
                lambda sync_connection: {
                    item["name"]: item for item in inspect(sync_connection).get_columns("payments")
                }
            )
            assert payment_columns["utility_record_id"]["nullable"] is True
            payment_foreign_keys = await connection.run_sync(
                lambda sync_connection: inspect(sync_connection).get_foreign_keys("payments")
            )
            assert any(
                item["name"] == "fk_payments_scope_utility_record_utility_records"
                and item["referred_table"] == "utility_records"
                for item in payment_foreign_keys
            )
    finally:
        await engine.dispose()


def test_meter_record_and_replacement_contracts_are_explicit() -> None:
    meter = CreateUtilityMeterRequest(
        utility_type="water",
        meter_kind="fixed",
        meter_number=" W-001 ",
        installed_on=date(2026, 1, 1),
        initial_reading=Decimal("12.345"),
    )
    record = CreateUtilityRecordRequest(
        utility_type="water",
        billing_year=2026,
        billing_month=8,
        current_reading=Decimal("25.125"),
        unit_price=Decimal("3.5000"),
        due_date=date(2026, 8, 31),
    )
    replacement = ReplaceUtilityMeterRequest(
        version=1,
        new_meter_number="W-002",
        replaced_at="2026-08-12T10:00:00+08:00",
        old_final_reading="26.000",
        new_initial_reading="0.000",
        reason="表计损坏更换",
    )
    assert meter.meter_number == "W-001"
    assert meter.meter_kind == "fixed"
    assert record.billing_month == 8
    assert replacement.reason == "表计损坏更换"


def test_property_meter_allows_optional_number_and_installation_date() -> None:
    meter = CreateUtilityMeterRequest(
        utility_type="electricity",
        meter_kind="property",
        initial_reading="0.000",
    )
    assert meter.meter_number is None
    assert meter.installed_on is None

    with pytest.raises(ValidationError):
        CreateUtilityMeterRequest(
            utility_type="water",
            meter_kind="fixed",
            initial_reading="0.000",
        )

    kind = SetUtilityMeterKindRequest(version=2, meter_kind="manual", meter_number=" W-009 ")
    assert kind.meter_kind == "manual"
    assert kind.meter_number == "W-009"
    assert SetUtilityMeterKindRequest(version=1, meter_kind="property").meter_number is None


@pytest.mark.parametrize(
    "payload",
    [
        {
            "utility_type": "water",
            "billing_year": 2026,
            "billing_month": 13,
            "current_reading": "1.000",
            "unit_price": "3.50",
            "due_date": "2026-08-31",
        },
        {
            "utility_type": "gas",
            "billing_year": 2026,
            "billing_month": 8,
            "current_reading": "1.000",
            "unit_price": "3.50",
            "due_date": "2026-08-31",
        },
        {
            "utility_type": "electricity",
            "billing_year": 2026,
            "billing_month": 8,
            "current_reading": "1.0001",
            "unit_price": "0.60",
            "due_date": "2026-08-31",
        },
    ],
)
def test_record_contract_rejects_invalid_period_type_or_precision(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        CreateUtilityRecordRequest.model_validate(payload)


def test_unit_batch_contract_requires_unique_bounded_room_entries() -> None:
    room_id = uuid4()
    payload = {
        "utility_type": "water",
        "billing_year": 2026,
        "billing_month": 8,
        "unit_price": "3.5000",
        "due_date": "2026-08-31",
        "preview_token": "a" * 64,
        "entries": [
            {"room_id": str(room_id), "current_reading": "120.000"},
            {"room_id": str(room_id), "current_reading": "121.000"},
        ],
    }
    with pytest.raises(ValidationError):
        CreateUnitUtilityRecordsRequest.model_validate(payload)

    payload["entries"] = [{"room_id": str(uuid4()), "current_reading": "1.000"} for _ in range(201)]
    with pytest.raises(ValidationError):
        CreateUnitUtilityRecordsRequest.model_validate(payload)


def test_unit_meter_batch_contract_normalizes_numbers_and_rejects_duplicate_rooms() -> None:
    room_id = uuid4()
    payload = {
        "utility_type": "water",
        "installed_on": "2026-01-01",
        "preview_token": "c" * 64,
        "entries": [
            {
                "room_id": str(room_id),
                "meter_number": " W-101 ",
                "initial_reading": "0.000",
            }
        ],
    }
    parsed = CreateUnitUtilityMetersRequest.model_validate(payload)
    assert parsed.entries[0].meter_number == "W-101"

    payload["entries"] = [
        {
            "room_id": str(room_id),
            "meter_number": f"W-{index}",
            "initial_reading": "0.000",
        }
        for index in range(2)
    ]
    with pytest.raises(ValidationError):
        CreateUnitUtilityMetersRequest.model_validate(payload)

    payload["entries"] = [
        {
            "room_id": str(uuid4()),
            "meter_number": f"W-{index}",
            "initial_reading": "0.000",
        }
        for index in range(201)
    ]
    with pytest.raises(ValidationError):
        CreateUnitUtilityMetersRequest.model_validate(payload)
