import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  resetAuthenticationRequiredNotification,
  setAuthenticationRequiredHandler,
} from "@/api/auth-required";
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

describe("terminal authentication failure", () => {
  const onAuthenticationRequired = vi.fn();

  beforeEach(() => {
    vi.resetAllMocks();
    resetAuthenticationRequiredNotification();
    setAuthenticationRequiredHandler(onAuthenticationRequired);
  });

  afterEach(() => {
    setAuthenticationRequiredHandler(null);
  });

  it("notifies once when refresh cannot recover a 401 response", async () => {
    vi.mocked(refreshSessionOnce).mockResolvedValue(false);
    vi.stubGlobal("uni", {
      request: vi.fn((options: UniApp.RequestOptions) => {
        options.success?.(authRequiredResponse());
        return {} as UniApp.RequestTask;
      }),
    });

    await expect(request({ path: "/buildings" })).rejects.toMatchObject({
      statusCode: 401,
    });
    await expect(request({ path: "/members" })).rejects.toMatchObject({
      statusCode: 401,
    });

    expect(refreshSessionOnce).toHaveBeenCalledTimes(2);
    expect(onAuthenticationRequired).toHaveBeenCalledTimes(1);
  });

  it("notifies when the retried business request is still unauthorized", async () => {
    vi.mocked(refreshSessionOnce).mockResolvedValue(true);
    vi.stubGlobal("uni", {
      request: vi.fn((options: UniApp.RequestOptions) => {
        options.success?.(authRequiredResponse());
        return {} as UniApp.RequestTask;
      }),
    });

    await expect(request({ path: "/buildings" })).rejects.toMatchObject({
      statusCode: 401,
    });

    expect(refreshSessionOnce).toHaveBeenCalledTimes(1);
    expect(onAuthenticationRequired).toHaveBeenCalledTimes(1);
  });

  it("does not redirect for explicit authentication endpoints", async () => {
    vi.stubGlobal("uni", {
      request: vi.fn((options: UniApp.RequestOptions) => {
        options.success?.(authRequiredResponse());
        return {} as UniApp.RequestTask;
      }),
    });

    await expect(
      request({ path: "/auth/refresh", retryOnAuthFailure: false }),
    ).rejects.toMatchObject({ statusCode: 401 });

    expect(refreshSessionOnce).not.toHaveBeenCalled();
    expect(onAuthenticationRequired).not.toHaveBeenCalled();
  });
});
