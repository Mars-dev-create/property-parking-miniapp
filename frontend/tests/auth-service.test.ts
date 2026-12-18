import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import {
  refreshSessionOnce,
  setSessionRefreshHandler,
} from "@/api/session-refresh";
import {
  SESSION_STORAGE_KEY,
  type PersistedRefreshSession,
  type StoragePort,
} from "@/auth/session-persistence";
import {
  ensureAuthenticationRestored,
  refreshAuthentication,
  refreshCapabilities,
  restoreAuthentication,
} from "@/services/auth";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

const refreshData = {
  access_token: "access-token-next",
  refresh_token: "refresh-token-next-that-is-long-enough",
  expires_at: "2099-08-13T02:00:00+08:00",
  refresh_expires_at: "2099-09-13T02:00:00+08:00",
  session: {
    session_id: "session-1",
    user_id: "user-1",
    tenant_id: "tenant-1",
    community_id: "community-1",
    community_timezone: "Asia/Shanghai",
    business_date: "2099-08-13",
    business_year: 2099,
    role_codes: ["OWNER"],
    permissions: ["building.read"],
    expires_at: "2099-08-13T02:00:00+08:00",
  },
};

function createStorage(): StoragePort {
  const values = new Map<string, PersistedRefreshSession>();
  values.set(SESSION_STORAGE_KEY, {
    refreshToken: "refresh-token-current-that-is-long-enough",
    refreshExpiresAt: Date.now() + 60_000,
  });
  return {
    get: (key) => values.get(key),
    set: (key, value) => values.set(key, value),
    remove: (key) => {
      values.delete(key);
    },
  };
}

function createDeferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });
  return { promise, resolve, reject };
}

describe("authentication refresh", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    setSessionRefreshHandler(null);
    vi.resetAllMocks();
  });

  it("shares one rotating refresh request between restore and a concurrent 401", async () => {
    const sessionStore = useSessionStore();
    const scopeStore = useScopeStore();
    const storage = createStorage();
    const refreshResponse = createDeferred<{
      data: typeof refreshData;
      meta: { request_id: string };
    }>();
    vi.mocked(request).mockImplementation(({ path }) => {
      if (path === "/auth/refresh") return refreshResponse.promise;
      return Promise.resolve({
        data: [],
        meta: { request_id: "scopes-1" },
      });
    });
    setSessionRefreshHandler(() =>
      refreshAuthentication(sessionStore, scopeStore, storage),
    );

    const restoration = restoreAuthentication(
      sessionStore,
      scopeStore,
      storage,
    );
    const retryAfter401 = refreshSessionOnce();

    expect(request).toHaveBeenCalledTimes(1);
    expect(request).toHaveBeenCalledWith({
      path: "/auth/refresh",
      method: "POST",
      data: { refresh_token: "refresh-token-current-that-is-long-enough" },
      retryOnAuthFailure: false,
      refreshCapabilitiesOnForbidden: false,
    });

    refreshResponse.resolve({
      data: refreshData,
      meta: { request_id: "refresh-1" },
    });
    await expect(Promise.all([restoration, retryAfter401])).resolves.toEqual([
      true,
      true,
    ]);
    expect(
      vi.mocked(request).mock.calls.filter(([options]) =>
        options.path === "/auth/refresh",
      ),
    ).toHaveLength(1);
  });

  it("waits for an in-flight refresh even after tokens have already been applied", async () => {
    const sessionStore = useSessionStore();
    const scopeStore = useScopeStore();
    const storage = createStorage();
    const scopesResponse = createDeferred<{
      data: Array<{
        tenant_id: string;
        tenant_name: string;
        community_id: string;
        community_name: string;
        community_timezone: string;
      }>;
      meta: { request_id: string };
    }>();
    vi.mocked(request).mockImplementation(({ path }) => {
      if (path === "/auth/refresh") {
        return Promise.resolve({
          data: refreshData,
          meta: { request_id: "refresh-1" },
        });
      }
      if (path === "/auth/session/scopes") {
        return scopesResponse.promise;
      }
      return Promise.resolve({
        data: [],
        meta: { request_id: "other-1" },
      });
    });

    const restoration = restoreAuthentication(
      sessionStore,
      scopeStore,
      storage,
    );
    await vi.waitFor(() => {
      expect(sessionStore.isAuthenticated).toBe(true);
    });
    expect(scopeStore.hasActiveScope).toBe(false);

    const ensured = ensureAuthenticationRestored(
      sessionStore,
      scopeStore,
      storage,
    );
    expect(scopeStore.hasActiveScope).toBe(false);

    scopesResponse.resolve({
      data: [
        {
          tenant_id: "tenant-1",
          tenant_name: "锦云物业",
          community_id: "community-1",
          community_name: "锦云府（演示）",
          community_timezone: "Asia/Shanghai",
        },
      ],
      meta: { request_id: "scopes-1" },
    });
    await expect(Promise.all([restoration, ensured])).resolves.toEqual([
      true,
      true,
    ]);
    expect(scopeStore.hasActiveScope).toBe(true);
    expect(scopeStore.communityName).toBe("锦云府（演示）");
    expect(
      vi.mocked(request).mock.calls.filter(([options]) =>
        options.path === "/auth/refresh",
      ),
    ).toHaveLength(1);
  });

  it("hydrates the restored scope names from the server scope catalog", async () => {
    const sessionStore = useSessionStore();
    const scopeStore = useScopeStore();
    const storage = createStorage();
    vi.mocked(request)
      .mockResolvedValueOnce({
        data: refreshData,
        meta: { request_id: "refresh-1" },
      })
      .mockResolvedValueOnce({
        data: [
          {
            tenant_id: "tenant-1",
            tenant_name: "锦云物业",
            community_id: "community-1",
            community_name: "锦云府（演示）",
            community_timezone: "Asia/Shanghai",
          },
        ],
        meta: { request_id: "scopes-1" },
      });

    await expect(
      restoreAuthentication(sessionStore, scopeStore, storage),
    ).resolves.toBe(true);

    expect(scopeStore.tenantId).toBe("tenant-1");
    expect(scopeStore.communityId).toBe("community-1");
    expect(scopeStore.tenantName).toBe("锦云物业");
    expect(scopeStore.communityName).toBe("锦云府（演示）");
    expect(scopeStore.businessTimezone).toBe("Asia/Shanghai");
    expect(scopeStore.businessDate).toBe("2099-08-13");
    expect(scopeStore.businessYear).toBe(2099);
  });

  it("keeps confirmed scope ids when optional name hydration fails", async () => {
    const sessionStore = useSessionStore();
    const scopeStore = useScopeStore();
    const storage = createStorage();
    vi.mocked(request)
      .mockResolvedValueOnce({
        data: refreshData,
        meta: { request_id: "refresh-1" },
      })
      .mockRejectedValueOnce(new Error("scope catalog unavailable"));

    await expect(
      restoreAuthentication(sessionStore, scopeStore, storage),
    ).resolves.toBe(true);

    expect(scopeStore.tenantId).toBe("tenant-1");
    expect(scopeStore.communityId).toBe("community-1");
    expect(scopeStore.displayCommunityName).toBe("已绑定服务端小区");
  });

  it("replaces stale permissions from the current server session snapshot", async () => {
    const scopeStore = useScopeStore();
    scopeStore.setScope("tenant-1", "community-1", {
      roleCodes: ["OWNER"],
      permissions: ["building.write", "member.manage"],
    });
    vi.mocked(request)
      .mockResolvedValueOnce({
        data: {
          ...refreshData.session,
          role_codes: ["ACCOUNTANT"],
          permissions: ["building.read", "statistics.read"],
        },
        meta: { request_id: "session-capabilities" },
      })
      .mockResolvedValueOnce({
        data: [],
        meta: { request_id: "scopes-capabilities" },
      });

    await refreshCapabilities(scopeStore);

    expect(request).toHaveBeenNthCalledWith(1, {
      path: "/auth/session",
      retryOnAuthFailure: false,
      refreshCapabilitiesOnForbidden: false,
    });
    expect(scopeStore.roleCodes).toEqual(["ACCOUNTANT"]);
    expect(scopeStore.permissions).toEqual([
      "building.read",
      "statistics.read",
    ]);
  });

  it("clears all local session state when refresh fails", async () => {
    const sessionStore = useSessionStore();
    const scopeStore = useScopeStore();
    const storage = createStorage();
    sessionStore.setSession({
      accessToken: "expired-access-token",
      refreshToken: "refresh-token-current-that-is-long-enough",
      expiresAt: Date.now() - 1,
      refreshExpiresAt: Date.now() + 60_000,
      userId: "user-1",
    });
    scopeStore.setScope("tenant-old", "community-old", {
      tenantName: "旧物业",
      communityName: "旧小区",
    });
    vi.mocked(request).mockRejectedValue(new Error("refresh rejected"));

    await expect(
      refreshAuthentication(sessionStore, scopeStore, storage),
    ).resolves.toBe(false);

    expect(sessionStore.accessToken).toBeNull();
    expect(sessionStore.refreshToken).toBeNull();
    expect(scopeStore.hasActiveScope).toBe(false);
    expect(storage.get(SESSION_STORAGE_KEY)).toBeUndefined();
  });
});
