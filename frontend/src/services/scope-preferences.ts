import type { AvailableScope } from "@/services/scopes";

const STORAGE_PREFIX = "property-recent-scopes-v2";
const MAX_RECENT_SCOPES = 5;

type StoredScope = {
  tenantId: string;
  communityId: string;
};

export type ScopePreferenceReadPort = {
  get(key: string): unknown;
};

const uniScopePreferenceReadPort: ScopePreferenceReadPort = {
  get(key) {
    return uni.getStorageSync(key);
  },
};

function storageKey(userId: string): string {
  return `${STORAGE_PREFIX}:${userId}`;
}

function isStoredScope(value: unknown): value is StoredScope {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Partial<StoredScope>;
  return (
    typeof candidate.tenantId === "string" &&
    candidate.tenantId.length > 0 &&
    typeof candidate.communityId === "string" &&
    candidate.communityId.length > 0
  );
}

function readRecentScopes(
  userId: string | null,
  storage: ScopePreferenceReadPort = uniScopePreferenceReadPort,
): StoredScope[] {
  if (!userId) return [];
  const value = storage.get(storageKey(userId));
  if (!Array.isArray(value)) return [];
  return value.filter(isStoredScope).slice(0, MAX_RECENT_SCOPES);
}

export function getRecentScopes(
  userId: string | null,
  storage: ScopePreferenceReadPort = uniScopePreferenceReadPort,
): StoredScope[] {
  return readRecentScopes(userId, storage);
}

export function getLastScope(
  userId: string | null,
  storage: ScopePreferenceReadPort = uniScopePreferenceReadPort,
): StoredScope | null {
  return readRecentScopes(userId, storage)[0] ?? null;
}

export function rememberScope(userId: string | null, scope: AvailableScope): void {
  if (!userId) return;
  const nextScope: StoredScope = {
    tenantId: scope.tenant_id,
    communityId: scope.community_id,
  };
  const next = [
    nextScope,
    ...readRecentScopes(userId).filter(
      (item) =>
        item.tenantId !== nextScope.tenantId ||
        item.communityId !== nextScope.communityId,
    ),
  ].slice(0, MAX_RECENT_SCOPES);
  uni.setStorageSync(storageKey(userId), next);
}

export function forgetLastScope(userId: string | null): void {
  if (!userId) return;
  uni.removeStorageSync(storageKey(userId));
}
