import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import {
  getMemberMetadata,
  listMemberBuildings,
  listMemberGroups,
  listMembers,
  updateMember,
} from "@/services/members";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

describe("members service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("loads bounded member pages and independent metadata", async () => {
    vi.mocked(request)
      .mockResolvedValueOnce({
        data: { roles: [] },
        meta: { request_id: "request-member-metadata" },
      })
      .mockResolvedValueOnce({
        data: { items: [], next_cursor: null, has_more: false },
        meta: { request_id: "request-members" },
      })
      .mockResolvedValueOnce({
        data: { items: [], next_cursor: null, has_more: false },
        meta: { request_id: "request-member-groups" },
      })
      .mockResolvedValueOnce({
        data: { items: [], next_cursor: null, has_more: false },
        meta: { request_id: "request-member-buildings" },
      });

    await getMemberMetadata();
    await listMembers({ cursor: "member-next", page_size: 20, query: "张", status: "active" });
    await listMemberGroups({ cursor: "group-next", page_size: 20, query: "夜班" });
    await listMemberBuildings({
      membership_id: "membership-1",
      page_size: 20,
      query: "1号",
      selected_only: true,
    });
    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/members/metadata" },
      {
        path: "/members?cursor=member-next&page_size=20&query=%E5%BC%A0&status=active",
      },
      {
        path: "/members/group-options?cursor=group-next&page_size=20&query=%E5%A4%9C%E7%8F%AD",
      },
      {
        path: "/members/building-options?membership_id=membership-1&page_size=20&query=1%E5%8F%B7&selected_only=true",
      },
    ]);
  });

  it("updates a member through optimistic and governed input", async () => {
    const input = {
      version: 3,
      role_code: "ACCOUNTANT",
      data_scope_type: "COMMUNITY_SET" as const,
      community_ids: ["community-1"],
      building_ids: [],
      status: "suspended" as const,
      reason: "岗位调整",
    };
    const updated = {
      membership_id: "membership-1",
      group_id: "group-1",
      group_name: "晨光物业组",
      user_id: "user-1",
      display_name: "成员 user-1",
      role_code: "ACCOUNTANT",
      role_name: "财务",
      data_scope_type: "COMMUNITY_SET" as const,
      community_ids: ["community-1"],
      building_ids: [],
      status: "suspended" as const,
      joined_at: "2026-08-11T08:00:00Z",
      left_at: null,
      version: 4,
      is_self: false,
      is_owner: false,
      idempotency_replayed: false,
    };
    vi.mocked(request).mockResolvedValue({
      data: updated,
      meta: { request_id: "request-member-update" },
    });

    await expect(updateMember("membership-1", input)).resolves.toEqual(updated);
    expect(request).toHaveBeenCalledWith({
      path: "/members/membership-1",
      method: "PATCH",
      data: input,
    });
  });
});
