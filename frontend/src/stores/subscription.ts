import { computed, ref } from "vue";
import { defineStore } from "pinia";

import type {
  PaymentSimulationResult,
  SimulatePurchaseOutput,
  SubscriptionPlan,
  SubscriptionPlanCode,
  SubscriptionSummary,
  VipEntitlement,
} from "@/domain/subscription/types";
import { appConfig } from "@/config/env";
import { UniStorageDriver } from "@/repositories/assets/storage";
import { getSubscriptionService } from "@/services/subscription";
import { useSessionStore } from "@/stores/session";

export const useSubscriptionStore = defineStore("subscription", () => {
  const summary = ref<SubscriptionSummary | null>(null);
  const plans = ref<SubscriptionPlan[]>([]);
  const loadedTenantId = ref<string | null>(null);
  const lastLoadedAt = ref<string | null>(null);
  const loading = ref(false);
  const sessionStore = useSessionStore();
  const service = getSubscriptionService();
  const previewService = getSubscriptionService(new UniStorageDriver());
  const activeService = () =>
    sessionStore.developmentPreview ? previewService : service;

  const isVip = computed(() => summary.value?.isVip ?? false);
  const isExpiring = computed(() => summary.value?.isExpiring ?? false);
  /**
   * 是否"新人"：从未领取过试用、也从未订阅。
   * 已经用过试用期的用户不再重复发放"新人首月免费"。
   */
  const isNewUser = computed(() => {
    const current = summary.value;
    // 读不到订阅时按老用户口径，不能因为网络失败误发"新人首月免费"。
    if (!current) return false;
    // 试用期内仍是"新人"；试用过期后不再重复发放首月免费。
    if (current.status === "trial") return true;
    return current.status === "none" && current.trialGrantedAt === null;
  });

  function hasEntitlement(entitlement: VipEntitlement): boolean {
    if (!appConfig.vipEnabled) return true;
    return summary.value?.entitlements.includes(entitlement) ?? false;
  }

  async function load(tenantId: string, force = false): Promise<SubscriptionSummary> {
    if (!force && loadedTenantId.value === tenantId && summary.value) {
      return summary.value;
    }
    loading.value = true;
    try {
      const loadedSummary = await activeService().loadSummary(tenantId);
      let nextPlans = plans.value;
      if (!nextPlans.length) {
        // 套餐列表加载失败不应把"未开通"的摘要一起丢掉。
        try {
          nextPlans = await activeService().listPlans();
        } catch {
          nextPlans = [];
        }
      }
      // 开发预览是演示态：没有订阅时自动发放 1 个月试用，避免预览页被 VIP 守卫挡住。
      const nextSummary =
        sessionStore.developmentPreview && loadedSummary.status === "none"
          ? await activeService().ensureTrial(tenantId)
          : loadedSummary;
      summary.value = nextSummary;
      plans.value = nextPlans;
      loadedTenantId.value = tenantId;
      lastLoadedAt.value = new Date().toISOString();
      return nextSummary;
    } finally {
      loading.value = false;
    }
  }

  async function ensureTrial(
    tenantId: string,
    createdAt?: string,
  ): Promise<SubscriptionSummary> {
    const nextSummary = createdAt
      ? await activeService().ensureTrial(tenantId, createdAt)
      : await activeService().ensureTrial(tenantId);
    summary.value = nextSummary;
    loadedTenantId.value = tenantId;
    lastLoadedAt.value = new Date().toISOString();
    return nextSummary;
  }

  async function simulatePayment(input: {
    tenantId: string;
    planCode: SubscriptionPlanCode;
    result: PaymentSimulationResult;
    idempotencyKey: string;
  }): Promise<SimulatePurchaseOutput> {
    const { output, summary: nextSummary } = await activeService().simulatePayment(input);
    summary.value = nextSummary;
    loadedTenantId.value = input.tenantId;
    lastLoadedAt.value = new Date().toISOString();
    return output;
  }

  function clear(): void {
    summary.value = null;
    loadedTenantId.value = null;
    lastLoadedAt.value = null;
  }

  async function resetDemoData(): Promise<void> {
    await activeService().resetDemoData();
    plans.value = [];
    clear();
  }

  return {
    summary,
    plans,
    loadedTenantId,
    lastLoadedAt,
    loading,
    isVip,
    isNewUser,
    isExpiring,
    hasEntitlement,
    load,
    ensureTrial,
    simulatePayment,
    clear,
    resetDemoData,
  };
});
