import { describe, expect, it } from "vitest";

import {
  clearRefreshSession,
  loadRefreshSession,
  saveRefreshSession,
  SESSION_STORAGE_KEY,
  type StoragePort,
} from "../src/auth/session-persistence";

function memoryStorage(initial?: unknown) {
  const values = new Map<string, unknown>();
  if (initial !== undefined) {
    values.set(SESSION_STORAGE_KEY, initial);
  }
  const storage: StoragePort = {
    get: (key) => values.get(key),
    set: (key, value) => values.set(key, value),
    remove: (key) => values.delete(key),
  };
  return { storage, values };
}

describe("refresh session persistence", () => {
  it("persists only refresh material and loads an unexpired record", () => {
    const { storage, values } = memoryStorage();
    saveRefreshSession(
      { refreshToken: "r".repeat(48), refreshExpiresAt: 2_000 },
      storage,
    );

    expect(loadRefreshSession(storage, 1_000)).toEqual({
      refreshToken: "r".repeat(48),
      refreshExpiresAt: 2_000,
    });
    expect(values.get(SESSION_STORAGE_KEY)).not.toHaveProperty("accessToken");
  });

  it("removes expired or malformed records before refresh", () => {
    const expired = memoryStorage({
      refreshToken: "r".repeat(48),
      refreshExpiresAt: 500,
    });
    expect(loadRefreshSession(expired.storage, 1_000)).toBeNull();
    expect(expired.values.has(SESSION_STORAGE_KEY)).toBe(false);

    const malformed = memoryStorage({ refreshToken: "short" });
    expect(loadRefreshSession(malformed.storage, 1_000)).toBeNull();
    expect(malformed.values.has(SESSION_STORAGE_KEY)).toBe(false);
  });

  it("clears persisted refresh material on logout", () => {
    const state = memoryStorage({
      refreshToken: "r".repeat(48),
      refreshExpiresAt: 2_000,
    });
    clearRefreshSession(state.storage);
    expect(state.values.has(SESSION_STORAGE_KEY)).toBe(false);
  });
});
