from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class CreateInvitationRequest(BaseModel):
    group_id: UUID
    max_uses: int | None = Field(default=None, ge=1, le=20)
    expires_in_hours: int | None = Field(default=None, ge=1, le=168)


class CreateInvitationData(BaseModel):
    invitation_id: UUID
    tenant_id: UUID
    community_id: UUID
    group_id: UUID
    default_role_code: str
    code: str
    expires_at: datetime
    max_uses: int
    used_count: int
    status: str
    idempotency_replayed: bool


class AcceptInvitationRequest(BaseModel):
    code: str = Field(min_length=6, max_length=6)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if len(normalized) != 6 or not normalized.isalnum() or not normalized.isascii():
            raise ValueError("invitation code must contain 6 uppercase letters or digits")
        return normalized


class AcceptInvitationData(BaseModel):
    invitation_id: UUID
    membership_id: UUID
    tenant_id: UUID
    community_id: UUID
    group_id: UUID
    role_code: str
    used_count: int
    max_uses: int
    invitation_status: str
    idempotency_replayed: bool


class RevokeInvitationData(BaseModel):
    invitation_id: UUID
    status: str
    revoked_at: datetime
    idempotency_replayed: bool
