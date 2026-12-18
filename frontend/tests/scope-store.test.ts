import { beforeEach, describe, expect, it } from "vitest";
import { createPinia, setActivePinia } from "pinia";

import { useScopeStore } from "../src/stores/scope";

describe("scope store display metadata", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("uses server candidate names after a confirmed binding", () => {
    const store = useScopeStore();
    store.setScope("tenant-a", "community-a", {
      tenantName: "安心物业",
      communityName: "安心家园一期",
      roleCodes: ["ACCOUNTANT"],
      permissions: ["building.read", "property_fee.record"],
    });

    expect(store.hasActiveScope).toBe(true);
    expect(store.tenantName).toBe("安心物业");
    expect(store.displayCommunityName).toBe("安心家园一期");
    expect(store.roleCodes).toEqual(["ACCOUNTANT"]);
    expect(store.hasPermission("property_fee.record")).toBe(true);
    expect(store.hasPermission("building.write")).toBe(false);
  });

  it("does not expose ids as names after a cold session restoration", () => {
    const store = useScopeStore();
    store.setScope("tenant-sensitive-id", "community-sensitive-id");

    expect(store.displayCommunityName).toBe("已绑定服务端小区");
    expect(store.displayCommunityName).not.toContain("sensitive-id");
  });

  it("preserves names when refresh confirms the same scope and clears on logout", () => {
    const store = useScopeStore();
    store.setScope("tenant-a", "community-a", {
      tenantName: "安心物业",
      communityName: "安心家园一期",
    });
    store.setScope("tenant-a", "community-a");
    expect(store.displayCommunityName).toBe("安心家园一期");

    store.clearScope();
    expect(store.hasActiveScope).toBe(false);
    expect(store.displayCommunityName).toBe("尚未连接业务数据");
    expect(store.roleCodes).toEqual([]);
    expect(store.permissions).toEqual([]);
  });

  it("can apply a permission-only preview access snapshot", () => {
    const store = useScopeStore();

    store.setAccessSnapshot({
      roleCodes: ["OWNER"],
      permissions: ["building.write", "property_fee.record"],
    });

    expect(store.hasActiveScope).toBe(false);
    expect(store.roleCodes).toEqual(["OWNER"]);
    expect(store.hasPermission("building.write")).toBe(true);
    expect(store.hasPermission("property_fee.record")).toBe(true);
  });
});
