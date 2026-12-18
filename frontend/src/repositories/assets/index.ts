import type { RepositoryScope } from "@/domain/assets/types";

import type { AssetRepository, AssetWriteAccessGuard } from "./contracts";
import { ApiAssetRepository } from "./api";
import { LocalAssetRepository } from "./local";
import type { StorageDriver } from "./storage";

export function createAssetRepository(
  scope: RepositoryScope,
  storage?: StorageDriver,
  accessGuard?: AssetWriteAccessGuard,
): AssetRepository {
  return storage
    ? new LocalAssetRepository(scope, storage, accessGuard)
    : new ApiAssetRepository(scope);
}

export type { AssetRepository, AssetWriteAccessGuard } from "./contracts";
export { MemoryStorageDriver, UniStorageDriver } from "./storage";
export { ApiAssetRepository } from "./api";
