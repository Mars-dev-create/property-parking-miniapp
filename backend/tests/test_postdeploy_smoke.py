from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from urllib.parse import urlsplit
from urllib.request import Request

import pytest


def load_smoke_module() -> ModuleType:
    path = Path(__file__).resolve().parents[2] / "deploy" / "self-hosted" / "postdeploy_smoke.py"
    spec = importlib.util.spec_from_file_location("postdeploy_smoke", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


smoke = load_smoke_module()

H5_ORIGIN = "https://wuye.example.test"
API_BASE_URL = "https://api.example.test/api/v1"
OPERATOR_TOKEN = "operator-token-that-must-never-be-printed"
CSP = (
    "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'self'; "
    "form-action 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob: https://cdn.dcloud.net.cn; font-src 'self' data:; "
    "connect-src 'self' https://api.example.test; media-src 'self' blob:; "
    "worker-src 'self' blob:; manifest-src 'self'; upgrade-insecure-requests"
)


def config() -> smoke.SmokeConfig:
    return smoke.SmokeConfig(
        h5_origin=H5_ORIGIN,
        api_base_url=API_BASE_URL,
        operator_token=OPERATOR_TOKEN,
        timeout_seconds=5,
    )


def h5_response(url: str) -> smoke.FetchResponse:
    return smoke.FetchResponse(
        status=200,
        final_url=url,
        headers={
            "content-type": "text/html; charset=utf-8",
            "x-content-type-options": "nosniff",
            "x-frame-options": "SAMEORIGIN",
            "referrer-policy": "strict-origin-when-cross-origin",
            "strict-transport-security": "max-age=15552000",
            "permissions-policy": "camera=(), geolocation=(), microphone=()",
            "content-security-policy": CSP,
        },
        body=b'<html><script type="module"></script><div id="app"></div></html>',
    )


def api_response(
    request: Request,
    data: dict[str, object],
    *,
    include_trace: bool = True,
) -> smoke.FetchResponse:
    request_id = request.get_header("X-request-id")
    traceparent = request.get_header("Traceparent")
    assert request_id is not None and traceparent is not None
    trace_id = traceparent.split("-")[1]
    headers = {
        "content-type": "application/json",
        "x-request-id": request_id,
        "x-content-type-options": "nosniff",
        "cache-control": "no-store",
    }
    if include_trace:
        headers["x-trace-id"] = trace_id
    return smoke.FetchResponse(
        status=200,
        final_url=request.full_url,
        headers=headers,
        body=json.dumps({"data": data, "meta": {"request_id": request_id}}).encode(),
    )


def cors_response(request: Request) -> smoke.FetchResponse:
    requested_method = request.get_header("Access-control-request-method")
    requested_headers = request.get_header("Access-control-request-headers")
    assert requested_method is not None and requested_headers is not None
    return smoke.FetchResponse(
        status=200,
        final_url=request.full_url,
        headers={
            "access-control-allow-origin": H5_ORIGIN,
            "access-control-allow-methods": f"GET,POST,{requested_method}",
            "access-control-allow-headers": requested_headers,
        },
        body=b"OK",
    )


def healthy_fetcher(request: Request, timeout_seconds: float) -> smoke.FetchResponse:
    assert timeout_seconds == 5
    path = urlsplit(request.full_url).path
    if request.get_method() == "OPTIONS":
        return cors_response(request)
    if request.full_url.startswith(H5_ORIGIN):
        return h5_response(request.full_url)
    if path.endswith("/health/live"):
        return api_response(request, {"status": "ok"}, include_trace=False)
    if path.endswith("/health/ready"):
        return api_response(
            request,
            {
                "status": "ready",
                "checks": {name: "ok" for name in smoke.READY_CHECKS},
            },
        )
    if path.endswith("/health/outbox"):
        assert request.get_header("X-operator-token") == OPERATOR_TOKEN
        return api_response(request, {"status": "healthy"})
    if path.endswith("/health/runtime"):
        assert request.get_header("X-operator-token") == OPERATOR_TOKEN
        return api_response(request, {"status": "healthy"})
    raise AssertionError(f"unexpected request: {request.get_method()} {request.full_url}")


def test_run_smoke_covers_h5_health_cors_and_operator_endpoints() -> None:
    report = smoke.run_smoke(config(), healthy_fetcher)
    assert report.checks == (
        "h5.root",
        "h5.deep_link",
        "api.live",
        "api.ready",
        "api.outbox",
        "api.runtime",
        "cors.get",
        "cors.put",
    )
    assert smoke.TRACE_ID_PATTERN.fullmatch(report.sampled_runtime_trace_id)


@pytest.mark.parametrize(
    ("value", "allow_path"),
    [
        ("http://wuye.example.test", False),
        ("https://user:secret@wuye.example.test", False),
        ("https://127.0.0.1", False),
        ("https://wuye.example.test/path", False),
        ("https://api.example.test/v1", True),
    ],
)
def test_normalize_https_url_rejects_unsafe_or_wrong_scope(
    value: str,
    allow_path: bool,
) -> None:
    with pytest.raises(smoke.SmokeFailure, match="must"):
        smoke.normalize_https_url(value, name="test URL", allow_path=allow_path)


def test_h5_csp_requires_business_api_without_dcloud_telemetry() -> None:
    response = h5_response(H5_ORIGIN)
    smoke.validate_h5_security_headers(response, "https://api.example.test", "h5")
    directives = smoke.parse_csp(response.headers["content-security-policy"])
    assert "https://api.example.test" in directives["connect-src"]
    assert "https://hac1.dcloud.net.cn" not in directives["connect-src"]
    assert "https://has1.dcloud.net.cn" not in directives["connect-src"]


def test_nginx_h5_applies_release_headers_in_every_add_header_context() -> None:
    config_body = (
        Path(__file__).resolve().parents[2] / "deploy" / "self-hosted" / "nginx-h5.conf"
    ).read_text(encoding="utf-8")
    assert config_body.count("add_header Content-Security-Policy") == 3
    assert config_body.count("add_header Permissions-Policy") == 3
    assert "connect-src 'self' https://api.joesix.cloud" in config_body
    assert "https://hac1.dcloud.net.cn" not in config_body
    assert "https://has1.dcloud.net.cn" not in config_body


def test_run_smoke_fails_closed_on_degraded_runtime_without_leaking_token() -> None:
    def degraded_fetcher(request: Request, timeout_seconds: float) -> smoke.FetchResponse:
        response = healthy_fetcher(request, timeout_seconds)
        if urlsplit(request.full_url).path.endswith("/health/runtime"):
            return api_response(request, {"status": "degraded"})
        return response

    with pytest.raises(smoke.SmokeFailure) as captured:
        smoke.run_smoke(config(), degraded_fetcher)
    assert captured.value.check == "api.runtime"
    assert OPERATOR_TOKEN not in str(captured.value)


def test_config_reads_operator_token_only_from_named_environment(monkeypatch) -> None:
    monkeypatch.setenv("RELEASE_OPERATOR_TOKEN", OPERATOR_TOKEN)
    args = argparse.Namespace(
        h5_origin=H5_ORIGIN,
        api_base_url=API_BASE_URL,
        operator_token_env="RELEASE_OPERATOR_TOKEN",
        timeout_seconds=5,
    )
    loaded = smoke.config_from_args(args)
    assert loaded.operator_token == OPERATOR_TOKEN


def test_main_failure_output_does_not_contain_operator_token(monkeypatch, capsys) -> None:
    monkeypatch.setenv("OPERATOR_HEALTH_TOKEN", OPERATOR_TOKEN)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "postdeploy_smoke.py",
            "--h5-origin",
            H5_ORIGIN,
            "--api-base-url",
            API_BASE_URL,
        ],
    )

    def fail_without_request(config: smoke.SmokeConfig) -> smoke.SmokeReport:
        assert config.operator_token == OPERATOR_TOKEN
        raise smoke.SmokeFailure("api.runtime", "runtime status is not healthy")

    monkeypatch.setattr(smoke, "run_smoke", fail_without_request)
    assert smoke.main() == 1
    output = capsys.readouterr().out
    assert OPERATOR_TOKEN not in output
    assert json.loads(output)["check"] == "api.runtime"
