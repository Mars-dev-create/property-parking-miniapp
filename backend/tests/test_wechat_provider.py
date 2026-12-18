from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.infrastructure.wechat import (
    DEVELOPMENT_PERSONA_CODES,
    DevelopmentWechatAuthProvider,
    MockWechatAuthProvider,
    UnavailableWechatAuthProvider,
    WechatCode2SessionProvider,
    WechatCodeRejectedError,
    WechatProviderUnavailableError,
    build_wechat_auth_provider,
)


def provider_with_response(payload: object, *, status_code: int = 200):
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(status_code, json=payload)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = WechatCode2SessionProvider(
        app_id="wx-test-app-id",
        app_secret=SecretStr("test-wechat-app-secret-never-log"),
        endpoint="https://api.weixin.qq.com/sns/jscode2session",
        timeout_seconds=5,
        client=client,
    )
    return provider, client, requests


@pytest.mark.anyio
async def test_code2session_maps_identity_without_exposing_secret() -> None:
    provider, client, requests = provider_with_response(
        {
            "openid": "openid-from-wechat",
            "unionid": "unionid-from-wechat",
            "session_key": "session-key-from-wechat",
        }
    )
    try:
        identity = await provider.exchange_code("one-time-code")
    finally:
        await client.aclose()

    assert identity.openid == "openid-from-wechat"
    assert identity.unionid == "unionid-from-wechat"
    assert identity.session_key.get_secret_value() == "session-key-from-wechat"
    assert requests[0].url.params["appid"] == "wx-test-app-id"
    assert requests[0].url.params["js_code"] == "one-time-code"
    assert "test-wechat-app-secret-never-log" not in repr(identity)


@pytest.mark.anyio
@pytest.mark.parametrize("error_code", [40029, 40163])
async def test_code2session_rejects_invalid_or_replayed_code(error_code: int) -> None:
    provider, client, _ = provider_with_response(
        {"errcode": error_code, "errmsg": "sensitive upstream wording"}
    )
    try:
        with pytest.raises(WechatCodeRejectedError):
            await provider.exchange_code("rejected-code")
    finally:
        await client.aclose()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "payload",
    [
        {"errcode": 45011, "errmsg": "frequency limit"},
        {"openid": "missing-session-key"},
        {"session_key": "missing-openid"},
    ],
)
async def test_code2session_maps_upstream_failures_to_safe_boundary(payload: object) -> None:
    provider, client, _ = provider_with_response(payload)
    try:
        with pytest.raises(WechatProviderUnavailableError):
            await provider.exchange_code("temporary-code")
    finally:
        await client.aclose()


def test_code2session_requires_https_and_bounded_timeout() -> None:
    with pytest.raises(ValueError, match="HTTPS"):
        WechatCode2SessionProvider(
            app_id="wx-test",
            app_secret=SecretStr("secret"),
            endpoint="http://example.test/code2session",
            timeout_seconds=5,
        )
    with pytest.raises(ValueError, match="timeout"):
        WechatCode2SessionProvider(
            app_id="wx-test",
            app_secret=SecretStr("secret"),
            endpoint="https://example.test/code2session",
            timeout_seconds=60,
        )


@pytest.mark.anyio
async def test_development_provider_only_accepts_fixed_personas() -> None:
    provider = DevelopmentWechatAuthProvider(environment="development")

    identity = await provider.exchange_code("owner_pro")

    assert identity.openid == "h5-dev-owner_pro"
    assert identity.unionid is None
    assert identity.session_key.get_secret_value() == "h5-dev-session-owner_pro"
    assert "owner_pro" in DEVELOPMENT_PERSONA_CODES
    with pytest.raises(WechatCodeRejectedError):
        await provider.exchange_code("owner_pro:tenant=arbitrary:role=superuser")


def test_provider_selection_is_environment_bounded() -> None:
    development = build_wechat_auth_provider(
        Settings(_env_file=None, app_env="development", wechat_auth_mode="development_persona")
    )
    assert isinstance(development, DevelopmentWechatAuthProvider)

    test_mock = build_wechat_auth_provider(
        Settings(
            _env_file=None,
            app_env="test",
            wechat_auth_mode="test_mock",
            wechat_app_id="wx0123456789abcdef",
            wechat_app_secret=SecretStr("test-mock-secret-not-for-production"),
            wechat_code2session_url="https://wechat-mock.example.test/sns/jscode2session",
        )
    )
    assert isinstance(test_mock, MockWechatAuthProvider)

    unavailable = build_wechat_auth_provider(
        Settings(
            _env_file=None,
            app_env="production",
            operator_health_token=SecretStr("production-operator-token-at-least-32-bytes"),
            wechat_message_push_token=SecretStr("production-message-push-token"),
            public_api_base_url="https://api.example.test",
        )
    )
    assert isinstance(unavailable, UnavailableWechatAuthProvider)

    with pytest.raises(ValidationError, match="development_persona"):
        Settings(
            app_env="production",
            wechat_auth_mode="development_persona",
            operator_health_token=SecretStr("production-operator-token-at-least-32-bytes"),
        )

    with pytest.raises(ValidationError, match="WECHAT_AUTH_MODE=test_mock"):
        Settings(
            app_env="staging",
            wechat_auth_mode="test_mock",
            operator_health_token=SecretStr("staging-operator-token-at-least-32-bytes"),
        )

    with pytest.raises(ValidationError, match="APP_ENV=test requires"):
        Settings(_env_file=None, app_env="test")

    with pytest.raises(ValidationError, match="non-official HTTPS"):
        Settings(
            app_env="test",
            wechat_auth_mode="test_mock",
            wechat_app_id="wx0123456789abcdef",
            wechat_app_secret=SecretStr("test-mock-secret-not-for-production"),
        )

    with pytest.raises(ValidationError, match="non-official HTTPS"):
        Settings(
            app_env="test",
            wechat_auth_mode="test_mock",
            wechat_app_id="wx0123456789abcdef",
            wechat_app_secret=SecretStr("test-mock-secret-not-for-production"),
            wechat_code2session_url="https://localhost/sns/jscode2session",
        )


def test_development_provider_cannot_be_constructed_for_production() -> None:
    with pytest.raises(ValueError, match="development environment"):
        DevelopmentWechatAuthProvider(environment="production")  # type: ignore[arg-type]


def test_test_environment_template_requires_isolated_mock_auth() -> None:
    template = Path(__file__).resolve().parents[2] / "deploy" / "self-hosted" / ".env.test.example"

    settings = Settings(_env_file=template)

    assert settings.app_env == "test"
    assert settings.wechat_auth_mode == "test_mock"
    assert settings.wechat_code2session_url.startswith("https://")
    assert "api.weixin.qq.com" not in settings.wechat_code2session_url
