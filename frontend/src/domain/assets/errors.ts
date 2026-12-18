export type AssetDomainErrorCode =
  | "NOT_FOUND"
  | "DUPLICATE_ASSET_NO"
  | "VERSION_CONFLICT"
  | "INVALID_STATE_TRANSITION"
  | "OPEN_ITEMS_EXIST"
  | "IDEMPOTENCY_CONFLICT"
  | "INVALID_INPUT";

export class AssetDomainError extends Error {
  readonly code: AssetDomainErrorCode;

  constructor(code: AssetDomainErrorCode, message: string) {
    super(message);
    this.name = "AssetDomainError";
    this.code = code;
  }
}

import { ApiClientError } from "@/api/response";

export function getAssetErrorMessage(error: unknown): string {
  if (error instanceof AssetDomainError) {
    return error.message;
  }
  // 服务端给出的原因（版本冲突、状态不允许、权限不足…）比兜底文案有用得多；
  // 这里吞掉它，页面就只剩「操作未完成，请稍后重试」，用户完全没法自救。
  if (error instanceof ApiClientError) {
    return error.message;
  }
  if (error instanceof Error && error.message.trim()) {
    return error.message;
  }
  return "操作未完成，请稍后重试";
}
