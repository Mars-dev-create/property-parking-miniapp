from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

MemberStatus = Literal["active", "suspended", "removed"]
MemberScopeType = Literal[
    "TENANT_ALL",
    "COMMUNITY_SET",
    "BUILDING_SET",
    "TEAM_SET",
    "SELF",
]


class MemberGroupData(BaseModel):
    id: UUID
    name: str
    community_id: UUID | None
    default_role_code: str
    default_role_name: str
    invite_expires_in_hours: int
    invite_max_uses: int


class MemberBuildingData(BaseModel):
    id: UUID
    community_id: UUID
    name: str
    status: str
    selected: bool


class MemberRoleData(BaseModel):
    code: str
    name: str
    permissions: list[str]
    assignable: bool


class ManagedMemberData(BaseModel):
    membership_id: UUID
    group_id: UUID
    group_name: str
    community_id: UUID | None
    user_id: UUID
    display_name: str
    role_code: str
    role_name: str
    data_scope_type: str
    community_ids: list[UUID]
    building_ids: list[UUID]
    status: str
    joined_at: datetime
    left_at: datetime | None
    version: int
    is_self: bool
    is_owner: bool
    is_group_owner: bool = False
    effective_permissions: list[str] = Field(default_factory=list)


class MemberMetadataData(BaseModel):
    roles: list[MemberRoleData]
    total_members: int = 0
    active_invitation_count: int = 0
    unused_invitation_count: int = 0


class MemberGroupListData(BaseModel):
    items: list[MemberGroupData]
    next_cursor: str | None = None
    has_more: bool


class MemberListData(BaseModel):
    items: list[ManagedMemberData]
    next_cursor: str | None = None
    has_more: bool


class MemberBuildingListData(BaseModel):
    items: list[MemberBuildingData]
    next_cursor: str | None = None
    has_more: bool


class UpdateMemberRequest(BaseModel):
    version: int = Field(ge=1)
    role_code: str = Field(min_length=2, max_length=64)
    data_scope_type: MemberScopeType
    community_ids: list[UUID] = Field(default_factory=list, max_length=100)
    building_ids: list[UUID] = Field(default_factory=list, max_length=500)
    status: MemberStatus
    reason: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def validate_scope(self) -> "UpdateMemberRequest":
        unique_community_ids = list(dict.fromkeys(self.community_ids))
        unique_building_ids = list(dict.fromkeys(self.building_ids))
        if self.data_scope_type == "TENANT_ALL" and (unique_community_ids or unique_building_ids):
            raise ValueError("TENANT_ALL cannot include resource IDs")
        if self.data_scope_type == "COMMUNITY_SET" and not unique_community_ids:
            raise ValueError("COMMUNITY_SET requires at least one community ID")
        if self.data_scope_type == "COMMUNITY_SET" and unique_building_ids:
            raise ValueError("COMMUNITY_SET cannot include building IDs")
        if self.data_scope_type == "BUILDING_SET" and not unique_building_ids:
            raise ValueError("BUILDING_SET requires at least one building ID")
        if self.data_scope_type == "BUILDING_SET" and unique_community_ids:
            raise ValueError("BUILDING_SET cannot include community IDs")
        if self.data_scope_type == "SELF" and (unique_community_ids or unique_building_ids):
            raise ValueError("SELF cannot include client-selected resource IDs")
        if self.data_scope_type == "TEAM_SET" and (unique_community_ids or unique_building_ids):
            raise ValueError("TEAM_SET cannot include client-selected resource IDs")
        self.community_ids = unique_community_ids
        self.building_ids = unique_building_ids
        self.role_code = self.role_code.strip().upper()
        self.reason = self.reason.strip()
        return self


class UpdateMemberData(ManagedMemberData):
    idempotency_replayed: bool


class MemberPermissionData(BaseModel):
    membership_id: UUID
    role_code: str
    role_permissions: list[str]
    overrides: dict[str, bool]
    version: int


class UpdateMemberPermissionsRequest(BaseModel):
    version: int = Field(ge=1)
    overrides: dict[str, bool] = Field(default_factory=dict, max_length=500)
    reason: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def normalize(self) -> "UpdateMemberPermissionsRequest":
        self.overrides = {code.strip(): bool(allowed) for code, allowed in self.overrides.items()}
        self.reason = self.reason.strip()
        return self
