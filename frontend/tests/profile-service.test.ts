import { beforeEach, describe, expect, it, vi } from "vitest";

import { downloadFile } from "@/api/download";
import { request } from "@/api/request";
import { upload } from "@/api/upload";
import {
  downloadAvatar,
  getProfileAccessSummary,
  getProfileGroups,
  getProfile,
  updateProfile,
  uploadAvatar,
} from "@/services/profile";

vi.mock("@/api/request", () => ({ request: vi.fn() }));
vi.mock("@/api/upload", () => ({ upload: vi.fn() }));
vi.mock("@/api/download", () => ({ downloadFile: vi.fn() }));

describe("profile service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({
      data: {},
      meta: { request_id: "profile-test" },
    });
    vi.mocked(upload).mockResolvedValue({
      data: {},
      meta: { request_id: "avatar-test" },
    });
    vi.mocked(downloadFile).mockResolvedValue("/tmp/avatar.png");
  });

  it("uses current-user profile contracts without client-selected identity fields", async () => {
    await getProfile();
    await getProfileGroups();
    await getProfileAccessSummary();
    await updateProfile({
      version: 3,
      nickname: "锦云负责人",
      city_code: "110000",
      default_scope: { tenant_id: "tenant 1", community_id: "community 1" },
    });
    await uploadAvatar("/tmp/avatar.png");
    await downloadAvatar();

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/profile" },
      { path: "/profile/groups" },
      { path: "/profile/access-summary" },
      {
        path: "/profile",
        method: "PATCH",
        data: {
          version: 3,
          nickname: "锦云负责人",
          city_code: "110000",
          default_scope: { tenant_id: "tenant 1", community_id: "community 1" },
        },
      },
    ]);
    expect(upload).toHaveBeenCalledWith({
      path: "/profile/avatar",
      filePath: "/tmp/avatar.png",
    });
    expect(downloadFile).toHaveBeenCalledWith({
      path: "/profile/avatar/content",
    });
  });
});
