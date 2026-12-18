from __future__ import annotations

import re
from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, SecretStr, field_validator, model_validator

from app.domains.vehicles.security import normalize_plate_number

PlateColor = Literal["blue", "yellow", "green", "white", "black", "other"]
VehicleType = Literal["small_car", "large_car", "motorcycle", "other"]
VehicleRelationType = Literal["resident", "tenant", "visitor", "other"]
VehicleBindingSource = Literal["manual"]


class NewVehicleInput(BaseModel):
    plate_number: SecretStr
    plate_color: PlateColor
    vehicle_type: VehicleType = "small_car"
    brand: str | None = Field(default=None, max_length=80)

    @field_validator("plate_number")
    @classmethod
    def normalize_plate(cls, value: SecretStr) -> SecretStr:
        return normalize_plate_number(value)

    @field_validator("brand")
    @classmethod
    def normalize_brand(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = re.sub(r"\s+", " ", value.strip())
        return normalized or None


class BindRoomVehicleRequest(BaseModel):
    vehicle_id: UUID | None = None
    vehicle: NewVehicleInput | None = None
    relation_type: VehicleRelationType = "resident"
    source: VehicleBindingSource = "manual"
    started_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def require_exact_vehicle_source(self) -> Self:
        if (self.vehicle_id is None) == (self.vehicle is None):
            raise ValueError("provide exactly one of vehicle_id or vehicle")
        return self


class UnbindRoomVehicleRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str = Field(min_length=2, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = re.sub(r"\s+", " ", value.strip())
        if len(normalized) < 2:
            raise ValueError("unbind reason must contain at least 2 characters")
        return normalized


class VehicleData(BaseModel):
    vehicle_id: UUID
    tenant_id: UUID
    display_plate_number: str
    full_plate_number: str | None = None
    plate_color: PlateColor
    vehicle_type: VehicleType
    brand: str | None = None
    status: Literal["active", "inactive"]
    version: int


class RoomVehicleBindingData(BaseModel):
    binding_id: UUID
    room_id: UUID
    vehicle: VehicleData
    relation_type: VehicleRelationType
    source: VehicleBindingSource
    status: Literal["active", "inactive"]
    started_at: datetime
    ended_at: datetime | None = None
    version: int
    idempotency_replayed: bool = False


class RoomVehiclesListData(BaseModel):
    room_id: UUID
    items: list[RoomVehicleBindingData]
    total: int


class VehicleSearchItemData(BaseModel):
    vehicle: VehicleData
    room_labels: list[str]


class VehicleSearchRequest(BaseModel):
    plate_number: SecretStr | None = Field(default=None, min_length=5, max_length=24)
    brand: str | None = Field(default=None, min_length=1, max_length=80)
    cursor: str | None = Field(default=None, max_length=1024)
    page_size: int = Field(default=20, ge=1, le=50)

    @field_validator("brand")
    @classmethod
    def normalize_search_brand(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = re.sub(r"\s+", " ", value.strip())
        return normalized or None


class VehicleSearchData(BaseModel):
    items: list[VehicleSearchItemData]
    next_cursor: str | None = None
    has_more: bool


class RoomVehicleUnboundData(BaseModel):
    binding_id: UUID
    room_id: UUID
    vehicle_id: UUID
    status: Literal["inactive"]
    ended_at: datetime
    version: int
    idempotency_replayed: bool = False
