import { requireApiBaseUrl } from "@/config/env";
import { notifyAuthenticationRequired } from "@/api/auth-required";
import { refreshCapabilitiesOnce } from "@/api/capability-refresh";
import { getApiRequestContext } from "@/api/context";
import { createIdempotencyKey } from "@/api/ids";
import { buildRequestPolicy } from "@/api/policy";
import { parseApiError } from "@/api/response";
import { ApiClientError } from "@/api/response";
import { refreshSessionOnce } from "@/api/session-refresh";

export type DownloadOptions = {
  path: `/${string}`;
  header?: Record<string, string>;
  retryOnAuthFailure?: boolean;
  refreshCapabilitiesOnForbidden?: boolean;
};

function performDownload(options: DownloadOptions): Promise<string> {
  return new Promise((resolve, reject) => {
    const policy = buildRequestPolicy(
      { method: "GET", timeoutMs: 30_000 },
      getApiRequestContext(),
      `client_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 12)}`,
      createIdempotencyKey,
    );
    uni.downloadFile({
      url: `${requireApiBaseUrl()}${options.path}`,
      header: { ...policy.header, ...options.header },
      timeout: policy.timeoutMs,
      success(response) {
        const statusCode = response.statusCode ?? 0;
        if (statusCode >= 200 && statusCode < 300 && response.tempFilePath) {
          resolve(response.tempFilePath);
          return;
        }
        reject(
          parseApiError(
            {
              error: {
                code: statusCode === 401 ? "AUTH_REQUIRED" : "DOWNLOAD_FAILED",
                message:
                  statusCode === 401
                    ? "登录状态已失效"
                    : "文件下载失败，请稍后重试",
                request_id: policy.requestId,
                details: {},
              },
            },
            statusCode,
          ),
        );
      },
      fail(error) {
        reject(
          parseApiError(
            {
              error: {
                code: "NETWORK_ERROR",
                message: error.errMsg || "文件下载失败，请稍后重试",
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

export async function downloadFile(options: DownloadOptions): Promise<string> {
  try {
    return await performDownload(options);
  } catch (error) {
    if (error instanceof ApiClientError && error.statusCode === 401) {
      if (
        options.retryOnAuthFailure !== false &&
        (await refreshSessionOnce())
      ) {
        try {
          return await performDownload({
            ...options,
            retryOnAuthFailure: false,
          });
        } catch (retryError) {
          if (
            retryError instanceof ApiClientError &&
            retryError.statusCode === 401
          ) {
            notifyAuthenticationRequired();
          }
          if (
            retryError instanceof ApiClientError &&
            retryError.statusCode === 403 &&
            options.refreshCapabilitiesOnForbidden !== false
          ) {
            await refreshCapabilitiesOnce().catch(() => undefined);
          }
          throw retryError;
        }
      }
      if (options.retryOnAuthFailure !== false) {
        notifyAuthenticationRequired();
      }
    }
    if (
      error instanceof ApiClientError &&
      error.statusCode === 403 &&
      options.refreshCapabilitiesOnForbidden !== false
    ) {
      await refreshCapabilitiesOnce().catch(() => undefined);
    }
    throw error;
  }
}

export function openXlsxDocument(filePath: string): Promise<void> {
  return new Promise((resolve, reject) => {
    uni.openDocument({
      filePath,
      fileType: "xlsx",
      showMenu: true,
      success() {
        resolve();
      },
      fail(error) {
        reject(new Error(error.errMsg || "无法打开 Excel 文件"));
      },
    });
  });
}

export function openCsvDocument(filePath: string): Promise<void> {
  return new Promise((resolve, reject) => {
    uni.openDocument({
      filePath,
      fileType: "csv",
      showMenu: true,
      success() {
        resolve();
      },
      fail(error) {
        reject(new Error(error.errMsg || "无法打开 CSV 文件"));
      },
    });
  });
}

export async function downloadAndOpenXlsx(path: `/${string}`): Promise<void> {
  const filePath = await downloadFile({ path });
  await openXlsxDocument(filePath);
}
