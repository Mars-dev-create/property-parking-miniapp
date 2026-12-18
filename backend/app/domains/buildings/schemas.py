from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.domains.buildings.floors import is_numeric_floor, normalize_floor_no
from app.domains.room_features.schemas import RoomFeatureGridSummaryItem


def _numeric_floor_as_int(value: str | int) -> int | str:
    """输出用：纯数字楼层转 int，字母/中文楼层原样返回字符串。

    旧版小程序把 floor_no 当 number 用（Map 键 + 数值遍历），收到 "1" 会导致
    整片户号网格查不到楼层而显示为空。这里让服务端对纯数字楼层继续输出数字，
    新旧客户端都能正常工作。
    """
    text = str(value)
    if is_numeric_floor(text):
        return int(text)
    return text


# 楼层号输出类型：纯数字 -> int，其他 -> str。
FloorNoOut = Annotated[str | int, AfterValidator(_numeric_floor_as_int)]

BuildingStatus = Literal["active"]
FloorUsage = Literal[
    "residential",
    "commercial",
    "refuge",
    "equipment",
    "lobby",
    "other",
]
NumberingStyle = Literal["floor_dash_sequence", "floor_sequence"]
LivingStatus = Literal[
    "unknown",
    "long_stay",
    "vacation",
    "rented",
    "awaiting_rental",
    "vacant",
    "delivered",
    "undelivered",
    "renovating",
]
UsagePurpose = Literal["unknown", "self_use", "investment", "tenant_use"]
CustomerType = Literal["A", "B", "C", "D"]
RoomOwnerRegistrationStatus = Literal["registered", "not_registered"]
RoomBillingStatus = Literal[
    "not_created",
    "unpaid",
    "partially_paid",
    "overdue",
    "paid",
]


def _normalize_room_number(value: str) -> str:
    normalized = re.sub(r"\s+", "", value.strip()).upper()
    if not normalized:
        raise ValueError("room number must not be blank")
    return normalized


class BuildingUnitInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    unit_no: int = Field(ge=1, le=99)
    name: str = Field(min_length=1, max_length=50)
    default_rooms_per_floor: int | None = Field(default=None, ge=1, le=50)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = re.sub(r"\s+", " ", value.strip())
        if not normalized:
            raise ValueError("unit name must not be blank")
        return normalized


class FloorOverrideInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    unit_no: int | None = Field(default=None, ge=1, le=99)
    start_floor: int = Field(ge=-20, le=200)
    end_floor: int = Field(ge=-20, le=200)
    usage: FloorUsage = "residential"
    rooms_per_floor: int | None = Field(default=None, ge=0, le=50)
    room_numbers: list[str] = Field(default_factory=list, max_length=50)
    numbering_style: NumberingStyle | None = None

    @field_validator("room_numbers")
    @classmethod
    def normalize_room_numbers(cls, value: list[str]) -> list[str]:
        normalized = [_normalize_room_number(item) for item in value]
        if len(normalized) != len(set(normalized)):
            raise ValueError("explicit room numbers must not contain duplicates")
        return normalized

    @model_validator(mode="after")
    def validate_rule(self) -> Self:
        if self.start_floor == 0 or self.end_floor == 0:
            raise ValueError("floor zero is not supported")
        if self.end_floor < self.start_floor:
            raise ValueError("override end floor must not be below start floor")
        if self.rooms_per_floor is None and not self.room_numbers:
            raise ValueError("floor override requires room count or explicit room numbers")
        if self.rooms_per_floor is not None and self.room_numbers:
            raise ValueError("floor override cannot mix room count and explicit room numbers")
        return self


class BuildingPlanInput(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    start_floor: int = Field(ge=-20, le=200)
    highest_floor: int = Field(ge=-20, le=200)
    default_rooms_per_floor: int = Field(ge=1, le=50)
    numbering_style: NumberingStyle = "floor_dash_sequence"
    skipped_floors: list[int] = Field(default_factory=list, max_length=220)
    excluded_room_numbers: list[str] = Field(default_factory=list, max_length=5000)
    units: list[BuildingUnitInput] = Field(min_length=1, max_length=99)
    floor_overrides: list[FloorOverrideInput] = Field(default_factory=list, max_length=2000)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = re.sub(r"\s+", " ", value.strip())
        if not normalized:
            raise ValueError("building name must not be blank")
        return normalized

    @field_validator("skipped_floors")
    @classmethod
    def normalize_skipped_floors(cls, value: list[int]) -> list[int]:
        if any(floor == 0 for floor in value):
            raise ValueError("floor zero is not supported")
        if len(value) != len(set(value)):
            raise ValueError("skipped floors must not contain duplicates")
        return sorted(value)

    @field_validator("excluded_room_numbers")
    @classmethod
    def normalize_excluded_room_numbers(cls, value: list[str]) -> list[str]:
        normalized = [_normalize_room_number(item) for item in value]
        if len(normalized) != len(set(normalized)):
            raise ValueError("excluded room numbers must not contain duplicates")
        return sorted(normalized)

    @field_validator("units")
    @classmethod
    def normalize_units(cls, value: list[BuildingUnitInput]) -> list[BuildingUnitInput]:
        unit_numbers = [unit.unit_no for unit in value]
        if len(unit_numbers) != len(set(unit_numbers)):
            raise ValueError("unit numbers must not contain duplicates")
        if sorted(unit_numbers) != list(range(1, len(value) + 1)):
            raise ValueError("unit numbers must be consecutive from one")
        return sorted(value, key=lambda item: item.unit_no)

    @field_validator("floor_overrides")
    @classmethod
    def normalize_floor_overrides(
        cls,
        value: list[FloorOverrideInput],
    ) -> list[FloorOverrideInput]:
        return sorted(
            value,
            key=lambda item: (
                item.unit_no is not None,
                item.unit_no or 0,
                item.start_floor,
                item.end_floor,
            ),
        )

    @model_validator(mode="after")
    def validate_generation_plan(self) -> Self:
        if self.start_floor == 0 or self.highest_floor == 0:
            raise ValueError("floor zero is not supported")
        if self.highest_floor < self.start_floor:
            raise ValueError("highest floor must not be below start floor")
        valid_floors = set(self.floor_numbers())
        if not valid_floors:
            raise ValueError("building must contain at least one floor")
        if any(floor not in valid_floors for floor in self.skipped_floors):
            raise ValueError("skipped floors must be inside the building floor range")
        unit_numbers = {unit.unit_no for unit in self.units}
        occupied: dict[int | None, set[int]] = {}
        skipped = set(self.skipped_floors)
        for override in self.floor_overrides:
            if override.unit_no is not None and override.unit_no not in unit_numbers:
                raise ValueError("floor override unit must exist in building units")
            override_floors = {
                floor for floor in range(override.start_floor, override.end_floor + 1) if floor != 0
            }
            if not override_floors or not override_floors.issubset(valid_floors):
                raise ValueError("floor override must be inside the building floor range")
            if override_floors & skipped:
                raise ValueError("floor override must not target skipped floors")
            used = occupied.setdefault(override.unit_no, set())
            if used & override_floors:
                raise ValueError("floor overrides in the same scope must not overlap")
            used.update(override_floors)
        return self

    def floor_numbers(self) -> list[int]:
        return [floor for floor in range(self.start_floor, self.highest_floor + 1) if floor != 0]


class PreviewBuildingRequest(BuildingPlanInput):
    pass


class CreateBuildingRequest(BuildingPlanInput):
    preview_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


class PreviewRoomData(BaseModel):
    room_no: str
    display_name: str


class PreviewFloorData(BaseModel):
    # 纯数字楼层输出 int、其余输出 str，兼容旧版小程序按 number 处理。
    floor_no: FloorNoOut
    floor_label: str
    usage: FloorUsage
    rooms: list[PreviewRoomData]


class PreviewUnitData(BaseModel):
    unit_no: int
    name: str
    room_count: int
    floors: list[PreviewFloorData]


class BuildingPreviewData(BaseModel):
    preview_fingerprint: str
    unit_count: int
    floor_count: int
    unit_floor_count: int
    room_count: int
    residential_room_count: int
    non_residential_space_count: int
    special_floor_count: int
    units: list[PreviewUnitData]
    warnings: list[str] = Field(default_factory=list)


class CreateBuildingData(BaseModel):
    building_id: UUID
    tenant_id: UUID
    community_id: UUID
    name: str
    status: Literal["active"]
    unit_count: int
    floor_count: int
    room_count: int
    special_floor_count: int
    idempotency_replayed: bool = False


class BuildingListItem(BaseModel):
    building_id: UUID
    name: str
    status: BuildingStatus
    unit_count: int
    room_count: int
    completeness_status: Literal["incomplete"] = "incomplete"
    overdue_count: int = 0
    version: int


class BuildingListData(BaseModel):
    items: list[BuildingListItem]
    next_cursor: str | None = None
    has_more: bool


class BuildingUnitData(BaseModel):
    unit_id: UUID
    unit_no: int
    name: str
    status: BuildingStatus
    room_count: int


class BuildingGenerationData(BaseModel):
    version: Literal[2] = 2
    mode: Literal["rules", "explicit"] = "rules"
    start_floor: int
    highest_floor: int
    default_rooms_per_floor: int
    numbering_style: NumberingStyle
    skipped_floors: list[int]
    excluded_room_numbers: list[str] = Field(default_factory=list)
    units: list[BuildingUnitInput]
    floor_overrides: list[FloorOverrideInput]


class BuildingDetailData(BaseModel):
    building_id: UUID
    tenant_id: UUID
    community_id: UUID
    name: str
    status: BuildingStatus
    version: int
    unit_count: int
    floor_count: int
    room_count: int
    generation: BuildingGenerationData
    units: list[BuildingUnitData]


class UpdateBuildingRequest(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    version: int = Field(ge=1)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = re.sub(r"\s+", " ", value.strip())
        if not normalized:
            raise ValueError("building name must not be blank")
        return normalized


class CreateBuildingUnitRequest(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    version: int = Field(ge=1)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = re.sub(r"\s+", " ", value.strip())
        if not normalized:
            raise ValueError("unit name must not be blank")
        return normalized


class UpdateBuildingUnitRequest(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    version: int = Field(ge=1)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = re.sub(r"\s+", " ", value.strip())
        if not normalized:
            raise ValueError("unit name must not be blank")
        return normalized


class CreateUnitRoomRequest(BaseModel):
    # 楼层允许 J、Z、3A 这类现场叫法，统一走 normalize_floor_no 归一化。
    floor_no: str = Field(min_length=1, max_length=16)
    room_no: str = Field(min_length=1, max_length=32)
    version: int = Field(ge=1)

    @field_validator("floor_no")
    @classmethod
    def normalize_floor(cls, value: str) -> str:
        try:
            return normalize_floor_no(value)
        except ValueError as error:
            raise ValueError(str(error)) from error

    @field_validator("room_no")
    @classmethod
    def normalize_room_no(cls, value: str) -> str:
        return _normalize_room_number(value)


class BuildingUnitMutationData(BaseModel):
    building_id: UUID
    unit_id: UUID
    unit_no: int
    name: str
    version: int
    idempotency_replayed: bool = False


class CreatedRoomData(BaseModel):
    room_id: UUID
    building_id: UUID
    unit_id: UUID
    floor_no: FloorNoOut
    room_no: str
    display_name: str
    building_version: int
    idempotency_replayed: bool = False


class DeleteBuildingRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = re.sub(r"\s+", " ", value.strip())
        return normalized or None


class BuildingMutationData(BaseModel):
    building_id: UUID
    name: str
    status: BuildingStatus
    version: int
    idempotency_replayed: bool = False


class BuildingDeletedData(BaseModel):
    building_id: UUID
    deleted: Literal[True] = True
    idempotency_replayed: bool = False


class DeleteRoomRequest(BaseModel):
    version: int = Field(ge=1)


class RoomDeletedData(BaseModel):
    room_id: UUID
    building_id: UUID
    unit_id: UUID
    building_version: int
    deleted: Literal[True] = True
    idempotency_replayed: bool = False


class RoomDetailData(BaseModel):
    room_id: UUID
    tenant_id: UUID
    community_id: UUID
    building_id: UUID
    building_name: str
    unit_id: UUID
    unit_no: int
    unit_name: str
    floor_no: FloorNoOut
    room_no: str
    display_name: str
    status: BuildingStatus
    version: int
    area_sqm: Decimal | None
    living_status: LivingStatus
    room_tags: list[str]
    usage_purpose: UsagePurpose
    customer_nature_score: int | None = Field(default=None, ge=1, le=5)
    customer_type: CustomerType | None = None
    property_fee_mode: Literal["prepay", "arrears"] = "prepay"
    property_fee_months: int = Field(default=0, ge=0, le=120)
    property_fee_monthly_fee: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), max_digits=12, decimal_places=2
    )
    property_fee_period_start: date | None = None
    property_fee_period_end: date | None = None
    move_in_date: date | None = None
    resident_count: int | None = Field(default=None, ge=0, le=99)
    owner_voice: str = ""


class RoomGridItemData(BaseModel):
    room_id: UUID
    # 纯数字楼层输出 int、字母/中文楼层输出 str，兼容仍在用旧版小程序的客户端：
    # 旧版把 floor_no 当 number 做 Map 键和数值遍历，收到 "1" 会查不到任何楼层。
    floor_no: FloorNoOut
    room_no: str
    display_name: str
    status: BuildingStatus
    living_status: LivingStatus
    owner_registration_status: RoomOwnerRegistrationStatus
    billing_year: int = Field(ge=2000, le=2100)
    billing_status: RoomBillingStatus
    is_overdue: bool = False
    customer_type: CustomerType | None = None
    customer_nature_score: int | None = Field(default=None, ge=1, le=5)
    feature_summary: list[RoomFeatureGridSummaryItem] | None = None
    feature_extra_count: int = Field(default=0, ge=0)
    version: int


class UnitRoomListData(BaseModel):
    unit_id: UUID
    unit_no: int
    unit_name: str
    building_id: UUID
    items: list[RoomGridItemData]
    total: int


class UpdateRoomRequest(BaseModel):
    version: int = Field(ge=1)
    room_no: str | None = Field(default=None, min_length=1, max_length=16)
    # 显示名允许用户自定义：楼层不是标准 4 层制时（如 3A01），自动拼出的 "3-3A01" 不符合现场习惯。
    display_name: str | None = Field(default=None, min_length=1, max_length=50)
    area_sqm: Decimal | None = Field(
        default=None,
        gt=Decimal("0"),
        max_digits=10,
        decimal_places=2,
    )
    living_status: LivingStatus | None = None
    room_tags: list[str] | None = Field(default=None, max_length=10)
    usage_purpose: UsagePurpose | None = None
    customer_nature_score: int | None = Field(default=None, ge=1, le=5)
    customer_type: CustomerType | None = None
    property_fee_mode: Literal["prepay", "arrears"] | None = None
    property_fee_months: int | None = Field(default=None, ge=0, le=120)
    property_fee_monthly_fee: Decimal | None = Field(
        default=None, ge=Decimal("0"), max_digits=12, decimal_places=2
    )
    property_fee_period_start: date | None = None
    property_fee_period_end: date | None = None
    move_in_date: date | None = None
    resident_count: int | None = Field(default=None, ge=0, le=99)
    owner_voice: str | None = Field(default=None, max_length=500)

    @field_validator("room_no")
    @classmethod
    def normalize_room_no(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_room_number(value)

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = re.sub(r"\s+", " ", value.strip())
        if not normalized:
            raise ValueError("display name must not be blank")
        return normalized

    @field_validator("room_tags")
    @classmethod
    def normalize_room_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        normalized = [re.sub(r"\s+", " ", item.strip()) for item in value]
        if any(not item or len(item) > 30 for item in normalized):
            raise ValueError("room tags must contain 1 to 30 characters")
        if len(normalized) != len(set(normalized)):
            raise ValueError("room tags must not contain duplicates")
        return normalized

    @field_validator("owner_voice")
    @classmethod
    def normalize_owner_voice(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()

    @model_validator(mode="after")
    def require_change(self) -> Self:
        changed_fields = self.model_fields_set - {"version"}
        if not changed_fields:
            raise ValueError("room update must contain at least one changed field")
        return self

    @model_validator(mode="after")
    def validate_property_fee_period(self) -> Self:
        if (
            self.property_fee_period_start is not None
            and self.property_fee_period_end is not None
            and self.property_fee_period_end < self.property_fee_period_start
        ):
            raise ValueError("property fee period end must not be before start")
        if (self.property_fee_period_start is None) != (self.property_fee_period_end is None):
            raise ValueError("property fee period requires both start and end")
        return self


class RoomPropertyFeeYearItem(BaseModel):
    year: int = Field(ge=2000, le=2100)
    amount: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=2)


class RoomPropertyFeeYearData(BaseModel):
    year_id: UUID
    room_id: UUID
    year: int = Field(ge=2000, le=2100)
    amount: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=2)
    version: int = Field(ge=1)


class RoomPropertyFeeYearsData(BaseModel):
    room_id: UUID
    items: list[RoomPropertyFeeYearData]
    total: int = Field(ge=0)
    idempotency_replayed: bool = False


class UpdateRoomPropertyFeeYearsRequest(BaseModel):
    years: list[RoomPropertyFeeYearItem] = Field(max_length=20)

    @model_validator(mode="after")
    def require_unique_years(self) -> Self:
        years = [item.year for item in self.years]
        if len(years) != len(set(years)):
            raise ValueError("property fee years must not contain duplicates")
        return self


class RoomCommunicationLogData(BaseModel):
    """户号沟通记录单条事实。"""

    log_id: UUID
    room_id: UUID
    content: str
    operator_member_id: UUID
    operator_name: str
    occurred_at: date
    created_at: datetime


class RoomCommunicationLogListData(BaseModel):
    room_id: UUID
    items: list[RoomCommunicationLogData]
    total: int = Field(ge=0)


class CreateRoomCommunicationLogRequest(BaseModel):
    content: str = Field(min_length=1, max_length=500)
    occurred_at: date | None = None

    @field_validator("content")
    @classmethod
    def normalize_content(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("communication content must not be blank")
        return normalized
