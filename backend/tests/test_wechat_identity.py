from datetime import UTC, datetime

import pytest
from pydantic import SecretStr, ValidationError

from app.domains.identity.schemas import (
    PrivacyConsentCreate,
    WechatIdentity,
    WechatLoginCode,
)
from app.domains.identity.service import WechatIdentityService


class FakeWechatAuthProvider:
    def __init__(self) -> None:
        self.received_codes: list[str] = []

    async def exchange_code(self, code: str) -> WechatIdentity:
        self.received_codes.append(code)
        return WechatIdentity(
            openid="fake-openid",
            unionid=None,
            session_key=SecretStr("not-a-real-session-key"),
        )


@pytest.mark.parametrize("value", ["", "   ", "code with spaces", "line\nbreak"])
def test_wechat_code_rejects_blank_or_whitespace(value: str) -> None:
    with pytest.raises(ValidationError):
        WechatLoginCode(code=value)


@pytest.mark.anyio
async def test_identity_service_uses_provider_without_exposing_session_key() -> None:
    provider = FakeWechatAuthProvider()
    service = WechatIdentityService(provider)

    identity = await service.resolve_identity(WechatLoginCode(code="temporary-code"))

    assert provider.received_codes == ["temporary-code"]
    assert identity.openid == "fake-openid"
    assert "not-a-real-session-key" not in repr(identity)
    assert identity.session_key.get_secret_value() == "not-a-real-session-key"


def test_privacy_consent_requires_current_versions_and_aware_time() -> None:
    consent = PrivacyConsentCreate(
        privacy_policy_version="2026-08-04-v1",
        service_terms_version="2026-08-04-v1",
        agreed=True,
        consented_at=datetime(2026, 8, 4, 1, 0, tzinfo=UTC),
    )

    assert consent.agreed is True
    assert consent.consented_at.tzinfo is UTC


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("agreed", False),
        ("privacy_policy_version", "latest"),
        ("service_terms_version", "v1"),
        ("consented_at", datetime(2026, 8, 4, 1, 0)),
    ],
)
def test_privacy_consent_rejects_ambiguous_values(field: str, value: object) -> None:
    payload: dict[str, object] = {
        "privacy_policy_version": "2026-08-04-v1",
        "service_terms_version": "2026-08-04-v1",
        "agreed": True,
        "consented_at": datetime(2026, 8, 4, 1, 0, tzinfo=UTC),
    }
    payload[field] = value

    with pytest.raises(ValidationError):
        PrivacyConsentCreate.model_validate(payload)
