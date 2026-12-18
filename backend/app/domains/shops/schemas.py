from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, SecretStr, field_validator, model_validator

from app.domains.files.schemas import FileBindingData
from app.domains.people.schemas import NewSubjectInput, SubjectData

ShopStatus = Literal["active"]
ShopSubjectRelationType = Literal["owner", "tenant", "operator", "contact"]
BusinessType = Literal["retail", "catering", "service", "office", "warehouse", "other"]
OperationStatus = Literal["unverified", "self_operated", "leased", "vacant", "renovating"]


def _normalize_text(value: str, *, field_name: str) -> str:
    normalized = re.sub(r"\s+", " ", value.strip())
    if not normalized:
        raise ValueError(f"{field_name} must not be blank")
    return normalized


class ShopFields(BaseModel):
    building_id: UUID | None = None
    shop_no: str = Field(min_length=1, max_length=32)
    name: str | None = Field(default=None, max_length=80)
    floor_no: int = Field(ge=-20, le=200)
    area_sqm: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    business_type: BusinessType
    operation_status: OperationStatus = "vacant"
    contact_name: str | None = Field(default=None, max_length=80)
    contact_phone: SecretStr | None = Field(default=None, max_length=20)
    business_hours: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=200)
    remark: SecretStr | None = Field(default=None, max_length=1000)

    @field_validator("shop_no")
    @classmethod
    def normalize_shop_no(cls, value: str) -> str:
        return _normalize_text(value, field_name="shop number")

    @field_validator("floor_no")
    @classmethod
    def reject_ground_zero(cls, value: int) -> int:
        if value == 0:
            raise ValueError("floor number must not be zero")
        return value

    @field_validator("name", "contact_name", "business_hours", "address")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_text(value, field_name="shop text field")

    @field_validator("contact_phone")
    @classmethod
    def normalize_phone(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        digits = re.sub(r"\D", "", value.get_secret_value())
        if not re.fullmatch(r"1[3-9]\d{9}", digits):
            raise ValueError("contact phone must be a valid 11-digit mobile number")
        return SecretStr(digits)


class CreateShopRequest(ShopFields):
    pass


class UpdateShopRequest(BaseModel):
    version: int = Field(ge=1)
    building_id: UUID | None = None
    shop_no: str | None = Field(default=None, min_length=1, max_length=32)
    name: str | None = Field(default=None, max_length=80)
    floor_no: int | None = Field(default=None, ge=-20, le=200)
    area_sqm: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    business_type: BusinessType | None = None
    operation_status: OperationStatus | None = None
    contact_name: str | None = Field(default=None, max_length=80)
    contact_phone: SecretStr | None = Field(default=None, max_length=20)
    business_hours: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=200)
    remark: SecretStr | None = Field(default=None, max_length=1000)

    @field_validator("shop_no")
    @classmethod
    def normalize_shop_no(cls, value: str | None) -> str | None:
        return _normalize_text(value, field_name="shop number") if value is not None else None

    @field_validator("floor_no")
    @classmethod
    def reject_ground_zero(cls, value: int | None) -> int | None:
        if value == 0:
            raise ValueError("floor number must not be zero")
        return value

    @field_validator("name", "contact_name", "business_hours", "address")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_text(value, field_name="shop text field")

    @field_validator("contact_phone")
    @classmethod
    def normalize_phone(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        digits = re.sub(r"\D", "", value.get_secret_value())
        if not re.fullmatch(r"1[3-9]\d{9}", digits):
            raise ValueError("contact phone must be a valid 11-digit mobile number")
        return SecretStr(digits)

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not (self.model_fields_set - {"version"}):
            raise ValueError("shop update must contain at least one changed field")
        return self

    @property
    def clears_building(self) -> bool:
        return "building_id" in self.model_fields_set and self.building_id is None

    @property
    def clears_remark(self) -> bool:
        return "remark" in self.model_fields_set and self.remark is None


class DeleteShopRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_text(value, field_name="delete reason")


class ShopMutationData(BaseModel):
    shop_id: UUID
    shop_no: str
    status: ShopStatus
    version: int
    idempotency_replayed: bool = False


class ShopDeletedData(BaseModel):
    shop_id: UUID
    deleted: Literal[True]
    idempotency_replayed: bool = False


class ShopListSummary(BaseModel):
    total: int = 0
    vacant: int = 0
    leased: int = 0
    self_operated: int = 0
    renovating: int = 0
    unverified: int = 0
    arrears: int = 0


class ShopListItem(BaseModel):
    shop_id: UUID
    building_id: UUID | None = None
    building_name: str | None = None
    shop_no: str
    name: str | None = None
    floor_no: int
    area_sqm: Decimal
    business_type: BusinessType
    operation_status: OperationStatus
    contact_name: str | None = None
    contact_phone: str | None = None
    business_hours: str | None = None
    address: str | None = None
    status: ShopStatus
    version: int
    has_remark: bool
    has_arrears: bool = False


class ShopListData(BaseModel):
    items: list[ShopListItem]
    summary: ShopListSummary = ShopListSummary()
    next_cursor: str | None = None
    has_more: bool


class ShopDetailData(ShopListItem):
    tenant_id: UUID
    community_id: UUID
    remark: str | None = None
    created_at: datetime
    updated_at: datetime


class BindShopSubjectRequest(BaseModel):
    subject_id: UUID | None = None
    subject: NewSubjectInput | None = None
    relation_type: ShopSubjectRelationType
    is_primary: bool = False
    source: Literal["manual"] = "manual"
    started_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def require_exact_subject_source(self) -> Self:
        if (self.subject_id is None) == (self.subject is None):
            raise ValueError("provide exactly one of subject_id or subject")
        return self


class UpdateShopSubjectBindingRequest(BaseModel):
    version: int = Field(ge=1)
    relation_type: ShopSubjectRelationType
    is_primary: bool = False


class UnbindShopSubjectRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str = Field(min_length=2, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = _normalize_text(value, field_name="unbind reason")
        if len(normalized) < 2:
            raise ValueError("unbind reason must contain at least 2 characters")
        return normalized


class ShopSubjectBindingData(BaseModel):
    binding_id: UUID
    shop_id: UUID
    subject: SubjectData
    relation_type: ShopSubjectRelationType
    is_primary: bool
    source: Literal["manual", "import", "self_claim"]
    status: Literal["active", "inactive"]
    started_at: datetime
    ended_at: datetime | None = None
    version: int
    idempotency_replayed: bool = False


class ShopSubjectsListData(BaseModel):
    shop_id: UUID
    items: list[ShopSubjectBindingData]
    total: int


class ShopSubjectUnboundData(BaseModel):
    binding_id: UUID
    shop_id: UUID
    subject_id: UUID
    status: Literal["inactive"]
    ended_at: datetime
    version: int
    idempotency_replayed: bool = False


class ShopAggregateData(BaseModel):
    shop: ShopDetailData
    subjects: ShopSubjectsListData
    files: list[FileBindingData]
