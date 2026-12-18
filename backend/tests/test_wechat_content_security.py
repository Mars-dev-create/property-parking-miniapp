from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.domains.chat.moderation import (
    ContentSecurityUnavailableError,
    DisabledContentSecurityProvider,
)
from app.infrastructure.wechat_content_security import (
    UnavailableContentSecurityProvider,
    WechatContentSecurityProvider,
    build_content_security_provider,
)

FAKE_APP_ID = "wx-content-security-test-app"
FAKE_APP_SECRET = "content-security-test-secret-never-real"
FAKE_OPENID = "content-security-test-openid"
TOKEN_PATH = "/cgi-bin/token"
TEXT_PATH = "/wxa/msg_sec_check"
IMAGE_PATH = "/wxa/img_sec_check"
MEDIA_CHECK_PATH = "/wxa/media_check_async"
PRODUCTION_PUSH_TOKEN = SecretStr("production-message-push-token")
PRODUCTION_PUBLIC_BASE = "https://api.example.test"


def _token_response(token: str = "token-1", expires_in: int = 7200) -> httpx.Response:
    return httpx.Response(200, json={"access_token": token, "expires_in": expires_in})


def _provider(
    handler,
    *,
    scene: int = 2,
    client: httpx.AsyncClient | None = None,
) -> tuple[WechatContentSecurityProvider, httpx.AsyncClient]:
    if client is None:
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = WechatContentSecurityProvider(
        app_id=FAKE_APP_ID,
        app_secret=SecretStr(FAKE_APP_SECRET),
        scene=scene,
        timeout_seconds=5,
        client=client,
    )
    return provider, client


@pytest.mark.anyio
async def test_access_token_is_cached_until_near_expiry() -> None:
    token_requests = 0
    text_requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_requests
        if request.url.path == TOKEN_PATH:
            token_requests += 1
            return _token_response()
        text_requests.append(request)
        return httpx.Response(200, json={"errcode": 0, "result": {"suggest": "pass"}})

    provider, client = _provider(handler)
    try:
        first = await provider.check_text("第一条", FAKE_OPENID)
        second = await provider.check_text("第二条", FAKE_OPENID)
    finally:
        await client.aclose()

    assert first.allowed is True
    assert second.allowed is True
    assert token_requests == 1
    assert len(text_requests) == 2
    assert text_requests[0].url.params["access_token"] == "token-1"
    body = json.loads(text_requests[0].content)
    assert body == {
        "content": "第一条",
        "version": 2,
        "scene": 2,
        "openid": FAKE_OPENID,
    }


@pytest.mark.anyio
async def test_concurrent_checks_fetch_the_token_once() -> None:
    token_requests = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_requests
        if request.url.path == TOKEN_PATH:
            token_requests += 1
            return _token_response()
        return httpx.Response(200, json={"errcode": 0, "result": {"suggest": "pass"}})

    provider, client = _provider(handler)
    try:
        verdicts = await asyncio.gather(
            *(provider.check_text(f"并发-{index}", FAKE_OPENID) for index in range(5))
        )
    finally:
        await client.aclose()

    assert all(verdict.allowed for verdict in verdicts)
    assert token_requests == 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("suggest", "allowed", "label"),
    [("pass", True, None), ("review", False, 20001), ("risky", False, 20002)],
)
async def test_text_suggestions_map_to_verdicts(
    suggest: str,
    allowed: bool,
    label: int | None,
) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            return _token_response()
        return httpx.Response(
            200,
            json={"errcode": 0, "result": {"suggest": suggest, "label": label}},
        )

    provider, client = _provider(handler)
    try:
        verdict = await provider.check_text("待审核文本", FAKE_OPENID)
    finally:
        await client.aclose()

    assert verdict.allowed is allowed
    assert verdict.suggest == suggest
    assert verdict.label == label


@pytest.mark.anyio
async def test_unknown_text_suggestion_fails_closed() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            return _token_response()
        return httpx.Response(200, json={"errcode": 0, "result": {"suggest": "unknown"}})

    provider, client = _provider(handler)
    try:
        with pytest.raises(ContentSecurityUnavailableError):
            await provider.check_text("待审核文本", FAKE_OPENID)
    finally:
        await client.aclose()


@pytest.mark.anyio
async def test_text_error_code_fails_closed() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            return _token_response()
        return httpx.Response(200, json={"errcode": 45011, "errmsg": "frequency limit"})

    provider, client = _provider(handler)
    try:
        with pytest.raises(ContentSecurityUnavailableError):
            await provider.check_text("待审核文本", FAKE_OPENID)
    finally:
        await client.aclose()


@pytest.mark.anyio
async def test_image_risky_code_is_rejected() -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            return _token_response()
        requests.append(request)
        return httpx.Response(200, json={"errcode": 87014, "errmsg": "risky"})

    provider, client = _provider(handler)
    try:
        verdict = await provider.check_image(b"fake-image-bytes", "image/png", FAKE_OPENID)
    finally:
        await client.aclose()

    assert verdict.allowed is False
    assert verdict.suggest == "risky"
    assert verdict.label is None
    request = requests[0]
    assert request.headers["content-type"].startswith("multipart/form-data")
    assert b'name="media"' in request.content
    assert b'name="openid"' in request.content


@pytest.mark.anyio
async def test_image_success_and_failure_codes() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            return _token_response()
        return httpx.Response(200, json={"errcode": 0, "errmsg": "ok"})

    provider, client = _provider(handler)
    try:
        verdict = await provider.check_image(b"fake-image-bytes", "image/jpeg", FAKE_OPENID)
    finally:
        await client.aclose()
    assert verdict.allowed is True
    assert verdict.suggest == "pass"

    async def failing_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            return _token_response()
        return httpx.Response(200, json={"errcode": 40004, "errmsg": "invalid media type"})

    provider, client = _provider(failing_handler)
    try:
        with pytest.raises(ContentSecurityUnavailableError):
            await provider.check_image(b"fake-image-bytes", "image/png", FAKE_OPENID)
    finally:
        await client.aclose()


@pytest.mark.anyio
@pytest.mark.parametrize("path", [TEXT_PATH, IMAGE_PATH])
async def test_invalid_token_is_refreshed_once_and_retried(path: str) -> None:
    tokens: list[str] = []
    used_tokens: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            tokens.append(f"token-{len(tokens) + 1}")
            return _token_response(tokens[-1])
        used_tokens.append(request.url.params["access_token"])
        if len(used_tokens) == 1:
            return httpx.Response(200, json={"errcode": 40001, "errmsg": "invalid token"})
        if path == TEXT_PATH:
            return httpx.Response(200, json={"errcode": 0, "result": {"suggest": "pass"}})
        return httpx.Response(200, json={"errcode": 0})

    provider, client = _provider(handler)
    try:
        if path == TEXT_PATH:
            verdict = await provider.check_text("待审核文本", FAKE_OPENID)
        else:
            verdict = await provider.check_image(b"fake-image-bytes", "image/png", FAKE_OPENID)
    finally:
        await client.aclose()

    assert verdict.allowed is True
    assert tokens == ["token-1", "token-2"]
    assert used_tokens == ["token-1", "token-2"]


@pytest.mark.anyio
async def test_repeated_token_rejection_fails_closed() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            return _token_response()
        return httpx.Response(200, json={"errcode": 42001, "errmsg": "expired token"})

    provider, client = _provider(handler)
    try:
        with pytest.raises(ContentSecurityUnavailableError):
            await provider.check_text("待审核文本", FAKE_OPENID)
    finally:
        await client.aclose()


@pytest.mark.anyio
async def test_network_error_fails_closed() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("mock connection refused", request=request)

    provider, client = _provider(handler)
    try:
        with pytest.raises(ContentSecurityUnavailableError):
            await provider.check_text("待审核文本", FAKE_OPENID)
    finally:
        await client.aclose()


@pytest.mark.anyio
async def test_server_error_and_invalid_json_fail_closed() -> None:
    async def server_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="upstream unavailable")

    provider, client = _provider(server_error)
    try:
        with pytest.raises(ContentSecurityUnavailableError):
            await provider.check_text("待审核文本", FAKE_OPENID)
    finally:
        await client.aclose()

    async def invalid_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-json")

    provider, client = _provider(invalid_json)
    try:
        with pytest.raises(ContentSecurityUnavailableError):
            await provider.check_text("待审核文本", FAKE_OPENID)
    finally:
        await client.aclose()


@pytest.mark.anyio
@pytest.mark.parametrize("openid", [None, "", "   "])
async def test_missing_openid_fails_closed_without_network(openid: str | None) -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _token_response()

    provider, client = _provider(handler)
    try:
        with pytest.raises(ContentSecurityUnavailableError):
            await provider.check_text("待审核文本", openid)
    finally:
        await client.aclose()

    assert requests == []


@pytest.mark.anyio
async def test_disabled_provider_approves_without_network() -> None:
    provider = DisabledContentSecurityProvider()

    assert provider.enabled is False
    assert provider.requires_openid is False
    assert (await provider.check_text("任意文本", None)).allowed is True
    assert (await provider.check_image(b"any-bytes", "image/png", None)).allowed is True


def test_provider_rejects_insecure_or_unbounded_configuration() -> None:
    with pytest.raises(ValueError, match="HTTPS"):
        WechatContentSecurityProvider(
            app_id="wx-test",
            app_secret=SecretStr("secret"),
            base_url="http://api.weixin.qq.com",
        )
    with pytest.raises(ValueError, match="scene"):
        WechatContentSecurityProvider(
            app_id="wx-test",
            app_secret=SecretStr("secret"),
            scene=5,
        )
    with pytest.raises(ValueError, match="timeout"):
        WechatContentSecurityProvider(
            app_id="wx-test",
            app_secret=SecretStr("secret"),
            timeout_seconds=60,
        )


def test_release_environments_require_content_security() -> None:
    operator_token = SecretStr("operator-health-token-at-least-32-bytes")

    production = Settings(
        _env_file=None,
        app_env="production",
        operator_health_token=operator_token,
        wechat_message_push_token=PRODUCTION_PUSH_TOKEN,
        public_api_base_url=PRODUCTION_PUBLIC_BASE,
    )
    assert production.wechat_content_security_enabled is True
    assert production.wechat_content_security_scene == 2
    assert production.wechat_content_security_image_mode == "async"

    development = Settings(_env_file=None, app_env="development")
    assert development.wechat_content_security_enabled is False

    with pytest.raises(ValidationError, match="WECHAT_CONTENT_SECURITY_ENABLED"):
        Settings(
            _env_file=None,
            app_env="staging",
            operator_health_token=operator_token,
            wechat_content_security_enabled=False,
        )
    with pytest.raises(ValidationError, match="WECHAT_CONTENT_SECURITY_SCENE"):
        Settings(
            _env_file=None,
            app_env="development",
            wechat_content_security_scene=5,
        )


def test_provider_selection_follows_content_security_setting() -> None:
    disabled = build_content_security_provider(Settings(_env_file=None, app_env="development"))
    assert isinstance(disabled, DisabledContentSecurityProvider)

    enabled = build_content_security_provider(
        Settings(
            _env_file=None,
            app_env="production",
            operator_health_token=SecretStr("operator-health-token-at-least-32-bytes"),
            wechat_app_id=FAKE_APP_ID,
            wechat_app_secret=SecretStr(FAKE_APP_SECRET),
            wechat_message_push_token=PRODUCTION_PUSH_TOKEN,
            public_api_base_url=PRODUCTION_PUBLIC_BASE,
        )
    )
    assert enabled.enabled is True
    assert enabled.requires_openid is True
    assert enabled.image_mode == "async"

    missing_credentials = build_content_security_provider(
        Settings(
            _env_file=None,
            app_env="development",
            wechat_content_security_enabled=True,
        )
    )
    assert isinstance(missing_credentials, UnavailableContentSecurityProvider)


@pytest.mark.anyio
async def test_media_check_async_posts_signed_url_and_returns_trace_id() -> None:
    media_requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            return _token_response()
        media_requests.append(request)
        return httpx.Response(200, json={"errcode": 0, "trace_id": "trace-media-1"})

    provider, client = _provider(handler)
    try:
        trace_id = await provider.check_image_async(
            media_url="https://api.example.test/api/v1/chat/media/file-1?token=abc",
            openid=FAKE_OPENID,
        )
    finally:
        await client.aclose()

    assert trace_id == "trace-media-1"
    assert media_requests[0].url.path == MEDIA_CHECK_PATH
    assert media_requests[0].url.params["access_token"] == "token-1"
    assert json.loads(media_requests[0].content) == {
        "media_url": "https://api.example.test/api/v1/chat/media/file-1?token=abc",
        "media_type": 2,
        "version": 2,
        "scene": 2,
        "openid": FAKE_OPENID,
    }


@pytest.mark.anyio
async def test_media_check_async_refreshes_invalid_token_once() -> None:
    tokens: list[str] = []
    used_tokens: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            tokens.append(f"token-{len(tokens) + 1}")
            return _token_response(tokens[-1])
        used_tokens.append(request.url.params["access_token"])
        if len(used_tokens) == 1:
            return httpx.Response(200, json={"errcode": 40001, "errmsg": "invalid token"})
        return httpx.Response(200, json={"errcode": 0, "trace_id": "trace-media-2"})

    provider, client = _provider(handler)
    try:
        trace_id = await provider.check_image_async(
            media_url="https://api.example.test/api/v1/chat/media/file-1?token=abc",
            openid=FAKE_OPENID,
        )
    finally:
        await client.aclose()

    assert trace_id == "trace-media-2"
    assert tokens == ["token-1", "token-2"]
    assert used_tokens == ["token-1", "token-2"]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "payload",
    [
        {"errcode": 40004, "errmsg": "invalid media"},
        {"errcode": 0},
        {"errcode": 0, "trace_id": "   "},
        {"errcode": 42001, "errmsg": "expired token"},
    ],
)
async def test_media_check_async_fails_closed(payload: dict[str, object]) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            return _token_response()
        return httpx.Response(200, json=payload)

    provider, client = _provider(handler)
    try:
        with pytest.raises(ContentSecurityUnavailableError):
            await provider.check_image_async(
                media_url="https://api.example.test/api/v1/chat/media/file-1?token=abc",
                openid=FAKE_OPENID,
            )
    finally:
        await client.aclose()


@pytest.mark.anyio
async def test_media_check_async_requires_openid_and_url() -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _token_response()

    provider, client = _provider(handler)
    try:
        with pytest.raises(ContentSecurityUnavailableError):
            await provider.check_image_async(media_url="https://example.test/a", openid=None)
        with pytest.raises(ContentSecurityUnavailableError):
            await provider.check_image_async(media_url="   ", openid=FAKE_OPENID)
    finally:
        await client.aclose()

    assert requests == []


def test_release_async_image_mode_requires_push_configuration() -> None:
    operator_token = SecretStr("operator-health-token-at-least-32-bytes")
    with pytest.raises(ValidationError, match="WECHAT_MESSAGE_PUSH_TOKEN"):
        Settings(
            _env_file=None,
            app_env="production",
            operator_health_token=operator_token,
        )
    with pytest.raises(ValidationError, match="PUBLIC_API_BASE_URL"):
        Settings(
            _env_file=None,
            app_env="production",
            operator_health_token=operator_token,
            wechat_message_push_token=PRODUCTION_PUSH_TOKEN,
        )
    with pytest.raises(ValidationError, match="PUBLIC_API_BASE_URL"):
        Settings(
            _env_file=None,
            app_env="production",
            operator_health_token=operator_token,
            wechat_message_push_token=PRODUCTION_PUSH_TOKEN,
            public_api_base_url="http://api.example.test",
        )
    with pytest.raises(ValidationError, match="ENCODING_AES_KEY"):
        Settings(
            _env_file=None,
            app_env="development",
            wechat_message_push_encoding_aes_key=SecretStr("too-short"),
        )

    sync_release = Settings(
        _env_file=None,
        app_env="production",
        operator_health_token=operator_token,
        wechat_content_security_image_mode="sync",
    )
    assert sync_release.wechat_content_security_image_mode == "sync"
