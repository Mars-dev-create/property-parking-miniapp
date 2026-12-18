#!/usr/bin/env python3
from __future__ import annotations

import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN_ROOT = ROOT / "harness/evidence/runs/PHASE-1G-A"
UI_ROOT = RUN_ROOT / "ui"
API_RECORD = RUN_ROOT / "api/API验收记录.md"
WORKSPACE_API_RECORD = ROOT / "harness/evidence/runs/PHASE-1I-C/api/API验收记录.md"
WORKSPACE_UI_ROOT = ROOT / "harness/evidence/runs/PHASE-1I-D/ui"
INVITATION_API_RECORD = ROOT / "harness/evidence/runs/PHASE-1J-C/api/API验收记录.md"
INVITATION_UI_ROOT = ROOT / "harness/evidence/runs/PHASE-1J-D/ui"
BUILDING_API_RECORD = ROOT / "harness/evidence/runs/PHASE-1L-A/api/API验收记录.md"

EXPECTED_SCREENSHOTS = {
    "01-login-desktop.png": (1200, 900),
    "02-building-preview-desktop.png": (1200, 900),
    "03-profile-desktop.png": (1200, 900),
    "04-login-mobile.png": (390, 800),
    "05-onboarding-create-mobile.png": (390, 800),
    "06-onboarding-join-mobile.png": (390, 800),
    "07-scope-controlled-error-mobile.png": (390, 800),
}
EXPECTED_WORKSPACE_SCREENSHOTS = {
    "01-create-workspace-form-mobile.png": (390, 800),
    "02-create-workspace-api-error-mobile.png": (390, 800),
    "03-create-workspace-success-mobile.png": (390, 800),
}
EXPECTED_INVITATION_SCREENSHOTS = {
    "01-join-invitation-form-mobile.png": (390, 800),
    "02-join-invitation-revoked-mobile.png": (390, 800),
    "03-join-invitation-success-mobile.png": (390, 800),
}
REQUIRED_ENDPOINTS = {
    "http://testserver/api/v1/auth/wechat/login",
    "http://testserver/api/v1/auth/session",
    "http://testserver/api/v1/auth/session/scopes",
    "http://testserver/api/v1/auth/session/scope",
    "http://testserver/api/v1/auth/refresh",
    "http://testserver/api/v1/auth/logout",
}
FORBIDDEN_PATTERNS = {
    "未脱敏 Bearer Token": re.compile(r"Bearer\s+[A-Za-z0-9._~-]{16,}"),
    "未脱敏微信 code": re.compile(
        r'"code"\s*:\s*"(?!<redacted:)(?![A-Z][A-Z0-9_]*")[^"]+"'
    ),
    "未脱敏访问令牌": re.compile(
        r'"(?:access_token|refresh_token|session_key)"\s*:\s*"(?!<redacted:)[^"]+"'
    ),
}


def read_png_size(path: Path) -> tuple[int, int]:
    with path.open("rb") as image_file:
        header = image_file.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"not a PNG file: {path}")
    return struct.unpack(">II", header[16:24])


def check_screenshots() -> None:
    for file_name, minimum_size in EXPECTED_SCREENSHOTS.items():
        path = UI_ROOT / file_name
        if not path.is_file() or path.stat().st_size < 10_000:
            raise SystemExit(f"FAIL missing or too small UI evidence: {path}")
        width, height = read_png_size(path)
        minimum_width, minimum_height = minimum_size
        if width < minimum_width or height < minimum_height:
            raise SystemExit(
                f"FAIL UI evidence dimensions {width}x{height}, expected at least "
                f"{minimum_width}x{minimum_height}: {path}"
            )

    for file_name, minimum_size in EXPECTED_WORKSPACE_SCREENSHOTS.items():
        path = WORKSPACE_UI_ROOT / file_name
        if not path.is_file() or path.stat().st_size < 10_000:
            raise SystemExit(f"FAIL missing or too small workspace UI evidence: {path}")
        width, height = read_png_size(path)
        minimum_width, minimum_height = minimum_size
        if width < minimum_width or height < minimum_height:
            raise SystemExit(
                f"FAIL workspace UI evidence dimensions {width}x{height}, expected at least "
                f"{minimum_width}x{minimum_height}: {path}"
            )

    for file_name, minimum_size in EXPECTED_INVITATION_SCREENSHOTS.items():
        path = INVITATION_UI_ROOT / file_name
        if not path.is_file() or path.stat().st_size < 10_000:
            raise SystemExit(f"FAIL missing or too small invitation UI evidence: {path}")
        width, height = read_png_size(path)
        minimum_width, minimum_height = minimum_size
        if width < minimum_width or height < minimum_height:
            raise SystemExit(
                f"FAIL invitation UI evidence dimensions {width}x{height}, expected at least "
                f"{minimum_width}x{minimum_height}: {path}"
            )


def check_api_record() -> None:
    if not API_RECORD.is_file() or API_RECORD.stat().st_size < 2_000:
        raise SystemExit(f"FAIL missing or too small API evidence: {API_RECORD}")
    content = API_RECORD.read_text(encoding="utf-8")
    if len(re.findall(r"^## API-\d{2} ", content, flags=re.MULTILINE)) != 10:
        raise SystemExit("FAIL API evidence must contain exactly 10 recorded requests")
    for endpoint in REQUIRED_ENDPOINTS:
        if endpoint not in content:
            raise SystemExit(f"FAIL API evidence missing endpoint: {endpoint}")
    for required_text in (
        "### 请求头",
        "### 请求内容",
        "### 响应内容",
        "响应状态码：`200`",
        "响应状态码：`401`",
        "响应状态码：`403`",
        "<redacted:authorization>",
        "<redacted:access_token>",
        "<redacted:refresh_token>",
    ):
        if required_text not in content:
            raise SystemExit(f"FAIL API evidence missing required content: {required_text}")
    for description, pattern in FORBIDDEN_PATTERNS.items():
        if pattern.search(content):
            raise SystemExit(f"FAIL {description} found in API evidence")


def check_workspace_api_record() -> None:
    if not WORKSPACE_API_RECORD.is_file() or WORKSPACE_API_RECORD.stat().st_size < 3_000:
        raise SystemExit(f"FAIL missing or too small workspace API evidence: {WORKSPACE_API_RECORD}")
    content = WORKSPACE_API_RECORD.read_text(encoding="utf-8")
    if len(re.findall(r"^## API-\d{2} ", content, flags=re.MULTILINE)) != 8:
        raise SystemExit("FAIL workspace API evidence must contain exactly 8 requests")
    for required_text in (
        "http://testserver/api/v1/tenants",
        "响应状态码：`201`",
        "响应状态码：`400`",
        "响应状态码：`401`",
        "响应状态码：`409`",
        '"idempotency_replayed": false',
        '"idempotency_replayed": true',
        "<redacted:authorization>",
        "<redacted:access_token>",
    ):
        if required_text not in content:
            raise SystemExit(
                f"FAIL workspace API evidence missing required content: {required_text}"
            )
    for description, pattern in FORBIDDEN_PATTERNS.items():
        if pattern.search(content):
            raise SystemExit(f"FAIL {description} found in workspace API evidence")


def check_invitation_api_record() -> None:
    if not INVITATION_API_RECORD.is_file() or INVITATION_API_RECORD.stat().st_size < 8_000:
        raise SystemExit(f"FAIL missing or too small invitation API evidence: {INVITATION_API_RECORD}")
    content = INVITATION_API_RECORD.read_text(encoding="utf-8")
    if len(re.findall(r"^## API-\d{2} ", content, flags=re.MULTILINE)) != 17:
        raise SystemExit("FAIL invitation API evidence must contain exactly 17 requests")
    for required_text in (
        "http://testserver/api/v1/groups",
        "http://testserver/api/v1/groups/",
        "http://testserver/api/v1/invites/actions/accept",
        "请求方法：`DELETE`",
        "响应状态码：`201`",
        "响应状态码：`200`",
        "响应状态码：`400`",
        "响应状态码：`401`",
        "响应状态码：`403`",
        "响应状态码：`404`",
        "响应状态码：`409`",
        "响应状态码：`503`",
        '"code": "<redacted:invitation_code>"',
        '"invite_code": "<redacted:invitation_code>"',
        '"role_code": "SECURITY_CLEANER"',
        '"idempotency_replayed": true',
        "<redacted:authorization>",
    ):
        if required_text not in content:
            raise SystemExit(
                f"FAIL invitation API evidence missing required content: {required_text}"
            )
    for description, pattern in FORBIDDEN_PATTERNS.items():
        if pattern.search(content):
            raise SystemExit(f"FAIL {description} found in invitation API evidence")


def check_building_api_record() -> None:
    if not BUILDING_API_RECORD.is_file() or BUILDING_API_RECORD.stat().st_size < 8_000:
        raise SystemExit(f"FAIL missing or too small building API evidence: {BUILDING_API_RECORD}")
    content = BUILDING_API_RECORD.read_text(encoding="utf-8")
    if len(re.findall(r"^## API-\d{2} ", content, flags=re.MULTILINE)) != 14:
        raise SystemExit("FAIL Building V2 API evidence must contain exactly 14 requests")
    for required_text in (
        "http://testserver/api/v1/buildings",
        "http://testserver/api/v1/buildings/actions/preview",
        "请求方法：`GET`",
        "请求方法：`POST`",
        "响应状态码：`201`",
        "响应状态码：`200`",
        "响应状态码：`401`",
        "响应状态码：`403`",
        "响应状态码：`404`",
        "响应状态码：`409`",
        '"room_count": 79',
        '"preview_fingerprint":',
        '"default_rooms_per_floor": 4',
        '"floor_overrides":',
        '"idempotency_replayed": true',
        '"code": "DUPLICATE_RESOURCE"',
        "<redacted:authorization>",
    ):
        if required_text not in content:
            raise SystemExit(
                f"FAIL building API evidence missing required content: {required_text}"
            )
    for description, pattern in FORBIDDEN_PATTERNS.items():
        if pattern.search(content):
            raise SystemExit(f"FAIL {description} found in building API evidence")


def main() -> None:
    check_screenshots()
    check_api_record()
    check_workspace_api_record()
    check_invitation_api_record()
    check_building_api_record()
    print("PASS Playwright screenshots and pytest API evidence verification")


if __name__ == "__main__":
    main()
