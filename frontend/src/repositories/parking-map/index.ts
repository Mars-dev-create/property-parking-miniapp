import type { RepositoryScope } from "@/domain/assets/types";
import type { StorageDriver } from "@/repositories/assets/storage";

import type { ParkingMapRepository } from "./contracts";
import { ApiParkingMapRepository } from "./api";
import {
  LocalParkingMapRepository,
  type LocalParkingMapRepositoryOptions,
} from "./local";

export function createParkingMapRepository(
  scope: RepositoryScope,
  storage?: StorageDriver,
): ParkingMapRepository {
  if (!storage) return new ApiParkingMapRepository(scope);
  const options: LocalParkingMapRepositoryOptions = { storage };
  return new LocalParkingMapRepository(scope, options);
}

export type { ParkingMapRepository } from "./contracts";
export { LocalParkingMapRepository } from "./local";
export { ApiParkingMapRepository } from "./api";
