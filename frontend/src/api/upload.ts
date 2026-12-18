import { requireApiBaseUrl } from "@/config/env";
import type { ApiSuccess } from "@/api/contracts";
import { notifyAuthenticationRequired } from "@/api/auth-required";
import { refreshCapabilitiesOnce } from "@/api/capability-refresh";
import { getApiRequestContext } from "@/api/context";
import { createIdempotencyKey } from "@/api/ids";
import { buildRequestPolicy } from "@/api/policy";
import { ApiClientError, parseApiError, parseApiSuccess } from "@/api/response";
import { refreshSessionOnce } from "@/api/session-refresh";

export type UploadOptions = {
  path: `/${string}`;
  filePath: string;
  fieldName?: string;
  idempotencyKey?: string;
  retryOnAuthFailure?: boolean;
  refreshCapabilitiesOnForbidden?: boolean;
};

function parsePayload(value: string): unknown {
  try {
    return JSON.parse(value) as unknown;
  } catch {
    return value;
  }
}

function performUpload<T>(options: UploadOptions): Promise<ApiSuccess<T>> {
  return new Promise((resolve, reject) => {
    const policy = buildRequestPolicy(
      {
        method: "POST",
        idempotencyKey: options.idempotencyKey ?? createIdempotencyKey(),
        timeoutMs: 30_000,
      },
      getApiRequestContext(),
      `client_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 12)}`,
      createIdempotencyKey,
    );

    uni.uploadFile({
      url: `${requireApiBaseUrl()}${options.path}`,
      filePath: options.filePath,
      name: options.fieldName ?? "file",
      header: policy.header,
      timeout: policy.timeoutMs,
      success(response) {
        const payload = parsePayload(response.data);
        if (response.statusCode >= 200 && response.statusCode < 300) {
          try {
            resolve(parseApiSuccess<T>(payload));
          } catch (error) {
            reject(error);
          }
          return;
        }
        reject(parseApiError(payload, response.statusCode));
      },
      fail(error) {
        reject(
          parseApiError(
            {
              error: {
                code: "NETWORK_ERROR",
                message: error.errMsg || "文件上传失败",
                request_id: policy.requestId,
                details: {},
              },
            },
            0,
          ),
        );
      },
    });
  });
}

export async function upload<T>(options: UploadOptions): Promise<ApiSuccess<T>> {
  const preparedOptions = {
    ...options,
    idempotencyKey: options.idempotencyKey ?? createIdempotencyKey(),
  };
  try {
    return await performUpload<T>(preparedOptions);
  } catch (error) {
    if (error instanceof ApiClientError && error.statusCode === 401) {
      if (preparedOptions.retryOnAuthFailure !== false) {
        const refreshed = await refreshSessionOnce();
        if (!refreshed) notifyAuthenticationRequired();
      }
    }
    if (
      error instanceof ApiClientError &&
      error.statusCode === 403 &&
      preparedOptions.refreshCapabilitiesOnForbidden !== false
    ) {
      await refreshCapabilitiesOnce().catch(() => undefined);
    }
    throw error;
  }
}
