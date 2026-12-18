from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

RoomFeatureCode = Literal[
    "elderly",
    "child",
    "disabled",
    "party_member",
    "low_income_household",
    "pet",
    "pet_cat",
    "pet_dog",
    "pet_other",
    "for_sale",
    "vehicle",
]
RoomFeatureGroup = Literal["people", "pets", "household"]
RoomFeatureValueKind = Literal["quantity", "flag"]


@dataclass(frozen=True)
class RoomFeatureDefinition:
    code: RoomFeatureCode
    label: str
    group: RoomFeatureGroup
    value_kind: RoomFeatureValueKind
    unit: str | None
    definition: str
    display_order: int
    grid_visible: bool = True


ROOM_FEATURE_CATALOG: tuple[RoomFeatureDefinition, ...] = (
    RoomFeatureDefinition(
        code="elderly",
        label="老人",
        group="people",
        value_kind="quantity",
        unit="人",
        definition="当前实际居住人员中年龄 60 岁及以上的人数。",
        display_order=10,
    ),
    RoomFeatureDefinition(
        code="child",
        label="儿童",
        group="people",
        value_kind="quantity",
        unit="人",
        definition="当前实际居住人员中年龄未满 14 岁的人数。",
        display_order=20,
    ),
    RoomFeatureDefinition(
        code="disabled",
        label="残障人士",
        group="people",
        value_kind="quantity",
        unit="人",
        definition="当前实际居住人员中已确认的残障人士人数。",
        display_order=30,
    ),
    RoomFeatureDefinition(
        code="party_member",
        label="党员",
        group="people",
        value_kind="quantity",
        unit="人",
        definition="当前实际居住人员中的党员人数。",
        display_order=40,
    ),
    RoomFeatureDefinition(
        code="pet",
        label="宠物（待补种类）",
        group="pets",
        value_kind="flag",
        unit=None,
        definition="当前已知该户饲养宠物，但尚未登记宠物种类与数量。",
        display_order=45,
        grid_visible=False,
    ),
    RoomFeatureDefinition(
        code="pet_dog",
        label="狗",
        group="pets",
        value_kind="quantity",
        unit="只",
        definition="当前户号实际饲养的犬只数量。",
        display_order=50,
    ),
    RoomFeatureDefinition(
        code="pet_cat",
        label="猫",
        group="pets",
        value_kind="quantity",
        unit="只",
        definition="当前户号实际饲养的猫数量。",
        display_order=60,
    ),
    RoomFeatureDefinition(
        code="pet_other",
        label="其他宠物",
        group="pets",
        value_kind="quantity",
        unit="只",
        definition="除猫、狗之外的其他宠物数量。",
        display_order=70,
    ),
    RoomFeatureDefinition(
        code="low_income_household",
        label="低保家庭",
        group="household",
        value_kind="flag",
        unit=None,
        definition="当前户号是否已确认属于低保家庭。",
        display_order=80,
    ),
    RoomFeatureDefinition(
        code="for_sale",
        label="在售",
        group="household",
        value_kind="flag",
        unit=None,
        definition="当前户号已知处于对外出售状态。",
        display_order=90,
    ),
    RoomFeatureDefinition(
        code="vehicle",
        label="车辆（待补档案）",
        group="household",
        value_kind="flag",
        unit=None,
        definition="当前已知该户有车辆，但尚未登记车辆具体资料。",
        display_order=100,
        grid_visible=False,
    ),
)

ROOM_FEATURE_BY_CODE = {item.code: item for item in ROOM_FEATURE_CATALOG}
ROOM_FEATURE_CODES = frozenset(ROOM_FEATURE_BY_CODE)
QUANTITY_FEATURE_CODES = frozenset(
    item.code for item in ROOM_FEATURE_CATALOG if item.value_kind == "quantity"
)


def room_feature_definition(code: str) -> RoomFeatureDefinition:
    try:
        return ROOM_FEATURE_BY_CODE[code]  # type: ignore[index]
    except KeyError as error:
        raise ValueError(f"unsupported room feature code: {code}") from error


__all__ = [
    "QUANTITY_FEATURE_CODES",
    "ROOM_FEATURE_BY_CODE",
    "ROOM_FEATURE_CATALOG",
    "ROOM_FEATURE_CODES",
    "RoomFeatureCode",
    "RoomFeatureDefinition",
    "RoomFeatureGroup",
    "RoomFeatureValueKind",
    "room_feature_definition",
]
