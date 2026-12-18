from uuid import UUID

from sqlalchemy import column
from sqlalchemy.dialects import postgresql

from app.domains.organization.resource_scope import (
    ResourceScope,
    room_scope_condition,
    shop_scope_condition,
)

BUILDING_A = UUID("11111111-1111-4111-8111-111111111111")
BUILDING_B = UUID("22222222-2222-4222-8222-222222222222")
ROOM_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
ROOM_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
SHOP_A = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
SHOP_B = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")


def test_resource_scope_merges_full_buildings_and_self_rooms() -> None:
    building_scope = ResourceScope.from_membership(
        data_scope_type="BUILDING_SET",
        data_scope_json={"building_ids": [str(BUILDING_A), "invalid"]},
    )
    self_scope = ResourceScope.from_membership(
        data_scope_type="SELF",
        data_scope_json={"room_ids": [str(ROOM_B)]},
        self_room_ids={ROOM_B},
    ).with_room_buildings(frozenset({BUILDING_B}))

    merged = building_scope.merge(self_scope)

    assert merged.allows_building(BUILDING_A, require_full=True)
    assert merged.allows_building(BUILDING_B)
    assert not merged.allows_building(BUILDING_B, require_full=True)
    assert merged.allows_room(building_id=BUILDING_A, room_id=ROOM_A)
    assert merged.allows_room(building_id=BUILDING_B, room_id=ROOM_B)
    assert merged.allows_shop(shop_id=SHOP_A, building_id=BUILDING_A)
    assert not merged.allows_shop(shop_id=SHOP_B, building_id=BUILDING_B)


def test_team_set_is_empty_and_community_scope_is_all() -> None:
    assert ResourceScope.from_membership(data_scope_type="TEAM_SET", data_scope_json={}).is_empty
    assert ResourceScope.from_membership(
        data_scope_type="COMMUNITY_SET", data_scope_json={}
    ).all_resources


def test_self_scope_ignores_client_room_ids() -> None:
    scope = ResourceScope.from_membership(
        data_scope_type="SELF",
        data_scope_json={"room_ids": [str(ROOM_A)]},
        self_room_ids={ROOM_B},
    )

    assert not scope.allows_room(building_id=BUILDING_A, room_id=ROOM_A)
    assert scope.allows_room(building_id=BUILDING_B, room_id=ROOM_B)


def test_team_scope_keeps_buildings_and_shops_as_independent_asset_mappings() -> None:
    scope = ResourceScope(
        building_ids=frozenset({BUILDING_A}),
        shop_ids=frozenset({SHOP_A}),
    )

    assert scope.allows_building(BUILDING_A)
    assert scope.allows_shop(shop_id=SHOP_A, building_id=BUILDING_A)
    assert not scope.allows_shop(shop_id=SHOP_B, building_id=BUILDING_A)

    room_sql = str(
        room_scope_condition(scope, column("room_building_id"), column("room_id")).compile(
            dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
        )
    )
    shop_sql = str(
        shop_scope_condition(
            scope,
            shop_column=column("shop_id"),
            building_column=column("shop_building_id"),
        ).compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
    )
    assert str(BUILDING_A) in room_sql
    assert str(BUILDING_A) not in shop_sql
    assert str(SHOP_A) in shop_sql
