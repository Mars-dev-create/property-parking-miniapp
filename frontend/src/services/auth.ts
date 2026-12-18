import type { PrivacyConsentDraft } from "@/auth/consent";
import { resetAuthenticationRequiredNotification } from "@/api/auth-required";
import {
  clearRefreshSession,
  loadRefreshSession,
  saveRefreshSession,
  type StoragePort,
  uniSessionStorage,
} from "@/auth/session-persistence";
import { request } from "@/api/request";
import type { useScopeStore } from "@/stores/scope";
import type { useSessionStore } from "@/stores/session";
import { bindLastUsedScope } from "@/services/scopes";
import { getLastScope } from "@/services/scope-preferences";

type SessionStore = ReturnType<typeof useSessionStore>;
type ScopeStore = ReturnType<typeof useScopeStore>;

type AvailableScopeSummary = {
  tenant_id: string;
  tenant_name: string;
  community_id: string;
  community_name: string;
  community_timezone: string;
};

let authenticationRefreshInFlight: Promise<boolean> | null = null;

export type SessionSummary = {
  session_id: string;
  user_id: string;
  tenant_id: string | null;
  community_id: string | null;
  community_timezone: string | null;
  business_date: string | null;
  business_year: number | null;
  role_codes: string[];
  permissions: string[];
  expires_at: string;
};

type LoginData = {
  access_token: string;
  refresh_token: string;
  expires_at: string;
  refresh_expires_at: string;
  user: {
    id: string;
    status: string;
    requires_onboarding: boolean;
  };
};

type RefreshData = {
  access_token: string;
  refresh_token: string;
  expires_at: string;
  refresh_expires_at: string;
  session: SessionSummary;
};

function parseTimestamp(value: string): number {
  const timestamp = Date.parse(value);
  if (!Number.isFinite(timestamp)) {
    throw new Error("认证服务返回了无效时间");
  }
  return timestamp;
}

function applyTokens(
  data: LoginData | RefreshData,
  userId: string,
  sessionStore: SessionStore,
  storage: StoragePort,
) {
  resetAuthenticationRequiredNotification();
  const refreshExpiresAt = parseTimestamp(data.refresh_expires_at);
  sessionStore.setSession({
    accessToken: data.access_token,
    refreshToken: data.refresh_token,
    expiresAt: parseTimestamp(data.expires_at),
    refreshExpiresAt,
    userId,
  });
  saveRefreshSession(
    { refreshToken: data.refresh_token, refreshExpiresAt },
    storage,
  );
}

async function applyScope(summary: SessionSummary, scopeStore: ScopeStore) {
  if (summary.tenant_id && summary.community_id) {
    let metadata: {
      tenantName?: string;
      communityName?: string;
      businessTimezone?: string;
    } = {};
    try {
      const response = await request<AvailableScopeSummary[]>({
        path: "/auth/session/scopes",
        retryOnAuthFailure: false,
        refreshCapabilitiesOnForbidden: false,
      });
      const selected = response.data.find(
        (item) =>
          item.tenant_id === summary.tenant_id &&
          item.community_id === summary.community_id,
      );
      if (selected) {
        metadata = {
          tenantName: selected.tenant_name,
          communityName: selected.community_name,
          businessTimezone: selected.community_timezone,
        };
      }
    } catch {
      // 作用域 ID 已由 refresh 响应确认；名称水合失败不应丢失有效会话。
    }
    scopeStore.setScope(summary.tenant_id, summary.community_id, {
      ...metadata,
      roleCodes: summary.role_codes,
      permissions: summary.permissions,
      ...(summary.community_timezone
        ? { businessTimezone: summary.community_timezone }
        : {}),
      ...(summary.business_date ? { businessDate: summary.business_date } : {}),
      ...(summary.business_year ? { businessYear: summary.business_year } : {}),
    });
  } else {
    scopeStore.clearScope();
  }
}

export async function login(
  code: string,
  consent: PrivacyConsentDraft,
  sessionStore: SessionStore,
  scopeStore: ScopeStore,
  storage: StoragePort = uniSessionStorage,
): Promise<LoginData> {
  const response = await request<LoginData>({
    path: "/auth/wechat/login",
    method: "POST",
    data: { code, privacy_consent: consent },
    retryOnAuthFailure: false,
    refreshCapabilitiesOnForbidden: false,
  });
  applyTokens(response.data, response.data.user.id, sessionStore, storage);
  scopeStore.clearScope();
  return response.data;
}

async function performRefreshAuthentication(
  sessionStore: SessionStore,
  scopeStore: ScopeStore,
  storage: StoragePort = uniSessionStorage,
): Promise<boolean> {
  const persisted = loadRefreshSession(storage);
  const refreshToken = sessionStore.refreshToken ?? persisted?.refreshToken;
  if (!refreshToken) {
    return false;
  }
  try {
    const response = await request<RefreshData>({
      path: "/auth/refresh",
      method: "POST",
      data: { refresh_token: refreshToken },
      retryOnAuthFailure: false,
      refreshCapabilitiesOnForbidden: false,
    });
    applyTokens(
      response.data,
      response.data.session.user_id,
      sessionStore,
      storage,
    );
    await applyScope(response.data.session, scopeStore);
    const preferenceStorage = { get: (key: string) => storage.get(key) };
    const lastScope = getLastScope(response.data.session.user_id, preferenceStorage);
    if (
      lastScope &&
      (response.data.session.tenant_id !== lastScope.tenantId ||
        response.data.session.community_id !== lastScope.communityId)
    ) {
      try {
        await bindLastUsedScope(
          response.data.session.user_id,
          scopeStore,
          preferenceStorage,
        );
      } catch {
        // 没有可恢复的最近小区时，路由守卫会进入工作区选择页。
      }
    }
    return true;
  } catch {
    sessionStore.clearSession();
    scopeStore.clearScope();
    clearRefreshSession(storage);
    return false;
  }
}

export function refreshAuthentication(
  sessionStore: SessionStore,
  scopeStore: ScopeStore,
  storage: StoragePort = uniSessionStorage,
): Promise<boolean> {
  if (!authenticationRefreshInFlight) {
    authenticationRefreshInFlight = performRefreshAuthentication(
      sessionStore,
      scopeStore,
      storage,
    ).finally(() => {
      authenticationRefreshInFlight = null;
    });
  }
  return authenticationRefreshInFlight;
}

export async function restoreAuthentication(
  sessionStore: SessionStore,
  scopeStore: ScopeStore,
  storage: StoragePort = uniSessionStorage,
): Promise<boolean> {
  if (!loadRefreshSession(storage)) {
    return false;
  }
  return refreshAuthentication(sessionStore, scopeStore, storage);
}

export function ensureAuthenticationRestored(
  sessionStore: SessionStore,
  scopeStore: ScopeStore,
  storage: StoragePort = uniSessionStorage,
): Promise<boolean> {
  if (authenticationRefreshInFlight) {
    return authenticationRefreshInFlight;
  }
  if (sessionStore.isAuthenticated) {
    return Promise.resolve(true);
  }
  return restoreAuthentication(sessionStore, scopeStore, storage);
}

export async function refreshCapabilities(scopeStore: ScopeStore): Promise<void> {
  const response = await request<SessionSummary>({
    path: "/auth/session",
    retryOnAuthFailure: false,
    refreshCapabilitiesOnForbidden: false,
  });
  await applyScope(response.data, scopeStore);
}

export async function logout(
  sessionStore: SessionStore,
  scopeStore: ScopeStore,
  storage: StoragePort = uniSessionStorage,
) {
  try {
    if (sessionStore.accessToken) {
      await request({
        path: "/auth/logout",
        method: "POST",
        retryOnAuthFailure: false,
        refreshCapabilitiesOnForbidden: false,
      });
    }
  } finally {
    sessionStore.clearSession();
    scopeStore.clearScope();
    clearRefreshSession(storage);
  }
}
