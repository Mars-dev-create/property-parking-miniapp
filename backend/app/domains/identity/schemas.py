from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, SecretStr, field_validator


class WechatLoginCode(BaseModel):
    code: str = Field(min_length=1, max_length=256)

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized or any(character.isspace() for character in normalized):
            raise ValueError("wechat login code must not be blank or contain whitespace")
        return normalized


class WechatIdentity(BaseModel):
    openid: str = Field(min_length=1, max_length=128)
    unionid: str | None = Field(default=None, max_length=128)
    session_key: SecretStr


class PrivacyConsentCreate(BaseModel):
    privacy_policy_version: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-v[0-9]+$")
    service_terms_version: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-v[0-9]+$")
    agreed: Literal[True]
    consented_at: AwareDatetime


class WechatLoginRequest(WechatLoginCode):
    privacy_consent: PrivacyConsentCreate


class AuthenticatedUserSummary(BaseModel):
    id: UUID
    status: str
    requires_onboarding: bool


class WechatLoginData(BaseModel):
    access_token: str
    refresh_token: str
    expires_at: AwareDatetime
    refresh_expires_at: AwareDatetime
    user: AuthenticatedUserSummary


class RefreshSessionRequest(BaseModel):
    refresh_token: str = Field(min_length=32, max_length=512)


class BindSessionScopeRequest(BaseModel):
    tenant_id: UUID
    community_id: UUID


class AvailableScopeData(BaseModel):
    tenant_id: UUID
    tenant_name: str
    community_id: UUID
    community_name: str
    community_timezone: str
    role_codes: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)


class SessionSummaryData(BaseModel):
    session_id: UUID
    user_id: UUID
    tenant_id: UUID | None
    community_id: UUID | None
    community_timezone: str | None = None
    business_date: date | None = None
    business_year: int | None = Field(default=None, ge=2000, le=2100)
    role_codes: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    expires_at: AwareDatetime


class SessionTokensData(BaseModel):
    access_token: str
    refresh_token: str
    expires_at: AwareDatetime
    refresh_expires_at: AwareDatetime
    session: SessionSummaryData


class LogoutData(BaseModel):
    status: Literal["logged_out"]
