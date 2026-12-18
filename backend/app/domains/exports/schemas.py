from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

ExportType = Literal[
    "statistics_workbook",
    "rooms",
    "room_utilities",
    "owners",
    "residents",
    "property_arrears",
    "property_paid",
    "property_fee_arrears",
    "property_fee_paid",
    "shops",
    "shop_arrears",
    "shop_paid",
    "shop_fee_arrears",
    "shop_fee_paid",
    "parking_spaces",
    "vehicles",
    "annual_parking_fees",
    "shop_utilities",
    "parking_utilities",
]
WorkbookSheetType = Literal[
    "rooms",
    "room_utilities",
    "owners",
    "residents",
    "property_arrears",
    "property_paid",
    "shops",
    "shop_arrears",
    "shop_paid",
    "parking_spaces",
    "vehicles",
    "annual_parking_fees",
    "shop_utilities",
    "parking_utilities",
]
ExportFormat = Literal["csv", "xlsx"]
ExportJobStatus = Literal[
    "queued",
    "running",
    "succeeded",
    "failed",
    "cancelled",
    "expired",
]
MaskingPolicy = Literal["full", "masked"]


class ExportFieldData(BaseModel):
    code: str
    label: str
    sensitive: bool = False


class ExportTypeData(BaseModel):
    export_type: ExportType
    label: str
    description: str
    fields: list[ExportFieldData]
    available: bool
    unavailable_reason: str | None = None


class ExportCatalogData(BaseModel):
    types: list[ExportTypeData]
    masking_policy: MaskingPolicy
    masking_description: str


class CreateExportRequest(BaseModel):
    export_type: ExportType
    export_types: list[WorkbookSheetType] = Field(default_factory=list, max_length=14)
    output_format: ExportFormat = "xlsx"
    year: int | None = Field(default=None, ge=2000, le=2100)
    month: int | None = Field(default=None, ge=1, le=12)
    building_id: UUID | None = None
    parking_ledger_id: UUID | None = None

    @model_validator(mode="after")
    def validate_filters(self) -> Self:
        if self.export_type == "statistics_workbook":
            if not self.export_types:
                raise ValueError("export_types is required for a statistics workbook")
            if len(self.export_types) != len(set(self.export_types)):
                raise ValueError("statistics workbook export types must be unique")
            if self.output_format != "xlsx":
                raise ValueError("statistics workbook only supports xlsx")
            selected_types = set(self.export_types)
        else:
            if self.export_types:
                raise ValueError("export_types is only supported for a statistics workbook")
            selected_types = {self.export_type}
        year_types = {
            "property_arrears",
            "property_paid",
            "property_fee_arrears",
            "property_fee_paid",
            "shop_arrears",
            "shop_paid",
            "shop_fee_arrears",
            "shop_fee_paid",
            "annual_parking_fees",
            "shop_utilities",
            "parking_utilities",
            "room_utilities",
        }
        if selected_types & year_types and self.year is None:
            raise ValueError("year is required for the selected export type")
        if self.month is not None and self.year is None:
            raise ValueError("year is required when month is selected")
        parking_types = {
            "parking_spaces",
            "vehicles",
            "annual_parking_fees",
            "parking_utilities",
        }
        if self.building_id is not None and selected_types & parking_types:
            raise ValueError("building filter cannot be mapped to the selected export type")
        if self.parking_ledger_id is not None and not selected_types <= parking_types:
            raise ValueError("parking ledger filter cannot be mapped to the selected export type")
        return self


class ExportJobData(BaseModel):
    export_id: UUID
    export_type: ExportType
    output_format: ExportFormat
    label: str
    status: ExportJobStatus
    progress_percent: int = Field(ge=0, le=100)
    filters: dict[str, str | int | list[str]]
    field_codes: list[str]
    masking_policy: MaskingPolicy
    row_count: int | None = Field(default=None, ge=0)
    size_bytes: int | None = Field(default=None, ge=1)
    failure_code: str | None = None
    failure_summary: str | None = None
    cancel_requested: bool
    attempt_count: int = Field(ge=0)
    version: int = Field(ge=1)
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    downloadable: bool
    cancellable: bool
    retryable: bool


class ExportJobListData(BaseModel):
    items: list[ExportJobData]
    next_cursor: str | None = None
    has_more: bool


class ExportActionRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str = Field(min_length=2, max_length=500)


class ExportMutationData(BaseModel):
    job: ExportJobData
    idempotency_replayed: bool = False


class ExportDownloadGrantData(BaseModel):
    export_id: UUID
    token: str = Field(min_length=32, max_length=200)
    expires_at: datetime
    header_name: Literal["X-Export-Download-Token"] = "X-Export-Download-Token"
