from __future__ import annotations

from typing import Any, Literal, Protocol
from urllib.parse import urlsplit

import httpx
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.core.observability import start_span
from app.domains.identity.schemas import WechatIdentity


class WechatAuthProvider(Protocol):
    async def exchange_code(self, code: str) -> WechatIdentity:
        """Exchange a one-time WeChat code without logging or persisting it."""
        ...


class WechatProviderUnavailableError(RuntimeError):
    """Raised when WeChat is unavailable or returns an invalid upstream response."""


class WechatCodeRejectedError(ValueError):
    """Raised when WeChat rejects an invalid, expired or already-used login code."""


class UnavailableWechatAuthProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        del code
        raise WechatProviderUnavailableError("WeChat provider is not configured")


DEVELOPMENT_PERSONA_CODES = frozenset(
    {
        "owner_pro",
        "general_manager",
        "manager_a",
        "clerk_building_1",
        "accountant_a",
        "security_a",
        "utility_worker_1",
        "resident_101",
        "owner_basic",
        "suspended_member",
        "new_owner",
        "new_member",
        "new_team_member",
    }
)


class DevelopmentWechatAuthProvider:
    """Maps a small local-only persona allowlist to deterministic test identities."""

    def __init__(
        self,
        *,
        environment: Literal["development"],
    ) -> None:
        if environment != "development":
            raise ValueError("development identity provider requires development environment")
        self.environment = environment

    async def exchange_code(self, code: str) -> WechatIdentity:
        if code not in DEVELOPMENT_PERSONA_CODES:
            raise WechatCodeRejectedError("development login code was rejected")
        return WechatIdentity(
            openid=f"h5-dev-{code}",
            unionid=None,
            session_key=SecretStr(f"h5-dev-session-{code}"),
        )


class WechatCode2SessionProvider:
    def __init__(
        self,
        *,
        app_id: str,
        app_secret: SecretStr,
        endpoint: str,
        timeout_seconds: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        normalized_app_id = app_id.strip()
        normalized_endpoint = endpoint.strip()
        if not normalized_app_id:
            raise ValueError("WeChat app ID is required")
        if not normalized_endpoint.startswith("https://"):
            raise ValueError("WeChat code2session endpoint must use HTTPS")
        if timeout_seconds <= 0 or timeout_seconds > 30:
            raise ValueError("WeChat request timeout must be between 0 and 30 seconds")
        self.app_id = normalized_app_id
        self.app_secret = app_secret
        self.endpoint = normalized_endpoint
        self.timeout_seconds = timeout_seconds
        self.client = client

    async def exchange_code(self, code: str) -> WechatIdentity:
        params = {
            "appid": self.app_id,
            "secret": self.app_secret.get_secret_value(),
            "js_code": code,
            "grant_type": "authorization_code",
        }
        endpoint = urlsplit(self.endpoint)
        with start_span(
            "wechat.code2session",
            attributes={
                "server.address": endpoint.hostname or "api.weixin.qq.com",
                "server.port": endpoint.port or 443,
                "http.request.method": "GET",
                "http.route": endpoint.path,
            },
        ):
            try:
                if self.client is not None:
                    response = await self.client.get(self.endpoint, params=params)
                else:
                    async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                        response = await client.get(self.endpoint, params=params)
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError) as error:
                raise WechatProviderUnavailableError(
                    "WeChat code2session request failed"
                ) from error

        if not isinstance(payload, dict):
            raise WechatProviderUnavailableError("WeChat returned a non-object response")
        return self._identity_from_payload(payload)

    @staticmethod
    def _identity_from_payload(payload: dict[str, Any]) -> WechatIdentity:
        error_code = payload.get("errcode")
        if error_code not in (None, 0):
            try:
                normalized_error_code = int(error_code)
            except (TypeError, ValueError) as error:
                raise WechatProviderUnavailableError(
                    "WeChat returned an invalid error code"
                ) from error
            if normalized_error_code in {40029, 40163}:
                raise WechatCodeRejectedError("WeChat login code was rejected")
            raise WechatProviderUnavailableError(
                f"WeChat code2session failed with errcode={normalized_error_code}"
            )

        openid = payload.get("openid")
        session_key = payload.get("session_key")
        unionid = payload.get("unionid")
        if not isinstance(openid, str) or not openid.strip():
            raise WechatProviderUnavailableError("WeChat response is missing openid")
        if not isinstance(session_key, str) or not session_key.strip():
            raise WechatProviderUnavailableError("WeChat response is missing session_key")
        if unionid is not None and (not isinstance(unionid, str) or not unionid.strip()):
            raise WechatProviderUnavailableError("WeChat response contains an invalid unionid")
        return WechatIdentity(
            openid=openid,
            unionid=unionid,
            session_key=SecretStr(session_key),
        )


class MockWechatAuthProvider(WechatCode2SessionProvider):
    """Uses the normal code2session contract against the isolated test mock."""


def build_wechat_auth_provider(settings: Settings) -> WechatAuthProvider:
    if settings.wechat_auth_mode == "development_persona":
        return DevelopmentWechatAuthProvider(environment=settings.app_env)
    if settings.wechat_app_id is None or settings.wechat_app_secret is None:
        return UnavailableWechatAuthProvider()
    provider_class = (
        MockWechatAuthProvider
        if settings.wechat_auth_mode == "test_mock"
        else WechatCode2SessionProvider
    )
    return provider_class(
        app_id=settings.wechat_app_id,
        app_secret=settings.wechat_app_secret,
        endpoint=settings.wechat_code2session_url,
        timeout_seconds=settings.wechat_request_timeout_seconds,
    )


def get_wechat_auth_provider() -> WechatAuthProvider:
    return build_wechat_auth_provider(get_settings())
