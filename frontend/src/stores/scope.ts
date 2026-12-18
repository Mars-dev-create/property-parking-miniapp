import { computed, ref } from "vue";
import { defineStore } from "pinia";

export const useScopeStore = defineStore("scope", () => {
  const tenantId = ref<string | null>(null);
  const communityId = ref<string | null>(null);
  const tenantName = ref<string | null>(null);
  const communityName = ref<string | null>(null);
  const businessTimezone = ref<string | null>(null);
  const businessDate = ref<string | null>(null);
  const businessYear = ref<number | null>(null);
  const roleCodes = ref<string[]>([]);
  const permissions = ref<string[]>([]);

  const hasActiveScope = computed(
    () => tenantId.value !== null && communityId.value !== null,
  );

  const displayCommunityName = computed(() => {
    if (communityName.value) {
      return communityName.value;
    }
    return hasActiveScope.value ? "已绑定服务端小区" : "尚未连接业务数据";
  });

  function setScope(
    nextTenantId: string,
    nextCommunityId: string,
    metadata?: {
      tenantName?: string;
      communityName?: string;
      businessTimezone?: string;
      businessDate?: string;
      businessYear?: number;
      roleCodes?: string[];
      permissions?: string[];
    },
  ) {
    const keepsExistingNames =
      tenantId.value === nextTenantId && communityId.value === nextCommunityId;
    tenantId.value = nextTenantId;
    communityId.value = nextCommunityId;
    tenantName.value = metadata?.tenantName ?? (keepsExistingNames ? tenantName.value : null);
    communityName.value =
      metadata?.communityName ?? (keepsExistingNames ? communityName.value : null);
    businessTimezone.value =
      metadata?.businessTimezone ?? (keepsExistingNames ? businessTimezone.value : null);
    businessDate.value =
      metadata?.businessDate ?? (keepsExistingNames ? businessDate.value : null);
    businessYear.value =
      metadata?.businessYear ?? (keepsExistingNames ? businessYear.value : null);
    roleCodes.value = metadata?.roleCodes ?? (keepsExistingNames ? roleCodes.value : []);
    permissions.value = metadata?.permissions ?? (keepsExistingNames ? permissions.value : []);
  }

  function hasPermission(permission: string): boolean {
    return permissions.value.includes(permission);
  }

  function setAccessSnapshot(metadata: {
    roleCodes: string[];
    permissions: string[];
  }) {
    roleCodes.value = [...metadata.roleCodes];
    permissions.value = [...metadata.permissions];
  }

  function clearScope() {
    tenantId.value = null;
    communityId.value = null;
    tenantName.value = null;
    communityName.value = null;
    businessTimezone.value = null;
    businessDate.value = null;
    businessYear.value = null;
    roleCodes.value = [];
    permissions.value = [];
  }

  return {
    tenantId,
    communityId,
    tenantName,
    communityName,
    businessTimezone,
    businessDate,
    businessYear,
    roleCodes,
    permissions,
    hasActiveScope,
    displayCommunityName,
    hasPermission,
    setScope,
    setAccessSnapshot,
    clearScope,
  };
});
