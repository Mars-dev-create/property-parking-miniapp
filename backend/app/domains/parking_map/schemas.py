from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, model_validator


class MapBounds(BaseModel):
    min_x: float
    min_y: float
    max_x: float
    max_y: float

    @model_validator(mode="after")
    def valid_bounds(self) -> "MapBounds":
        if self.max_x <= self.min_x or self.max_y <= self.min_y:
            raise ValueError("map bounds must have positive width and height")
        return self


class CreateParkingMapRequest(BaseModel):
    ledger_id: UUID
    floor_no: str = Field(min_length=1, max_length=32)
    zone_code: str | None = Field(default=None, max_length=32)
    bounds: MapBounds
    accuracy: Literal["visual", "calibrated", "cad"] = "visual"


class SaveParkingMapDocumentRequest(BaseModel):
    expected_version: int = Field(ge=0)
    document: dict[str, object]


class ValidateParkingMapDocumentRequest(BaseModel):
    document: dict[str, object]


class ValidateParkingMapBindingsRequest(BaseModel):
    document: dict[str, object]


class CrossFloorCopyPreviewRequest(BaseModel):
    target_floor_no: str = Field(min_length=1, max_length=32)
    target_zone_code: str | None = Field(default=None, max_length=32)
    expected_source_version: int = Field(ge=0)


class ConfirmCrossFloorCopyRequest(CrossFloorCopyPreviewRequest):
    expected_target_version: int | None = Field(default=None, ge=0)
    preview_hash: str = Field(min_length=64, max_length=64)


class ParkingMapSummaryData(BaseModel):
    id: UUID
    tenant_id: UUID
    community_id: UUID
    ledger_id: UUID
    floor_no: str
    zone_code: str | None
    accuracy: Literal["visual", "calibrated", "cad"]
    version: int
    current_published_version_id: UUID | None
    created_at: AwareDatetime
    updated_at: AwareDatetime


class ParkingMapVersionSummaryData(BaseModel):
    id: UUID
    map_id: UUID
    version_no: int
    document_hash: str
    published_at: AwareDatetime


class ParkingMapVersionData(ParkingMapVersionSummaryData):
    document: dict[str, object]


class ParkingMapValidationIssueData(BaseModel):
    code: str
    path: str
    message: str
    severity: Literal["error", "warning"]
    element_ids: list[str] = Field(default_factory=list)


class ParkingMapBindingValidationItemData(BaseModel):
    element_id: str
    parking_space_id: UUID | None = None
    space_no: str | None = None
    position_order: int | None = None
    status: Literal["bound", "unmatched", "conflict", "invalid"]
    message: str


class ParkingMapBindingValidationData(BaseModel):
    items: list[ParkingMapBindingValidationItemData]
    bound_count: int
    unmatched_count: int
    conflict_count: int
    invalid_count: int
    valid: bool


class ParkingMapValidationData(BaseModel):
    errors: list[ParkingMapValidationIssueData]
    warnings: list[ParkingMapValidationIssueData]
    binding: ParkingMapBindingValidationData
    can_save: bool


class CrossFloorCopyPreviewData(BaseModel):
    source_map_id: UUID
    source_version: int
    target_map_id: UUID | None
    target_version: int | None
    target_floor_no: str
    target_zone_code: str | None
    document: dict[str, object]
    preview_hash: str
    copied_element_count: int
    copied_parking_count: int
    binding: ParkingMapBindingValidationData
    errors: list[ParkingMapValidationIssueData]
    warnings: list[ParkingMapValidationIssueData]
    can_confirm: bool


class CrossFloorCopyResultData(BaseModel):
    map: ParkingMapSummaryData
    version: ParkingMapVersionData
