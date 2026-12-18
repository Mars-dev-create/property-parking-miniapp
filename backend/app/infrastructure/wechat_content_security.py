from __future__ import annotations

import asyncio
import time
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import SecretStr

from app.core.config import Settings
from app.domains.chat.moderation import (
    ContentSecurityProvider,
    ContentSecurityUnavailableError,
    ContentSecurityVerdict,
    DisabledContentSecurityProvider,
)

WECHAT_API_BASE_URL = "https://api.weixin.qq.com"
TOKEN_ENDPOINT = "/cgi-bin/token"
TEXT_SECURITY_ENDPOINT = "/wxa/msg_sec_check"
IMAGE_SECURITY_ENDPOINT = "/wxa/img_sec_check"
MEDIA_CHECK_ENDPOINT = "/wxa/media_check_async"
TOKEN_INVALID_CODES = frozenset({40001, 42001})
IMAGE_CONTENT_RISKY_CODE = 87014
TOKEN_EXPIRY_SKEW_SECONDS = 60


def _errcode(payload: dict[str, Any]) -> int:
    value = payload.get("errcode", 0)
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise ContentSecurityUnavailableError(
            "WeChat content security returned an invalid error code"
        ) from error


def _label(payload: dict[str, Any]) -> int | None:
    value = payload.get("label")
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class UnavailableContentSecurityProvider:
    """Enabled provider whose credentials are missing; every check fails closed."""

    name = "wechat"
    enabled = True
    requires_openid = True
    image_mode: Literal["sync", "async"] = "async"

    async def check_text(self, content: str, openid: str | None) -> ContentSecurityVerdict:
        del content, openid
        raise ContentSecurityUnavailableError("WeChat content security is not configured")

    async def check_image(
        self,
        content: bytes,
        content_type: str,
        openid: str | None,
    ) -> ContentSecurityVerdict:
        del content, content_type, openid
        raise ContentSecurityUnavailableError("WeChat content security is not configured")

    async def check_image_async(
        self,
        *,
        media_url: str,
        openid: str | None,
    ) -> str:
        del media_url, openid
        raise ContentSecurityUnavailableError("WeChat content security is not configured")


class WechatContentSecurityProvider:
    """WeChat content moderation for text and images with a cached access token."""

    name = "wechat"
    enabled = True
    requires_openid = True

    def __init__(
        self,
        *,
        app_id: str,
        app_secret: SecretStr,
        scene: int = 2,
        timeout_seconds: float = 5.0,
        base_url: str = WECHAT_API_BASE_URL,
        client: httpx.AsyncClient | None = None,
        image_mode: Literal["sync", "async"] = "async",
    ) -> None:
        normalized_app_id = app_id.strip()
        normalized_base_url = base_url.strip().rstrip("/")
        endpoint = urlsplit(normalized_base_url)
        if not normalized_app_id:
            raise ValueError("WeChat app ID is required")
        if endpoint.scheme != "https" or not endpoint.hostname:
            raise ValueError("WeChat content security base URL must use HTTPS")
        if not 1 <= scene <= 4:
            raise ValueError("WeChat content security scene must be between 1 and 4")
        if timeout_seconds <= 0 or timeout_seconds > 30:
            raise ValueError("WeChat request timeout must be between 0 and 30 seconds")
        if image_mode not in {"sync", "async"}:
            raise ValueError("WeChat image moderation mode must be sync or async")
        self.app_id = normalized_app_id
        self.app_secret = app_secret
        self.scene = scene
        self.timeout_seconds = timeout_seconds
        self.base_url = normalized_base_url
        self.client = client
        self.image_mode = image_mode
        self._token: str | None = None
        self._token_expires_at = 0.0
        self._token_lock = asyncio.Lock()

    async def check_text(self, content: str, openid: str | None) -> ContentSecurityVerdict:
        resolved_openid = self._require_openid(openid)
        payload = await self._check_text_once(
            token=await self._access_token(),
            content=content,
            openid=resolved_openid,
        )
        if _errcode(payload) in TOKEN_INVALID_CODES:
            payload = await self._check_text_once(
                token=await self._access_token(force_refresh=True),
                content=content,
                openid=resolved_openid,
            )
        error_code = _errcode(payload)
        if error_code in TOKEN_INVALID_CODES:
            raise ContentSecurityUnavailableError("WeChat access token was rejected")
        if error_code != 0:
            raise ContentSecurityUnavailableError("WeChat text content security failed")
        result = payload.get("result")
        if not isinstance(result, dict):
            raise ContentSecurityUnavailableError(
                "WeChat text content security returned an invalid result"
            )
        suggest = result.get("suggest")
        if suggest == "pass":
            return ContentSecurityVerdict.passed()
        if suggest in {"review", "risky"}:
            return ContentSecurityVerdict(
                allowed=False,
                suggest=suggest,
                label=_label(result),
            )
        raise ContentSecurityUnavailableError(
            "WeChat text content security returned an unknown suggestion"
        )

    async def check_image(
        self,
        content: bytes,
        content_type: str,
        openid: str | None,
    ) -> ContentSecurityVerdict:
        resolved_openid = self._require_openid(openid)
        if not content:
            raise ContentSecurityUnavailableError("image content is empty")
        payload = await self._check_image_once(
            token=await self._access_token(),
            content=content,
            content_type=content_type,
            openid=resolved_openid,
        )
        if _errcode(payload) in TOKEN_INVALID_CODES:
            payload = await self._check_image_once(
                token=await self._access_token(force_refresh=True),
                content=content,
                content_type=content_type,
                openid=resolved_openid,
            )
        error_code = _errcode(payload)
        if error_code == 0:
            return ContentSecurityVerdict.passed()
        if error_code == IMAGE_CONTENT_RISKY_CODE:
            return ContentSecurityVerdict(allowed=False, suggest="risky", label=None)
        if error_code in TOKEN_INVALID_CODES:
            raise ContentSecurityUnavailableError("WeChat access token was rejected")
        raise ContentSecurityUnavailableError("WeChat image content security failed")

    async def check_image_async(
        self,
        *,
        media_url: str,
        openid: str | None,
    ) -> str:
        resolved_openid = self._require_openid(openid)
        normalized_url = media_url.strip()
        if not normalized_url:
            raise ContentSecurityUnavailableError("media URL is empty")
        payload = await self._check_image_async_once(
            token=await self._access_token(),
            media_url=normalized_url,
            openid=resolved_openid,
        )
        if _errcode(payload) in TOKEN_INVALID_CODES:
            payload = await self._check_image_async_once(
                token=await self._access_token(force_refresh=True),
                media_url=normalized_url,
                openid=resolved_openid,
            )
        error_code = _errcode(payload)
        if error_code in TOKEN_INVALID_CODES:
            raise ContentSecurityUnavailableError("WeChat access token was rejected")
        if error_code != 0:
            raise ContentSecurityUnavailableError("WeChat media check submission failed")
        trace_id = payload.get("trace_id")
        if not isinstance(trace_id, str) or not trace_id.strip():
            raise ContentSecurityUnavailableError("WeChat media check response is missing trace_id")
        return trace_id.strip()

    def _require_openid(self, openid: str | None) -> str:
        if openid is None or not openid.strip():
            raise ContentSecurityUnavailableError("wechat openid is required")
        return openid

    async def _access_token(self, *, force_refresh: bool = False) -> str:
        if (
            not force_refresh
            and self._token is not None
            and time.monotonic() < self._token_expires_at
        ):
            return self._token
        async with self._token_lock:
            if (
                not force_refresh
                and self._token is not None
                and time.monotonic() < self._token_expires_at
            ):
                return self._token
            payload = await self._request_json(
                "GET",
                TOKEN_ENDPOINT,
                params={
                    "grant_type": "client_credential",
                    "appid": self.app_id,
                    "secret": self.app_secret.get_secret_value(),
                },
            )
            access_token = payload.get("access_token")
            expires_in = payload.get("expires_in")
            if not isinstance(access_token, str) or not access_token.strip():
                raise ContentSecurityUnavailableError(
                    "WeChat access token response is missing access_token"
                )
            try:
                expires_in_seconds = int(expires_in)
            except (TypeError, ValueError) as error:
                raise ContentSecurityUnavailableError(
                    "WeChat access token response has an invalid expiry"
                ) from error
            if expires_in_seconds <= 0:
                raise ContentSecurityUnavailableError(
                    "WeChat access token response has an invalid expiry"
                )
            self._token = access_token
            self._token_expires_at = time.monotonic() + max(
                expires_in_seconds - TOKEN_EXPIRY_SKEW_SECONDS,
                1,
            )
            return access_token

    async def _check_text_once(
        self,
        *,
        token: str,
        content: str,
        openid: str,
    ) -> dict[str, Any]:
        return await self._request_json(
            "POST",
            TEXT_SECURITY_ENDPOINT,
            params={"access_token": token},
            json={
                "content": content,
                "version": 2,
                "scene": self.scene,
                "openid": openid,
            },
        )

    async def _check_image_once(
        self,
        *,
        token: str,
        content: bytes,
        content_type: str,
        openid: str,
    ) -> dict[str, Any]:
        filename = "image.jpg" if content_type == "image/jpeg" else "image.png"
        return await self._request_json(
            "POST",
            IMAGE_SECURITY_ENDPOINT,
            params={"access_token": token},
            files={"media": (filename, content, content_type)},
            data={"openid": openid},
        )

    async def _check_image_async_once(
        self,
        *,
        token: str,
        media_url: str,
        openid: str,
    ) -> dict[str, Any]:
        return await self._request_json(
            "POST",
            MEDIA_CHECK_ENDPOINT,
            params={"access_token": token},
            json={
                "media_url": media_url,
                "media_type": 2,
                "version": 2,
                "scene": self.scene,
                "openid": openid,
            },
        )

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        files: dict[str, tuple[str, bytes, str]] | None = None,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        try:
            if self.client is not None:
                response = await self.client.request(
                    method,
                    url,
                    params=params,
                    json=json,
                    files=files,
                    data=data,
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.request(
                        method,
                        url,
                        params=params,
                        json=json,
                        files=files,
                        data=data,
                    )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise ContentSecurityUnavailableError(
                "WeChat content security request failed"
            ) from error
        if not isinstance(payload, dict):
            raise ContentSecurityUnavailableError(
                "WeChat content security returned a non-object response"
            )
        return payload


def build_content_security_provider(settings: Settings) -> ContentSecurityProvider:
    if not settings.wechat_content_security_enabled:
        return DisabledContentSecurityProvider()
    if settings.wechat_app_id is None or settings.wechat_app_secret is None:
        return UnavailableContentSecurityProvider()
    return WechatContentSecurityProvider(
        app_id=settings.wechat_app_id,
        app_secret=settings.wechat_app_secret,
        scene=settings.wechat_content_security_scene,
        timeout_seconds=settings.wechat_request_timeout_seconds,
        image_mode=settings.wechat_content_security_image_mode,
    )
