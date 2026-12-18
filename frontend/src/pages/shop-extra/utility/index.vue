<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import PeriodPicker from "@/components/base/PeriodPicker.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { usePullDownRefresh } from "@/composables/usePullDownRefresh";
import RoomRegisterPageShell from "@/pages/building/components/RoomRegisterPageShell.vue";
import {
  aggregateUtilityRecords,
  shopOperationLabel,
  type UtilityAggregate,
} from "@/pages/shop/model";
import { getShop, type ShopDetail } from "@/services/shops";
import { listShopUtilityRecords, type UtilityRecordData, type UtilityType } from "@/services/utilities";
import { useScopeStore } from "@/stores/scope";
import RoomUtilitiesSection from "@/components/utilities/RoomUtilitiesSection.vue";

useProtectedPage();

const scopeStore = useScopeStore();
const shopId = ref("");
const shop = ref<ShopDetail | null>(null);
const loading = ref(true);
const errorMessage = ref("");
const utilityType = ref<UtilityType>("water");
const year = ref(new Date().getFullYear());
const month = ref<number | "all">("all");
const records = ref<UtilityRecordData[]>([]);
const availableYears = ref<number[]>([]);

const identity = computed(() => {
  const next = shop.value;
  if (!next) return "";
  return next.shop_no;
});
const identityNote = computed(() => {
  const next = shop.value;
  if (!next) return "";
  return [
    next.name,
    next.building_name || "独立商铺",
    next.floor_no != null ? `${next.floor_no} 层` : "",
    next.area_sqm ? `${next.area_sqm} ㎡` : "",
  ]
    .filter(Boolean)
    .join(" · ");
});
const identityTag = computed(() => {
  const next = shop.value;
  if (!next) return "";
  return shopOperationLabel(next.operation_status);
});

const pageState = computed(() => {
  if (loading.value) return "loading" as const;
  if (errorMessage.value && !shop.value) return "error" as const;
  if (!scopeStore.hasPermission("utility_fee.write")) return "no-permission" as const;
  return null;
});
const periodMinYear = computed(() =>
  availableYears.value.length ? Math.min(...availableYears.value) : (scopeStore.businessYear ?? new Date().getFullYear()) - 5,
);
const periodMaxYear = computed(() =>
  availableYears.value.length ? Math.max(...availableYears.value) : (scopeStore.businessYear ?? new Date().getFullYear()) + 1,
);

/** 组件内录入/更正读数之后，顶部用量与金额必须跟着重算。 */
function reloadRecords() {
  void loadRecords();
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function goBack() {
  uni.navigateBack();
}

const unitLabel = computed(() => (utilityType.value === "water" ? "吨" : "度"));

async function loadShop() {
  if (!shopId.value) {
    loading.value = false;
    errorMessage.value = "缺少商铺编号，无法加载水电记录";
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  try {
    shop.value = await getShop(shopId.value);
  } catch (error) {
    shop.value = null;
    errorMessage.value = errorText(error, "商铺信息加载失败，请稍后重试");
  } finally {
    loading.value = false;
  }
}

function filterRecords(): UtilityRecordData[] {
  const typed = records.value.filter((record) => record.utility_type === utilityType.value);
  return typed.filter((record) => {
    if (record.billing_year !== year.value) return false;
    if (month.value === "all") return true;
    return record.billing_month === month.value;
  });
}

async function loadRecords() {
  if (!shopId.value) return;
  try {
    // 不带年份查一次，才能算出真实的年份范围；按年过滤交给 filterRecords。
    const data = await listShopUtilityRecords(shopId.value);
    records.value = data.items;
    availableYears.value = Array.from(
      new Set(data.items.map((item) => item.billing_year)),
    ).sort((a, b) => b - a);
  } catch (error) {
    records.value = [];
    errorMessage.value = errorText(error, "水电记录加载失败，请稍后重试");
  }
}

const summary = computed<UtilityAggregate>(() => aggregateUtilityRecords(filterRecords()));

onLoad((options) => {
  shopId.value = typeof options?.shop_id === "string" ? options.shop_id : "";
  void loadShop();
  void loadRecords();
});

usePullDownRefresh(() => Promise.all([loadShop(), loadRecords()]));
</script>

<template>
  <RoomRegisterPageShell
    title="水电"
    :identity="identity"
    :identity-note="identityNote"
    :identity-tag="identityTag"
    :page-state="pageState"
    state-title="正在准备水电"
    :state-description="errorMessage || '当前账号无权登记水电。'"
    state-action-label="重新加载"
    :error-message="errorMessage"
    :submitting="false"
    :show-save="false"
    @back="goBack"
    @state-action="loadShop"
  >
    <PeriodPicker
      mode="year-month"
      :year="year"
      :month="month"
      title="选择水电账期"
      :min-year="periodMinYear"
      :max-year="periodMaxYear"
      @update:year="year = $event"
      @update:month="month = $event"
    />

    <view class="utility-type-switch" role="tablist" aria-label="水电类型" data-testid="utility-type-switch">
      <button
        v-for="type in (['water', 'electricity'] as UtilityType[])"
        :key="type"
        class="utility-type-switch__button"
        :class="{ 'utility-type-switch__button--active': utilityType === type }"
        role="tab"
        :aria-selected="utilityType === type"
        :data-testid="`utility-type-${type}`"
        @click="utilityType = type"
      >{{ type === "water" ? "水费" : "电费" }}</button>
    </view>

    <view class="utility-summary" data-testid="utility-summary">
      <view class="summary-cell">
        <text class="summary-cell__label">用量</text>
        <text class="summary-cell__value">{{ summary.usage }} <text class="summary-cell__unit">{{ unitLabel }}</text></text>
      </view>
      <view class="summary-cell">
        <text class="summary-cell__label">均价</text>
        <text class="summary-cell__value">{{ summary.avgPrice }} <text class="summary-cell__unit">元/{{ unitLabel }}</text></text>
      </view>
      <view class="summary-cell">
        <text class="summary-cell__label">应缴</text>
        <text class="summary-cell__value">{{ summary.payable }}</text>
      </view>
      <view class="summary-cell">
        <text class="summary-cell__label">未缴</text>
        <text class="summary-cell__value">{{ summary.outstanding }}</text>
      </view>
    </view>

    <RoomUtilitiesSection
      v-if="shopId"
      v-model:type="utilityType"
      :shop-id="shopId"
      :editable="scopeStore.hasPermission('utility_fee.write')"
      :year="year"
      hide-heading
      @summary-change="reloadRecords"
    />
  </RoomRegisterPageShell>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.utility-type-switch {
  display: flex;
  padding: 6rpx;
  background: $color-tag-neutral;
  border-radius: $radius-control;
}

.utility-type-switch__button {
  min-height: $touch-min;
  margin: 0;
  flex: 1;
  color: $color-text-secondary;
  font-size: $font-body;
  font-weight: 600;
  background: transparent;
  border: 0;
  border-radius: $radius-input;
}

.utility-type-switch__button::after {
  border: 0;
}

.utility-type-switch__button--active {
  color: $color-text-primary;
  background: $color-surface;
  box-shadow: $shadow-segment;
}

.utility-summary {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  padding: $spacing-1-5 0;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.summary-cell {
  display: flex;
  min-height: 88rpx;
  padding: $spacing-1;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 2rpx;
  border-right: 2rpx solid $color-border-subtle;
}

.summary-cell:last-child { border-right: 0; }

.summary-cell__label {
  color: $color-text-secondary;
  font-size: $font-caption;
}

.summary-cell__value {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 750;
}

.summary-cell__unit {
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 500;
}
</style>