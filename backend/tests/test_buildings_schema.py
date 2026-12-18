import importlib.util
import os
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.domains.buildings.schemas import UpdateRoomRequest
from app.models.buildings import Building, BuildingFloor, BuildingUnit, Room, RoomPropertyFeeYear


def load_revision():
    revision_path = (
        Path(__file__).parents[1] / "alembic" / "versions" / "20260810_0005_buildings_rooms.py"
    )
    spec = importlib.util.spec_from_file_location("buildings_rooms_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def load_v2_revision():
    revision_path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "20260812_0012_building_generation_v2.py"
    )
    spec = importlib.util.spec_from_file_location("building_generation_v2_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_building_models_have_scope_constraints_and_query_indexes() -> None:
    assert {
        "id",
        "tenant_id",
        "community_id",
        "name",
        "unit_count",
        "highest_floor",
        "start_floor",
        "rooms_per_floor",
        "generation_config",
        "status",
        "created_at",
        "updated_at",
        "version",
        "deleted_at",
    } == set(Building.__table__.columns.keys())
    assert "uq_buildings_scope_name_active" in {index.name for index in Building.__table__.indexes}
    assert "fk_building_units_scope_building_buildings" in {
        constraint.name for constraint in BuildingUnit.__table__.constraints
    }
    assert "fk_rooms_scope_unit_building_units" in {
        constraint.name for constraint in Room.__table__.constraints
    }
    assert "fk_building_floors_scope_unit_building_units" in {
        constraint.name for constraint in BuildingFloor.__table__.constraints
    }
    assert "uq_building_floors_unit_number_active" in {
        index.name for index in BuildingFloor.__table__.indexes
    }
    assert "ix_rooms_building_unit_floor_position" in {
        index.name for index in Room.__table__.indexes
    }
    assert {
        "area_sqm",
        "living_status",
        "room_tags",
        "usage_purpose",
        "move_in_date",
        "resident_count",
        "owner_voice",
    } <= set(Room.__table__.columns.keys())
    assert {
        "ck_rooms_room_area_sqm",
        "ck_rooms_room_living_status",
        "ck_rooms_room_usage_purpose",
        "ck_rooms_room_tags_count",
        "ck_rooms_resident_count",
    } <= {constraint.name for constraint in Room.__table__.constraints}
    assert {
        "id",
        "tenant_id",
        "community_id",
        "room_id",
        "billing_year",
        "amount_cents",
        "created_at",
        "updated_at",
        "version",
        "deleted_at",
    } == set(RoomPropertyFeeYear.__table__.columns.keys())
    assert "uq_room_property_fee_years_room_year_active" in {
        index.name for index in RoomPropertyFeeYear.__table__.indexes
    }
    assert "fk_room_property_fee_years_scope_room_rooms" in {
        constraint.name for constraint in RoomPropertyFeeYear.__table__.constraints
    }


def test_buildings_revision_is_linear() -> None:
    revision = load_revision()
    assert revision.revision == "20260810_0005"
    assert revision.down_revision == "20260806_0004"
    v2_revision = load_v2_revision()
    assert v2_revision.revision == "20260812_0012"
    assert v2_revision.down_revision == "20260812_0011"


@pytest.mark.anyio
async def test_migrated_building_schema_enforces_name_and_cross_tenant_boundaries() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for building schema checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    user_id = uuid4()
    first_tenant = uuid4()
    second_tenant = uuid4()
    first_community = uuid4()
    second_community = uuid4()
    building_id = uuid4()
    unit_id = uuid4()

    try:
        async with engine.connect() as connection:
            table_names = await connection.run_sync(
                lambda sync_connection: set(inspect(sync_connection).get_table_names())
            )
            assert {"buildings", "building_units", "building_floors", "rooms"} <= table_names

            transaction = await connection.begin_nested()
            try:
                await connection.execute(
                    text(
                        """
                        INSERT INTO user_profiles (
                            id, wechat_openid_hash, wechat_openid_ciphertext, status
                        ) VALUES (:id, :hash, :ciphertext, 'active')
                        """
                    ),
                    {"id": user_id, "hash": uuid4().hex * 2, "ciphertext": b"encrypted"},
                )
                for tenant_id, name in (
                    (first_tenant, "虚构楼栋约束物业甲"),
                    (second_tenant, "虚构楼栋约束物业乙"),
                ):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO tenants (id, name, owner_user_id, status)
                            VALUES (:id, :name, :owner, 'active')
                            """
                        ),
                        {"id": tenant_id, "name": name, "owner": user_id},
                    )
                for community_id, tenant_id, name in (
                    (first_community, first_tenant, "虚构楼栋小区甲"),
                    (second_community, second_tenant, "虚构楼栋小区乙"),
                ):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO communities (id, tenant_id, name, status)
                            VALUES (:id, :tenant_id, :name, 'active')
                            """
                        ),
                        {"id": community_id, "tenant_id": tenant_id, "name": name},
                    )
                await connection.execute(
                    text(
                        """
                        INSERT INTO buildings (
                            id, tenant_id, community_id, name, unit_count,
                            highest_floor, start_floor, rooms_per_floor, status
                        ) VALUES (
                            :id, :tenant_id, :community_id, '1号楼', 2, 10, 1, 4, 'active'
                        )
                        """
                    ),
                    {
                        "id": building_id,
                        "tenant_id": first_tenant,
                        "community_id": first_community,
                    },
                )

                duplicate = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO buildings (
                                id, tenant_id, community_id, name, unit_count,
                                highest_floor, start_floor, rooms_per_floor, status
                            ) VALUES (
                                :id, :tenant_id, :community_id, '1号楼', 1, 1, 1, 1, 'active'
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": first_tenant,
                            "community_id": first_community,
                        },
                    )
                await duplicate.rollback()

                cross_scope = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO building_units (
                                id, tenant_id, community_id, building_id,
                                unit_no, name, sort_order, status
                            ) VALUES (
                                :id, :tenant_id, :community_id, :building_id,
                                1, '1单元', 1, 'active'
                            )
                            """
                        ),
                        {
                            "id": unit_id,
                            "tenant_id": second_tenant,
                            "community_id": second_community,
                            "building_id": building_id,
                        },
                    )
                await cross_scope.rollback()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


def test_room_update_accepts_resident_profile_fields() -> None:
    payload = UpdateRoomRequest(
        version=1,
        move_in_date="2026-10-01",
        resident_count=3,
    )
    assert payload.model_fields_set == {"version", "move_in_date", "resident_count"}
    assert payload.move_in_date.isoformat() == "2026-10-01"
    assert payload.resident_count == 3

    with pytest.raises(ValidationError):
        UpdateRoomRequest(version=1, resident_count=100)

    cleared = UpdateRoomRequest(version=2, move_in_date=None, resident_count=None)
    assert cleared.model_fields_set == {"version", "move_in_date", "resident_count"}
    assert cleared.move_in_date is None and cleared.resident_count is None
