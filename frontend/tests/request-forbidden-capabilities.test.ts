import { beforeEach, describe, expect, it, vi } from "vitest";

import { refreshCapabilitiesOnce } from "@/api/capability-refresh";
import { request } from "@/api/request";
import { refreshSessionOnce } from "@/api/session-refresh";

vi.mock("@/config/env", () => ({ requireApiBaseUrl: () => "http://api.test" }));
vi.mock("@/api/context", () => ({
  getApiRequestContext: () => ({
    accessToken: "access-token",
    tenantId: "tenant-1",
    communityId: "community-1",
  }),
}));
vi.mock("@/api/capability-refresh", () => ({
  refreshCapabilitiesOnce: vi.fn(),
}));
vi.mock("@/api/session-refresh", () => ({ refreshSessionOnce: vi.fn() }));

function errorResponse(statusCode: 401 | 403) {
  return {
    statusCode,
    header: {},
    cookies: [],
    data: {
      error: {
        code: statusCode === 401 ? "AUTH_REQUIRED" : "PERMISSION_DENIED",
        message: statusCode === 401 ? "会话失效" : "权限已撤销",
        request_id: `request-${statusCode}`,
        details: {},
      },
    },
  } as UniApp.RequestSuccessCallbackResult;
}

describe("forbidden capability refresh and write replay policy", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(refreshCapabilitiesOnce).mockResolvedValue(undefined);
  });

  it("refreshes the capability snapshot after 403 without replaying a write", async () => {
    const requestMock = vi.fn((options: UniApp.RequestOptions) => {
      options.success?.(errorResponse(403));
      return {} as UniApp.RequestTask;
    });
    vi.stubGlobal("uni", { request: requestMock });

    await expect(
      request({ path: "/buildings/building-1", method: "PATCH", data: {} }),
    ).rejects.toMatchObject({ statusCode: 403 });

    expect(requestMock).toHaveBeenCalledTimes(1);
    expect(refreshCapabilitiesOnce).toHaveBeenCalledTimes(1);
  });

  it("returns the 403 without waiting for a slow capability refresh", async () => {
    let resolveRefresh: (() => void) | undefined;
    vi.mocked(refreshCapabilitiesOnce).mockImplementation(
      () =>
        new Promise<void>((resolve) => {
          resolveRefresh = resolve;
        }),
    );
    vi.stubGlobal("uni", {
      request: vi.fn((options: UniApp.RequestOptions) => {
        options.success?.(errorResponse(403));
        return {} as UniApp.RequestTask;
      }),
    });

    await expect(request({ path: "/rooms/room-1/vehicles" })).rejects.toMatchObject({
      statusCode: 403,
    });
    expect(refreshCapabilitiesOnce).toHaveBeenCalledTimes(1);
    resolveRefresh?.();
  });

  it("can disable forbidden refresh for the snapshot endpoint itself", async () => {
    vi.stubGlobal("uni", {
      request: vi.fn((options: UniApp.RequestOptions) => {
        options.success?.(errorResponse(403));
        return {} as UniApp.RequestTask;
      }),
    });

    await expect(
      request({
        path: "/auth/session",
        retryOnAuthFailure: false,
        refreshCapabilitiesOnForbidden: false,
      }),
    ).rejects.toMatchObject({ statusCode: 403 });

    expect(refreshCapabilitiesOnce).not.toHaveBeenCalled();
  });

  it("refreshes authentication after a write 401 but never replays the write", async () => {
    vi.mocked(refreshSessionOnce).mockResolvedValue(true);
    const requestMock = vi.fn((options: UniApp.RequestOptions) => {
      options.success?.(errorResponse(401));
      return {} as UniApp.RequestTask;
    });
    vi.stubGlobal("uni", { request: requestMock });

    await expect(
      request({ path: "/buildings", method: "POST", data: {} }),
    ).rejects.toMatchObject({ statusCode: 401 });

    expect(refreshSessionOnce).toHaveBeenCalledTimes(1);
    expect(requestMock).toHaveBeenCalledTimes(1);
  });
});
