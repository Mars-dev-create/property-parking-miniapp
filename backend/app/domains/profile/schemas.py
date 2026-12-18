import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ProfileScopeData(BaseModel):
    tenant_id: UUID
    tenant_name: str
    community_id: UUID
    community_name: str


class ProfileData(BaseModel):
    user_id: UUID
    nickname: str | None
    city_code: str | None
    avatar_file_id: UUID | None
    default_scope: ProfileScopeData | None
    version: int


class ProfileGroupMembershipData(BaseModel):
    group_id: UUID
    group_name: str
    group_status: Literal["active", "inactive", "archived"]
    community_id: UUID
    community_name: str
    role_code: str
    role_name: str
    data_scope_type: Literal[
        "TENANT_ALL",
        "COMMUNITY_SET",
        "BUILDING_SET",
        "TEAM_SET",
        "SELF",
    ]
    joined_at: datetime
    is_owner_group: bool
    is_group_owner: bool = False
    invite_code: str | None = None
    invite_code_expires_at: datetime | None = None
    invite_code_used_count: int = 0
    invite_code_max_uses: int = 0
    # 我在本群的昵称与我对这个群的私有备注，都取自 group_members。
    my_nickname: str | None = None
    my_remark: str | None = None


class ProfileAccessRoleData(BaseModel):
    code: str
    name: str


class ProfileAccessPlanData(BaseModel):
    code: str
    name: str
    status: Literal["trial", "active", "grace", "cancelled", "expired"]
    access_mode: Literal["full", "read_only"]


class ProfilePermissionAccessData(BaseModel):
    code: str
    name: str
    description: str
    category: str
    risk_level: Literal["low", "medium", "high"]
    granted: bool
    entitlement_code: str | None
    entitlement_available: bool
    entitlement_write_allowed: bool


class ProfileAccessSummaryData(BaseModel):
    roles: list[ProfileAccessRoleData]
    plan: ProfileAccessPlanData | None
    permissions: list[ProfilePermissionAccessData]
    can_manage_roles: bool
    can_manage_groups: bool = False
    is_tenant_owner: bool = False


class DefaultProfileScopeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: UUID
    community_id: UUID


class UpdateProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    nickname: str | None = Field(default=None, max_length=80)
    city_code: str | None = Field(default=None, max_length=20)
    default_scope: DefaultProfileScopeInput | None = None

    @field_validator("nickname")
    @classmethod
    def normalize_nickname(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = re.sub(r"\s+", " ", value.strip())
        if not normalized:
            return None
        if len(normalized) < 2:
            raise ValueError("nickname must contain at least two characters")
        return normalized

    @field_validator("city_code")
    @classmethod
    def normalize_city_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            return None
        if not re.fullmatch(r"\d{6}", normalized):
            raise ValueError("city_code must be a six-digit administrative code")
        return normalized

    @model_validator(mode="after")
    def require_a_change(self) -> "UpdateProfileRequest":
        if not ({"nickname", "city_code", "default_scope"} & self.model_fields_set):
            raise ValueError("at least one editable profile field is required")
        return self


class AvatarData(BaseModel):
    file_id: UUID
    content_type: Literal["image/jpeg", "image/png"]
    size_bytes: int
    profile_version: int
    idempotency_replayed: bool = False


class SettingsData(BaseModel):
    in_app_notifications_enabled: bool
    wechat_notifications_enabled: bool
    version: int


class UpdateSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    in_app_notifications_enabled: bool
    wechat_notifications_enabled: bool
