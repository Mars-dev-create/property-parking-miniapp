from __future__ import annotations

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, SecretStr, model_validator

from app.domains.room_features.catalog import (
    ROOM_FEATURE_CATALOG,
    RoomFeatureCode,
    RoomFeatureGroup,
    RoomFeatureValueKind,
    room_feature_definition,
)

RoomFeaturePresence = Literal["unregistered", "none", "present"]


class RoomFeatureItemData(BaseModel):
    code: RoomFeatureCode
    label: str
    group: RoomFeatureGroup
    value_kind: RoomFeatureValueKind
    unit: str | None
    definition: str
    display_order: int
    grid_visible: bool
    presence: RoomFeaturePresence
    quantity: int | None = Field(default=None, ge=0, le=99)
    flag_value: bool | None = None
    has_note: bool
    note: str | None = None
    verified_at: datetime | None = None
    verified_by_member_id: UUID | None = None
    verified_by_name: str | None = None
    version: int = Field(ge=0)


class RoomFeaturesListData(BaseModel):
    room_id: UUID
    items: list[RoomFeatureItemData]
    total: int = Field(ge=0)


class UpdateRoomFeatureItem(BaseModel):
    code: RoomFeatureCode
    version: int = Field(ge=0)
    presence: RoomFeaturePresence
    quantity: int | None = Field(default=None, ge=0, le=99)
    flag_value: bool | None = None
    note: SecretStr | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def validate_value(self) -> Self:
        definition = room_feature_definition(self.code)
        note_value = self.note.get_secret_value().strip() if self.note is not None else None
        self.note = SecretStr(note_value) if note_value else None
        if self.presence == "unregistered":
            if self.quantity is not None or self.flag_value is not None or self.note is not None:
                raise ValueError("unregistered feature cannot contain value or note")
            return self
        if definition.value_kind == "quantity":
            if self.flag_value is not None:
                raise ValueError("quantity feature cannot contain flag_value")
            if self.presence == "none" and self.quantity != 0:
                raise ValueError("confirmed-none quantity feature must contain quantity 0")
            if self.presence == "present" and not (self.quantity and 1 <= self.quantity <= 99):
                raise ValueError("present quantity feature must contain quantity 1 to 99")
            return self
        if self.quantity is not None:
            raise ValueError("flag feature cannot contain quantity")
        if self.presence == "none" and self.flag_value is not False:
            raise ValueError("confirmed-none flag feature must contain false")
        if self.presence == "present" and self.flag_value is not True:
            raise ValueError("present flag feature must contain true")
        return self


class UpdateRoomFeaturesRequest(BaseModel):
    items: list[UpdateRoomFeatureItem] = Field(min_length=1, max_length=len(ROOM_FEATURE_CATALOG))

    @model_validator(mode="after")
    def unique_codes(self) -> Self:
        codes = [item.code for item in self.items]
        if len(codes) != len(set(codes)):
            raise ValueError("room feature update codes must be unique")
        return self


class UpdatedRoomFeatureItemData(BaseModel):
    code: RoomFeatureCode
    presence: RoomFeaturePresence
    quantity: int | None = Field(default=None, ge=0, le=99)
    flag_value: bool | None = None
    has_note: bool
    verified_at: datetime | None = None
    verified_by_member_id: UUID | None = None
    version: int = Field(ge=1)


class RoomFeaturesUpdatedData(BaseModel):
    room_id: UUID
    items: list[UpdatedRoomFeatureItemData]
    total: int = Field(ge=0)
    idempotency_replayed: bool = False


class RoomFeatureGridSummaryItem(BaseModel):
    code: RoomFeatureCode
    label: str
    quantity: int | None = Field(default=None, ge=1, le=99)
    unit: str | None = None


__all__ = [
    "RoomFeatureGridSummaryItem",
    "RoomFeatureItemData",
    "RoomFeaturePresence",
    "RoomFeaturesListData",
    "RoomFeaturesUpdatedData",
    "UpdateRoomFeatureItem",
    "UpdateRoomFeaturesRequest",
    "UpdatedRoomFeatureItemData",
]
