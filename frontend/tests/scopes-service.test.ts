import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import {
  bindAvailableScope,
  bindLastUsedScope,
  type AvailableScope,
} from "@/services/scopes";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

const selected: AvailableScope = {
  tenant_id: "tenant-1",
  tenant_name: "锦云物业",
  community_id: "community-1",
  community_name: "锦云府",
  community_timezone: "Asia/Shanghai",
  role_codes: ["OWNER"],
  permissions: ["building.read"],
};

describe("scope binding service", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    vi.resetAllMocks();
  });

  it("commits local scope only after a matching server confirmation", async () => {
    vi.mocked(request).mockResolvedValue({
      data: {
        session_id: "session-1",
        user_id: "user-1",
        tenant_id: "tenant-1",
        community_id: "community-1",
        community_timezone: "Asia/Shanghai",
        business_date: "2099-08-13",
        business_year: 2099,
        role_codes: ["OWNER"],
        permissions: ["building.read"],
        expires_at: "2099-08-13T00:00:00Z",
      },
      meta: { request_id: "scope-1" },
    });
    const scopeStore = { setScope: vi.fn() };

    await bindAvailableScope(selected, scopeStore as never);

    expect(scopeStore.setScope).toHaveBeenCalledWith(
      "tenant-1",
      "community-1",
      {
        tenantName: "锦云物业",
        communityName: "锦云府",
        businessTimezone: "Asia/Shanghai",
        businessDate: "2099-08-13",
        businessYear: 2099,
        roleCodes: ["OWNER"],
        permissions: ["building.read"],
      },
    );
  });

  it("does not overwrite the current local scope when binding fails", async () => {
    const failure = new Error("scope rejected");
    vi.mocked(request).mockRejectedValue(failure);
    const scopeStore = { setScope: vi.fn() };

    await expect(
      bindAvailableScope(selected, scopeStore as never),
    ).rejects.toBe(failure);
    expect(scopeStore.setScope).not.toHaveBeenCalled();
  });

  it("rejects a mismatched server scope without mutating local state", async () => {
    vi.mocked(request).mockResolvedValue({
      data: {
        session_id: "session-1",
        user_id: "user-1",
        tenant_id: "tenant-1",
        community_id: "community-other",
        community_timezone: "Asia/Shanghai",
        business_date: "2099-08-13",
        business_year: 2099,
        role_codes: ["OWNER"],
        permissions: ["building.read"],
        expires_at: "2099-08-13T00:00:00Z",
      },
      meta: { request_id: "scope-mismatch" },
    });
    const scopeStore = { setScope: vi.fn() };

    await expect(
      bindAvailableScope(selected, scopeStore as never),
    ).rejects.toThrow("服务端返回了不匹配的小区作用域");
    expect(scopeStore.setScope).not.toHaveBeenCalled();
  });

  it("restores the user's last saved community before the building workbench opens", async () => {
    const rememberedScopes = [
      { tenantId: "tenant-1", communityId: "community-1" },
    ];
    vi.stubGlobal("uni", {
      getStorageSync: (key: string) =>
        key === "property-recent-scopes-v2:user-1" ? rememberedScopes : undefined,
    });
    vi.mocked(request).mockImplementation(async ({ path }) => {
      if (path === "/auth/session/scopes") {
        return { data: [selected], meta: { request_id: "scope-list" } };
      }
      return {
        data: {
          session_id: "session-1",
          user_id: "user-1",
          tenant_id: "tenant-1",
          community_id: "community-1",
          community_timezone: "Asia/Shanghai",
          business_date: "2099-08-13",
          business_year: 2099,
          role_codes: ["OWNER"],
          permissions: ["building.read"],
          expires_at: "2099-08-13T00:00:00Z",
        },
        meta: { request_id: "scope-bind" },
      };
    });
    const scopeStore = { setScope: vi.fn() };

    await expect(bindLastUsedScope("user-1", scopeStore as never)).resolves.toEqual(
      selected,
    );

    expect(scopeStore.setScope).toHaveBeenCalledWith(
      "tenant-1",
      "community-1",
      expect.objectContaining({ communityName: "锦云府" }),
    );
  });
});
