from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from app.domains.buildings.floors import (  # noqa: F401  (re-exported for callers)
    floor_label,
    floor_sort_key,
    is_numeric_floor,
    normalize_floor_no,
    room_display_name,
)
from app.domains.buildings.schemas import (
    BuildingGenerationData,
    BuildingPlanInput,
    BuildingPreviewData,
    BuildingUnitInput,
    CreateBuildingRequest,
    CreateRoomCommunicationLogRequest,
    FloorOverrideInput,
    FloorUsage,
    NumberingStyle,
    PreviewFloorData,
    PreviewRoomData,
    PreviewUnitData,
    _normalize_room_number,
)

MAX_GENERATED_SPACES = 10_000


class BuildingStateConflictError(RuntimeError):
    pass


class BuildingPreviewConflictError(RuntimeError):
    pass


class BuildingGenerationLimitError(RuntimeError):
    pass


class ManualRoomNumberError(RuntimeError):
    pass


class UnitLimitError(RuntimeError):
    pass


class UnitNameConflictError(RuntimeError):
    pass


class AdditionalUnitEmptyError(RuntimeError):
    pass


class BuildingGenerationUnavailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class GeneratedRoom:
    floor_no: str
    room_no: str
    display_name: str
    position_order: int


@dataclass(frozen=True)
class GeneratedFloor:
    floor_no: str
    floor_label: str
    usage: FloorUsage
    rooms: tuple[GeneratedRoom, ...]


@dataclass(frozen=True)
class GeneratedUnit:
    unit_no: int
    name: str
    floors: tuple[GeneratedFloor, ...]

    @property
    def rooms(self) -> tuple[GeneratedRoom, ...]:
        return tuple(room for floor in self.floors for room in floor.rooms)


FLOOR_NO_PATTERN = re.compile(r"^-?(?:[0-9]{1,3}|[A-Z][0-9A-Z]{0,3})$")


def iter_floor_numbers(start_floor: int, highest_floor: int) -> list[int]:
    return [floor for floor in range(start_floor, highest_floor + 1) if floor != 0]


def _exclusion_keys(value: str) -> set[str]:
    normalized = value.upper()
    keys = {normalized}
    canonical = re.sub(r"[^0-9A-Z]", "", normalized)
    if canonical:
        keys.add(canonical)
    return keys


def _exclusion_index(values: list[str]) -> dict[str, set[str]]:
    index: dict[str, set[str]] = {}
    for value in values:
        for key in _exclusion_keys(value):
            index.setdefault(key, set()).add(value)
    return index


def generated_room_number(
    *,
    floor_no: int,
    position: int,
    rooms_per_floor: int,
    numbering_style: NumberingStyle,
) -> str:
    width = max(2, len(str(rooms_per_floor)))
    suffix = f"{position:0{width}d}"
    label = floor_label(floor_no)
    if numbering_style == "floor_sequence":
        return f"{label}{suffix}"
    return suffix


def _matching_override(
    overrides: list[FloorOverrideInput],
    *,
    unit_no: int,
    floor_no: int | str,
) -> FloorOverrideInput | None:
    # 生成器内部仍按数字楼层遍历；这里容忍传入字符串形态，
    # 非数字楼层（J、3A、夹层）不会命中任何数值区间覆盖规则。
    if not is_numeric_floor(str(floor_no)):
        return None
    number = int(floor_no)
    unit_match: FloorOverrideInput | None = None
    global_match: FloorOverrideInput | None = None
    for override in overrides:
        if not override.start_floor <= number <= override.end_floor:
            continue
        if override.unit_no == unit_no:
            unit_match = override
        elif override.unit_no is None:
            global_match = override
    return unit_match or global_match


def _generated_floor(
    payload: BuildingPlanInput,
    *,
    unit_no: int,
    floor_no: int,
    unit_default_rooms: int,
    exclusion_index: dict[str, set[str]],
    matched_exclusions: set[str],
) -> GeneratedFloor:
    override = _matching_override(
        payload.floor_overrides,
        unit_no=unit_no,
        floor_no=floor_no,
    )
    usage: FloorUsage = override.usage if override is not None else "residential"
    numbering_style = (
        override.numbering_style
        if override is not None and override.numbering_style is not None
        else payload.numbering_style
    )
    if override is not None and override.room_numbers:
        room_numbers = list(override.room_numbers)
    else:
        rooms_per_floor = (
            override.rooms_per_floor
            if override is not None and override.rooms_per_floor is not None
            else unit_default_rooms
        )
        room_numbers = [
            generated_room_number(
                floor_no=floor_no,
                position=position,
                rooms_per_floor=rooms_per_floor,
                numbering_style=numbering_style,
            )
            for position in range(1, rooms_per_floor + 1)
        ]
    if usage == "refuge":
        room_numbers = []

    def is_excluded(room_number: str) -> bool:
        display_number = room_display_name(floor_no, room_number)
        keys = _exclusion_keys(room_number) | _exclusion_keys(display_number)
        matched = {token for key in keys for token in exclusion_index.get(key, ())}
        if not matched:
            return False
        matched_exclusions.update(matched)
        return True

    rooms = tuple(
        GeneratedRoom(
            floor_no=str(floor_no),
            room_no=room_no,
            display_name=room_display_name(floor_no, room_no),
            position_order=position,
        )
        for position, room_no in enumerate(
            [number for number in room_numbers if not is_excluded(number)],
            start=1,
        )
    )
    return GeneratedFloor(
        floor_no=str(floor_no),
        floor_label=floor_label(floor_no),
        usage=usage,
        rooms=rooms,
    )


def generate_units_and_rooms(
    payload: BuildingPlanInput,
    *,
    matched_exclusions: set[str] | None = None,
) -> tuple[GeneratedUnit, ...]:
    skipped = set(payload.skipped_floors)
    floors = [floor for floor in payload.floor_numbers() if floor not in skipped]
    units: list[GeneratedUnit] = []
    generated_space_count = 0
    exclusion_index = _exclusion_index(payload.excluded_room_numbers)
    matched = matched_exclusions if matched_exclusions is not None else set()
    for unit in payload.units:
        unit_default_rooms = unit.default_rooms_per_floor or payload.default_rooms_per_floor
        generated_floors = tuple(
            _generated_floor(
                payload,
                unit_no=unit.unit_no,
                floor_no=floor_no,
                unit_default_rooms=unit_default_rooms,
                exclusion_index=exclusion_index,
                matched_exclusions=matched,
            )
            for floor_no in floors
        )
        generated_space_count += sum(len(floor.rooms) for floor in generated_floors)
        if generated_space_count > MAX_GENERATED_SPACES:
            raise BuildingGenerationLimitError(
                f"building generation exceeds {MAX_GENERATED_SPACES} spaces"
            )
        units.append(
            GeneratedUnit(
                unit_no=unit.unit_no,
                name=unit.name,
                floors=generated_floors,
            )
        )
    if generated_space_count < 1:
        raise BuildingGenerationLimitError("building generation must create at least one space")
    return tuple(units)


def normalize_manual_room_number(floor_no: int, room_no: str) -> str:
    """Store only the suffix so display stays `{floor}-{suffix}`."""

    if floor_no == 0:
        raise ManualRoomNumberError("floor zero is not supported")
    try:
        normalized = _normalize_room_number(room_no)
    except ValueError as error:
        raise ManualRoomNumberError("room number must not be blank") from error
    prefix = f"{floor_label(floor_no)}-"
    if normalized.startswith(prefix):
        normalized = normalized[len(prefix) :]
    if not normalized or len(normalized) > 16:
        raise ManualRoomNumberError("room number must contain 1 to 16 characters")
    return normalized


@dataclass(frozen=True)
class AdditionalUnitPlan:
    unit_no: int
    name: str
    generated: GeneratedUnit
    generation_config: dict[str, Any]


def plan_additional_unit(
    *,
    building_name: str,
    start_floor: int,
    highest_floor: int,
    rooms_per_floor: int,
    generation_config: dict[str, Any],
    existing_units: list[tuple[int, str]],
    name: str,
) -> AdditionalUnitPlan:
    """Append one unit that follows the building's stored generation rules."""

    if not existing_units:
        raise BuildingGenerationUnavailableError("building has no units to extend")
    try:
        stored = BuildingGenerationData.model_validate(generation_config)
        requested = BuildingUnitInput(unit_no=1, name=name)
    except ValidationError as error:
        raise BuildingGenerationUnavailableError(
            "building generation config is unusable"
        ) from error
    next_no = max(unit_no for unit_no, _unit_name in existing_units) + 1
    if len(existing_units) >= 99 or next_no > 99:
        raise UnitLimitError("building already has 99 units")
    if any(unit_name == requested.name for _unit_no, unit_name in existing_units):
        raise UnitNameConflictError("unit name already exists in building")
    stored_by_no = {unit.unit_no: unit for unit in stored.units}
    plan_units = [
        BuildingUnitInput(
            unit_no=unit_no,
            name=unit_name,
            default_rooms_per_floor=(
                stored_by_no[unit_no].default_rooms_per_floor if unit_no in stored_by_no else None
            ),
        )
        for unit_no, unit_name in sorted(existing_units)
    ]
    plan_units.append(
        BuildingUnitInput(unit_no=next_no, name=requested.name),
    )
    try:
        plan = BuildingPlanInput(
            name=building_name,
            start_floor=start_floor,
            highest_floor=highest_floor,
            default_rooms_per_floor=rooms_per_floor,
            numbering_style=stored.numbering_style,
            skipped_floors=list(stored.skipped_floors),
            excluded_room_numbers=list(stored.excluded_room_numbers),
            units=plan_units,
            floor_overrides=list(stored.floor_overrides),
        )
    except ValidationError as error:
        raise BuildingGenerationUnavailableError(
            "building generation config is unusable"
        ) from error
    generated_units = generate_units_and_rooms(plan)
    generated = generated_units[-1]
    if generated.unit_no != next_no or not generated.rooms:
        raise AdditionalUnitEmptyError("additional unit would not create any rooms")
    config = plan.model_dump(mode="json")
    config["version"] = 2
    config["mode"] = "rules"
    return AdditionalUnitPlan(
        unit_no=next_no,
        name=requested.name,
        generated=generated,
        generation_config=config,
    )


def renamed_generation_config(
    generation_config: dict[str, Any],
    *,
    unit_no: int,
    name: str,
) -> dict[str, Any]:
    config = json.loads(json.dumps(generation_config))
    units = config.get("units")
    if isinstance(units, list):
        for unit in units:
            if isinstance(unit, dict) and unit.get("unit_no") == unit_no:
                unit["name"] = name
    return config


def build_preview_fingerprint(payload: BuildingPlanInput) -> str:
    plan = BuildingPlanInput.model_validate(
        payload.model_dump(include=set(BuildingPlanInput.model_fields))
    )
    canonical = json.dumps(
        {
            "request": plan.model_dump(mode="json"),
            "version": 2,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_building_preview(payload: BuildingPlanInput) -> BuildingPreviewData:
    matched_exclusions: set[str] = set()
    units = generate_units_and_rooms(payload, matched_exclusions=matched_exclusions)
    preview_units: list[PreviewUnitData] = []
    room_count = 0
    residential_room_count = 0
    non_residential_space_count = 0
    special_coordinates: set[tuple[int, int]] = set()
    for unit in units:
        preview_floors: list[PreviewFloorData] = []
        for floor in unit.floors:
            count = len(floor.rooms)
            room_count += count
            if floor.usage == "residential":
                residential_room_count += count
            else:
                non_residential_space_count += count
            if (
                floor.usage != "residential"
                or _matching_override(
                    payload.floor_overrides,
                    unit_no=unit.unit_no,
                    floor_no=floor.floor_no,
                )
                is not None
            ):
                special_coordinates.add((unit.unit_no, floor.floor_no))
            preview_floors.append(
                PreviewFloorData(
                    floor_no=floor.floor_no,
                    floor_label=floor.floor_label,
                    usage=floor.usage,
                    rooms=[
                        PreviewRoomData(room_no=room.room_no, display_name=room.display_name)
                        for room in floor.rooms
                    ],
                )
            )
        preview_units.append(
            PreviewUnitData(
                unit_no=unit.unit_no,
                name=unit.name,
                room_count=sum(len(floor.rooms) for floor in unit.floors),
                floors=preview_floors,
            )
        )
    effective_floor_count = len(
        [floor for floor in payload.floor_numbers() if floor not in set(payload.skipped_floors)]
    )
    warnings: list[str] = []
    refuge_floors = sorted(
        {floor.floor_no for unit in units for floor in unit.floors if floor.usage == "refuge"}
    )
    if refuge_floors:
        labels = "、".join(floor_label(floor_no) for floor_no in refuge_floors)
        warnings.append(f"避难层 {labels} 不生成户号")
    if payload.skipped_floors:
        labels = "、".join(floor_label(floor_no) for floor_no in payload.skipped_floors)
        warnings.append(f"剔除层 {labels} 不生成户号")
    unmatched = [
        value for value in payload.excluded_room_numbers if value not in matched_exclusions
    ]
    if unmatched:
        shown = "、".join(unmatched[:8])
        extra = f" 等 {len(unmatched)} 个" if len(unmatched) > 8 else ""
        warnings.append(f"这些房号没有对上，未剔除：{shown}{extra}")
    return BuildingPreviewData(
        preview_fingerprint=build_preview_fingerprint(payload),
        unit_count=len(units),
        floor_count=effective_floor_count,
        unit_floor_count=sum(len(unit.floors) for unit in units),
        room_count=room_count,
        residential_room_count=residential_room_count,
        non_residential_space_count=non_residential_space_count,
        special_floor_count=len(special_coordinates),
        units=preview_units,
        warnings=warnings,
    )


def assert_preview_fingerprint(payload: CreateBuildingRequest) -> None:
    expected = build_preview_fingerprint(payload)
    if payload.preview_fingerprint != expected:
        raise BuildingPreviewConflictError("building preview fingerprint no longer matches request")


def build_create_building_fingerprint(payload: CreateBuildingRequest) -> str:
    canonical = json.dumps(
        {
            "request": payload.model_dump(mode="json"),
            "version": 2,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_room_communication_fingerprint(payload: CreateRoomCommunicationLogRequest) -> str:
    """沟通记录新增的幂等指纹：内容或日期不同即视为不同请求。"""

    canonical = json.dumps(
        {
            "request": payload.model_dump(mode="json"),
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_room_communication_delete_fingerprint(*, room_id: UUID, log_id: UUID) -> str:
    """沟通记录软删的幂等指纹：只由目标记录决定，重复删除同一条视为同一请求。"""

    canonical = json.dumps(
        {
            "action": "room.communication.delete",
            "room_id": str(room_id),
            "log_id": str(log_id),
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_building_action_fingerprint(
    *,
    resource_id: UUID,
    action: str,
    payload: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "action": action,
            "resource_id": str(resource_id),
            "request": payload,
            "version": 2,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
