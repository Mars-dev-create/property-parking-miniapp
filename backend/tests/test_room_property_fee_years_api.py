import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_session_token_manager
from app.domains.identity.security import SessionTokenManager
from app.infrastructure.database import get_session
from app.main import create_app
from app.models.buildings import Building, BuildingUnit, Room, RoomPropertyFeeYear
from app.models.identity_organization import Session

from .test_parking_api import _create_actor


async def _room(
    session: AsyncSession,
    *,
    tenant_id,
    community_id,
    name: str,
) -> Room:
    building = Building(
        id=uuid4(),
        tenant_id=tenant_id,
        community_id=community_id,
        name=name,
        unit_count=1,
        start_floor=1,
        highest_floor=1,
        rooms_per_floor=1,
        generation_config={},
        status="active",
    )
    session.add(building)
    await session.flush()
    unit = BuildingUnit(
        id=uuid4(),
        tenant_id=tenant_id,
        community_id=community_id,
        building_id=building.id,
        unit_no=1,
        name="1单元",
        sort_order=1,
        status="active",
    )
    session.add(unit)
    await session.flush()
    room = Room(
        id=uuid4(),
        tenant_id=tenant_id,
        community_id=community_id,
        building_id=building.id,
        unit_id=unit.id,
        floor_no=1,
        room_no="101",
        display_name="1-101",
        position_order=1,
        living_status="long_stay",
        status="active",
    )
    session.add(room)
    await session.flush()
    return room


@pytest.mark.anyio
async def test_room_property_fee_years_are_upserted_by_calendar_year() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for room property fee year API checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("room-fee-year-api-session-key-at-least-32-bytes")
    )
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_headers = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="年度物业费负责人",
                )
                owner_session = await setup.scalar(
                    select(Session).where(
                        Session.access_token_hash
                        == manager.hash_token(
                            SecretStr(owner_headers["Authorization"].removeprefix("Bearer "))
                        )
                    )
                )
                assert owner_session is not None
                assert owner_session.tenant_id is not None
                assert owner_session.community_id is not None
                room = await _room(
                    setup,
                    tenant_id=owner_session.tenant_id,
                    community_id=owner_session.community_id,
                    name="年度物业费测试楼",
                )
                await setup.commit()
                await setup.close()

                app = create_app()

                async def session_override():
                    async with AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    ) as session:
                        yield session

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_session_token_manager] = lambda: manager
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    path = f"/api/v1/rooms/{room.id}/property-fee-years"
                    assert (await client.get(path)).status_code == 401
                    initial = await client.get(path, headers=owner_headers)
                    assert initial.status_code == 200
                    assert initial.json()["data"]["items"] == []

                    update_headers = {
                        **owner_headers,
                        "Idempotency-Key": str(uuid4()),
                    }
                    payload = {
                        "years": [
                            {"year": 2026, "amount": "3600.00"},
                            {"year": 2025, "amount": "2400.50"},
                        ]
                    }
                    updated = await client.put(path, headers=update_headers, json=payload)
                    assert updated.status_code == 200
                    body = updated.json()["data"]
                    assert body["idempotency_replayed"] is False
                    assert [(item["year"], item["amount"]) for item in body["items"]] == [
                        (2026, "3600.00"),
                        (2025, "2400.50"),
                    ]

                    replayed = await client.put(path, headers=update_headers, json=payload)
                    assert replayed.status_code == 200
                    assert replayed.json()["data"]["idempotency_replayed"] is True

                    replace_headers = {
                        **owner_headers,
                        "Idempotency-Key": str(uuid4()),
                    }
                    replaced = await client.put(
                        path,
                        headers=replace_headers,
                        json={"years": [{"year": 2025, "amount": "1800.00"}]},
                    )
                    assert replaced.status_code == 200
                    replaced_items = replaced.json()["data"]["items"]
                    assert [(item["year"], item["amount"]) for item in replaced_items] == [
                        (2025, "1800.00")
                    ]

                    listed = await client.get(path, headers=owner_headers)
                    assert listed.status_code == 200
                    assert [
                        (item["year"], item["amount"]) for item in listed.json()["data"]["items"]
                    ] == [(2025, "1800.00")]

                persisted = await connection.scalar(
                    select(RoomPropertyFeeYear.amount_cents).where(
                        RoomPropertyFeeYear.room_id == room.id,
                        RoomPropertyFeeYear.billing_year == 2025,
                        RoomPropertyFeeYear.deleted_at.is_(None),
                    )
                )
                assert persisted == 180000
                deleted_2026 = await connection.scalar(
                    select(RoomPropertyFeeYear.deleted_at).where(
                        RoomPropertyFeeYear.room_id == room.id,
                        RoomPropertyFeeYear.billing_year == 2026,
                    )
                )
                assert deleted_2026 is not None
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
