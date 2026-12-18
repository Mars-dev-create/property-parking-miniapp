from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.core.business_clock import DEFAULT_BUSINESS_TIMEZONE, validate_business_timezone

CommunityStatus = Literal["active", "inactive", "archived"]


def _normalize_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


class CreateCommunityRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    city_code: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=200)
    timezone: str = Field(default=DEFAULT_BUSINESS_TIMEZONE, max_length=64)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = _normalize_text(value)
        if len(normalized) < 2:
            raise ValueError("community name must contain at least two characters")
        return normalized

    @field_validator("city_code", "address")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = _normalize_text(value)
        return normalized or None

    @field_validator("timezone")
    @classmethod
    def normalize_timezone(cls, value: str) -> str:
        return validate_business_timezone(value)


class UpdateCommunityRequest(CreateCommunityRequest):
    expected_version: int = Field(ge=1)
    reason: str = Field(default="", max_length=200)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        return _normalize_text(value)


class CommunityRiskActionRequest(BaseModel):
    expected_version: int = Field(ge=1)
    reason: str = Field(default="", max_length=200)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        return _normalize_text(value)


class CommunityProtectionData(BaseModel):
    has_business_data: bool
    can_deactivate: bool
    can_delete: bool
    reasons: list[str] = Field(default_factory=list)


class CommunityListItem(BaseModel):
    community_id: UUID
    tenant_id: UUID
    name: str
    city_code: str | None
    has_address: bool
    logo_file_id: UUID | None = None
    timezone: str
    status: CommunityStatus
    version: int
    building_count: int
    room_count: int
    shop_count: int
    parking_ledger_count: int
    created_at: datetime
    updated_at: datetime
    protection: CommunityProtectionData


class CommunityListData(BaseModel):
    items: list[CommunityListItem]


class CommunityDetailData(CommunityListItem):
    address: str | None


class CommunityMutationData(CommunityDetailData):
    idempotency_replayed: bool


class CommunityLogoData(BaseModel):
    community_id: UUID
    file_id: UUID
    content_type: Literal["image/jpeg", "image/png"]
    size_bytes: int = Field(ge=1, le=5 * 1024 * 1024)
    idempotency_replayed: bool = False


class CommunityDeletedData(BaseModel):
    community_id: UUID
    deleted: Literal[True]
    idempotency_replayed: bool
