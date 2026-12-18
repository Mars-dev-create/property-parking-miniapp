from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

PermissionRisk = Literal["low", "medium", "high"]


class PermissionCatalogItemData(BaseModel):
    code: str
    name: str
    description: str
    risk_level: PermissionRisk
    category: str


class ManagedRoleData(BaseModel):
    role_id: UUID
    code: str
    name: str
    is_system: bool
    permissions: list[str]
    permission_count: int = Field(ge=0)
    active_member_count: int = Field(ge=0)
    version: int = Field(ge=1)
    can_copy: bool
    can_edit: bool
    can_deactivate: bool


class RoleOverviewData(BaseModel):
    permissions: list[PermissionCatalogItemData]
    system_roles: list[ManagedRoleData]
    custom_roles: list[ManagedRoleData]


class RolePermissionsInput(BaseModel):
    permissions: dict[str, bool]


class CreateRoleRequest(RolePermissionsInput):
    name: str = Field(min_length=2, max_length=80)
    reason: str = Field(default="", max_length=200)

    @field_validator("name", "reason", mode="before")
    @classmethod
    def normalize_text(cls, value: str | None) -> str:
        return " ".join((value or "").strip().split())


class CopyRoleRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    reason: str = Field(default="", max_length=200)

    @field_validator("name", "reason", mode="before")
    @classmethod
    def normalize_text(cls, value: str | None) -> str:
        return " ".join((value or "").strip().split())


class UpdateRoleRequest(RolePermissionsInput):
    expected_version: int = Field(ge=1)
    name: str = Field(min_length=2, max_length=80)
    reason: str = Field(default="", max_length=200)

    @field_validator("name", "reason", mode="before")
    @classmethod
    def normalize_text(cls, value: str | None) -> str:
        return " ".join((value or "").strip().split())


class DeactivateRoleRequest(BaseModel):
    expected_version: int = Field(ge=1)
    reason: str = Field(default="", max_length=200)

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str:
        return " ".join((value or "").strip().split())


class RoleMutationData(ManagedRoleData):
    idempotency_replayed: bool


class DeactivatedRoleData(BaseModel):
    role_id: UUID
    code: str
    name: str
    version: int = Field(ge=1)
    deactivated: bool
    idempotency_replayed: bool
