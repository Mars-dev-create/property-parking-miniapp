from typing import Any

from pydantic import BaseModel, Field

ErrorDetails = dict[str, Any] | list[dict[str, Any]]


class ResponseMeta(BaseModel):
    request_id: str


class SuccessResponse[DataT](BaseModel):
    data: DataT
    meta: ResponseMeta


class ErrorInfo(BaseModel):
    code: str
    message: str
    request_id: str
    details: ErrorDetails = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorInfo
