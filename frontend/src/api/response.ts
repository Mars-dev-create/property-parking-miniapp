import type {
  ApiErrorDetails,
  ApiErrorInfo,
  ApiSuccess,
} from "@/api/contracts";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function normalizeDetails(value: unknown): ApiErrorDetails {
  if (isRecord(value)) {
    return value;
  }

  if (Array.isArray(value)) {
    return value.filter(isRecord);
  }

  return {};
}

export function parseApiSuccess<T>(payload: unknown): ApiSuccess<T> {
  if (!isRecord(payload) || !("data" in payload) || !isRecord(payload.meta)) {
    throw new ApiClientError({
      statusCode: 502,
      code: "INVALID_API_RESPONSE",
      message: "服务返回了无法识别的数据格式",
      requestId: "unknown",
      details: {},
    });
  }

  const requestId = payload.meta.request_id;
  if (typeof requestId !== "string" || requestId.length === 0) {
    throw new ApiClientError({
      statusCode: 502,
      code: "INVALID_API_RESPONSE",
      message: "服务响应缺少 request_id",
      requestId: "unknown",
      details: {},
    });
  }

  return {
    data: payload.data as T,
    meta: { request_id: requestId },
  };
}

type ApiClientErrorOptions = {
  statusCode: number;
  code: string;
  message: string;
  requestId: string;
  details: ApiErrorDetails;
};

export class ApiClientError extends Error {
  readonly statusCode: number;
  readonly code: string;
  readonly requestId: string;
  readonly details: ApiErrorDetails;

  constructor(options: ApiClientErrorOptions) {
    super(options.message);
    this.name = "ApiClientError";
    this.statusCode = options.statusCode;
    this.code = options.code;
    this.requestId = options.requestId;
    this.details = options.details;
  }
}

export function parseApiError(payload: unknown, statusCode: number): ApiClientError {
  const error = isRecord(payload) && isRecord(payload.error) ? payload.error : null;
  const fallback: ApiErrorInfo = {
    code: "NETWORK_OR_SERVER_ERROR",
    message: "请求失败，请稍后重试",
    request_id: "unknown",
    details: {},
  };

  return new ApiClientError({
    statusCode,
    code: typeof error?.code === "string" ? error.code : fallback.code,
    message: typeof error?.message === "string" ? error.message : fallback.message,
    requestId:
      typeof error?.request_id === "string" ? error.request_id : fallback.request_id,
    details: normalizeDetails(error?.details),
  });
}
