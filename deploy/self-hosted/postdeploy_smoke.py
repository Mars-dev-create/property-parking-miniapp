#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import ssl
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen
from uuid import uuid4

MAX_RESPONSE_BYTES = 1024 * 1024
READY_CHECKS = {
    "application",
    "database",
    "file_storage",
    "import_storage",
    "export_storage",
}
OPERATOR_ENV_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
TRACE_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")


class SmokeFailure(RuntimeError):
    def __init__(self, check: str, message: str) -> None:
        super().__init__(message)
        self.check = check


@dataclass(frozen=True)
class SmokeConfig:
    h5_origin: str
    api_base_url: str
    operator_token: str
    timeout_seconds: float


@dataclass(frozen=True)
class FetchResponse:
    status: int
    final_url: str
    headers: Mapping[str, str]
    body: bytes


@dataclass(frozen=True)
class SmokeReport:
    checks: tuple[str, ...]
    sampled_runtime_trace_id: str


Fetcher = Callable[[Request, float], FetchResponse]


def normalize_https_url(raw_value: str, *, name: str, allow_path: bool) -> str:
    value = raw_value.strip()
    try:
        parsed = urlsplit(value)
    except ValueError as error:
        raise SmokeFailure("config.url", f"{name} must be a valid HTTPS URL") from error
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.hostname.lower() in {"localhost", "127.0.0.1", "::1"}
    ):
        raise SmokeFailure(
            "config.url",
            f"{name} must be a non-loopback HTTPS URL without credentials, query, or fragment",
        )
    path = parsed.path.rstrip("/")
    if not allow_path and path:
        raise SmokeFailure("config.url", f"{name} must be an origin without a path")
    if allow_path and not path.endswith("/api/v1"):
        raise SmokeFailure("config.url", f"{name} must end with /api/v1")
    return urlunsplit(("https", parsed.netloc, path, "", ""))


def fetch_url(request: Request, timeout_seconds: float) -> FetchResponse:
    try:
        with urlopen(
            request,
            timeout=timeout_seconds,
            context=ssl.create_default_context(),
        ) as response:
            content_length = response.headers.get("Content-Length")
            if content_length is not None and int(content_length) > MAX_RESPONSE_BYTES:
                raise SmokeFailure("http.response_too_large", "response exceeds the smoke limit")
            body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                raise SmokeFailure("http.response_too_large", "response exceeds the smoke limit")
            return FetchResponse(
                status=response.status,
                final_url=response.geturl(),
                headers={key.lower(): value for key, value in response.headers.items()},
                body=body,
            )
    except HTTPError as error:
        raise SmokeFailure(
            "http.status",
            f"endpoint returned HTTP {error.code}",
        ) from error
    except (TimeoutError, URLError, ssl.SSLError, ValueError) as error:
        raise SmokeFailure("http.transport", "HTTPS request failed") from error


def same_origin(left: str, right: str) -> bool:
    left_parts = urlsplit(left)
    right_parts = urlsplit(right)
    return (
        left_parts.scheme,
        left_parts.hostname,
        left_parts.port or 443,
    ) == (
        right_parts.scheme,
        right_parts.hostname,
        right_parts.port or 443,
    )


def require_same_origin(response: FetchResponse, requested_url: str, check: str) -> None:
    if not same_origin(response.final_url, requested_url):
        raise SmokeFailure(check, "endpoint redirected to a different origin")


def header(response: FetchResponse, name: str, check: str) -> str:
    value = response.headers.get(name.lower(), "").strip()
    if not value:
        raise SmokeFailure(check, f"missing {name} response header")
    return value


def parse_csp(value: str) -> dict[str, set[str]]:
    directives: dict[str, set[str]] = {}
    for raw_directive in value.split(";"):
        parts = raw_directive.strip().split()
        if parts:
            directives[parts[0].lower()] = set(parts[1:])
    return directives


def validate_h5_security_headers(response: FetchResponse, api_origin: str, check: str) -> None:
    if header(response, "X-Content-Type-Options", check).lower() != "nosniff":
        raise SmokeFailure(check, "X-Content-Type-Options must be nosniff")
    if header(response, "X-Frame-Options", check).upper() != "SAMEORIGIN":
        raise SmokeFailure(check, "X-Frame-Options must be SAMEORIGIN")
    if header(response, "Referrer-Policy", check).lower() != "strict-origin-when-cross-origin":
        raise SmokeFailure(check, "Referrer-Policy is not the release policy")
    if "max-age=" not in header(response, "Strict-Transport-Security", check).lower():
        raise SmokeFailure(check, "Strict-Transport-Security must include max-age")
    permissions = header(response, "Permissions-Policy", check).replace(" ", "")
    for policy in ("camera=()", "geolocation=()", "microphone=()"):
        if policy not in permissions:
            raise SmokeFailure(check, f"Permissions-Policy must disable {policy[:-3]}")

    directives = parse_csp(header(response, "Content-Security-Policy", check))
    required_sources = {
        "default-src": {"'self'"},
        "base-uri": {"'self'"},
        "object-src": {"'none'"},
        "frame-ancestors": {"'self'"},
        "form-action": {"'self'"},
        "script-src": {"'self'"},
        "style-src": {"'self'", "'unsafe-inline'"},
        "img-src": {"'self'", "data:", "blob:", "https://cdn.dcloud.net.cn"},
        "font-src": {"'self'", "data:"},
        "connect-src": {"'self'", api_origin},
    }
    for directive, sources in required_sources.items():
        if not sources.issubset(directives.get(directive, set())):
            raise SmokeFailure(check, f"Content-Security-Policy is missing {directive}")
    if "upgrade-insecure-requests" not in directives:
        raise SmokeFailure(check, "Content-Security-Policy must upgrade insecure requests")


def fetch_h5(config: SmokeConfig, fetcher: Fetcher, path: str, check: str) -> None:
    url = f"{config.h5_origin}{path}"
    response = fetcher(Request(url, headers={"Accept": "text/html"}), config.timeout_seconds)
    require_same_origin(response, url, check)
    if response.status != 200:
        raise SmokeFailure(check, f"H5 returned HTTP {response.status}")
    if "text/html" not in header(response, "Content-Type", check).lower():
        raise SmokeFailure(check, "H5 response is not HTML")
    html = response.body.decode("utf-8", errors="replace")
    if '<div id="app"></div>' not in html or 'type="module"' not in html:
        raise SmokeFailure(check, "H5 response is not the expected application shell")
    api_origin = urlunsplit((*urlsplit(config.api_base_url)[:2], "", "", ""))
    validate_h5_security_headers(response, api_origin, check)


def fetch_json(
    config: SmokeConfig,
    fetcher: Fetcher,
    path: str,
    *,
    operator: bool,
    require_trace: bool = True,
    check: str,
) -> tuple[dict[str, object], str | None]:
    request_id = f"smoke-{uuid4().hex}"
    requested_trace_id = uuid4().hex
    parent_span_id = uuid4().hex[:16]
    headers = {
        "Accept": "application/json",
        "X-Request-ID": request_id,
        "traceparent": f"00-{requested_trace_id}-{parent_span_id}-01",
    }
    if operator:
        headers["X-Operator-Token"] = config.operator_token
    url = f"{config.api_base_url}{path}"
    response = fetcher(Request(url, headers=headers), config.timeout_seconds)
    require_same_origin(response, url, check)
    if response.status != 200:
        raise SmokeFailure(check, f"API returned HTTP {response.status}")
    if "application/json" not in header(response, "Content-Type", check).lower():
        raise SmokeFailure(check, "API response is not JSON")
    if header(response, "X-Request-ID", check) != request_id:
        raise SmokeFailure(check, "X-Request-ID was not preserved end to end")
    trace_id: str | None = None
    if require_trace:
        trace_id = header(response, "X-Trace-ID", check).lower()
        if trace_id != requested_trace_id or not TRACE_ID_PATTERN.fullmatch(trace_id):
            raise SmokeFailure(check, "W3C trace context was not preserved end to end")
    if header(response, "X-Content-Type-Options", check).lower() != "nosniff":
        raise SmokeFailure(check, "API security headers are missing")
    if header(response, "Cache-Control", check).lower() != "no-store":
        raise SmokeFailure(check, "API health response must not be cached")
    try:
        payload = json.loads(response.body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SmokeFailure(check, "API returned invalid JSON") from error
    if not isinstance(payload, dict):
        raise SmokeFailure(check, "API response envelope must be an object")
    meta = payload.get("meta")
    if not isinstance(meta, dict) or meta.get("request_id") != request_id:
        raise SmokeFailure(check, "API response envelope request ID does not match")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise SmokeFailure(check, "API response envelope has no data object")
    return data, trace_id


def check_cors(
    config: SmokeConfig,
    fetcher: Fetcher,
    path: str,
    *,
    method: str,
    requested_headers: tuple[str, ...],
    check: str,
) -> None:
    url = f"{config.api_base_url}{path}"
    request = Request(
        url,
        method="OPTIONS",
        headers={
            "Origin": config.h5_origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": ",".join(requested_headers),
        },
    )
    response = fetcher(request, config.timeout_seconds)
    require_same_origin(response, url, check)
    if response.status not in {200, 204}:
        raise SmokeFailure(check, f"CORS preflight returned HTTP {response.status}")
    if header(response, "Access-Control-Allow-Origin", check) != config.h5_origin:
        raise SmokeFailure(check, "CORS origin does not match the H5 origin")
    allowed_methods = {
        item.strip().upper()
        for item in header(response, "Access-Control-Allow-Methods", check).split(",")
    }
    if method not in allowed_methods:
        raise SmokeFailure(check, f"CORS does not allow {method}")
    allowed_headers = {
        item.strip().lower()
        for item in header(response, "Access-Control-Allow-Headers", check).split(",")
    }
    if not {item.lower() for item in requested_headers}.issubset(allowed_headers):
        raise SmokeFailure(check, "CORS does not allow the required request headers")


def run_smoke(config: SmokeConfig, fetcher: Fetcher = fetch_url) -> SmokeReport:
    checks: list[str] = []
    fetch_h5(config, fetcher, "/", "h5.root")
    checks.append("h5.root")
    fetch_h5(config, fetcher, "/pages/workbench/index", "h5.deep_link")
    checks.append("h5.deep_link")

    live, _ = fetch_json(
        config,
        fetcher,
        "/health/live",
        operator=False,
        require_trace=False,
        check="api.live",
    )
    if live.get("status") != "ok":
        raise SmokeFailure("api.live", "live status is not ok")
    checks.append("api.live")

    ready, _ = fetch_json(config, fetcher, "/health/ready", operator=False, check="api.ready")
    ready_checks = ready.get("checks")
    if ready.get("status") != "ready" or not isinstance(ready_checks, dict):
        raise SmokeFailure("api.ready", "ready status is not ready")
    if set(ready_checks) != READY_CHECKS or set(ready_checks.values()) != {"ok"}:
        raise SmokeFailure("api.ready", "ready dependency checks are incomplete")
    checks.append("api.ready")

    outbox, _ = fetch_json(
        config,
        fetcher,
        "/health/outbox",
        operator=True,
        check="api.outbox",
    )
    if outbox.get("status") != "healthy":
        raise SmokeFailure("api.outbox", "outbox status is not healthy")
    checks.append("api.outbox")

    runtime, runtime_trace_id = fetch_json(
        config,
        fetcher,
        "/health/runtime",
        operator=True,
        check="api.runtime",
    )
    if runtime.get("status") != "healthy":
        raise SmokeFailure("api.runtime", "runtime status is not healthy")
    if runtime_trace_id is None:
        raise SmokeFailure("api.runtime", "runtime trace ID is missing")
    checks.append("api.runtime")

    check_cors(
        config,
        fetcher,
        "/health/live",
        method="GET",
        requested_headers=("X-Request-ID",),
        check="cors.get",
    )
    checks.append("cors.get")
    check_cors(
        config,
        fetcher,
        "/settings",
        method="PUT",
        requested_headers=("Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"),
        check="cors.put",
    )
    checks.append("cors.put")
    return SmokeReport(tuple(checks), runtime_trace_id)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run read-only H5 and API checks after a production deployment."
    )
    parser.add_argument("--h5-origin", default=os.getenv("PROPERTY_H5_ORIGIN"))
    parser.add_argument("--api-base-url", default=os.getenv("PROPERTY_API_BASE_URL"))
    parser.add_argument("--operator-token-env", default="OPERATOR_HEALTH_TOKEN")
    parser.add_argument("--timeout-seconds", type=float, default=5.0)
    return parser.parse_args()


def config_from_args(args: argparse.Namespace) -> SmokeConfig:
    if not args.h5_origin or not args.api_base_url:
        raise SmokeFailure(
            "config.required",
            "H5 origin and API base URL are required",
        )
    if not OPERATOR_ENV_PATTERN.fullmatch(args.operator_token_env):
        raise SmokeFailure("config.operator_env", "operator token environment name is invalid")
    operator_token = os.getenv(args.operator_token_env)
    if not operator_token:
        raise SmokeFailure("config.operator_token", "operator token environment is not set")
    if not 0 < args.timeout_seconds <= 30:
        raise SmokeFailure("config.timeout", "timeout must be greater than 0 and at most 30")
    return SmokeConfig(
        h5_origin=normalize_https_url(
            args.h5_origin,
            name="H5 origin",
            allow_path=False,
        ),
        api_base_url=normalize_https_url(
            args.api_base_url,
            name="API base URL",
            allow_path=True,
        ),
        operator_token=operator_token,
        timeout_seconds=args.timeout_seconds,
    )


def main() -> int:
    try:
        report = run_smoke(config_from_args(parse_args()))
    except SmokeFailure as error:
        print(json.dumps({"ok": False, "check": error.check, "message": str(error)}))
        return 1
    print(
        json.dumps(
            {
                "ok": True,
                "checks": list(report.checks),
                "sampled_runtime_trace_id": report.sampled_runtime_trace_id,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
