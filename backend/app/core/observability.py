from __future__ import annotations

import json
import logging
import re
import sys
from collections.abc import Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import unquote

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import Event, ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
from opentelemetry.trace import Link, Span, Status, Tracer

from app.core.config import Settings
from app.core.request_context import get_current_request_id

type ServiceRole = Literal["api", "outbox", "export", "statistics"]

_NAMESPACE_PATTERN = re.compile(r"^[a-z][a-z0-9.-]{2,62}$")
_CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")
_SENSITIVE_ASSIGNMENT_PATTERN = re.compile(
    r"(?i)\b(authorization|password|secret|session_key|wechat_code)"
    r"\s*[:=]\s*(?:Bearer\s+)?\S+"
)
_BEARER_PATTERN = re.compile(r"(?i)\bbearer\s+[a-z0-9._~+/=-]+")
_PHONE_PATTERN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_DROPPED_TRACE_ATTRIBUTES = {
    "client.address",
    "http.client_ip",
    "http.host",
    "http.request.header.authorization",
    "http.target",
    "http.url",
    "http.user_agent",
    "net.peer.ip",
    "net.peer.port",
    "network.peer.address",
    "network.peer.port",
    "url.full",
    "url.path",
    "user_agent.original",
}
_SENSITIVE_TRACE_KEY_PARTS = (
    "authorization",
    "password",
    "request.body",
    "response.body",
    "secret",
    "session_key",
    "wechat_code",
)


class ObservabilityConfigurationError(RuntimeError):
    pass


@dataclass
class ObservabilityRuntime:
    enabled: bool
    service_role: ServiceRole
    service_name: str
    tracer_provider: TracerProvider | None = None
    meter_provider: MeterProvider | None = None

    def tracer(self, instrumentation_name: str) -> Tracer:
        if self.tracer_provider is None:
            return trace.get_tracer(instrumentation_name)
        return self.tracer_provider.get_tracer(instrumentation_name)

    def shutdown(self) -> None:
        if self.tracer_provider is not None:
            self.tracer_provider.shutdown()
        if self.meter_provider is not None:
            self.meter_provider.shutdown()


_active_runtime: ObservabilityRuntime | None = None


def safe_log_message(value: str) -> str:
    redacted = _SENSITIVE_ASSIGNMENT_PATTERN.sub(
        lambda match: f"{match.group(1)}=[REDACTED]",
        value,
    )
    redacted = _BEARER_PATTERN.sub("Bearer [REDACTED]", redacted)
    return _PHONE_PATTERN.sub("[REDACTED_PHONE]", redacted)


def _safe_trace_attributes(
    attributes: Mapping[str, object] | None,
) -> dict[
    str, str | bool | int | float | Sequence[str] | Sequence[bool] | Sequence[int] | Sequence[float]
]:
    safe: dict[
        str,
        str | bool | int | float | Sequence[str] | Sequence[bool] | Sequence[int] | Sequence[float],
    ] = {}
    for key, value in (attributes or {}).items():
        normalized_key = key.lower()
        if normalized_key in _DROPPED_TRACE_ATTRIBUTES:
            continue
        if any(part in normalized_key for part in _SENSITIVE_TRACE_KEY_PARTS):
            safe[key] = "[REDACTED]"
            continue
        if normalized_key == "url.query":
            safe[key] = ""
            continue
        if isinstance(value, str):
            safe[key] = safe_log_message(value)
        elif isinstance(value, (bool, int, float)):
            safe[key] = value
        elif isinstance(value, Sequence):
            safe[key] = tuple(
                safe_log_message(item) if isinstance(item, str) else item for item in value
            )
    return safe


def sanitize_span(span: ReadableSpan) -> ReadableSpan:
    events: list[Event] = []
    for event in span.events:
        if event.name == "exception":
            exception_type = event.attributes.get("exception.type", "Exception")
            escaped = event.attributes.get("exception.escaped", "False")
            events.append(
                Event(
                    "exception",
                    {
                        "exception.type": safe_log_message(str(exception_type))[:128],
                        "exception.escaped": str(escaped),
                    },
                    event.timestamp,
                )
            )
        else:
            events.append(
                Event(
                    safe_log_message(event.name)[:128],
                    _safe_trace_attributes(event.attributes),
                    event.timestamp,
                )
            )
    links = tuple(Link(link.context) for link in span.links)
    status = Status(span.status.status_code)
    return ReadableSpan(
        name=safe_log_message(span.name.split("?", 1)[0])[:256],
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=_safe_trace_attributes(span.attributes),
        events=events,
        links=links,
        kind=span.kind,
        status=status,
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


class SafeSpanExporter(SpanExporter):
    def __init__(self, delegate: SpanExporter) -> None:
        self.delegate = delegate

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self.delegate.export(tuple(sanitize_span(span) for span in spans))

    def shutdown(self) -> None:
        self.delegate.shutdown()

    def force_flush(self, timeout_millis: int = 30_000) -> bool:
        return self.delegate.force_flush(timeout_millis)


def current_trace_id() -> str | None:
    context = trace.get_current_span().get_span_context()
    if not context.is_valid:
        return None
    return f"{context.trace_id:032x}"


def current_span_id() -> str | None:
    context = trace.get_current_span().get_span_context()
    if not context.is_valid:
        return None
    return f"{context.span_id:016x}"


class SafeJsonLogFormatter(logging.Formatter):
    def __init__(
        self,
        *,
        service_name: str,
        service_role: ServiceRole,
        environment: str,
        version: str,
    ) -> None:
        super().__init__()
        self.service_name = service_name
        self.service_role = service_role
        self.environment = environment
        self.version = version

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC)
            .isoformat()
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": safe_log_message(record.getMessage()),
            "service": self.service_name,
            "service_role": self.service_role,
            "environment": self.environment,
            "version": self.version,
        }
        request_id = get_current_request_id()
        trace_id = current_trace_id()
        span_id = current_span_id()
        if request_id is not None:
            payload["request_id"] = request_id
        if trace_id is not None and span_id is not None:
            payload["trace_id"] = trace_id
            payload["span_id"] = span_id
        if record.exc_info and record.exc_info[0] is not None:
            payload["exception_type"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_logging(settings: Settings, *, service_role: ServiceRole) -> str:
    service_name = f"{settings.otel_service_namespace}-{service_role}"
    handler = logging.StreamHandler(sys.stdout)
    if settings.log_format == "json":
        handler.setFormatter(
            SafeJsonLogFormatter(
                service_name=service_name,
                service_role=service_role,
                environment=settings.app_env,
                version=settings.app_version,
            )
        )
    else:
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        configured = logging.getLogger(logger_name)
        configured.handlers = []
        configured.propagate = True
        configured.setLevel(level)
    if settings.log_format == "json":
        logging.getLogger("uvicorn.access").disabled = True
    return service_name


def parse_otlp_headers(value: str | None) -> dict[str, str] | None:
    if value is None or not value.strip():
        return None
    headers: dict[str, str] = {}
    for raw_item in value.split(","):
        raw_name, separator, raw_value = raw_item.partition("=")
        name = unquote(raw_name.strip())
        header_value = unquote(raw_value.strip())
        if (
            not separator
            or not name
            or not header_value
            or _CONTROL_PATTERN.search(name)
            or _CONTROL_PATTERN.search(header_value)
        ):
            raise ObservabilityConfigurationError("OTLP headers must use safe name=value entries")
        headers[name] = header_value
    return headers


def build_runtime(settings: Settings, *, service_role: ServiceRole) -> ObservabilityRuntime:
    service_name = f"{settings.otel_service_namespace}-{service_role}"
    if not _NAMESPACE_PATTERN.fullmatch(settings.otel_service_namespace):
        raise ObservabilityConfigurationError("OTEL_SERVICE_NAMESPACE is invalid")
    resource = Resource.create(
        {
            "service.name": service_name,
            "service.namespace": settings.otel_service_namespace,
            "service.version": settings.app_version,
            "deployment.environment.name": settings.app_env,
            "service.instance.role": service_role,
        }
    )
    if not settings.otel_enabled:
        return ObservabilityRuntime(
            False,
            service_role,
            service_name,
            tracer_provider=TracerProvider(
                resource=resource,
                sampler=ParentBased(TraceIdRatioBased(0)),
            ),
            meter_provider=MeterProvider(resource=resource),
        )
    if not settings.otel_exporter_otlp_traces_endpoint:
        raise ObservabilityConfigurationError("OTLP traces endpoint is required")
    if not settings.otel_exporter_otlp_metrics_endpoint:
        raise ObservabilityConfigurationError("OTLP metrics endpoint is required")

    headers = parse_otlp_headers(
        settings.otel_exporter_otlp_headers.get_secret_value()
        if settings.otel_exporter_otlp_headers is not None
        else None
    )
    tracer_provider = TracerProvider(
        resource=resource,
        sampler=ParentBased(TraceIdRatioBased(settings.otel_trace_sample_ratio)),
    )
    tracer_provider.add_span_processor(
        BatchSpanProcessor(
            SafeSpanExporter(
                OTLPSpanExporter(
                    endpoint=settings.otel_exporter_otlp_traces_endpoint,
                    headers=headers,
                    timeout=settings.otel_exporter_otlp_timeout_seconds,
                )
            ),
            export_timeout_millis=settings.otel_exporter_otlp_timeout_seconds * 1000,
        )
    )
    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(
            endpoint=settings.otel_exporter_otlp_metrics_endpoint,
            headers=headers,
            timeout=settings.otel_exporter_otlp_timeout_seconds,
        ),
        export_interval_millis=settings.otel_metric_export_interval_seconds * 1000,
        export_timeout_millis=settings.otel_exporter_otlp_timeout_seconds * 1000,
    )
    meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
    return ObservabilityRuntime(
        True,
        service_role,
        service_name,
        tracer_provider=tracer_provider,
        meter_provider=meter_provider,
    )


def initialize_observability(
    settings: Settings,
    *,
    service_role: ServiceRole,
) -> ObservabilityRuntime:
    global _active_runtime
    if _active_runtime is not None:
        if _active_runtime.service_role != service_role:
            raise RuntimeError("observability is already initialized for another service role")
        return _active_runtime
    service_name = configure_logging(settings, service_role=service_role)
    runtime = build_runtime(settings, service_role=service_role)
    runtime.service_name = service_name
    _active_runtime = runtime
    return runtime


def instrument_fastapi(application: FastAPI, runtime: ObservabilityRuntime) -> None:
    if runtime.tracer_provider is None or runtime.meter_provider is None:
        return
    FastAPIInstrumentor.instrument_app(
        application,
        tracer_provider=runtime.tracer_provider,
        meter_provider=runtime.meter_provider,
        excluded_urls=r".*/api/v1/health/live$",
        exclude_spans=["receive", "send"],
    )


def start_span(
    name: str,
    *,
    attributes: dict[str, str | int | float | bool] | None = None,
) -> AbstractContextManager[Span]:
    runtime = _active_runtime
    tracer = (
        runtime.tracer("app.property_parking")
        if runtime is not None
        else trace.get_tracer("app.property_parking")
    )
    return tracer.start_as_current_span(name, attributes=attributes)
