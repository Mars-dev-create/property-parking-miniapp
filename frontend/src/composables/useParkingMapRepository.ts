import { computed } from "vue";

import { createParkingMapRepository } from "@/repositories/parking-map";
import { UniStorageDriver } from "@/repositories/assets";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";

export function useParkingMapRepository() {
  const scopeStore = useScopeStore();
  const sessionStore = useSessionStore();
  const previewStorage = new UniStorageDriver();
  const scope = computed(() => ({
    tenantId: scopeStore.tenantId ?? "demo-tenant",
    communityId: scopeStore.communityId ?? "demo-community",
  }));
  const repository = computed(() =>
    createParkingMapRepository(
      scope.value,
      sessionStore.developmentPreview ? previewStorage : undefined,
    ),
  );
  return { repository, scope };
}
