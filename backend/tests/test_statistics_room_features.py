import os
from datetime import UTC, datetime, timedelta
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
from app.models.buildings import Building, BuildingUnit, Room
from app.models.identity_organization import (
    Group,
    GroupMember,
    Role,
    RolePermission,
    Session,
    UserProfile,
)
from app.models.room_features import RoomFeatureRecord

from .test_parking_api import _create_actor


async def _create_room(
    session: AsyncSession,
    *,
    tenant_id,
    community_id,
    building_name: str,
    room_no: str,
    display_name: str,
    floor_no: int = 1,
    position_order: int = 1,
) -> Room:
    building = await session.scalar(
        select(Building).where(
            Building.tenant_id == tenant_id,
            Building.community_id == community_id,
            Building.name == building_name,
            Building.deleted_at.is_(None),
        )
    )
    if building is None:
        building = Building(
            id=uuid4(),
            tenant_id=tenant_id,
            community_id=community_id,
            name=building_name,
            unit_count=1,
            start_floor=1,
            highest_floor=1,
            rooms_per_floor=8,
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
    else:
        unit = await session.scalar(
            select(BuildingUnit).where(
                BuildingUnit.building_id == building.id,
                BuildingUnit.deleted_at.is_(None),
            )
        )
        assert unit is not None
    room = Room(
        id=uuid4(),
        tenant_id=tenant_id,
        community_id=community_id,
        building_id=building.id,
        unit_id=unit.id,
        floor_no=floor_no,
        room_no=room_no,
        display_name=display_name,
        position_order=position_order,
        living_status="long_stay",
        status="active",
    )
    session.add(room)
    await session.flush()
    return room


def _present_record(
    *,
    tenant_id,
    community_id,
    room_id,
    member_id,
    feature_code: str,
    quantity: int | None = None,
    flag_value: bool | None = None,
    verified_at: datetime | None = None,
) -> RoomFeatureRecord:
    return RoomFeatureRecord(
        tenant_id=tenant_id,
        community_id=community_id,
        room_id=room_id,
        feature_code=feature_code,
        presence_state="present",
        quantity=quantity,
        flag_value=flag_value,
        verified_at=verified_at or datetime.now(UTC),
        verified_by_member_id=member_id,
    )


@pytest.mark.anyio
async def test_statistics_pet_rooms_union_unique_rooms_and_building_filter() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for statistics room feature checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("statistics-room-feature-session-key-at-least-32")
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
                headers = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="特征统计负责人",
                )
                owner_session = await setup.scalar(
                    select(Session).where(
                        Session.access_token_hash
                        == manager.hash_token(
                            SecretStr(headers["Authorization"].removeprefix("Bearer "))
                        )
                    )
                )
                assert owner_session is not None
                assert owner_session.tenant_id is not None
                assert owner_session.community_id is not None
                member = await setup.scalar(
                    select(GroupMember).where(
                        GroupMember.user_id == owner_session.user_id,
                        GroupMember.tenant_id == owner_session.tenant_id,
                        GroupMember.status == "active",
                    )
                )
                assert member is not None
                tenant_id = owner_session.tenant_id
                community_id = owner_session.community_id
                now = datetime.now(UTC)
                flag_room = await _create_room(
                    setup,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_name="A栋",
                    room_no="101",
                    display_name="A-101",
                    position_order=1,
                )
                cat_room = await _create_room(
                    setup,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_name="A栋",
                    room_no="102",
                    display_name="A-102",
                    position_order=2,
                )
                mixed_room = await _create_room(
                    setup,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_name="A栋",
                    room_no="103",
                    display_name="A-103",
                    position_order=3,
                )
                tagged_room = await _create_room(
                    setup,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_name="A栋",
                    room_no="104",
                    display_name="A-104",
                    position_order=4,
                )
                other_building_room = await _create_room(
                    setup,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_name="B栋",
                    room_no="201",
                    display_name="B-201",
                )
                none_room = await _create_room(
                    setup,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_name="A栋",
                    room_no="105",
                    display_name="A-105",
                    position_order=5,
                )
                setup.add(
                    _present_record(
                        tenant_id=tenant_id,
                        community_id=community_id,
                        room_id=flag_room.id,
                        member_id=member.id,
                        feature_code="pet",
                        flag_value=True,
                        verified_at=now - timedelta(days=2),
                    )
                )
                setup.add(
                    _present_record(
                        tenant_id=tenant_id,
                        community_id=community_id,
                        room_id=cat_room.id,
                        member_id=member.id,
                        feature_code="pet_cat",
                        quantity=2,
                        verified_at=now - timedelta(days=1),
                    )
                )
                setup.add(
                    _present_record(
                        tenant_id=tenant_id,
                        community_id=community_id,
                        room_id=mixed_room.id,
                        member_id=member.id,
                        feature_code="pet_dog",
                        quantity=1,
                        verified_at=now - timedelta(hours=3),
                    )
                )
                setup.add(
                    _present_record(
                        tenant_id=tenant_id,
                        community_id=community_id,
                        room_id=mixed_room.id,
                        member_id=member.id,
                        feature_code="pet_other",
                        quantity=1,
                        verified_at=now,
                    )
                )
                setup.add(
                    _present_record(
                        tenant_id=tenant_id,
                        community_id=community_id,
                        room_id=tagged_room.id,
                        member_id=member.id,
                        feature_code="party_member",
                        quantity=1,
                    )
                )
                setup.add(
                    _present_record(
                        tenant_id=tenant_id,
                        community_id=community_id,
                        room_id=tagged_room.id,
                        member_id=member.id,
                        feature_code="low_income_household",
                        flag_value=True,
                    )
                )
                setup.add(
                    _present_record(
                        tenant_id=tenant_id,
                        community_id=community_id,
                        room_id=other_building_room.id,
                        member_id=member.id,
                        feature_code="pet",
                        flag_value=True,
                    )
                )
                setup.add(
                    RoomFeatureRecord(
                        tenant_id=tenant_id,
                        community_id=community_id,
                        room_id=none_room.id,
                        feature_code="pet",
                        presence_state="none",
                        flag_value=False,
                        verified_at=now,
                        verified_by_member_id=member.id,
                    )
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
                    pet = await client.get(
                        "/api/v1/statistics/room-features/pet/rooms",
                        headers=headers,
                        params={"page_size": 30},
                    )
                    assert pet.status_code == 200
                    pet_data = pet.json()["data"]
                    pet_ids = [item["room_id"] for item in pet_data["items"]]
                    assert pet_ids == [
                        str(flag_room.id),
                        str(cat_room.id),
                        str(mixed_room.id),
                        str(other_building_room.id),
                    ]
                    assert pet_data["feature_code"] == "pet"
                    assert pet_data["value_kind"] == "flag"
                    assert all(item["quantity"] is None for item in pet_data["items"])
                    assert all(item["flag_value"] is True for item in pet_data["items"])
                    assert all("note" not in item for item in pet_data["items"])
                    mixed_item = next(
                        item for item in pet_data["items"] if item["room_id"] == str(mixed_room.id)
                    )
                    assert mixed_item["verified_at"].startswith(now.date().isoformat())

                    filtered = await client.get(
                        "/api/v1/statistics/room-features/pet/rooms",
                        headers=headers,
                        params={"building_id": str(flag_room.building_id), "page_size": 30},
                    )
                    assert filtered.status_code == 200
                    filtered_ids = [item["room_id"] for item in filtered.json()["data"]["items"]]
                    assert filtered_ids == [
                        str(flag_room.id),
                        str(cat_room.id),
                        str(mixed_room.id),
                    ]

                    first_page = await client.get(
                        "/api/v1/statistics/room-features/pet/rooms",
                        headers=headers,
                        params={"page_size": 2},
                    )
                    assert first_page.status_code == 200
                    first_data = first_page.json()["data"]
                    assert [item["room_id"] for item in first_data["items"]] == [
                        str(flag_room.id),
                        str(cat_room.id),
                    ]
                    assert first_data["has_more"] is True
                    assert first_data["next_cursor"]
                    second_page = await client.get(
                        "/api/v1/statistics/room-features/pet/rooms",
                        headers=headers,
                        params={
                            "page_size": 2,
                            "cursor": first_data["next_cursor"],
                        },
                    )
                    assert second_page.status_code == 200
                    second_ids = [item["room_id"] for item in second_page.json()["data"]["items"]]
                    assert second_ids == [
                        str(mixed_room.id),
                        str(other_building_room.id),
                    ]
                    assert {item["room_id"] for item in first_data["items"]}.isdisjoint(
                        set(second_ids)
                    )

                    party = await client.get(
                        "/api/v1/statistics/room-features/party_member/rooms",
                        headers=headers,
                    )
                    assert party.status_code == 200
                    assert [item["room_id"] for item in party.json()["data"]["items"]] == [
                        str(tagged_room.id)
                    ]
                    assert party.json()["data"]["items"][0]["quantity"] == 1

                    dibao = await client.get(
                        "/api/v1/statistics/room-features/low_income_household/rooms",
                        headers=headers,
                    )
                    assert dibao.status_code == 200
                    assert [item["room_id"] for item in dibao.json()["data"]["items"]] == [
                        str(tagged_room.id)
                    ]
                    assert dibao.json()["data"]["items"][0]["flag_value"] is True
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_room_feature_down_drill_intersects_feature_and_statistics_scopes() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for statistics room feature checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("statistics-room-feature-scope-session-key-32")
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
                headers = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="特征范围统计负责人",
                )
                workspace = await setup.scalar(
                    select(Session).where(
                        Session.access_token_hash
                        == manager.hash_token(
                            SecretStr(headers["Authorization"].removeprefix("Bearer "))
                        )
                    )
                )
                assert workspace is not None
                tenant_id = workspace.tenant_id
                community_id = workspace.community_id
                assert tenant_id is not None and community_id is not None
                owner_member = await setup.scalar(
                    select(GroupMember).where(
                        GroupMember.user_id == workspace.user_id,
                        GroupMember.tenant_id == tenant_id,
                        GroupMember.status == "active",
                    )
                )
                assert owner_member is not None

                viewer = UserProfile(
                    id=uuid4(),
                    wechat_openid_hash=uuid4().hex * 2,
                    wechat_openid_ciphertext=b"statistics-scope-viewer",
                    nickname="虚构受限统计员",
                    status="active",
                )
                setup.add(viewer)
                await setup.flush()
                statistics_role = Role(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    code=f"STATS_{uuid4().hex[:6].upper()}",
                    name=f"虚构统计角色{uuid4().hex[:4]}",
                    is_system=False,
                )
                feature_role = Role(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    code=f"FEATURE_{uuid4().hex[:6].upper()}",
                    name=f"虚构特征角色{uuid4().hex[:4]}",
                    is_system=False,
                )
                statistics_group = Group(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    primary_community_id=community_id,
                    name=f"虚构统计组{uuid4().hex[:4]}",
                    status="active",
                )
                feature_group = Group(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    primary_community_id=community_id,
                    name=f"虚构特征组{uuid4().hex[:4]}",
                    status="active",
                )
                setup.add_all([statistics_role, feature_role, statistics_group, feature_group])
                await setup.flush()
                setup.add_all(
                    [
                        RolePermission(
                            role_id=statistics_role.id,
                            permission_code="statistics.read",
                            allowed=True,
                        ),
                        RolePermission(
                            role_id=feature_role.id,
                            permission_code="room_feature.read",
                            allowed=True,
                        ),
                        RolePermission(
                            role_id=feature_role.id,
                            permission_code="room_feature.statistics",
                            allowed=True,
                        ),
                    ]
                )

                building_a_room = await _create_room(
                    setup,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_name="范围A栋",
                    room_no="101",
                    display_name="范围A-101",
                )
                building_b_room = await _create_room(
                    setup,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_name="范围B栋",
                    room_no="201",
                    display_name="范围B-201",
                )
                setup.add_all(
                    [
                        GroupMember(
                            id=uuid4(),
                            tenant_id=tenant_id,
                            group_id=statistics_group.id,
                            user_id=viewer.id,
                            role_id=statistics_role.id,
                            data_scope_type="COMMUNITY_SET",
                            data_scope_json={"community_ids": [str(community_id)]},
                            status="active",
                        ),
                        GroupMember(
                            id=uuid4(),
                            tenant_id=tenant_id,
                            group_id=feature_group.id,
                            user_id=viewer.id,
                            role_id=feature_role.id,
                            data_scope_type="BUILDING_SET",
                            data_scope_json={"building_ids": [str(building_a_room.building_id)]},
                            status="active",
                        ),
                    ]
                )
                now = datetime.now(UTC)
                for room in (building_a_room, building_b_room):
                    setup.add(
                        _present_record(
                            tenant_id=tenant_id,
                            community_id=community_id,
                            room_id=room.id,
                            member_id=owner_member.id,
                            feature_code="pet",
                            flag_value=True,
                        )
                    )
                    setup.add(
                        _present_record(
                            tenant_id=tenant_id,
                            community_id=community_id,
                            room_id=room.id,
                            member_id=owner_member.id,
                            feature_code="low_income_household",
                            flag_value=True,
                        )
                    )
                tokens = manager.issue(now)
                setup.add(
                    Session(
                        id=uuid4(),
                        user_id=viewer.id,
                        tenant_id=tenant_id,
                        community_id=community_id,
                        access_token_hash=manager.hash_token(tokens.access_token),
                        refresh_token_hash=manager.hash_token(tokens.refresh_token),
                        status="active",
                        issued_at=tokens.issued_at,
                        expires_at=tokens.expires_at,
                        refresh_expires_at=tokens.refresh_expires_at,
                    )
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
                viewer_headers = {
                    "Authorization": f"Bearer {tokens.access_token.get_secret_value()}"
                }
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    pet = await client.get(
                        "/api/v1/statistics/room-features/pet/rooms",
                        headers=viewer_headers,
                    )
                    assert pet.status_code == 200
                    assert [item["room_id"] for item in pet.json()["data"]["items"]] == [
                        str(building_a_room.id)
                    ]
                    care = await client.get(
                        "/api/v1/statistics/room-groups/care_households/rooms",
                        headers=viewer_headers,
                        params={"year": now.year},
                    )
                    assert care.status_code == 200
                    assert [item["room_id"] for item in care.json()["data"]["items"]] == [
                        str(building_a_room.id)
                    ]
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
