import type { StorageDriver } from "@/repositories/assets/storage";

import type { SubscriptionRepository } from "./contracts";
import { ApiSubscriptionRepository } from "./api";
import { LocalSubscriptionRepository } from "./local";

export function createSubscriptionRepository(
  storage?: StorageDriver,
): SubscriptionRepository {
  return storage
    ? new LocalSubscriptionRepository(storage)
    : new ApiSubscriptionRepository();
}

export type { SubscriptionRepository } from "./contracts";
export { LocalSubscriptionRepository } from "./local";
export { ApiSubscriptionRepository } from "./api";
