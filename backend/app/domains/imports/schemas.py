from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class ImportErrorData(BaseModel):
    sheet: str
    row: int
    column: str
    message: str


class ImportSummaryData(BaseModel):
    building_count: int = 0
    room_count: int = 0
    person_count: int = 0
    person_binding_count: int = 0
    vehicle_count: int = 0
    vehicle_binding_count: int = 0
    error_count: int = 0


class ImportPreflightData(BaseModel):
    import_id: UUID
    status: Literal["preflight_ready", "invalid"]
    original_name: str
    size_bytes: int
    expires_at: datetime
    summary: ImportSummaryData
    errors: list[ImportErrorData]
    can_confirm: bool


class ImportConfirmData(BaseModel):
    import_id: UUID
    status: Literal["completed"]
    summary: ImportSummaryData
    imported_at: datetime
    idempotency_replayed: bool = False
