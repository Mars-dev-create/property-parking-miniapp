from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import SecretStr

import app.core.observability as observability
from app.core.config import Settings
from app.core.observability import (
    ObservabilityConfigurationError,
    ObservabilityRuntime,
    SafeJsonLogFormatter,
    SafeSpanExporter,
    build_runtime,
    current_span_id,
    current_trace_id,
    instrument_fastapi,
    parse_otlp_headers,
)
from app.core.request_context import RequestContextMiddleware
from app.infrastructure.wechat import WechatCode2SessionProvider
from app.models.audit_outbox import AuditLog


def in_memory_runtime() -> tuple[ObservabilityRuntime, InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    tracer_provider = TracerProvider(shutdown_on_exit=False)
    tracer_provider.add_span_processor(SimpleSpanProcessor(SafeSpanExporter(exporter)))
    meter_provider = MeterProvider(metric_readers=[InMemoryMetricReader()], shutdown_on_exit=False)
    return (
        ObservabilityRuntime(
            enabled=True,
            service_role="api",
            service_name="property-parking-api",
            tracer_provider=tracer_provider,
            meter_provider=meter_provider,
        ),
        exporter,
    )


def test_json_logging_redacts_secrets_and_correlates_trace() -> None:
    runtime, _ = in_memory_runtime()
    formatter = SafeJsonLogFormatter(
        service_name=runtime.service_name,
        service_role="api",
        environment="production",
        version="release-1",
    )
    tracer = runtime.tracer("test.logging")
    with tracer.start_as_current_span("logging-test"):
        trace_id = current_trace_id()
        span_id = current_span_id()
        record = logging.LogRecord(
            name="app.test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg=(
                "authorization=Bearer abc.def secret=never-log "
                "wechat_code=one-time phone=13800138000"
            ),
            args=(),
            exc_info=None,
        )
        payload = json.loads(formatter.format(record))

    assert payload["trace_id"] == trace_id
    assert payload["span_id"] == span_id
    assert payload["service_role"] == "api"
    assert "abc.def" not in payload["message"]
    assert "never-log" not in payload["message"]
    assert "one-time" not in payload["message"]
    assert "13800138000" not in payload["message"]


def test_json_logging_only_emits_exception_type() -> None:
    formatter = SafeJsonLogFormatter(
        service_name="property-parking-api",
        service_role="api",
        environment="production",
        version="release-1",
    )
    try:
        raise RuntimeError("database-password=must-not-leak")
    except RuntimeError:
        import sys

        exc_info = sys.exc_info()
    record = logging.LogRecord(
        name="app.test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="worker cycle failed",
        args=(),
        exc_info=exc_info,
    )
    output = formatter.format(record)
    assert json.loads(output)["exception_type"] == "RuntimeError"
    assert "must-not-leak" not in output


def test_otlp_header_parser_decodes_values_without_accepting_control_characters() -> None:
    assert parse_otlp_headers("Authorization=Bearer%20token,x-tenant=demo") == {
        "Authorization": "Bearer token",
        "x-tenant": "demo",
    }
    with pytest.raises(ObservabilityConfigurationError, match="safe name=value"):
        parse_otlp_headers("Authorization=Bearer%0Ainjected")


def test_enabled_runtime_requires_explicit_signal_endpoints() -> None:
    disabled = build_runtime(Settings(otel_enabled=False), service_role="api")
    assert disabled.enabled is False
    assert disabled.tracer_provider is not None
    assert disabled.meter_provider is not None

    with pytest.raises(ObservabilityConfigurationError, match="traces endpoint"):
        build_runtime(Settings(otel_enabled=True), service_role="api")


@pytest.mark.anyio
async def test_disabled_otlp_still_preserves_request_trace_context() -> None:
    runtime = build_runtime(Settings(otel_enabled=False), service_role="api")
    expected_trace_id = "c" * 32
    application = FastAPI()
    application.add_middleware(RequestContextMiddleware)

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    instrument_fastapi(application, runtime)
    try:
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/health",
                headers={"traceparent": f"00-{expected_trace_id}-{'d' * 16}-01"},
            )
        assert response.status_code == 200
        assert response.headers["X-Trace-ID"] == expected_trace_id
    finally:
        runtime.shutdown()


def test_otlp_runtime_exports_trace_and_metric_without_sensitive_values() -> None:
    received: list[tuple[str, dict[str, str], bytes]] = []

    class CollectorHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            received.append(
                (
                    self.path,
                    {key.lower(): value for key, value in self.headers.items()},
                    self.rfile.read(length),
                )
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/x-protobuf")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), CollectorHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    runtime = build_runtime(
        Settings(
            _env_file=None,
            app_env="test",
            wechat_auth_mode="test_mock",
            wechat_code2session_url="https://wechat-mock.example.test/sns/jscode2session",
            wechat_app_id="wx0123456789abcdef",
            wechat_app_secret=SecretStr("test-mock-secret-not-for-production"),
            app_version="release-test",
            otel_enabled=True,
            otel_exporter_otlp_traces_endpoint=f"http://127.0.0.1:{port}/v1/traces",
            otel_exporter_otlp_metrics_endpoint=f"http://127.0.0.1:{port}/v1/metrics",
            otel_exporter_otlp_headers=SecretStr("Authorization=Bearer%20collector-token"),
            otel_trace_sample_ratio=1,
            otel_metric_export_interval_seconds=300,
        ),
        service_role="api",
    )
    try:
        with runtime.tracer("test.export").start_as_current_span(
            "release.telemetry.probe",
            attributes={
                "probe.kind": "safe",
                "authorization": "Bearer operator-token-must-not-leak",
                "http.url": (
                    "https://api.example.invalid/items/private-item-id"
                    "?phone=13800138000&search=raw-query-must-not-leak"
                ),
                "appsecret": "wechat-app-secret-must-not-leak",
                "wechat_code": "one-time-code-must-not-leak",
            },
        ) as span:
            try:
                raise RuntimeError("must-not-leak /private/application/path 13800138000")
            except RuntimeError as error:
                span.record_exception(error)
        meter = runtime.meter_provider.get_meter("test.export")
        meter.create_counter("release.telemetry.probe").add(1, {"outcome": "ok"})
        assert runtime.tracer_provider.force_flush()
        runtime.meter_provider.force_flush()
    finally:
        runtime.shutdown()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert {path for path, _, _ in received} == {"/v1/traces", "/v1/metrics"}
    for _, headers, body in received:
        assert headers["authorization"] == "Bearer collector-token"
        assert b"collector-token" not in body
        for forbidden in (
            b"operator-token-must-not-leak",
            b"wechat-app-secret-must-not-leak",
            b"one-time-code-must-not-leak",
            b"raw-query-must-not-leak",
            b"private-item-id",
            b"13800138000",
            b"must-not-leak",
            b"/private/application/path",
        ):
            assert forbidden not in body


@pytest.mark.anyio
async def test_fastapi_span_contains_request_id_without_headers_or_body() -> None:
    runtime, exporter = in_memory_runtime()
    expected_trace_id = "a" * 32
    item_id = uuid4()
    application = FastAPI()
    application.add_middleware(RequestContextMiddleware)

    @application.get("/items/{item_id}")
    async def item(item_id: str) -> dict[str, str]:
        return {"item_id": item_id}

    instrument_fastapi(application, runtime)
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            f"/items/{item_id}?phone=13800138000&search=must-not-be-captured",
            headers={
                "Authorization": "Bearer must-not-be-captured",
                "X-Request-ID": "observability-request-1",
                "traceparent": f"00-{expected_trace_id}-{'b' * 16}-01",
            },
        )
    assert response.status_code == 200
    assert response.headers["X-Trace-ID"] == expected_trace_id
    runtime.tracer_provider.force_flush()
    server_spans = [
        span
        for span in exporter.get_finished_spans()
        if span.attributes.get("http.route") == "/items/{item_id}"
    ]
    assert len(server_spans) == 1
    attributes = dict(server_spans[0].attributes)
    assert attributes["property.request_id"] == "observability-request-1"
    assert f"{server_spans[0].context.trace_id:032x}" == expected_trace_id
    rendered = json.dumps(attributes, ensure_ascii=False)
    assert "must-not-be-captured" not in rendered
    assert "13800138000" not in rendered
    assert str(item_id) not in rendered
    assert "net.peer.ip" not in attributes
    assert "http.user_agent" not in attributes


@pytest.mark.anyio
async def test_fastapi_exception_span_drops_message_and_stacktrace() -> None:
    runtime, exporter = in_memory_runtime()
    application = FastAPI()
    application.add_middleware(RequestContextMiddleware)

    @application.get("/fail")
    async def fail() -> None:
        raise RuntimeError("password=must-not-leak /private/application/path")

    from app.core.exception_handlers import register_exception_handlers

    register_exception_handlers(application)
    instrument_fastapi(application, runtime)
    transport = httpx.ASGITransport(app=application, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/fail")
    assert response.status_code == 500
    runtime.tracer_provider.force_flush()
    server_span = next(
        span
        for span in exporter.get_finished_spans()
        if span.attributes.get("http.route") == "/fail"
    )
    exception_event = next(event for event in server_span.events if event.name == "exception")
    assert set(exception_event.attributes) == {"exception.type", "exception.escaped"}
    rendered = server_span.to_json()
    assert "must-not-leak" not in rendered
    assert "/private/application/path" not in rendered
    assert "exception.stacktrace" not in rendered
    assert server_span.status.description is None
    assert "Authorization" not in rendered


@pytest.mark.anyio
async def test_wechat_span_never_contains_code_appsecret_or_query(monkeypatch) -> None:
    runtime, exporter = in_memory_runtime()
    monkeypatch.setattr(observability, "_active_runtime", runtime)

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"openid": "safe-openid", "session_key": "safe-session"},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = WechatCode2SessionProvider(
        app_id="wx-secret-app-id",
        app_secret=SecretStr("wechat-app-secret-must-not-leak"),
        endpoint="https://api.weixin.qq.com/sns/jscode2session",
        timeout_seconds=5,
        client=client,
    )
    try:
        await provider.exchange_code("one-time-code-must-not-leak")
    finally:
        await client.aclose()
    runtime.tracer_provider.force_flush()
    spans = [span for span in exporter.get_finished_spans() if span.name == "wechat.code2session"]
    assert len(spans) == 1
    rendered = json.dumps(dict(spans[0].attributes), ensure_ascii=False)
    assert "api.weixin.qq.com" in rendered
    assert "/sns/jscode2session" in rendered
    assert "wx-secret-app-id" not in rendered
    assert "wechat-app-secret-must-not-leak" not in rendered
    assert "one-time-code-must-not-leak" not in rendered
    assert "?" not in rendered


def test_audit_log_default_uses_current_trace_id() -> None:
    runtime, _ = in_memory_runtime()
    default = AuditLog.__table__.c.trace_id.default
    assert default is not None and callable(default.arg)
    with runtime.tracer("test.audit").start_as_current_span("governed-write"):
        expected = current_trace_id()
        assert default.arg(None) == expected
