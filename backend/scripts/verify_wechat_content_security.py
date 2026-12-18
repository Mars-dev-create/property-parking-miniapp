#!/usr/bin/env python3
"""Probe the real WeChat content-security APIs without printing credentials.

Run from ``backend/`` with the deployment environment loaded, for example:

    APP_ENV=production uv run python scripts/verify_wechat_content_security.py

The script only prints HTTP status, errcode, errmsg, suggest/label and trace_id.
It never prints AppSecret, access_token, openid, message text or image bytes.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402

TOKEN_URL = "https://api.weixin.qq.com/cgi-bin/token"
TEXT_URL = "https://api.weixin.qq.com/wxa/msg_sec_check"
IMAGE_URL = "https://api.weixin.qq.com/wxa/img_sec_check"
ASYNC_URL = "https://api.weixin.qq.com/wxa/media_check_async"
DEFAULT_MEDIA_URL = "https://www.baidu.com/img/flexible/logo/pc/result.png"
PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
)


def _safe(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"payload_type": type(payload).__name__}
    result = payload.get("result")
    safe: dict[str, Any] = {}
    for key in ("errcode", "errmsg", "trace_id"):
        if key in payload:
            safe[key] = payload[key]
    if isinstance(result, dict):
        safe["result"] = {k: result.get(k) for k in ("suggest", "label") if k in result}
    return safe


def _post_json(
    client: httpx.Client,
    url: str,
    *,
    token: str,
    body: dict[str, Any],
) -> dict[str, Any]:
    response = client.post(url, params={"access_token": token}, json=body)
    print(f"{url.rsplit('/', 1)[-1]}_http={response.status_code}")
    payload = response.json()
    print(f"{url.rsplit('/', 1)[-1]}={json.dumps(_safe(payload), ensure_ascii=False)}")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--openid", default="", help="optional real test-user openid")
    parser.add_argument("--media-url", default=DEFAULT_MEDIA_URL)
    parser.add_argument("--skip-async", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.wechat_app_id or settings.wechat_app_secret is None:
        print("missing WECHAT_APP_ID/WECHAT_APP_SECRET")
        return 2

    with httpx.Client(timeout=20) as client:
        token_response = client.get(
            TOKEN_URL,
            params={
                "grant_type": "client_credential",
                "appid": settings.wechat_app_id,
                "secret": settings.wechat_app_secret.get_secret_value(),
            },
        )
        print(f"token_http={token_response.status_code}")
        token_payload = token_response.json()
        print(f"token={json.dumps(_safe(token_payload), ensure_ascii=False)}")
        token = token_payload.get("access_token")
        if not isinstance(token, str) or not token:
            print(
                "No access_token. Replace WECHAT_APP_SECRET with the current value "
                "from the mini program admin."
            )
            return 1

        openid = args.openid.strip()
        text_body: dict[str, Any] = {
            "content": "内容安全接口连通性测试，物业巡检正常。",
            "version": 2,
            "scene": 2,
        }
        if openid:
            text_body["openid"] = openid
        text_payload = _post_json(client, TEXT_URL, token=token, body=text_body)
        if text_payload.get("errcode") not in (0, None):
            print(
                "Text probe needs a real openid if errcode=40003; "
                "rerun with --openid <real test openid>."
            )

        image_response = client.post(
            IMAGE_URL,
            params={"access_token": token},
            files={"media": ("probe.png", PNG_1X1, "image/png")},
        )
        print(f"img_sec_check_http={image_response.status_code}")
        print("img_sec_check=" + json.dumps(_safe(image_response.json()), ensure_ascii=False))

        if not args.skip_async:
            async_body: dict[str, Any] = {
                "media_url": args.media_url,
                "media_type": 2,
                "version": 2,
                "scene": 2,
            }
            if openid:
                async_body["openid"] = openid
            async_payload = _post_json(client, ASYNC_URL, token=token, body=async_body)
            if not async_payload.get("trace_id"):
                print(
                    "mediaCheckAsync did not return trace_id; "
                    "check media_url reachability and scene/openid."
                )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
