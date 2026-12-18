import { computed } from "vue";

import { appConfig } from "@/config/env";
import type { VipEntitlement, VipScene } from "@/domain/subscription/types";
import {
  buildVipBenefitsUrl,
  getEntitlementForScene,
} from "@/services/vip-access";
import { useScopeStore } from "@/stores/scope";
import { useSubscriptionStore } from "@/stores/subscription";

export function useVipAccess() {
  const scopeStore = useScopeStore();
  const subscriptionStore = useSubscriptionStore();
  const tenantId = computed(() => scopeStore.tenantId ?? "demo-tenant");

  async function refresh(force = true) {
    if (!appConfig.vipEnabled) return null;
    return subscriptionStore.load(tenantId.value, force);
  }

  function can(entitlement: VipEntitlement): boolean {
    return subscriptionStore.hasEntitlement(entitlement);
  }

  function openBenefits(scene: VipScene, redirect?: string): void {
    uni.navigateTo({ url: buildVipBenefitsUrl(scene, redirect) });
  }

  async function guardScene(scene: VipScene, redirect?: string): Promise<boolean> {
    if (!appConfig.vipEnabled) return true;
    await refresh();
    if (can(getEntitlementForScene(scene))) return true;
    openBenefits(scene, redirect);
    return false;
  }

  return {
    tenantId,
    summary: computed(() => subscriptionStore.summary),
    plans: computed(() => subscriptionStore.plans),
    isVip: computed(() => subscriptionStore.isVip),
    isNewUser: computed(() => subscriptionStore.isNewUser),
    isExpiring: computed(() => subscriptionStore.isExpiring),
    loading: computed(() => subscriptionStore.loading),
    refresh,
    can,
    guardScene,
    openBenefits,
  };
}
