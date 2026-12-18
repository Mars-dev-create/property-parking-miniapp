from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.buildings.schemas import BuildingPlanInput
from app.domains.buildings.service import (
    build_building_preview,
    generate_units_and_rooms,
)
from app.models.buildings import Building, BuildingFloor, BuildingUnit, Room


@dataclass(frozen=True)
class PersistedBuilding:
    building_id: UUID
    name: str
    unit_count: int
    floor_count: int
    room_count: int
    special_floor_count: int


def building_generation_config(payload: BuildingPlanInput) -> dict[str, object]:
    return {
        "version": 2,
        "mode": "rules",
        "start_floor": payload.start_floor,
        "highest_floor": payload.highest_floor,
        "default_rooms_per_floor": payload.default_rooms_per_floor,
        "numbering_style": payload.numbering_style,
        "skipped_floors": payload.skipped_floors,
        "excluded_room_numbers": payload.excluded_room_numbers,
        "units": [unit.model_dump(mode="json") for unit in payload.units],
        "floor_overrides": [
            override.model_dump(mode="json") for override in payload.floor_overrides
        ],
    }


async def persist_generated_building(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    community_id: UUID,
    payload: BuildingPlanInput,
    building_id: UUID | None = None,
) -> PersistedBuilding:
    """Persist a validated building plan into the caller's open transaction."""

    generated_units = generate_units_and_rooms(payload)
    preview = build_building_preview(payload)
    resolved_building_id = building_id or uuid4()
    session.add(
        Building(
            id=resolved_building_id,
            tenant_id=tenant_id,
            community_id=community_id,
            name=payload.name,
            unit_count=len(payload.units),
            start_floor=payload.start_floor,
            highest_floor=payload.highest_floor,
            rooms_per_floor=payload.default_rooms_per_floor,
            generation_config=building_generation_config(payload),
            status="active",
        )
    )
    await session.flush()

    generated_unit_rows: list[tuple[object, UUID]] = []
    for generated_unit in generated_units:
        unit_id = uuid4()
        session.add(
            BuildingUnit(
                id=unit_id,
                tenant_id=tenant_id,
                community_id=community_id,
                building_id=resolved_building_id,
                unit_no=generated_unit.unit_no,
                name=generated_unit.name,
                sort_order=generated_unit.unit_no,
                status="active",
            )
        )
        generated_unit_rows.append((generated_unit, unit_id))
    await session.flush()

    for generated_unit, unit_id in generated_unit_rows:
        session.add_all(
            [
                BuildingFloor(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_id=resolved_building_id,
                    unit_id=unit_id,
                    floor_no=floor.floor_no,
                    floor_label=floor.floor_label,
                    usage=floor.usage,
                    sort_order=index,
                    status="active",
                )
                for index, floor in enumerate(generated_unit.floors, start=1)
            ]
        )
        session.add_all(
            [
                Room(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_id=resolved_building_id,
                    unit_id=unit_id,
                    floor_no=room.floor_no,
                    room_no=room.room_no,
                    display_name=room.display_name,
                    position_order=room.position_order,
                    status="active",
                )
                for room in generated_unit.rooms
            ]
        )
    await session.flush()

    return PersistedBuilding(
        building_id=resolved_building_id,
        name=payload.name,
        unit_count=len(payload.units),
        floor_count=len(generated_units[0].floors) if generated_units else 0,
        room_count=sum(len(unit.rooms) for unit in generated_units),
        special_floor_count=preview.special_floor_count,
    )
