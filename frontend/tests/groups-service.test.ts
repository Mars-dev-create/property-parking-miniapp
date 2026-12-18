import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import {
  createGroup,
  deleteGroup,
  getGroupOverview,
  listGroupAssets,
  transitionGroup,
  updateGroup,
} from "@/services/groups";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

describe("groups service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("uses governed group endpoints", async () => {
    vi.mocked(request).mockResolvedValue({ data: {}, meta: { request_id: "r" } });
    await getGroupOverview({ query: "夜班 组", status: "active" });
    await listGroupAssets("group-id", {
      asset_type: "shop",
      query: "A 101",
      selected_only: true,
    });
    await createGroup("夜班组", "建立协作范围");
    await updateGroup("group-id", {
      expected_version: 1,
      name: "夜班组",
      default_role_code: "SECURITY_CLEANER",
      invite_expires_in_hours: 12,
      invite_max_uses: 5,
      all_community: false,
      building_ids: ["building-id"],
      shop_ids: [],
      parking_ledger_ids: [],
      reason: "配置资产范围",
    });
    await transitionGroup("group-id", "deactivate", {
      expected_version: 2,
      reason: "暂停该班组",
    });
    await deleteGroup("group-id", { expected_version: 3, reason: "删除空群组" });

    expect(request).toHaveBeenNthCalledWith(1, {
      path: "/groups?page_size=20&query=%E5%A4%9C%E7%8F%AD%20%E7%BB%84&status=active",
    });
    expect(request).toHaveBeenNthCalledWith(2, {
      path: "/groups/group-id/assets?asset_type=shop&page_size=20&query=A%20101&selected_only=true",
    });
    expect(request).toHaveBeenNthCalledWith(3, {
      path: "/groups",
      method: "POST",
      data: { name: "夜班组", reason: "建立协作范围" },
    });
    expect(request).toHaveBeenNthCalledWith(
      5,
      expect.objectContaining({ path: "/groups/group-id/actions/deactivate" }),
    );
    expect(request).toHaveBeenNthCalledWith(
      6,
      expect.objectContaining({ path: "/groups/group-id", method: "DELETE" }),
    );
  });
});
