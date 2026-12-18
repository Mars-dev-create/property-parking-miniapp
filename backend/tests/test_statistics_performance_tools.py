import pytest

from app.dev import seed_statistics_performance
from app.dev.seed_statistics_performance import (
    PERFORMANCE_DATABASE,
    expected_counts,
    performance_building_generation_config,
    require_safe_database_url,
)
from app.domains.buildings.schemas import BuildingGenerationData
from app.domains.buildings.service import generate_units_and_rooms
from app.models.billing import ParkingFeeBill, PropertyFeeBill, ShopFeeBill
from app.models.utilities import UtilityRecord


def test_statistics_performance_shape_matches_target_scale() -> None:
    assert expected_counts() == {
        "buildings": 20,
        "building_floors": 400,
        "rooms": 2_000,
        "shops": 500,
        "parking_spaces": 1_000,
        "property_fee_bills": 10_000,
        "shop_fee_bills": 2_500,
        "parking_fee_bills": 5_000,
        "utility_meters": 3_500,
        "utility_records": 17_500,
    }


def test_statistics_performance_building_fixture_matches_detail_contract() -> None:
    generation = BuildingGenerationData.model_validate(performance_building_generation_config(0))

    assert generation.start_floor == 1
    assert generation.highest_floor == 20
    assert len(generation.units) == 1


def test_capacity_building_fixture_has_twenty_rooms_on_four_floors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seed_statistics_performance, "ROOMS_PER_BUILDING", 20)

    plan = seed_statistics_performance.performance_building_plan(0)
    generated = generate_units_and_rooms(plan)

    assert plan.highest_floor == 4
    assert len(generated[0].floors) == 4
    assert sum(len(floor.rooms) for floor in generated[0].floors) == 20


def test_statistics_performance_seed_rejects_non_local_or_wrong_database() -> None:
    safe = require_safe_database_url(
        f"postgresql+asyncpg://local:local@127.0.0.1:5432/{PERFORMANCE_DATABASE}"
    )
    assert safe.endswith(f"/{PERFORMANCE_DATABASE}")
    with pytest.raises(RuntimeError, match="loopback"):
        require_safe_database_url(
            f"postgresql+asyncpg://local:local@db.example.com:5432/{PERFORMANCE_DATABASE}"
        )
    with pytest.raises(RuntimeError, match=PERFORMANCE_DATABASE):
        require_safe_database_url(
            "postgresql+asyncpg://local:local@127.0.0.1:5432/property_parking"
        )


def test_statistics_models_index_scoped_year_and_asset_filters() -> None:
    assert {
        "ix_property_fee_bills_scope_year_room_status",
    }.issubset({index.name for index in PropertyFeeBill.__table__.indexes})
    assert {
        "ix_shop_fee_bills_scope_year_shop_status",
    }.issubset({index.name for index in ShopFeeBill.__table__.indexes})
    assert {
        "ix_parking_fee_bills_scope_year_space_status",
    }.issubset({index.name for index in ParkingFeeBill.__table__.indexes})
    assert {
        "ix_utility_records_scope_year_room_status",
        "ix_utility_records_scope_year_shop_status",
        "ix_utility_records_scope_year_parking_status",
    }.issubset({index.name for index in UtilityRecord.__table__.indexes})
