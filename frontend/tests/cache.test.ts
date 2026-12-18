import { beforeEach, describe, expect, it, vi } from "vitest";

import { SESSION_STORAGE_KEY } from "@/auth/session-persistence";
import { clearNonSecurityCache } from "@/utils/cache";

const storage = new Map<string, unknown>();

beforeEach(() => {
  storage.clear();
  vi.stubGlobal("uni", {
    getStorageInfoSync: () => ({ keys: [...storage.keys()] }),
    getStorageSync: (key: string) => storage.get(key),
    removeStorageSync: (key: string) => storage.delete(key),
  });
});

describe("non-security cache cleanup", () => {
  it("removes only drafts, filters and display cache while preserving refresh session", () => {
    storage.set(SESSION_STORAGE_KEY, { refreshToken: "r".repeat(48) });
    storage.set("building-generation-draft", { draft: true });
    storage.set("building-generation-draft:building-1", { draft: true });
    storage.set("parking-ledger-draft-v1:ledger-1", { draft: true });
    storage.set("statistics-drilldown", { buildingId: "building-1" });
    storage.set("unrelated-user-data", { keep: true });

    const result = clearNonSecurityCache();

    expect(result.preservedSession).toBe(true);
    expect(result.removedKeys).toHaveLength(4);
    expect(storage.has(SESSION_STORAGE_KEY)).toBe(true);
    expect(storage.has("building-generation-draft")).toBe(false);
    expect(storage.has("building-generation-draft:building-1")).toBe(false);
    expect(storage.has("parking-ledger-draft-v1:ledger-1")).toBe(false);
    expect(storage.has("unrelated-user-data")).toBe(true);
    expect(storage.has("statistics-drilldown")).toBe(false);
  });
});
