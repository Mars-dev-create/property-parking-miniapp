import { beforeEach, describe, expect, it, vi } from "vitest";

import { refreshCapabilitiesOnce } from "@/api/capability-refresh";
import { refreshSessionOnce } from "@/api/session-refresh";
import { upload } from "@/api/upload";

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

function uploadError(statusCode: 401 | 403) {
  return {
    statusCode,
    data: JSON.stringify({
      error: {
        code: statusCode === 401 ? "AUTH_REQUIRED" : "PERMISSION_DENIED",
        message: statusCode === 401 ? "会话失效" : "权限已撤销",
        request_id: `upload-${statusCode}`,
        details: {},
      },
    }),
  } as UniApp.UploadFileSuccessCallbackResult;
}

describe("upload security refresh policy", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(refreshCapabilitiesOnce).mockResolvedValue(undefined);
  });

  it("refreshes authentication but never automatically replays a failed upload", async () => {
    vi.mocked(refreshSessionOnce).mockResolvedValue(true);
    const uploadMock = vi.fn((options: UniApp.UploadFileOption) => {
      options.success?.(uploadError(401));
      return {} as UniApp.UploadTask;
    });
    vi.stubGlobal("uni", { uploadFile: uploadMock });

    await expect(
      upload({ path: "/profile/avatar", filePath: "/tmp/avatar.png" }),
    ).rejects.toMatchObject({ statusCode: 401 });

    expect(refreshSessionOnce).toHaveBeenCalledTimes(1);
    expect(uploadMock).toHaveBeenCalledTimes(1);
  });

  it("refreshes capabilities after a forbidden upload without replaying it", async () => {
    const uploadMock = vi.fn((options: UniApp.UploadFileOption) => {
      options.success?.(uploadError(403));
      return {} as UniApp.UploadTask;
    });
    vi.stubGlobal("uni", { uploadFile: uploadMock });

    await expect(
      upload({ path: "/profile/avatar", filePath: "/tmp/avatar.png" }),
    ).rejects.toMatchObject({ statusCode: 403 });

    expect(refreshCapabilitiesOnce).toHaveBeenCalledTimes(1);
    expect(uploadMock).toHaveBeenCalledTimes(1);
  });
});
