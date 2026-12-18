import { beforeEach, describe, expect, it, vi } from "vitest";

import { downloadFile } from "@/api/download";
import { request } from "@/api/request";
import { upload } from "@/api/upload";
import {
  activateCommunity,
  createCommunity,
  deactivateCommunity,
  deleteCommunity,
  downloadCommunityLogo,
  getCommunity,
  listCommunities,
  updateCommunity,
  uploadCommunityLogo,
} from "@/services/communities";

vi.mock("@/api/request", () => ({ request: vi.fn() }));
vi.mock("@/api/upload", () => ({ upload: vi.fn() }));
vi.mock("@/api/download", () => ({ downloadFile: vi.fn() }));

describe("communities service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({
      data: { items: [] },
      meta: { request_id: "community-request" },
    });
    vi.mocked(upload).mockResolvedValue({
      data: {
        community_id: "community-1",
        file_id: "logo-1",
        content_type: "image/png",
        size_bytes: 512,
        idempotency_replayed: false,
      },
      meta: { request_id: "community-logo-upload" },
    });
    vi.mocked(downloadFile).mockResolvedValue("/tmp/community-logo.png");
  });

  it("uses the independent community resource routes", async () => {
    await listCommunities();
    await getCommunity("community-1");
    await createCommunity({ name: "晨光花园二期" });
    await updateCommunity("community-1", {
      name: "晨光花园二期",
      expected_version: 1,
      reason: "补充资料",
    });
    await activateCommunity("community-1", { expected_version: 2, reason: "恢复服务" });
    await deactivateCommunity("community-1", { expected_version: 3, reason: "暂停服务" });
    await deleteCommunity("community-1", { expected_version: 4, reason: "删除空小区" });
    await uploadCommunityLogo("community-1", "/tmp/community-logo.png");
    await downloadCommunityLogo("community-1");

    expect(vi.mocked(request).mock.calls).toEqual([
      [{ path: "/communities" }],
      [{ path: "/communities/community-1" }],
      [{ path: "/communities", method: "POST", data: { name: "晨光花园二期" } }],
      [{ path: "/communities/community-1", method: "PATCH", data: { name: "晨光花园二期", expected_version: 1, reason: "补充资料" } }],
      [{ path: "/communities/community-1/actions/activate", method: "POST", data: { expected_version: 2, reason: "恢复服务" } }],
      [{ path: "/communities/community-1/actions/deactivate", method: "POST", data: { expected_version: 3, reason: "暂停服务" } }],
      [{ path: "/communities/community-1", method: "DELETE", data: { expected_version: 4, reason: "删除空小区" } }],
    ]);
    expect(upload).toHaveBeenCalledWith({
      path: "/communities/community-1/logo",
      filePath: "/tmp/community-logo.png",
    });
    expect(downloadFile).toHaveBeenCalledWith({
      path: "/communities/community-1/logo/content",
    });
  });
});
