export const SESSION_STORAGE_KEY = "property-auth-refresh-v1";

export type PersistedRefreshSession = {
  refreshToken: string;
  refreshExpiresAt: number;
};

export type StoragePort = {
  get(key: string): unknown;
  set(key: string, value: PersistedRefreshSession): void;
  remove(key: string): void;
};

export const uniSessionStorage: StoragePort = {
  get(key) {
    return uni.getStorageSync(key);
  },
  set(key, value) {
    uni.setStorageSync(key, value);
  },
  remove(key) {
    uni.removeStorageSync(key);
  },
};

function isPersistedRefreshSession(value: unknown): value is PersistedRefreshSession {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const candidate = value as Partial<PersistedRefreshSession>;
  return (
    typeof candidate.refreshToken === "string" &&
    candidate.refreshToken.length >= 32 &&
    typeof candidate.refreshExpiresAt === "number" &&
    Number.isFinite(candidate.refreshExpiresAt)
  );
}

export function saveRefreshSession(
  session: PersistedRefreshSession,
  storage: StoragePort = uniSessionStorage,
) {
  storage.set(SESSION_STORAGE_KEY, session);
}

export function loadRefreshSession(
  storage: StoragePort = uniSessionStorage,
  now = Date.now(),
): PersistedRefreshSession | null {
  const value = storage.get(SESSION_STORAGE_KEY);
  if (!isPersistedRefreshSession(value) || value.refreshExpiresAt <= now) {
    storage.remove(SESSION_STORAGE_KEY);
    return null;
  }
  return value;
}

export function clearRefreshSession(storage: StoragePort = uniSessionStorage) {
  storage.remove(SESSION_STORAGE_KEY);
}
