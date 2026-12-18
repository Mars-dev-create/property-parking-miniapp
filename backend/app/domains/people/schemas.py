from __future__ import annotations

import re
from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

from app.domains.people.security import (
    normalize_credit_code,
    normalize_id_card,
    normalize_phone,
)

SubjectType = Literal["individual", "organization"]
ContactType = Literal["phone"]
ContactLabel = Literal["mobile", "home", "work", "other"]
RelationType = Literal[
    "primary_owner",
    "co_owner",
    "tenant",
    "operator",
    "user",
    "contact",
]
BindingSource = Literal["manual", "import", "invitation", "self_claim"]


def normalize_display_name(value: str, *, field_name: str) -> str:
    normalized = re.sub(r"\s+", " ", value.strip())
    if not normalized:
        raise ValueError(f"{field_name} must not be blank")
    return normalized


class SubjectContactInput(BaseModel):
    value: SecretStr
    contact_type: ContactType = "phone"
    label: ContactLabel = "mobile"
    is_primary: bool = False

    @field_validator("value")
    @classmethod
    def normalize_value(cls, value: SecretStr) -> SecretStr:
        return normalize_phone(value)


class NewSubjectInput(BaseModel):
    subject_type: SubjectType = "individual"
    individual_name: str | None = Field(default=None, min_length=1, max_length=80)
    organization_name: str | None = Field(default=None, min_length=1, max_length=160)
    credit_code: SecretStr | None = Field(default=None, min_length=18, max_length=24)
    # 个人身份证：仅 individual 主体可填，服务端加密存储并回传脱敏值
    id_card: SecretStr | None = Field(default=None, min_length=18, max_length=18)
    contacts: list[SubjectContactInput] = Field(default_factory=list, max_length=10)
    note: SecretStr | None = None

    @field_validator("individual_name")
    @classmethod
    def normalize_individual_name(cls, value: str | None) -> str | None:
        return (
            normalize_display_name(value, field_name="individual name")
            if value is not None
            else None
        )

    @field_validator("organization_name")
    @classmethod
    def normalize_organization_name(cls, value: str | None) -> str | None:
        return (
            normalize_display_name(value, field_name="organization name")
            if value is not None
            else None
        )

    @field_validator("credit_code")
    @classmethod
    def normalize_credit_code_value(cls, value: SecretStr | None) -> SecretStr | None:
        return normalize_credit_code(value) if value is not None else None

    @field_validator("id_card")
    @classmethod
    def normalize_id_card_value(cls, value: SecretStr | None) -> SecretStr | None:
        return normalize_id_card(value) if value is not None else None

    @model_validator(mode="after")
    def validate_shape(self) -> Self:
        if self.subject_type == "individual":
            if self.individual_name is None:
                raise ValueError("individual subject requires individual_name")
            if self.organization_name is not None or self.credit_code is not None:
                raise ValueError("individual subject cannot contain organization fields")
        else:
            if self.organization_name is None or self.credit_code is None:
                raise ValueError("organization subject requires organization_name and credit_code")
            if self.individual_name is not None:
                raise ValueError("organization subject cannot contain individual_name")
            # 身份证属于自然人，企业主体不接受该字段
            if self.id_card is not None:
                raise ValueError("organization subject cannot contain id_card")
        primary_count = sum(contact.is_primary for contact in self.contacts)
        if self.contacts and primary_count != 1:
            raise ValueError("subject with contacts must contain exactly one primary contact")
        values = [contact.value.get_secret_value() for contact in self.contacts]
        if len(values) != len(set(values)):
            raise ValueError("subject contact list must not contain duplicates")
        return self


class BindRoomSubjectRequest(BaseModel):
    subject_id: UUID | None = None
    subject: NewSubjectInput | None = None
    relation_type: RelationType
    source: Literal["manual"] = "manual"
    started_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def require_exact_subject_source(self) -> Self:
        if (self.subject_id is None) == (self.subject is None):
            raise ValueError("provide exactly one of subject_id or subject")
        return self


class UpdateSubjectRequest(BaseModel):
    version: int = Field(ge=1)
    individual_name: str | None = Field(default=None, min_length=1, max_length=80)
    organization_name: str | None = Field(default=None, min_length=1, max_length=160)
    credit_code: SecretStr | None = Field(default=None, min_length=18, max_length=24)
    # 身份证：传 null 表示清除，传值表示覆盖保存
    id_card: SecretStr | None = Field(default=None, min_length=18, max_length=18)
    contacts: list[SubjectContactInput] | None = Field(default=None, max_length=10)
    note: SecretStr | None = None

    @field_validator("individual_name")
    @classmethod
    def normalize_individual_name(cls, value: str | None) -> str | None:
        return (
            normalize_display_name(value, field_name="individual name")
            if value is not None
            else None
        )

    @field_validator("organization_name")
    @classmethod
    def normalize_organization_name(cls, value: str | None) -> str | None:
        return (
            normalize_display_name(value, field_name="organization name")
            if value is not None
            else None
        )

    @field_validator("credit_code")
    @classmethod
    def normalize_credit_code_value(cls, value: SecretStr | None) -> SecretStr | None:
        return normalize_credit_code(value) if value is not None else None

    @field_validator("id_card")
    @classmethod
    def normalize_id_card_value(cls, value: SecretStr | None) -> SecretStr | None:
        return normalize_id_card(value) if value is not None else None

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        if not (self.model_fields_set - {"version"}):
            raise ValueError("subject update must contain at least one changed field")
        if self.contacts is not None:
            primary_count = sum(contact.is_primary for contact in self.contacts)
            if self.contacts and primary_count != 1:
                raise ValueError("subject with contacts must contain exactly one primary contact")
            values = [contact.value.get_secret_value() for contact in self.contacts]
            if len(values) != len(set(values)):
                raise ValueError("subject contact list must not contain duplicates")
        return self


class UpdateRoomSubjectBindingRequest(BaseModel):
    version: int = Field(ge=1)
    relation_type: RelationType


class UnbindRoomSubjectRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str = Field(min_length=2, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = re.sub(r"\s+", " ", value.strip())
        if len(normalized) < 2:
            raise ValueError("unbind reason must contain at least 2 characters")
        return normalized


class SubjectContactData(BaseModel):
    contact_id: UUID
    contact_type: ContactType
    label: ContactLabel
    is_primary: bool
    display_value: str
    full_value: str | None = None


class SubjectAssetData(BaseModel):
    asset_type: Literal["room", "shop", "parking"]
    asset_id: UUID
    asset_label: str
    binding_id: UUID
    relation_type: RelationType | Literal["owner", "tenant", "operator", "user", "contact"]
    status: Literal["active", "inactive"]
    started_at: datetime
    ended_at: datetime | None = None


class SubjectData(BaseModel):
    subject_id: UUID
    tenant_id: UUID
    subject_type: SubjectType
    display_name: str
    individual_name: str | None = None
    organization_name: str | None = None
    display_credit_code: str | None = None
    full_credit_code: str | None = None
    # 身份证：默认只返回脱敏值；include_sensitive=true 且调用者有 building.write 时才回传明文
    display_id_card: str | None = None
    full_id_card: str | None = None
    status: Literal["active", "inactive"]
    version: int
    contacts: list[SubjectContactData]
    assets: list[SubjectAssetData] = Field(default_factory=list)
    has_note: bool
    note: str | None = None
    idempotency_replayed: bool = False


class RoomSubjectBindingData(BaseModel):
    binding_id: UUID
    room_id: UUID
    subject: SubjectData
    relation_type: RelationType
    source: BindingSource
    status: Literal["active", "inactive"]
    started_at: datetime
    ended_at: datetime | None = None
    version: int
    idempotency_replayed: bool = False


class RoomSubjectsListData(BaseModel):
    room_id: UUID
    items: list[RoomSubjectBindingData]
    total: int


class SubjectSearchItemData(BaseModel):
    subject: SubjectData
    asset_labels: list[str]


class SubjectSearchRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    phone: SecretStr | None = Field(default=None, min_length=8, max_length=32)
    credit_code: SecretStr | None = Field(default=None, min_length=18, max_length=24)
    subject_type: SubjectType | None = None
    cursor: str | None = Field(default=None, max_length=1024)
    page_size: int = Field(default=20, ge=1, le=50)

    @field_validator("name")
    @classmethod
    def normalize_search_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = re.sub(r"\s+", " ", value.strip())
        return normalized or None

    @field_validator("credit_code")
    @classmethod
    def normalize_search_credit_code(cls, value: SecretStr | None) -> SecretStr | None:
        return normalize_credit_code(value) if value is not None else None


class SubjectSearchData(BaseModel):
    items: list[SubjectSearchItemData]
    next_cursor: str | None = None
    has_more: bool


class RoomSubjectUnboundData(BaseModel):
    binding_id: UUID
    room_id: UUID
    subject_id: UUID
    status: Literal["inactive"]
    ended_at: datetime
    version: int
    idempotency_replayed: bool = False


class ProtectedContactData(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    value_hash: str
    value_ciphertext: bytes
    display_value: str
