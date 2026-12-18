import re
from contextvars import ContextVar, Token
from uuid import uuid4

from fastapi import Request
from opentelemetry import trace
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

REQUEST_ID_HEADER = "X-Request-ID"
TRACE_ID_HEADER = "X-Trace-ID"
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_REQUEST_ID_CONTEXT: ContextVar[str | None] = ContextVar(
    "property_parking_request_id",
    default=None,
)


def create_request_id() -> str:
    return f"req_{uuid4().hex}"


def normalize_request_id(value: str | None) -> str:
    if value is not None:
        candidate = value.strip()
        if _REQUEST_ID_PATTERN.fullmatch(candidate):
            return candidate
    return create_request_id()


def get_request_id(request: Request) -> str:
    request_id = getattr(request.state, "request_id", None)
    if isinstance(request_id, str) and request_id:
        return request_id
    return create_request_id()


def get_current_request_id() -> str | None:
    return _REQUEST_ID_CONTEXT.get()


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        request_id = normalize_request_id(request.headers.get(REQUEST_ID_HEADER))
        request.state.request_id = request_id
        span = trace.get_current_span()
        span_context = span.get_span_context()
        trace_id = f"{span_context.trace_id:032x}" if span_context.is_valid else None
        if span.is_recording():
            span.set_attribute("property.request_id", request_id)
        context_token: Token[str | None] = _REQUEST_ID_CONTEXT.set(request_id)
        try:
            response = await call_next(request)
            route = request.scope.get("route")
            route_path = getattr(route, "path", None)
            if span.is_recording() and isinstance(route_path, str) and route_path:
                span.set_attribute("http.target", route_path)
                span.set_attribute("http.url", route_path)
                span.set_attribute("url.path", route_path)
                span.set_attribute("url.query", "")
                span.set_attribute("url.full", route_path)
            response.headers[REQUEST_ID_HEADER] = request_id
            if trace_id is not None:
                response.headers[TRACE_ID_HEADER] = trace_id
            return response
        finally:
            _REQUEST_ID_CONTEXT.reset(context_token)
