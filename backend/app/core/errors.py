from enum import StrEnum
from typing import Any

from app.schemas.envelope import ErrorDetails


class ErrorCode(StrEnum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    ENTITLEMENT_REQUIRED = "ENTITLEMENT_REQUIRED"
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    STATE_CONFLICT = "STATE_CONFLICT"
    VERSION_CONFLICT = "VERSION_CONFLICT"
    DUPLICATE_RESOURCE = "DUPLICATE_RESOURCE"
    BUSINESS_RULE_VIOLATION = "BUSINESS_RULE_VIOLATION"
    RATE_LIMITED = "RATE_LIMITED"
    CONTENT_REJECTED = "CONTENT_REJECTED"
    CONTENT_SECURITY_UNAVAILABLE = "CONTENT_SECURITY_UNAVAILABLE"
    UPSTREAM_UNAVAILABLE = "UPSTREAM_UNAVAILABLE"
    STATISTICS_PROJECTION_UNAVAILABLE = "STATISTICS_PROJECTION_UNAVAILABLE"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class AppError(Exception):
    def __init__(
        self,
        *,
        status_code: int,
        code: ErrorCode,
        message: str,
        details: ErrorDetails | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details if details is not None else {}
        self.headers = headers if headers is not None else {}


HTTP_ERROR_DEFAULTS: dict[int, tuple[ErrorCode, str]] = {
    400: (ErrorCode.VALIDATION_ERROR, "请求参数不正确"),
    401: (ErrorCode.AUTH_REQUIRED, "需要登录后访问"),
    403: (ErrorCode.PERMISSION_DENIED, "无权执行此操作"),
    404: (ErrorCode.RESOURCE_NOT_FOUND, "请求的资源不存在"),
    409: (ErrorCode.STATE_CONFLICT, "资源状态发生冲突"),
    422: (ErrorCode.BUSINESS_RULE_VIOLATION, "业务规则校验失败"),
    429: (ErrorCode.RATE_LIMITED, "请求过于频繁"),
    502: (ErrorCode.UPSTREAM_UNAVAILABLE, "上游服务暂时不可用"),
}


def normalize_error_details(value: Any) -> ErrorDetails:
    if isinstance(value, dict):
        return {str(key): item for key, item in value.items()}
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    return {}
