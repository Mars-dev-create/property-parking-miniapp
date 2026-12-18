from __future__ import annotations

import re
from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator

from app.domains.files.schemas import FileBindingData
from app.domains.people.schemas import NewSubjectInput, SubjectData
from app.domains.vehicles.schemas import NewVehicleInput, VehicleData

ParkingGenerationMode = Literal["rules", "explicit"]
ParkingLedgerStatus = Literal["active"]
ParkingSpaceType = Literal["normal", "tandem", "accessible", "mechanical"]
MechanicalLevel = Literal["upper", "middle", "lower"]
ParkingPreviewIssueSeverity = Literal["conflict", "warning"]
ParkingOccupancy = Literal["vacant", "reserved", "occupied"]
ParkingFeeFilter = Literal["arrears", "clear"]
ParkingSubjectRelationType = Literal["owner", "tenant", "user", "contact"]
ParkingVehicleRelationType = Literal["resident", "tenant", "visitor", "other"]
ParkingUsageType = Literal["owner_use", "rented", "self_leased"]


def _normalized_text(value: str, *, field_name: str) -> str:
    normalized = re.sub(r"\s+", " ", value.strip())
    if not normalized:
        raise ValueError(f"{field_name} must not be blank")
    return normalized


class ParkingSpaceAttributes(BaseModel):
    space_type: ParkingSpaceType = "normal"
    charging_enabled: bool = False
    mechanical_level: MechanicalLevel | None = None

    @model_validator(mode="after")
    def validate_mechanical_state(self) -> Self:
        if self.space_type == "mechanical" and self.mechanical_level is None:
            raise ValueError("mechanical space requires mechanical_level")
        if self.space_type != "mechanical" and self.mechanical_level is not None:
            raise ValueError("mechanical_level is only valid for mechanical spaces")
        return self


class ParkingSpaceAttributeOverride(BaseModel):
    space_type: ParkingSpaceType | None = None
    charging_enabled: bool | None = None
    mechanical_level: MechanicalLevel | None = None

    @model_validator(mode="after")
    def validate_mechanical_state(self) -> Self:
        if self.space_type == "mechanical" and self.mechanical_level is None:
            raise ValueError("mechanical override requires mechanical_level")
        if self.mechanical_level is not None and self.space_type != "mechanical":
            raise ValueError("mechanical_level is only valid for mechanical spaces")
        changed_attributes = self.model_fields_set & {
            "space_type",
            "charging_enabled",
            "mechanical_level",
        }
        if not changed_attributes:
            raise ValueError("parking override must change at least one attribute")
        return self


class ParkingRuleSegment(BaseModel):
    floor_label: str = Field(min_length=1, max_length=16)
    zone_name: str = Field(min_length=1, max_length=32)
    count: int = Field(ge=1, le=1000)
    number_prefix: str = Field(default="", max_length=20)
    start_number: int = Field(default=1, ge=1, le=999999)
    number_width: int = Field(default=3, ge=1, le=6)

    @field_validator("floor_label", "zone_name")
    @classmethod
    def normalize_labels(cls, value: str, info) -> str:
        return _normalized_text(value, field_name=info.field_name)

    @field_validator("number_prefix")
    @classmethod
    def normalize_prefix(cls, value: str) -> str:
        return re.sub(r"\s+", "", value.strip()).upper()


class ParkingFloorOverride(ParkingSpaceAttributeOverride):
    floor_label: str = Field(min_length=1, max_length=16)

    @field_validator("floor_label")
    @classmethod
    def normalize_floor(cls, value: str) -> str:
        return _normalized_text(value, field_name="floor_label")


class ParkingZoneOverride(ParkingSpaceAttributeOverride):
    zone_name: str = Field(min_length=1, max_length=32)

    @field_validator("zone_name")
    @classmethod
    def normalize_zone(cls, value: str) -> str:
        return _normalized_text(value, field_name="zone_name")


class ParkingIntersectionOverride(ParkingSpaceAttributeOverride):
    floor_label: str = Field(min_length=1, max_length=16)
    zone_name: str = Field(min_length=1, max_length=32)

    @field_validator("floor_label", "zone_name")
    @classmethod
    def normalize_labels(cls, value: str, info) -> str:
        return _normalized_text(value, field_name=info.field_name)


class ParkingRulesInput(BaseModel):
    defaults: ParkingSpaceAttributes = Field(default_factory=ParkingSpaceAttributes)
    segments: list[ParkingRuleSegment] = Field(min_length=1, max_length=1000)
    floor_overrides: list[ParkingFloorOverride] = Field(default_factory=list, max_length=200)
    zone_overrides: list[ParkingZoneOverride] = Field(default_factory=list, max_length=200)
    intersection_overrides: list[ParkingIntersectionOverride] = Field(
        default_factory=list,
        max_length=1000,
    )


class ExplicitParkingSpaceInput(ParkingSpaceAttributes):
    space_no: str = Field(min_length=1, max_length=32)
    floor_label: str = Field(min_length=1, max_length=16)
    zone_name: str = Field(min_length=1, max_length=32)
    position_order: int = Field(ge=1, le=1000)
    parent_space_no: str | None = Field(default=None, min_length=1, max_length=32)

    @field_validator("space_no")
    @classmethod
    def normalize_space_no(cls, value: str) -> str:
        return re.sub(r"\s+", "", value.strip()).upper()

    @field_validator("parent_space_no")
    @classmethod
    def normalize_parent_space_no(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return re.sub(r"\s+", "", value.strip()).upper()

    @field_validator("floor_label", "zone_name")
    @classmethod
    def normalize_labels(cls, value: str, info) -> str:
        return _normalized_text(value, field_name=info.field_name)

    @model_validator(mode="after")
    def validate_parent_type(self) -> Self:
        if self.parent_space_no is not None and self.space_type not in {
            "tandem",
            "mechanical",
        }:
            raise ValueError("only tandem or mechanical spaces may reference a parent")
        return self


class PreviewParkingLedgerRequest(BaseModel):
    ledger_name: str = Field(min_length=1, max_length=80)
    generation_mode: ParkingGenerationMode
    rules: ParkingRulesInput | None = None
    explicit_spaces: list[ExplicitParkingSpaceInput] | None = Field(
        default=None,
        min_length=1,
        max_length=1000,
    )

    @field_validator("ledger_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _normalized_text(value, field_name="ledger_name")

    @model_validator(mode="after")
    def validate_generation_input(self) -> Self:
        if self.generation_mode == "rules":
            if self.rules is None or self.explicit_spaces is not None:
                raise ValueError("rules mode requires only rules input")
        elif self.explicit_spaces is None or self.rules is not None:
            raise ValueError("explicit mode requires only explicit_spaces input")
        return self


class CreateParkingLedgerRequest(PreviewParkingLedgerRequest):
    preview_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


class ParkingPreviewSpaceData(BaseModel):
    space_no: str
    floor_label: str
    zone_name: str
    position_order: int
    space_type: ParkingSpaceType
    charging_enabled: bool
    mechanical_level: MechanicalLevel | None = None
    parent_space_no: str | None = None


class ParkingPreviewIssueData(BaseModel):
    severity: ParkingPreviewIssueSeverity
    code: str
    message: str
    space_nos: list[str] = Field(default_factory=list)


class ParkingPreviewGroupData(BaseModel):
    floor_label: str
    zone_name: str
    spaces: list[ParkingPreviewSpaceData]


class ParkingLedgerPreviewData(BaseModel):
    ledger_name: str
    generation_mode: ParkingGenerationMode
    total_spaces: int
    valid: bool
    fingerprint: str | None = None
    conflicts: list[ParkingPreviewIssueData] = Field(default_factory=list)
    warnings: list[ParkingPreviewIssueData] = Field(default_factory=list)
    groups: list[ParkingPreviewGroupData]


class ParkingLedgerListItem(BaseModel):
    ledger_id: UUID
    name: str
    generation_mode: ParkingGenerationMode
    total_spaces: int
    registered_spaces: int
    occupied_spaces: int
    vacant_spaces: int
    arrears_spaces: int
    status: ParkingLedgerStatus
    version: int


class ParkingLedgerListData(BaseModel):
    items: list[ParkingLedgerListItem]
    next_cursor: str | None = None
    has_more: bool


class ParkingLedgerDetailData(BaseModel):
    ledger_id: UUID
    tenant_id: UUID
    community_id: UUID
    name: str
    generation_mode: ParkingGenerationMode
    status: ParkingLedgerStatus
    version: int
    total_spaces: int
    created_at: datetime
    updated_at: datetime


class CreateParkingLedgerData(BaseModel):
    ledger_id: UUID
    tenant_id: UUID
    community_id: UUID
    name: str
    generation_mode: ParkingGenerationMode
    total_spaces: int
    status: Literal["active"]
    version: int
    idempotency_replayed: bool = False


class UpdateParkingLedgerRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    version: int = Field(ge=1)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _normalized_text(value, field_name="name")


class ParkingLedgerMutationData(BaseModel):
    ledger_id: UUID
    name: str
    status: ParkingLedgerStatus
    version: int
    idempotency_replayed: bool = False


class DeleteParkingLedgerRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalized_text(value, field_name="reason")


class ParkingLedgerDeletedData(BaseModel):
    ledger_id: UUID
    deleted: Literal[True]
    idempotency_replayed: bool = False


class ParkingSpaceSummaryData(BaseModel):
    space_id: UUID
    space_no: str
    floor_label: str
    zone_name: str
    position_order: int
    space_type: ParkingSpaceType
    charging_enabled: bool
    mechanical_level: MechanicalLevel | None = None
    usage_type: ParkingUsageType | None = None
    parent_space_no: str | None = None
    status: ParkingLedgerStatus
    occupancy: ParkingOccupancy
    has_registration: bool
    has_arrears: bool = False
    subject_count: int
    vehicle_count: int
    attachment_count: int
    version: int


class ParkingLedgerLayoutData(BaseModel):
    ledger_id: UUID
    name: str
    status: ParkingLedgerStatus
    total_spaces: int
    filtered_count: int
    items: list[ParkingSpaceSummaryData]
    next_cursor: str | None = None
    has_more: bool


class ParkingReservationCreateRequest(BaseModel):
    reserved_for: str = Field(min_length=1, max_length=100)
    contact: str | None = Field(default=None, max_length=100)
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    reason: str | None = Field(default=None, max_length=240)
    space_version: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        if self.ends_at <= self.starts_at:
            raise ValueError("reservation end must be later than start")
        return self


class ParkingReservationCancelRequest(BaseModel):
    version: int = Field(ge=1)
    space_version: int = Field(ge=1)
    reason: str = Field(min_length=2, max_length=240)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        return _normalized_text(value, field_name="reason")


class ParkingReservationData(BaseModel):
    id: UUID
    parking_space_id: UUID
    reserved_for: str
    contact: str | None
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    status: Literal["active", "cancelled", "completed", "expired"]
    reason: str | None
    version: int
    created_at: AwareDatetime
    updated_at: AwareDatetime


class UpdateParkingSpaceRequest(BaseModel):
    version: int = Field(ge=1)
    space_no: str | None = Field(default=None, min_length=1, max_length=32)
    floor_label: str | None = Field(default=None, min_length=1, max_length=16)
    zone_name: str | None = Field(default=None, min_length=1, max_length=32)
    position_order: int | None = Field(default=None, ge=1, le=1000)
    space_type: ParkingSpaceType | None = None
    charging_enabled: bool | None = None
    mechanical_level: MechanicalLevel | None = None
    usage_type: ParkingUsageType | None = None

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        changed = self.model_fields_set - {"version"}
        if not changed:
            raise ValueError("parking space update must change at least one attribute")
        resulting_type = self.space_type
        if (
            "space_type" in changed
            and resulting_type != "mechanical"
            and "mechanical_level" in changed
            and self.mechanical_level is not None
        ):
            raise ValueError("mechanical_level is only valid for mechanical spaces")
        if resulting_type == "mechanical" and self.mechanical_level is None:
            raise ValueError("mechanical space requires mechanical_level")
        return self


class ParkingSpaceMutationData(BaseModel):
    space_id: UUID
    space_type: ParkingSpaceType
    charging_enabled: bool
    mechanical_level: MechanicalLevel | None = None
    usage_type: ParkingUsageType | None = None
    status: ParkingLedgerStatus
    version: int
    idempotency_replayed: bool = False


class BindParkingSubjectRequest(BaseModel):
    subject_id: UUID | None = None
    subject: NewSubjectInput | None = None
    relation_type: ParkingSubjectRelationType
    is_primary: bool = False
    source: Literal["manual"] = "manual"
    started_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def require_exact_subject_source(self) -> Self:
        if (self.subject_id is None) == (self.subject is None):
            raise ValueError("provide exactly one of subject_id or subject")
        if self.relation_type == "contact" and self.is_primary:
            raise ValueError("contact relationship cannot be primary")
        return self


class ParkingSubjectBindingData(BaseModel):
    binding_id: UUID
    ledger_id: UUID
    space_id: UUID
    subject: SubjectData
    relation_type: ParkingSubjectRelationType
    is_primary: bool
    source: Literal["manual", "import"]
    status: Literal["active", "inactive"]
    started_at: datetime
    ended_at: datetime | None = None
    version: int
    idempotency_replayed: bool = False


class ParkingSubjectsListData(BaseModel):
    ledger_id: UUID
    space_id: UUID
    items: list[ParkingSubjectBindingData]
    total: int


class BindParkingVehicleRequest(BaseModel):
    vehicle_id: UUID | None = None
    vehicle: NewVehicleInput | None = None
    relation_type: ParkingVehicleRelationType = "resident"
    is_primary: bool = False
    source: Literal["manual"] = "manual"
    started_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def require_exact_vehicle_source(self) -> Self:
        if (self.vehicle_id is None) == (self.vehicle is None):
            raise ValueError("provide exactly one of vehicle_id or vehicle")
        return self


class ParkingVehicleBindingData(BaseModel):
    binding_id: UUID
    ledger_id: UUID
    space_id: UUID
    vehicle: VehicleData
    relation_type: ParkingVehicleRelationType
    is_primary: bool
    source: Literal["manual", "import"]
    status: Literal["active", "inactive"]
    started_at: datetime
    ended_at: datetime | None = None
    version: int
    idempotency_replayed: bool = False


class ParkingVehiclesListData(BaseModel):
    ledger_id: UUID
    space_id: UUID
    items: list[ParkingVehicleBindingData]
    total: int


class UnbindParkingRelationshipRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str = Field(default="", max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        return " ".join(value.strip().split())


class ParkingRelationshipUnboundData(BaseModel):
    binding_id: UUID
    ledger_id: UUID
    space_id: UUID
    related_id: UUID
    status: Literal["inactive"]
    occupancy: ParkingOccupancy
    ended_at: datetime
    version: int
    idempotency_replayed: bool = False


class ParkingSpaceDetailData(BaseModel):
    space: ParkingSpaceSummaryData
    subjects: ParkingSubjectsListData
    vehicles: ParkingVehiclesListData
    files: list[FileBindingData]
