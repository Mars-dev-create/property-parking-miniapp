from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

AuditResult = Literal["succeeded"]


class AuditLogListItemData(BaseModel):
    audit_id: UUID
    action: str
    resource_type: str
    resource_id: UUID
    actor_user_id: UUID
    actor_display_name: str
    reason: str | None
    request_id: str
    result: AuditResult = "succeeded"
    created_at: datetime


class AuditLogListData(BaseModel):
    items: list[AuditLogListItemData]
    next_cursor: str | None = None
    has_more: bool


class AuditLogDetailData(AuditLogListItemData):
    before_summary: dict[str, object]
    after_summary: dict[str, object]


class AuditLogFilters(BaseModel):
    action: str | None = Field(default=None, min_length=3, max_length=128)
    actor_user_id: UUID | None = None
    resource_type: str | None = Field(default=None, min_length=2, max_length=64)
    from_time: datetime | None = None
    to_time: datetime | None = None
    cursor: str | None = Field(default=None, max_length=1024)
    page_size: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def validate_time_range(self) -> "AuditLogFilters":
        if self.from_time is not None and self.from_time.tzinfo is None:
            raise ValueError("from_time must include timezone")
        if self.to_time is not None and self.to_time.tzinfo is None:
            raise ValueError("to_time must include timezone")
        if (
            self.from_time is not None
            and self.to_time is not None
            and self.to_time < self.from_time
        ):
            raise ValueError("to_time must not be earlier than from_time")
        return self
