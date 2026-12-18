from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

UtilityType = Literal["water", "electricity"]
UtilityMeterKind = Literal["fixed", "manual", "property"]
MeterStatus = Literal["active", "inactive"]
ReadingStatus = Literal["issued", "corrected", "void"]
UtilityPaymentStatus = Literal["unpaid", "partially_paid", "paid"]
UtilityBatchEligibility = Literal[
    "ready",
    "missing_meter",
    "existing_record",
    "period_not_newer",
    "inactive_room",
]
UtilityMeterBatchEligibility = Literal["ready", "existing_meter", "inactive_room"]


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip())


class CreateUtilityMeterRequest(BaseModel):
    utility_type: UtilityType
    meter_kind: UtilityMeterKind
    meter_number: str | None = Field(default=None, min_length=1, max_length=64)
    installed_on: date | None = None
    initial_reading: Decimal = Field(ge=Decimal("0"), max_digits=14, decimal_places=3)

    @field_validator("meter_number")
    @classmethod
    def normalize_meter_number(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = _normalize_text(value)
        if not normalized:
            raise ValueError("meter number is required")
        return normalized

    @model_validator(mode="after")
    def require_number_for_non_property_meter(self) -> CreateUtilityMeterRequest:
        if self.meter_kind != "property" and self.meter_number is None:
            raise ValueError("fixed and manual meters require a meter number")
        return self


class PreviewUnitUtilityMetersRequest(BaseModel):
    utility_type: UtilityType
    installed_on: date


class UnitUtilityMeterEntryInput(BaseModel):
    room_id: UUID
    meter_number: str = Field(min_length=1, max_length=64)
    initial_reading: Decimal = Field(ge=Decimal("0"), max_digits=14, decimal_places=3)

    @field_validator("meter_number")
    @classmethod
    def normalize_meter_number(cls, value: str) -> str:
        normalized = _normalize_text(value)
        if not normalized:
            raise ValueError("meter number is required")
        return normalized


class CreateUnitUtilityMetersRequest(PreviewUnitUtilityMetersRequest):
    preview_token: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )
    entries: list[UnitUtilityMeterEntryInput] = Field(min_length=1, max_length=200)

    @field_validator("entries")
    @classmethod
    def require_unique_rooms(
        cls, value: list[UnitUtilityMeterEntryInput]
    ) -> list[UnitUtilityMeterEntryInput]:
        room_ids = [entry.room_id for entry in value]
        if len(room_ids) != len(set(room_ids)):
            raise ValueError("batch utility meter entries must not contain duplicate rooms")
        return value


class ReplaceUtilityMeterRequest(BaseModel):
    version: int = Field(ge=1)
    new_meter_number: str = Field(min_length=1, max_length=64)
    replaced_at: datetime
    old_final_reading: Decimal = Field(ge=Decimal("0"), max_digits=14, decimal_places=3)
    new_initial_reading: Decimal = Field(ge=Decimal("0"), max_digits=14, decimal_places=3)
    reason: str = Field(min_length=2, max_length=500)

    @field_validator("new_meter_number", "reason")
    @classmethod
    def normalize_strings(cls, value: str) -> str:
        normalized = _normalize_text(value)
        if not normalized:
            raise ValueError("value is required")
        return normalized


class SetUtilityMeterKindRequest(BaseModel):
    version: int = Field(ge=1)
    meter_kind: UtilityMeterKind
    meter_number: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("meter_number")
    @classmethod
    def normalize_optional_meter_number(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = _normalize_text(value)
        if not normalized:
            raise ValueError("meter number is required")
        return normalized


class CreateUtilityRecordRequest(BaseModel):
    utility_type: UtilityType
    billing_year: int = Field(ge=2000, le=2100)
    billing_month: int = Field(ge=1, le=12)
    current_reading: Decimal = Field(ge=Decimal("0"), max_digits=14, decimal_places=3)
    unit_price: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=4)
    due_date: date


class PreviewUnitUtilityRecordsRequest(BaseModel):
    utility_type: UtilityType
    billing_year: int = Field(ge=2000, le=2100)
    billing_month: int = Field(ge=1, le=12)
    unit_price: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=4)
    due_date: date


class UnitUtilityRecordEntryInput(BaseModel):
    room_id: UUID
    current_reading: Decimal = Field(ge=Decimal("0"), max_digits=14, decimal_places=3)


class CreateUnitUtilityRecordsRequest(PreviewUnitUtilityRecordsRequest):
    preview_token: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )
    entries: list[UnitUtilityRecordEntryInput] = Field(min_length=1, max_length=200)

    @field_validator("entries")
    @classmethod
    def require_unique_rooms(
        cls, value: list[UnitUtilityRecordEntryInput]
    ) -> list[UnitUtilityRecordEntryInput]:
        room_ids = [entry.room_id for entry in value]
        if len(room_ids) != len(set(room_ids)):
            raise ValueError("batch utility entries must not contain duplicate rooms")
        return value


class UtilityActionRequest(BaseModel):
    version: int = Field(ge=1)


class UtilityRiskActionRequest(UtilityActionRequest):
    reason: str = Field(min_length=2, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        return _normalize_text(value)


class CorrectUtilityRecordRequest(UtilityRiskActionRequest):
    current_reading: Decimal = Field(ge=Decimal("0"), max_digits=14, decimal_places=3)
    unit_price: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=4)
    due_date: date


class UtilityMeterData(BaseModel):
    meter_id: UUID
    room_id: UUID | None = None
    shop_id: UUID | None = None
    parking_space_id: UUID | None = None
    utility_type: UtilityType
    meter_kind: UtilityMeterKind
    meter_number: str | None = None
    installed_on: date | None = None
    initial_reading: Decimal
    status: MeterStatus
    version: int
    deactivated_at: datetime | None = None


class UtilityMeterMutationData(UtilityMeterData):
    idempotency_replayed: bool = False


class UtilityMeterListData(BaseModel):
    room_id: UUID | None = None
    shop_id: UUID | None = None
    parking_space_id: UUID | None = None
    items: list[UtilityMeterData]
    total: int


class UnitUtilityMeterPreviewItemData(BaseModel):
    room_id: UUID
    floor_no: int
    room_no: str
    display_name: str
    room_status: str
    eligibility: UtilityMeterBatchEligibility
    existing_meter_id: UUID | None = None
    existing_meter_number: str | None = None


class UnitUtilityMeterBatchPreviewData(BaseModel):
    unit_id: UUID
    building_id: UUID
    unit_name: str
    utility_type: UtilityType
    installed_on: date
    target_room_count: int
    ready_count: int
    existing_meter_count: int
    inactive_room_count: int
    can_create: bool
    preview_token: str
    items: list[UnitUtilityMeterPreviewItemData]


class CreatedUnitUtilityMeterItemData(BaseModel):
    meter_id: UUID
    room_id: UUID
    meter_number: str
    initial_reading: Decimal


class CreateUnitUtilityMetersData(BaseModel):
    operation_id: UUID
    unit_id: UUID
    utility_type: UtilityType
    installed_on: date
    created_count: int
    items: list[CreatedUnitUtilityMeterItemData]
    idempotency_replayed: bool = False


class UtilityMeterReplacementData(BaseModel):
    replacement_id: UUID
    old_meter: UtilityMeterData
    new_meter: UtilityMeterData
    old_final_reading: Decimal
    new_initial_reading: Decimal
    replaced_at: datetime
    reason: str
    idempotency_replayed: bool = False


class UtilityRecordData(BaseModel):
    record_id: UUID
    room_id: UUID | None = None
    shop_id: UUID | None = None
    parking_space_id: UUID | None = None
    meter_id: UUID
    utility_type: UtilityType
    billing_year: int
    billing_month: int
    previous_reading: Decimal
    current_reading: Decimal
    usage_amount: Decimal
    unit_price: Decimal
    amount_payable: Decimal
    amount_paid: Decimal
    outstanding_amount: Decimal
    due_date: date
    reading_status: ReadingStatus
    payment_status: UtilityPaymentStatus
    pricing_snapshot: dict[str, object]
    supersedes_id: UUID | None = None
    version: int
    issued_at: datetime | None = None


class UtilityRecordMutationData(UtilityRecordData):
    idempotency_replayed: bool = False


class UtilityRecordListData(BaseModel):
    room_id: UUID | None = None
    shop_id: UUID | None = None
    parking_space_id: UUID | None = None
    items: list[UtilityRecordData]
    total: int


class UnitUtilityRecordPreviewItemData(BaseModel):
    room_id: UUID
    floor_no: int
    room_no: str
    display_name: str
    room_status: str
    eligibility: UtilityBatchEligibility
    meter_id: UUID | None = None
    meter_number: str | None = None
    previous_reading: Decimal | None = None
    latest_billing_year: int | None = None
    latest_billing_month: int | None = None
    existing_record_id: UUID | None = None
    existing_reading_status: ReadingStatus | None = None


class UnitUtilityRecordBatchPreviewData(BaseModel):
    unit_id: UUID
    building_id: UUID
    unit_name: str
    utility_type: UtilityType
    billing_year: int
    billing_month: int
    unit_price: Decimal
    due_date: date
    target_room_count: int
    ready_count: int
    missing_meter_count: int
    existing_record_count: int
    period_not_newer_count: int
    inactive_room_count: int
    can_create: bool
    preview_token: str
    items: list[UnitUtilityRecordPreviewItemData]


class CreatedUnitUtilityRecordItemData(BaseModel):
    record_id: UUID
    room_id: UUID
    previous_reading: Decimal
    current_reading: Decimal
    usage_amount: Decimal
    reading_status: ReadingStatus
    amount_payable: Decimal


class CreateUnitUtilityRecordsData(BaseModel):
    operation_id: UUID
    unit_id: UUID
    utility_type: UtilityType
    billing_year: int
    billing_month: int
    created_count: int
    items: list[CreatedUnitUtilityRecordItemData]
    idempotency_replayed: bool = False


class UtilityPaymentData(BaseModel):
    payment_id: UUID
    utility_record_id: UUID
    amount: Decimal
    method: Literal["cash", "bank_transfer", "wechat", "other"]
    source: Literal["manual", "reversal"]
    status: Literal["succeeded", "reversed"]
    paid_at: datetime
    operator_member_id: UUID
    reason: str | None = None
    proof_file_id: UUID | None = None
    reverses_payment_id: UUID | None = None
    version: int


class UtilityPaymentMutationData(BaseModel):
    record: UtilityRecordData
    payment: UtilityPaymentData
    idempotency_replayed: bool = False


class UtilityPaymentsData(BaseModel):
    utility_record_id: UUID
    items: list[UtilityPaymentData]
    total: int
