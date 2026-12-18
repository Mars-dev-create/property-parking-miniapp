import { SESSION_STORAGE_KEY } from "@/auth/session-persistence";

const NON_SECURITY_CACHE_KEYS = new Set(["statistics-drilldown"]);
const NON_SECURITY_CACHE_PREFIXES = [
  // 实际存储 key 由 stores/building-generation.ts 的 DRAFT_STORAGE_KEY 决定。
  "building-generation-draft",
  "parking-ledger-draft-v1",
] as const;

export type CacheClearResult = {
  removedKeys: string[];
  preservedSession: boolean;
};

function isNonSecurityCacheKey(key: string): boolean {
  return (
    NON_SECURITY_CACHE_KEYS.has(key) ||
    NON_SECURITY_CACHE_PREFIXES.some((prefix) => key === prefix || key.startsWith(`${prefix}:`) || key.startsWith(prefix))
  );
}

export function clearNonSecurityCache(): CacheClearResult {
  const storageInfo = uni.getStorageInfoSync();
  const keys = Array.isArray(storageInfo.keys)
    ? storageInfo.keys.filter((key): key is string => typeof key === "string")
    : [];
  const removedKeys = keys.filter(
    (key) => key !== SESSION_STORAGE_KEY && isNonSecurityCacheKey(key),
  );
  for (const key of removedKeys) {
    uni.removeStorageSync(key);
  }
  return {
    removedKeys,
    preservedSession: Boolean(uni.getStorageSync(SESSION_STORAGE_KEY)),
  };
}
