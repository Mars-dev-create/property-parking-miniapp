import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import { getSettings, updateSettings } from "@/services/settings";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

describe("settings service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({
      data: {},
      meta: { request_id: "settings-test" },
    });
  });

  it("reads and writes versioned personal preferences", async () => {
    await getSettings();
    await updateSettings({
      version: 2,
      in_app_notifications_enabled: true,
      wechat_notifications_enabled: true,
    });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/settings" },
      {
        path: "/settings",
        method: "PUT",
        data: {
          version: 2,
          in_app_notifications_enabled: true,
          wechat_notifications_enabled: true,
        },
      },
    ]);
  });
});
