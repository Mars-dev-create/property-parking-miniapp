import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.core.errors import HTTP_ERROR_DEFAULTS, AppError, ErrorCode, normalize_error_details
from app.core.operational_metrics import record_operational_metric
from app.core.request_context import REQUEST_ID_HEADER, get_request_id
from app.schemas.envelope import ErrorInfo, ErrorResponse

logger = logging.getLogger(__name__)


def build_error_response(
    request: Request,
    *,
    status_code: int,
    code: ErrorCode,
    message: str,
    details: dict[str, Any] | list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    request_id = get_request_id(request)
    response_headers = {REQUEST_ID_HEADER: request_id}
    if headers:
        response_headers.update(headers)

    payload = ErrorResponse(
        error=ErrorInfo(
            code=code.value,
            message=message,
            request_id=request_id,
            details=details if details is not None else {},
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(mode="json"),
        headers=response_headers,
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    if exc.status_code == 409:
        record_operational_metric(
            name="api_conflict",
            outcome="rejected",
            reason=exc.code.value,
        )
    return build_error_response(
        request,
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        details=exc.details,
        headers=exc.headers,
    )


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    details = [
        {
            "field": ".".join(str(part) for part in error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return build_error_response(
        request,
        status_code=400,
        code=ErrorCode.VALIDATION_ERROR,
        message="请求参数校验失败",
        details=details,
    )


async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
    code, default_message = HTTP_ERROR_DEFAULTS.get(
        exc.status_code,
        (ErrorCode.INTERNAL_ERROR, "请求处理失败"),
    )
    if exc.status_code == 409:
        record_operational_metric(
            name="api_conflict",
            outcome="rejected",
            reason=code.value,
        )
    return build_error_response(
        request,
        status_code=exc.status_code,
        code=code,
        message=default_message,
        details=normalize_error_details(exc.detail),
        headers=exc.headers,
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = get_request_id(request)
    logger.exception("Unhandled API error request_id=%s", request_id, exc_info=exc)
    return build_error_response(
        request,
        status_code=500,
        code=ErrorCode.INTERNAL_ERROR,
        message="服务暂时不可用，请稍后重试",
    )


def register_exception_handlers(application: FastAPI) -> None:
    application.add_exception_handler(AppError, app_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.add_exception_handler(HTTPException, http_error_handler)
    application.add_exception_handler(Exception, unhandled_error_handler)
