import importlib.util
import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine


def load_revision():
    revision_path = Path(__file__).parents[1] / "alembic" / "versions" / "20260813_0018_shops.py"
    spec = importlib.util.spec_from_file_location("shops_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_shops_revision_extends_schema_linearly() -> None:
    revision = load_revision()

    assert revision.revision == "20260813_0018"
    assert revision.down_revision == "20260813_0017"


@pytest.mark.anyio
async def test_shops_database_constraints_and_scoped_building_foreign_key() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for shop schema checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            tables = await connection.run_sync(lambda sync: set(inspect(sync).get_table_names()))
            assert "shops" in tables
            await connection.rollback()
            transaction = await connection.begin()
            try:
                tenant_id = uuid4()
                other_tenant_id = uuid4()
                community_id = uuid4()
                other_community_id = uuid4()
                building_id = uuid4()
                user_id = uuid4()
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
                await connection.execute(
                    text(
                        "INSERT INTO tenants (id, name, owner_user_id, status) VALUES "
                        "(:tenant_id, '虚构商铺物业', :owner, 'active'), "
                        "(:other_tenant_id, '虚构其他物业', :owner, 'active')"
                    ),
                    {
                        "tenant_id": tenant_id,
                        "other_tenant_id": other_tenant_id,
                        "owner": user_id,
                    },
                )
                await connection.execute(
                    text(
                        "INSERT INTO communities (id, tenant_id, name, status) VALUES "
                        "(:community_id, :tenant_id, '虚构商铺小区', 'active'), "
                        "(:other_community_id, :other_tenant_id, '虚构其他小区', 'active')"
                    ),
                    {
                        "community_id": community_id,
                        "tenant_id": tenant_id,
                        "other_community_id": other_community_id,
                        "other_tenant_id": other_tenant_id,
                    },
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO buildings (
                            id, tenant_id, community_id, name, unit_count,
                            highest_floor, start_floor, rooms_per_floor, status
                        ) VALUES (
                            :id, :tenant_id, :community_id, '商业楼', 1, 3, 1, 1, 'active'
                        )
                        """
                    ),
                    {
                        "id": building_id,
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                    },
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO shops (
                            id, tenant_id, community_id, building_id, shop_no, floor_no,
                            area_sqm, business_type, operation_status, status
                        ) VALUES (
                            :id, :tenant_id, :community_id, :building_id, 'A101', 1,
                            88.50, 'retail', 'self_operated', 'active'
                        )
                        """
                    ),
                    {
                        "id": uuid4(),
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                        "building_id": building_id,
                    },
                )

                duplicate = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO shops (
                                id, tenant_id, community_id, shop_no, floor_no,
                                area_sqm, business_type, operation_status, status
                            ) VALUES (
                                :id, :tenant_id, :community_id, 'A101', 2,
                                40, 'service', 'leased', 'active'
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": tenant_id,
                            "community_id": community_id,
                        },
                    )
                await duplicate.rollback()

                cross_scope = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO shops (
                                id, tenant_id, community_id, building_id, shop_no, floor_no,
                                area_sqm, business_type, operation_status, status
                            ) VALUES (
                                :id, :tenant_id, :community_id, :building_id, 'B201', 2,
                                50, 'office', 'vacant', 'active'
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": other_tenant_id,
                            "community_id": other_community_id,
                            "building_id": building_id,
                        },
                    )
                await cross_scope.rollback()

                invalid_values = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO shops (
                                id, tenant_id, community_id, shop_no, floor_no,
                                area_sqm, business_type, operation_status, status
                            ) VALUES (
                                :id, :tenant_id, :community_id, 'C001', 0,
                                0, 'retail', 'leased', 'active'
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": tenant_id,
                            "community_id": community_id,
                        },
                    )
                await invalid_values.rollback()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
