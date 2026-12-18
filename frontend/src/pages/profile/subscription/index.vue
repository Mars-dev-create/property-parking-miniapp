<script setup lang="ts">
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { appConfig } from "@/config/env";
import {
  entitlementStateTone,
  entitlementValueLabel,
  billingCycleLabel,
  createSubscriptionOrder,
  planAmountForCycle,
  planPriceForCycleLabel,
  subscriptionDateLabel,
  visiblePlanFeatures,
  getCurrentEntitlements,
  getCurrentSubscription,
  getSubscriptionOrder,
  listPlans,
  type BillingCycle,
  type CurrentEntitlements,
  type CurrentSubscription,
  type Plan,
  type SubscriptionOrder,
} from "@/services/subscriptions";

type PageStatus = "loading" | "ready" | "empty" | "error" | "no-permission";

useProtectedPage();

const status = ref<PageStatus>("loading");
const vipEnabled = appConfig.vipEnabled;
const plans = ref<Plan[]>([]);
const subscription = ref<CurrentSubscription | null>(null);
const entitlements = ref<CurrentEntitlements | null>(null);
const errorMessage = ref("");
const billingCycle = ref<BillingCycle>("monthly");
const paying = ref(false);
const paymentMessage = ref("");
const selectedOrder = ref<SubscriptionOrder | null>(null);

const currentPlanId = computed(() => subscription.value?.plan.plan_id ?? "");
const availableCycles = computed(() =>
  (["monthly", "quarterly", "annual"] as BillingCycle[]).filter((cycle) =>
    plans.value.some((plan) => planAmountForCycle(plan, cycle) !== null),
  ),
);
const selectedCycleLabel = computed(() => billingCycleLabel(billingCycle.value));
const stateTitle = computed(() => {
  if (status.value === "loading") return "正在加载VIP会员信息";
  if (status.value === "empty") return "当前物业尚未配置服务套餐";
  if (status.value === "no-permission") return "无法查看VIP会员信息";
  return "VIP会员信息加载失败";
});
const stateDescription = computed(() => {
  if (status.value === "loading") return "正在读取当前套餐、周期与权益快照。";
  if (status.value === "empty") return "请联系平台运营了解可开通套餐。";
  return errorMessage.value;
});

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

async function loadOverview() {
  status.value = "loading";
  errorMessage.value = "";
  if (!vipEnabled) {
    try {
      entitlements.value = await getCurrentEntitlements();
      subscription.value = null;
      plans.value = [];
      status.value = "ready";
    } catch (error) {
      entitlements.value = null;
      status.value = "error";
      errorMessage.value = readableError(error, "权益信息加载失败，请稍后重试");
    }
    return;
  }
  try {
    // 套餐目录失败不应把订阅和权益一起清空；只有订阅/权益失败才进入错误态。
    const [plansResult, subscriptionResult, entitlementsResult] = await Promise.allSettled([
      listPlans(),
      getCurrentSubscription(),
      getCurrentEntitlements(),
    ]);
    if (subscriptionResult.status === "rejected") throw subscriptionResult.reason;
    if (entitlementsResult.status === "rejected") throw entitlementsResult.reason;
    plans.value = plansResult.status === "fulfilled" ? plansResult.value : [];
    subscription.value = subscriptionResult.value;
    entitlements.value = entitlementsResult.value;
    status.value = subscription.value && entitlements.value ? "ready" : "empty";
  } catch (error) {
    plans.value = [];
    subscription.value = null;
    entitlements.value = null;
    if (error instanceof ApiClientError && error.statusCode === 404) {
      status.value = "empty";
    } else if (error instanceof ApiClientError && error.statusCode === 403) {
      status.value = "no-permission";
    } else {
      status.value = "error";
    }
    errorMessage.value = readableError(error, "VIP会员信息加载失败，请稍后重试");
  }
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function waitForPayment(orderId: string): Promise<void> {
  for (let attempt = 0; attempt < 30; attempt += 1) {
    const order = await getSubscriptionOrder(orderId);
    selectedOrder.value = order;
    if (order.status === "paid") {
      paymentMessage.value = "支付成功，会员权益已生效";
      uni.showModal({
        title: "开通成功",
        content: "套餐权益已经生效，当前周期和到期时间已更新。",
        showCancel: false,
        confirmText: "知道了",
      });
      await loadOverview();
      return;
    }
    if (order.status === "failed" || order.status === "expired") {
      throw new Error(order.failure_message || "支付未完成，请重新尝试");
    }
    await sleep(1500);
  }
  paymentMessage.value = "支付结果处理中，请稍后到本页查看";
}

function requestPayment(order: SubscriptionOrder): Promise<void> {
  const payParams = order.pay_params;
  if (!payParams) return Promise.reject(new Error("支付参数缺失，请重试"));
  const { timeStamp, nonceStr, package: packageValue, signType, paySign } = payParams;
  if (!timeStamp || !nonceStr || !packageValue || !signType || !paySign) {
    return Promise.reject(new Error("支付参数不完整，请重试"));
  }
  return new Promise((resolve, reject) => {
    uni.requestPayment({
      provider: "wxpay",
      timeStamp,
      nonceStr,
      package: packageValue,
      signType: signType as "MD5" | "HMAC-SHA256" | "RSA",
      paySign,
      success: () => resolve(),
      fail: (error) => {
        const message = typeof error?.errMsg === "string" ? error.errMsg : "";
        reject(new Error(message.includes("cancel") ? "已取消支付" : "支付失败，请重试"));
      },
    });
  });
}

async function requestPlan(plan: Plan) {
  if (paying.value) return;
  const isCurrent = plan.plan_id === currentPlanId.value;
  if (isCurrent) {
    uni.showModal({
      title: `当前为${plan.name}`,
      content: "当前服务周期与完整权益已展示在本页。",
      showCancel: false,
      confirmText: "我知道了",
    });
    return;
  }
  if (!plan.price.purchasable) {
    uni.showModal({
      title: `了解${plan.name}`,
      content: "该套餐暂不支持自助开通，请联系平台运营了解适用范围。",
      showCancel: false,
      confirmText: "我知道了",
    });
    return;
  }
  const amount = planAmountForCycle(plan, billingCycle.value);
  if (amount === null) {
    uni.showToast({ title: "该套餐未开放当前计费周期", icon: "none" });
    return;
  }
  const confirmation = await uni.showModal({
    title: `开通${plan.name}`,
    content: `${selectedCycleLabel.value}支付 ${planPriceForCycleLabel(plan, billingCycle.value)}，支付成功后立即生效。`,
    confirmText: "去支付",
  });
  if (!confirmation.confirm) return;
  paying.value = true;
  paymentMessage.value = "正在创建支付订单…";
  try {
    const order = await createSubscriptionOrder(plan.code, billingCycle.value);
    selectedOrder.value = order;
    if (!order.pay_params) throw new Error("支付参数缺失，请重试");
    paymentMessage.value = "正在拉起微信支付…";
    await requestPayment(order);
    paymentMessage.value = "支付完成，正在确认会员权益…";
    await waitForPayment(order.order_id);
  } catch (error) {
    paymentMessage.value = "";
    uni.showToast({
      title: error instanceof Error ? error.message : "支付失败，请稍后重试",
      icon: "none",
    });
  } finally {
    paying.value = false;
  }
}

void loadOverview();
</script>

<template>
  <AppPage
    warm
    :show-scope-switcher="false"
    :show-scope-context="false"
  >
    <AppStatePanel
      v-if="status !== 'ready'"
      :kind="status"
      :title="stateTitle"
      :description="stateDescription"
      :action-label="status === 'error' ? '重新加载' : ''"
      @action="loadOverview"
    />
    <template v-else-if="entitlements">
      <AppNotice
        v-if="!vipEnabled"
        tone="info"
        title="当前阶段全部功能开放"
        description="VIP会员与在线支付将在第二阶段上线，当前无需付费即可使用全部已授权功能。"
      />
      <AppNotice
        v-if="subscription && subscription.access_mode === 'read_only'"
        tone="warning"
        title="当前服务为只读模式"
        description="历史数据仍可查看，新增、修改和删除等写操作暂不可用。"
      />
      <AppNotice
        v-else-if="subscription && (subscription.status === 'grace' || subscription.status === 'cancelled')"
        tone="warning"
        :title="subscription?.status === 'grace' ? '当前处于宽限期' : '套餐已取消续订'"
        :description="subscription ? `现有能力可使用至 ${subscriptionDateLabel(subscription.access_ends_at)}，请及时联系平台运营。` : ''"
      />

      <view class="vip-section">
        <view class="vip-section__heading">
          <text class="vip-section__title">当前权益</text>
        </view>
        <view class="vip-list">
          <view
            v-for="item in entitlements.entitlements"
            :key="item.code"
            class="vip-row"
          >
            <AppIcon
              :name="item.available ? 'check-circle' : 'lock-simple'"
              :tone="item.available ? 'success' : 'muted'"
              :size="21"
              decorative
            />
            <view class="vip-row__copy">
              <text class="vip-row__title">{{ item.name }}</text>
              <text class="vip-row__description">{{ item.description }}</text>
            </view>
            <text class="vip-row__state" :class="`vip-row__state--${entitlementStateTone(item)}`">
              {{ entitlementValueLabel(item) }}
            </text>
          </view>
        </view>
      </view>

      <view v-if="vipEnabled" class="vip-section">
        <view class="vip-section__heading">
          <text class="vip-section__title">可用套餐</text>
        </view>
        <view v-if="availableCycles.length > 1" class="vip-cycle-switch" role="tablist" aria-label="计费周期">
          <button
            v-for="cycle in availableCycles"
            :key="cycle"
            class="vip-cycle-switch__item"
            :class="{ 'vip-cycle-switch__item--active': billingCycle === cycle }"
            :aria-pressed="billingCycle === cycle"
            @click="billingCycle = cycle"
          >{{ billingCycleLabel(cycle) }}</button>
        </view>
        <view class="vip-list">
          <button
            v-for="plan in plans"
            :key="plan.plan_id"
            class="plan-row"
            :class="{ 'plan-row--current': plan.plan_id === currentPlanId }"
            :disabled="paying || plan.plan_id === currentPlanId"
            @click="requestPlan(plan)"
          >
            <view class="plan-row__copy">
              <view class="plan-row__heading">
                <text class="plan-row__name">{{ plan.name }}</text>
                <text v-if="plan.plan_id === currentPlanId" class="plan-row__current">当前套餐</text>
              </view>
              <text class="plan-row__features">{{ visiblePlanFeatures(plan) || "基础物业服务" }}</text>
            </view>
            <view class="plan-row__price-wrap">
              <text class="plan-row__price">{{ planPriceForCycleLabel(plan, billingCycle) }}</text>
            </view>
            <text v-if="plan.plan_id !== currentPlanId" class="plan-row__action">
              {{ paying ? "处理中" : "去开通" }}
            </text>
          </button>
        </view>
      </view>

      <AppNotice
        v-if="vipEnabled && paymentMessage"
        tone="info"
        title="正在处理支付"
        :description="paymentMessage"
      />
      <AppNotice
        v-if="vipEnabled"
        tone="info"
        title="会员在线支付"
        description="由汇付天下提供微信支付。支付成功后套餐立即生效；退款、发票和升级请联系平台运营。"
      />
    </template>
    <AppNotice
      v-else
      tone="info"
      title="暂无可用权益"
      description="当前物业还没有可展示的套餐或权益快照，请联系平台运营确认服务范围。"
    />
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.vip-section {
  overflow: hidden;
  margin-top: $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.vip-section__heading {
  display: flex;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-half;
  border-bottom: 2rpx solid $color-border-subtle;
}

.vip-section__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 700;
  line-height: 48rpx;
}

.vip-row__description,
.plan-row__features,
.plan-row__secondary {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 36rpx;
}

.vip-cycle-switch {
  display: grid;
  margin: 0 $spacing-2 $spacing-1;
  padding: 4rpx;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  background: $color-tag-neutral;
  border-radius: $radius-control;
}

.vip-cycle-switch__item {
  min-height: 44px;
  margin: 0;
  padding: 0 $spacing-1;
  color: $color-text-secondary;
  font-size: $font-small;
  font-weight: 650;
  background: transparent;
  border: 2rpx solid transparent;
  border-radius: $radius-md;
}

.vip-cycle-switch__item--active {
  color: $color-membership-strong;
  background: $color-surface;
  border-color: $color-membership;
}

.vip-list {
  display: flex;
  flex-direction: column;
}

.vip-row,
.plan-row {
  display: flex;
  min-height: 112rpx;
  padding: $spacing-1-5 $spacing-2;
  align-items: center;
  gap: $spacing-1-5;
  border-bottom: 2rpx solid $color-border-subtle;
}

.vip-row:last-child,
.plan-row:last-child {
  border-bottom: 0;
}

.vip-row__copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 4rpx;
}

.vip-row__title,
.vip-row__description {
  display: block;
}

.vip-row__title,
.plan-row__name {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 700;
  line-height: 42rpx;
}

.vip-row__state {
  flex: 0 0 auto;
  font-size: $font-small;
  font-weight: 700;
}

.vip-row__state--success {
  color: $color-success;
}

.vip-row__state--warning {
  color: $color-warning;
}

.vip-row__state--muted {
  color: $color-text-muted;
}

.plan-row {
  width: 100%;
  margin: 0;
  text-align: left;
  background: transparent;
  border-right: 0;
  border-left: 0;
  border-radius: 0;
}

.plan-row::after {
  border: 0;
}

.plan-row--current {
  background: $color-membership-soft;
}

.plan-row__heading {
  gap: $spacing-1;
}

.plan-row__current {
  padding: 2rpx $spacing-1;
  color: $color-membership-strong;
  font-size: $font-caption;
  line-height: 32rpx;
  background: $color-surface;
  border-radius: $radius-pill;
}

.plan-row__price-wrap {
  display: flex;
  flex: 0 0 auto;
  align-items: flex-end;
  flex-direction: column;
}

.plan-row__price {
  color: $color-membership-strong;
  font-size: $font-body-large;
  font-weight: 750;
  line-height: 42rpx;
}

.plan-row__action {
  flex: 0 0 auto;
  color: $color-membership-strong;
  font-size: $font-small;
  font-weight: 700;
}

@media (max-width: 480px) {
  .plan-row {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .plan-row__price-wrap {
    flex: 1;
    width: auto;
    align-items: flex-start;
  }

  .plan-row__copy {
    flex: 0 0 100%;
  }

  .plan-row__heading {
    flex-wrap: wrap;
  }
}
</style>
