import { beforeEach, describe, expect, it, vi } from "vitest";

import { requestCancelable } from "@/api/request";
import { refreshSessionOnce } from "@/api/session-refresh";

vi.mock("@/config/env", () => ({ requireApiBaseUrl: () => "http://api.test" }));
vi.mock("@/api/context", () => ({
  getApiRequestContext: () => ({
    accessToken: "access-token",
    tenantId: "tenant-1",
    communityId: "community-1",
  }),
}));
vi.mock("@/api/session-refresh", () => ({ refreshSessionOnce: vi.fn() }));

function authRequiredResponse() {
  return {
    statusCode: 401,
    header: {},
    cookies: [],
    data: {
      error: {
        code: "AUTH_REQUIRED",
        message: "会话无效或已过期",
        request_id: "request-auth-required",
        details: {},
      },
    },
  } as UniApp.RequestSuccessCallbackResult;
}

describe("cancelable request", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("aborts the active RequestTask and maps the failure to REQUEST_ABORTED", async () => {
    const abort = vi.fn();
    vi.stubGlobal("uni", {
      request: vi.fn((options: UniApp.RequestOptions) => ({
        abort() {
          abort();
          options.fail?.({ errMsg: "request:fail abort" });
        },
      }) as UniApp.RequestTask),
    });

    const operation = requestCancelable({ path: "/statistics/dashboard?year=2026" });
    operation.abort();

    await expect(operation.promise).rejects.toMatchObject({
      statusCode: 0,
      code: "REQUEST_ABORTED",
    });
    expect(abort).toHaveBeenCalledTimes(1);
    expect(refreshSessionOnce).not.toHaveBeenCalled();
  });

  it("does not replay a request when it is aborted during session refresh", async () => {
    let resolveRefresh: (value: boolean) => void = () => undefined;
    vi.mocked(refreshSessionOnce).mockReturnValue(
      new Promise<boolean>((resolve) => {
        resolveRefresh = resolve;
      }),
    );
    const requestMock = vi.fn((options: UniApp.RequestOptions) => {
      options.success?.(authRequiredResponse());
      return { abort: vi.fn() } as unknown as UniApp.RequestTask;
    });
    vi.stubGlobal("uni", { request: requestMock });

    const operation = requestCancelable({ path: "/statistics/dashboard?year=2026" });
    await Promise.resolve();
    operation.abort();
    resolveRefresh(true);

    await expect(operation.promise).rejects.toMatchObject({
      code: "REQUEST_ABORTED",
    });
    expect(requestMock).toHaveBeenCalledTimes(1);
  });
});
