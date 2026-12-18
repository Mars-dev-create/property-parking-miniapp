from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import false, or_, true


def _uuid_set(values: object) -> frozenset[UUID]:
    if not isinstance(values, list):
        return frozenset()
    parsed: set[UUID] = set()
    for value in values:
        try:
            parsed.add(UUID(str(value)))
        except (TypeError, ValueError, AttributeError):
            continue
    return frozenset(parsed)


@dataclass(frozen=True)
class ResourceScope:
    """The resource union granted to one permission in the active community."""

    all_resources: bool = False
    building_ids: frozenset[UUID] = frozenset()
    shop_building_ids: frozenset[UUID] = frozenset()
    room_ids: frozenset[UUID] = frozenset()
    room_building_ids: frozenset[UUID] = frozenset()
    shop_ids: frozenset[UUID] = frozenset()
    parking_ledger_ids: frozenset[UUID] = frozenset()

    @classmethod
    def none(cls) -> ResourceScope:
        return cls()

    @classmethod
    def all(cls) -> ResourceScope:
        return cls(all_resources=True)

    @classmethod
    def from_membership(
        cls,
        *,
        data_scope_type: str,
        data_scope_json: dict[str, object],
        self_room_ids: set[UUID] | frozenset[UUID] = frozenset(),
        team_scope: ResourceScope | None = None,
    ) -> ResourceScope:
        if data_scope_type in {"TENANT_ALL", "COMMUNITY_SET"}:
            return cls.all()
        if data_scope_type == "BUILDING_SET":
            building_ids = _uuid_set(data_scope_json.get("building_ids"))
            return cls(building_ids=building_ids, shop_building_ids=building_ids)
        if data_scope_type == "SELF":
            return cls(room_ids=frozenset(self_room_ids))
        if data_scope_type == "TEAM_SET":
            return team_scope or cls.none()
        return cls.none()

    def merge(self, other: ResourceScope) -> ResourceScope:
        if self.all_resources or other.all_resources:
            return ResourceScope.all()
        return ResourceScope(
            building_ids=self.building_ids | other.building_ids,
            shop_building_ids=self.shop_building_ids | other.shop_building_ids,
            room_ids=self.room_ids | other.room_ids,
            room_building_ids=self.room_building_ids | other.room_building_ids,
            shop_ids=self.shop_ids | other.shop_ids,
            parking_ledger_ids=self.parking_ledger_ids | other.parking_ledger_ids,
        )

    def with_room_buildings(self, building_ids: frozenset[UUID]) -> ResourceScope:
        if self.all_resources:
            return self
        return ResourceScope(
            building_ids=self.building_ids,
            shop_building_ids=self.shop_building_ids,
            room_ids=self.room_ids,
            room_building_ids=building_ids,
            shop_ids=self.shop_ids,
            parking_ledger_ids=self.parking_ledger_ids,
        )

    @property
    def visible_building_ids(self) -> frozenset[UUID]:
        return self.building_ids | self.room_building_ids

    @property
    def is_empty(self) -> bool:
        return (
            not self.all_resources
            and not self.building_ids
            and not self.shop_building_ids
            and not self.room_ids
            and not self.shop_ids
            and not self.parking_ledger_ids
        )

    def allows_building(self, building_id: UUID, *, require_full: bool = False) -> bool:
        if self.all_resources:
            return True
        if require_full:
            return building_id in self.building_ids
        return building_id in self.visible_building_ids

    def allows_room(self, *, building_id: UUID, room_id: UUID) -> bool:
        return self.all_resources or building_id in self.building_ids or room_id in self.room_ids

    def allows_shop(self, *, shop_id: UUID, building_id: UUID | None) -> bool:
        return (
            self.all_resources
            or shop_id in self.shop_ids
            or (building_id is not None and building_id in self.shop_building_ids)
        )

    def allows_parking_ledger(self, ledger_id: UUID) -> bool:
        return self.all_resources or ledger_id in self.parking_ledger_ids


def building_scope_condition(
    scope: ResourceScope,
    building_column: Any,
    *,
    require_full: bool = False,
):
    if scope.all_resources:
        return true()
    allowed = scope.building_ids if require_full else scope.visible_building_ids
    if not allowed:
        return false()
    return building_column.in_(allowed)


def room_scope_condition(scope: ResourceScope, building_column: Any, room_column: Any):
    if scope.all_resources:
        return true()
    conditions = []
    if scope.building_ids:
        conditions.append(building_column.in_(scope.building_ids))
    if scope.room_ids:
        conditions.append(room_column.in_(scope.room_ids))
    if not conditions:
        return false()
    return or_(*conditions)


def shop_scope_condition(
    scope: ResourceScope,
    *,
    shop_column: Any,
    building_column: Any,
):
    if scope.all_resources:
        return true()
    conditions = []
    if scope.shop_ids:
        conditions.append(shop_column.in_(scope.shop_ids))
    if scope.shop_building_ids:
        conditions.append(building_column.in_(scope.shop_building_ids))
    if not conditions:
        return false()
    return or_(*conditions)


def parking_ledger_scope_condition(scope: ResourceScope, ledger_column: Any):
    if scope.all_resources:
        return true()
    if not scope.parking_ledger_ids:
        return false()
    return ledger_column.in_(scope.parking_ledger_ids)
