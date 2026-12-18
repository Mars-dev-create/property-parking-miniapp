import pytest
from pydantic import ValidationError

from app.domains.buildings.schemas import CreateBuildingRequest, PreviewBuildingRequest
from app.domains.buildings.service import (
    AdditionalUnitEmptyError,
    BuildingGenerationLimitError,
    BuildingPreviewConflictError,
    UnitLimitError,
    UnitNameConflictError,
    assert_preview_fingerprint,
    build_building_preview,
    build_preview_fingerprint,
    floor_label,
    generate_units_and_rooms,
    normalize_manual_room_number,
    plan_additional_unit,
    renamed_generation_config,
)


def standard_plan(**changes: object) -> dict[str, object]:
    return {
        "name": "1号楼",
        "start_floor": 1,
        "highest_floor": 10,
        "default_rooms_per_floor": 4,
        "numbering_style": "floor_dash_sequence",
        "skipped_floors": [],
        "units": [
            {"unit_no": 1, "name": "1单元"},
            {"unit_no": 2, "name": "2单元"},
        ],
        "floor_overrides": [],
        **changes,
    }


def test_generation_applies_global_and_unit_specific_floor_overrides() -> None:
    payload = PreviewBuildingRequest.model_validate(
        standard_plan(
            floor_overrides=[
                {
                    "start_floor": 1,
                    "end_floor": 2,
                    "usage": "commercial",
                    "rooms_per_floor": 2,
                },
                {
                    "start_floor": 10,
                    "end_floor": 10,
                    "usage": "refuge",
                    "rooms_per_floor": 0,
                },
                {
                    "unit_no": 2,
                    "start_floor": 5,
                    "end_floor": 5,
                    "usage": "residential",
                    "room_numbers": ["A", "B", "C"],
                },
            ]
        )
    )

    preview = build_building_preview(payload)
    units = generate_units_and_rooms(payload)

    assert preview.unit_count == 2
    assert preview.floor_count == 10
    assert preview.room_count == 63
    assert preview.special_floor_count == 7
    assert [room.room_no for room in units[1].floors[4].rooms] == ["A", "B", "C"]
    assert units[0].floors[-1].usage == "refuge"
    assert units[0].floors[-1].rooms == ()


def test_generation_supports_basements_skipped_floors_and_unit_defaults() -> None:
    payload = PreviewBuildingRequest.model_validate(
        standard_plan(
            start_floor=-2,
            highest_floor=3,
            skipped_floors=[2],
            units=[
                {"unit_no": 1, "name": "东塔"},
                {"unit_no": 2, "name": "西塔", "default_rooms_per_floor": 2},
            ],
            floor_overrides=[],
        )
    )

    units = generate_units_and_rooms(payload)
    preview = build_building_preview(payload)

    assert [floor.floor_no for floor in units[0].floors] == ["-2", "-1", "1", "3"]
    assert [floor_label(floor.floor_no) for floor in units[0].floors] == ["B2", "B1", "1", "3"]
    assert [len(unit.rooms) for unit in units] == [16, 8]
    assert preview.floor_count == 4
    assert units[0].floors[0].rooms[0].display_name == "B2-01"


def test_generation_excludes_visible_room_numbers_across_units() -> None:
    payload = PreviewBuildingRequest.model_validate(
        standard_plan(
            highest_floor=2,
            excluded_room_numbers=["101", "202"],
        )
    )

    units = generate_units_and_rooms(payload)

    assert [[room.display_name for room in floor.rooms] for floor in units[0].floors] == [
        ["1-02", "1-03", "1-04"],
        ["2-01", "2-03", "2-04"],
    ]
    assert [len(unit.rooms) for unit in units] == [6, 6]


def test_generation_matches_visible_room_numbers_and_reports_adjustments() -> None:
    payload = PreviewBuildingRequest.model_validate(
        standard_plan(
            highest_floor=3,
            skipped_floors=[2],
            excluded_room_numbers=["1-01", "9-01"],
            floor_overrides=[
                {
                    "start_floor": 1,
                    "end_floor": 1,
                    "usage": "refuge",
                    "rooms_per_floor": 0,
                }
            ],
        )
    )
    displayed = generate_units_and_rooms(
        PreviewBuildingRequest.model_validate(
            standard_plan(highest_floor=1, excluded_room_numbers=["1-01"])
        )
    )
    canonical = generate_units_and_rooms(
        PreviewBuildingRequest.model_validate(
            standard_plan(highest_floor=1, excluded_room_numbers=["101"])
        )
    )

    assert [room.display_name for room in displayed[0].floors[0].rooms] == [
        "1-02",
        "1-03",
        "1-04",
    ]
    assert [room.display_name for room in canonical[0].floors[0].rooms] == [
        room.display_name for room in displayed[0].floors[0].rooms
    ]

    preview = build_building_preview(payload)

    assert preview.warnings == [
        "避难层 1 不生成户号",
        "剔除层 2 不生成户号",
        "这些房号没有对上，未剔除：1-01、9-01",
    ]


def test_preview_fingerprint_ignores_create_only_fields_and_detects_changes() -> None:
    plan = PreviewBuildingRequest.model_validate(standard_plan())
    fingerprint = build_preview_fingerprint(plan)
    create = CreateBuildingRequest.model_validate(
        {**plan.model_dump(mode="json"), "preview_fingerprint": fingerprint}
    )

    assert_preview_fingerprint(create)
    changed = create.model_copy(update={"default_rooms_per_floor": 3})
    with pytest.raises(BuildingPreviewConflictError):
        assert_preview_fingerprint(changed)


def test_create_requires_preview_fingerprint() -> None:
    with pytest.raises(ValidationError):
        CreateBuildingRequest.model_validate(standard_plan())


@pytest.mark.parametrize(
    "change",
    [
        {"start_floor": 0},
        {"skipped_floors": [11]},
        {"units": [{"unit_no": 2, "name": "2单元"}]},
        {
            "floor_overrides": [
                {"start_floor": 3, "end_floor": 5, "rooms_per_floor": 2},
                {"start_floor": 5, "end_floor": 6, "rooms_per_floor": 3},
            ]
        },
        {
            "floor_overrides": [
                {"start_floor": 4, "end_floor": 4, "rooms_per_floor": 2},
            ],
            "skipped_floors": [4],
        },
        {
            "floor_overrides": [
                {
                    "start_floor": 4,
                    "end_floor": 4,
                    "rooms_per_floor": 2,
                    "room_numbers": ["A"],
                }
            ]
        },
    ],
)
def test_generation_rejects_invalid_rule_configuration(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        PreviewBuildingRequest.model_validate(standard_plan(**change))


def test_manual_room_number_keeps_only_the_suffix() -> None:
    assert normalize_manual_room_number(1, "05") == "05"
    assert normalize_manual_room_number(1, "1-05") == "05"
    assert normalize_manual_room_number(-1, "b1-02") == "02"


def test_additional_unit_follows_stored_rules_and_keeps_old_units() -> None:
    empty_new_unit = PreviewBuildingRequest.model_validate(
        standard_plan(
            highest_floor=1,
            default_rooms_per_floor=1,
            excluded_room_numbers=["101"],
            units=[{"unit_no": 1, "name": "1单元"}],
            floor_overrides=[
                {
                    "unit_no": 1,
                    "start_floor": 1,
                    "end_floor": 1,
                    "room_numbers": ["A"],
                }
            ],
        )
    )
    with pytest.raises(AdditionalUnitEmptyError):
        plan_additional_unit(
            building_name=empty_new_unit.name,
            start_floor=empty_new_unit.start_floor,
            highest_floor=empty_new_unit.highest_floor,
            rooms_per_floor=empty_new_unit.default_rooms_per_floor,
            generation_config={
                "version": 2,
                "mode": "rules",
                **empty_new_unit.model_dump(mode="json", exclude={"name"}),
            },
            existing_units=[(1, "1单元")],
            name="东单元",
        )

    usable = PreviewBuildingRequest.model_validate(
        standard_plan(
            highest_floor=2,
            default_rooms_per_floor=2,
            skipped_floors=[2],
            excluded_room_numbers=["101"],
        )
    )
    plan = plan_additional_unit(
        building_name=usable.name,
        start_floor=usable.start_floor,
        highest_floor=usable.highest_floor,
        rooms_per_floor=usable.default_rooms_per_floor,
        generation_config={
            "version": 2,
            "mode": "rules",
            **usable.model_dump(mode="json", exclude={"name"}),
        },
        existing_units=[(1, "1单元"), (2, "2单元")],
        name="  东单元  ",
    )
    assert plan.unit_no == 3
    assert plan.name == "东单元"
    assert [room.display_name for room in plan.generated.rooms] == ["1-02"]
    assert plan.generation_config["units"][-1] == {
        "unit_no": 3,
        "name": "东单元",
        "default_rooms_per_floor": None,
    }
    renamed = renamed_generation_config(plan.generation_config, unit_no=3, name="西单元")
    assert renamed["units"][-1]["name"] == "西单元"
    assert plan.generation_config["units"][-1]["name"] == "东单元"


def test_additional_unit_rejects_duplicate_names_and_the_unit_limit() -> None:
    payload = PreviewBuildingRequest.model_validate(standard_plan(highest_floor=1))
    config = {
        "version": 2,
        "mode": "rules",
        **payload.model_dump(mode="json", exclude={"name"}),
    }
    with pytest.raises(UnitNameConflictError):
        plan_additional_unit(
            building_name=payload.name,
            start_floor=payload.start_floor,
            highest_floor=payload.highest_floor,
            rooms_per_floor=payload.default_rooms_per_floor,
            generation_config=config,
            existing_units=[(1, "1单元"), (2, "2单元")],
            name="1单元",
        )
    with pytest.raises(UnitLimitError):
        plan_additional_unit(
            building_name=payload.name,
            start_floor=payload.start_floor,
            highest_floor=payload.highest_floor,
            rooms_per_floor=payload.default_rooms_per_floor,
            generation_config=config,
            existing_units=[(index, f"{index}单元") for index in range(1, 100)],
            name="新单元",
        )


def test_generation_rejects_more_than_ten_thousand_spaces() -> None:
    payload = PreviewBuildingRequest.model_validate(
        standard_plan(
            highest_floor=200,
            default_rooms_per_floor=50,
            units=[
                {"unit_no": 1, "name": "1单元"},
                {"unit_no": 2, "name": "2单元"},
            ],
        )
    )
    with pytest.raises(BuildingGenerationLimitError):
        build_building_preview(payload)
