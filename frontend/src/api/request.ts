import { requireApiBaseUrl } from "@/config/env";
import type { ApiSuccess } from "@/api/contracts";
import { notifyAuthenticationRequired } from "@/api/auth-required";
import { refreshCapabilitiesOnce } from "@/api/capability-refresh";
import { getApiRequestContext } from "@/api/context";
import { createIdempotencyKey } from "@/api/ids";
import {
  buildRequestPolicy,
  type HttpMethod,
  type RequestPolicyInput,
} from "@/api/policy";
import {
  ApiClientError,
  parseApiError,
  parseApiSuccess,
} from "@/api/response";
import { refreshSessionOnce } from "@/api/session-refresh";

export { createIdempotencyKey } from "@/api/ids";

export type RequestOptions = RequestPolicyInput & {
  path: `/${string}`;
  method?: HttpMethod;
  data?: Exclude<UniApp.RequestOptions["data"], undefined>;
  retryOnAuthFailure?: boolean;
  refreshCapabilitiesOnForbidden?: boolean;
};

export type CancelableRequest<T> = {
  promise: Promise<ApiSuccess<T>>;
  abort: () => void;
};

type RequestCancellation = {
  isAborted: () => boolean;
  setActiveTask: (task: UniApp.RequestTask | null) => void;
  setRequestId: (requestId: string) => void;
};

export function createClientRequestId(): string {
  const timestamp = Date.now().toString(36);
  const random = Math.random().toString(36).slice(2, 12);
  return `client_${timestamp}_${random}`;
}

function prepareRequestOptions(options: RequestOptions): RequestOptions {
  const method = options.method ?? "GET";
  if (
    options.idempotencyKey ||
    !["POST", "PUT", "PATCH", "DELETE"].includes(method)
  ) {
    return options;
  }
  return { ...options, idempotencyKey: createIdempotencyKey() };
}

function requestAbortedError(requestId: string): ApiClientError {
  return new ApiClientError({
    statusCode: 0,
    code: "REQUEST_ABORTED",
    message: "请求已取消",
    requestId,
    details: {},
  });
}

export function isRequestAbortedError(error: unknown): boolean {
  return error instanceof ApiClientError && error.code === "REQUEST_ABORTED";
}

function isSafeAutomaticRetry(options: RequestOptions): boolean {
  return (options.method ?? "GET") === "GET";
}

function refreshCapabilitiesAfterForbidden(
  error: unknown,
  options: RequestOptions,
) {
  if (
    error instanceof ApiClientError &&
    error.statusCode === 403 &&
    options.refreshCapabilitiesOnForbidden !== false
  ) {
    void refreshCapabilitiesOnce().catch(() => undefined);
  }
}

function performRequest<T>(
  options: RequestOptions,
  cancellation: RequestCancellation,
): Promise<ApiSuccess<T>> {
  return new Promise((resolve, reject) => {
    const policy = buildRequestPolicy(
      options,
      getApiRequestContext(),
      createClientRequestId(),
      createIdempotencyKey,
    );
    cancellation.setRequestId(policy.requestId);
    if (cancellation.isAborted()) {
      reject(requestAbortedError(policy.requestId));
      return;
    }
    const requestOptions: UniApp.RequestOptions = {
      url: `${requireApiBaseUrl()}${options.path}`,
      method: policy.method,
      header: policy.header,
      timeout: policy.timeoutMs,
      success(response) {
        cancellation.setActiveTask(null);
        if (cancellation.isAborted()) {
          reject(requestAbortedError(policy.requestId));
          return;
        }
        if (response.statusCode >= 200 && response.statusCode < 300) {
          try {
            resolve(parseApiSuccess<T>(response.data));
          } catch (error) {
            reject(error);
          }
          return;
        }

        reject(parseApiError(response.data, response.statusCode));
      },
      fail(error) {
        cancellation.setActiveTask(null);
        const errorMessage = error.errMsg || "";
        if (
          cancellation.isAborted() ||
          errorMessage.toLowerCase().includes("abort")
        ) {
          reject(requestAbortedError(policy.requestId));
          return;
        }
        reject(
          parseApiError(
            {
              error: {
                code: "NETWORK_ERROR",
                message: errorMessage || "网络请求失败",
                request_id: policy.requestId,
                details: {},
              },
            },
            0,
          ),
        );
      },
    };

    if (options.data !== undefined) {
      requestOptions.data = options.data;
    }

    const task = uni.request(requestOptions) as unknown as UniApp.RequestTask;
    cancellation.setActiveTask(task);
    if (cancellation.isAborted()) {
      task.abort();
    }
  });
}

export function requestCancelable<T>(
  options: RequestOptions,
): CancelableRequest<T> {
  const preparedOptions = prepareRequestOptions(options);
  let aborted = false;
  let activeTask: UniApp.RequestTask | null = null;
  let currentRequestId = "unknown";
  let rejectAbort: (error: ApiClientError) => void = () => undefined;
  const abortPromise = new Promise<never>((_resolve, reject) => {
    rejectAbort = reject;
  });
  const cancellation: RequestCancellation = {
    isAborted: () => aborted,
    setActiveTask(task) {
      activeTask = task;
    },
    setRequestId(requestId) {
      currentRequestId = requestId;
    },
  };

  const run = async (): Promise<ApiSuccess<T>> => {
    try {
      return await performRequest<T>(preparedOptions, cancellation);
    } catch (error) {
      if (aborted || isRequestAbortedError(error)) {
        throw requestAbortedError(currentRequestId);
      }
      if (error instanceof ApiClientError && error.statusCode === 401) {
        if (preparedOptions.retryOnAuthFailure !== false) {
          const refreshed = await Promise.race([
            refreshSessionOnce(),
            abortPromise,
          ]);
          if (aborted) {
            throw requestAbortedError(currentRequestId);
          }
          if (refreshed) {
            if (!isSafeAutomaticRetry(preparedOptions)) {
              throw error;
            }
            try {
              return await performRequest<T>(
                {
                  ...preparedOptions,
                  retryOnAuthFailure: false,
                },
                cancellation,
              );
            } catch (retryError) {
              if (aborted || isRequestAbortedError(retryError)) {
                throw requestAbortedError(currentRequestId);
              }
              if (
                retryError instanceof ApiClientError &&
                retryError.statusCode === 401
              ) {
                notifyAuthenticationRequired();
              }
              refreshCapabilitiesAfterForbidden(retryError, preparedOptions);
              throw retryError;
            }
          }
          notifyAuthenticationRequired();
        }
      }
      refreshCapabilitiesAfterForbidden(error, preparedOptions);
      throw error;
    }
  };

  const promise = Promise.race([run(), abortPromise]).finally(() => {
    activeTask = null;
  });

  return {
    promise,
    abort() {
      if (aborted) return;
      aborted = true;
      activeTask?.abort();
      activeTask = null;
      rejectAbort(requestAbortedError(currentRequestId));
    },
  };
}

export function request<T>(options: RequestOptions): Promise<ApiSuccess<T>> {
  return requestCancelable<T>(options).promise;
}
