import { computed } from "vue";

import {
  createAssetRepository,
  UniStorageDriver,
} from "@/repositories/assets";
import { createSubscriptionRepository } from "@/repositories/subscription";
import {
  createTenantVipGuard,
  createVipAccessService,
} from "@/services/vip-access";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";

export function useAssetRepository() {
  const scopeStore = useScopeStore();
  const sessionStore = useSessionStore();
  const previewStorage = new UniStorageDriver();
  const previewVipService = createVipAccessService(
    createSubscriptionRepository(previewStorage),
  );
  const scope = computed(() => ({
    tenantId: scopeStore.tenantId ?? "demo-tenant",
    communityId: scopeStore.communityId ?? "demo-community",
  }));
  const repository = computed(() =>
    createAssetRepository(
      scope.value,
      sessionStore.developmentPreview ? previewStorage : undefined,
      createTenantVipGuard(
        scope.value.tenantId,
        sessionStore.developmentPreview ? previewVipService : undefined,
      ),
    ),
  );
  return { repository, scope };
}
