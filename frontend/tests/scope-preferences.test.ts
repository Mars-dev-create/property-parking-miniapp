import { beforeEach, describe, expect, it, vi } from "vitest";

import { getLastScope, getRecentScopes, rememberScope } from "../src/services/scope-preferences";

describe("scope preferences", () => {
  beforeEach(() => {
    const storage = new Map<string, unknown>();
    vi.stubGlobal("uni", {
      getStorageSync: (key: string) => storage.get(key),
      setStorageSync: (key: string, value: unknown) => storage.set(key, value),
      removeStorageSync: (key: string) => storage.delete(key),
    });
  });

  it("stores only the server-confirmed scope ids per user", () => {
    rememberScope("user-a", {
      tenant_id: "tenant-a",
      tenant_name: "安心物业",
      community_id: "community-a",
      community_name: "安心家园",
      community_timezone: "Asia/Shanghai",
      role_codes: ["OWNER"],
      permissions: ["building.read"],
    });

    expect(getLastScope("user-a")).toEqual({
      tenantId: "tenant-a",
      communityId: "community-a",
    });
    expect(getRecentScopes("user-a")).toHaveLength(1);
    expect(getLastScope("user-b")).toBeNull();
  });

  it("ignores malformed or empty local values", () => {
    uni.setStorageSync("property-recent-scopes-v2:user-a", { tenantId: 12 });
    expect(getLastScope("user-a")).toBeNull();
    expect(getLastScope(null)).toBeNull();
  });
});
