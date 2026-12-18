from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

GroupStatus = Literal["active", "inactive", "archived"]
GroupAssetType = Literal["building", "shop", "parking_ledger"]


class GroupAssetOptionData(BaseModel):
    id: UUID
    name: str
    status: str
    selected: bool


class GroupRoleOptionData(BaseModel):
    id: UUID
    code: str
    name: str
    status: str


class GroupResourceScopeData(BaseModel):
    all_community: bool
    building_ids: list[UUID]
    shop_ids: list[UUID]
    parking_ledger_ids: list[UUID]


class ManagedGroupData(BaseModel):
    group_id: UUID
    name: str
    community_id: UUID | None = None
    community_name: str
    status: GroupStatus
    default_role_code: str
    default_role_name: str
    invite_expires_in_hours: int
    invite_max_uses: int
    active_member_count: int
    active_invitation_count: int
    resources: GroupResourceScopeData
    version: int
    is_owner_group: bool
    is_group_owner: bool = False
    owner_display_name: str | None = None
    invite_code: str | None = None
    invite_code_expires_at: datetime | None = None
    invite_code_used_count: int = 0
    invite_code_max_uses: int = 0
    can_delete: bool


class GroupOverviewData(BaseModel):
    groups: list[ManagedGroupData]
    assignable_roles: list[GroupRoleOptionData]
    total_groups: int = 0
    active_group_count: int = 0
    next_cursor: str | None = None
    has_more: bool


class GroupAssetListData(BaseModel):
    items: list[GroupAssetOptionData]
    next_cursor: str | None = None
    has_more: bool


class CreateGroupRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    # 群组归属小区：新建时必须明确属于哪个小区，保证「每个小区分开」。
    # 存量历史群组可能为 null（跨小区协作组），读取时仍按原逻辑兼容。
    community_id: UUID | None = None
    reason: str = Field(default="", max_length=200)

    @field_validator("name", "reason", mode="before")
    @classmethod
    def normalize_text(cls, value: str | None) -> str:
        return " ".join((value or "").strip().split())


class UpdateGroupRequest(BaseModel):
    expected_version: int = Field(ge=1)
    name: str = Field(min_length=2, max_length=100)
    default_role_code: str = Field(min_length=2, max_length=64)
    invite_expires_in_hours: int = Field(ge=1, le=168)
    invite_max_uses: int = Field(ge=1, le=20)
    all_community: bool = False
    building_ids: list[UUID] = Field(default_factory=list, max_length=500)
    shop_ids: list[UUID] = Field(default_factory=list, max_length=1000)
    parking_ledger_ids: list[UUID] = Field(default_factory=list, max_length=200)
    reason: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def normalize(self) -> "UpdateGroupRequest":
        self.name = " ".join(self.name.strip().split())
        self.default_role_code = self.default_role_code.strip().upper()
        self.reason = " ".join(self.reason.strip().split())
        self.building_ids = list(dict.fromkeys(self.building_ids))
        self.shop_ids = list(dict.fromkeys(self.shop_ids))
        self.parking_ledger_ids = list(dict.fromkeys(self.parking_ledger_ids))
        if self.all_community and (self.building_ids or self.shop_ids or self.parking_ledger_ids):
            raise ValueError("all-community scope cannot include individual assets")
        return self


class GroupActionRequest(BaseModel):
    expected_version: int = Field(ge=1)
    reason: str = Field(default="", max_length=200)

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str:
        return " ".join((value or "").strip().split())


class GroupLeaveRequest(BaseModel):
    successor_user_id: UUID | None = None
    reason: str = Field(default="", max_length=200)

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str:
        return " ".join((value or "").strip().split())


class GroupTransferOwnerRequest(BaseModel):
    successor_user_id: UUID
    reason: str = Field(default="", max_length=200)

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str:
        return " ".join((value or "").strip().split())


class GroupInviteCodeData(BaseModel):
    group_id: UUID
    code: str
    status: Literal["active", "revoked"]
    created_at: datetime
    expires_at: datetime
    max_uses: int
    used_count: int


class GroupInviteCodeRevokedData(BaseModel):
    group_id: UUID
    status: Literal["revoked"]
    revoked_at: datetime


class GroupLeaveData(BaseModel):
    group_id: UUID
    left: bool
    successor_user_id: UUID | None = None
    group_deleted: bool = False
    granted_member_manage: bool = False


class GroupTransferOwnerData(BaseModel):
    group_id: UUID
    owner_user_id: UUID
    granted_member_manage: bool = False


class GroupMutationData(ManagedGroupData):
    idempotency_replayed: bool


class GroupDeletedData(BaseModel):
    group_id: UUID
    deleted: bool
    idempotency_replayed: bool
