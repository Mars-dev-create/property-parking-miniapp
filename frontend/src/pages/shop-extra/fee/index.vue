<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import PeriodPicker from "@/components/base/PeriodPicker.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { usePullDownRefresh } from "@/composables/usePullDownRefresh";
import RoomRegisterPageShell from "@/pages/building/components/RoomRegisterPageShell.vue";
import ShopBillingSection from "@/pages/shop-extra/components/ShopBillingSection.vue";
import {
  aggregateShopBills,
  formatYuanGrouped,
  shopOperationLabel,
  type BillAggregate,
} from "@/pages/shop/model";
import { getShop, type ShopDetail } from "@/services/shops";
import { listShopBills, type ShopBillData } from "@/services/billing";
import { useScopeStore } from "@/stores/scope";

useProtectedPage();

const scopeStore = useScopeStore();
const shopId = ref("");
const shop = ref<ShopDetail | null>(null);
const loading = ref(true);
const errorMessage = ref("");
// 与楼栋物业费同一套账期口径：起止月 + 快捷区间，跨年用绝对月序比较
const year = ref(new Date().getFullYear());
const month = ref(1);
const monthEnd = ref(12);
const monthEndYear = ref(new Date().getFullYear());
const bills = ref<ShopBillData[]>([]);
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
    next.building_name,
    next.floor_no != null ? `${next.floor_no} 层` : "",
    next.area_sqm ? `${next.area_sqm}㎡` : "",
  ]
    .filter(Boolean)
    .join(" · ");
});
const identityTag = computed(() => {
  const next = shop.value;
  if (!next) return "";
  return shopOperationLabel(next.operation_status);
});

const identityLocation = computed(() => {
  const next = shop.value;
  if (!next) return "";
  return [
    next.building_name || "独立商铺",
    next.floor_no != null ? `${next.floor_no} 层` : "",
    next.area_sqm ? `${next.area_sqm} ㎡` : "",
  ]
    .filter(Boolean)
    .join(" · ");
});

const operationPillClass = computed(() => {
  const next = shop.value;
  if (!next) return "";
  const status = next.operation_status;
  if (status === "self_operated") return "fee-identity__pill--success";
  if (status === "leased") return "fee-identity__pill--info";
  if (status === "renovating") return "fee-identity__pill--warning";
  return "fee-identity__pill--neutral";
});

const pageState = computed(() => {
  if (loading.value) return "loading" as const;
  if (errorMessage.value && !shop.value) return "error" as const;
  if (!scopeStore.hasPermission("shop_fee.record")) return "no-permission" as const;
  return null;
});
const periodMinYear = computed(() =>
  availableYears.value.length ? Math.min(...availableYears.value) : (scopeStore.businessYear ?? new Date().getFullYear()) - 5,
);
const periodMaxYear = computed(() =>
  availableYears.value.length ? Math.max(...availableYears.value) : (scopeStore.businessYear ?? new Date().getFullYear()) + 1,
);

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function goBack() {
  uni.navigateBack();
}

function chooseYear(value: number) {
  year.value = value;
}

function chooseMonth(value: number | "all") {
  month.value = value === "all" ? 1 : value;
}

function chooseMonthEnd(value: number) {
  monthEnd.value = value;
}

function chooseMonthEndYear(value: number) {
  monthEndYear.value = value;
}

async function loadShop() {
  if (!shopId.value) {
    loading.value = false;
    errorMessage.value = "缺少商铺编号，无法加载商铺费";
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

function monthIndex(yearValue: number, monthValue: number): number {
  return yearValue * 12 + (monthValue - 1);
}

function periodMonthIndex(value: string): number {
  const [yearText, monthText] = value.slice(0, 7).split("-");
  return monthIndex(Number(yearText), Number(monthText));
}

/** 账单账期与所选区间有重叠就计入，跨年区间也正确。 */
function filterBills(): ShopBillData[] {
  const from = monthIndex(year.value, month.value);
  const to = monthIndex(monthEndYear.value, monthEnd.value);
  return bills.value.filter((bill) => {
    const start = periodMonthIndex(bill.billing_period_start);
    const end = periodMonthIndex(bill.billing_period_end);
    return start <= to && end >= from;
  });
}

async function loadBills() {
  if (!shopId.value) return;
  try {
    // 不带年份查一次，才能算出真实的年份范围；按年过滤交给 filterBills。
    const data = await listShopBills(shopId.value);
    bills.value = data.items;
    availableYears.value = Array.from(
      new Set(data.items.map((item) => item.billing_year)),
    ).sort((a, b) => b - a);
  } catch (error) {
    bills.value = [];
    errorMessage.value = errorText(error, "商铺费账单加载失败，请稍后重试");
  }
}

const summary = computed<BillAggregate>(() => aggregateShopBills(filterBills()));

/** 组件内生成/登记/作废/撤销之后，顶部汇总必须跟着重算，否则一直停在旧数字。 */
function reloadBills() {
  void loadBills();
}

onLoad((options) => {
  shopId.value = typeof options?.shop_id === "string" ? options.shop_id : "";
  void loadShop();
  void loadBills();
});

usePullDownRefresh(() => Promise.all([loadShop(), loadBills()]));

</script>

<template>
  <RoomRegisterPageShell
    title="商铺费"
    :page-state="pageState"
    state-title="正在准备商铺费"
    :state-description="errorMessage || '当前账号无权查看商铺费。'"
    state-action-label="重新加载"
    :error-message="errorMessage"
    :submitting="false"
    :show-save="false"
    @back="goBack"
    @state-action="loadShop"
  >
    <PeriodPicker
      mode="year-month"
      range
      :year="year"
      :month="month"
      :month-end="monthEnd"
      :month-end-year="monthEndYear"
      title="选择商铺费账期"
      :min-year="periodMinYear"
      :max-year="periodMaxYear"
      @update:year="chooseYear"
      @update:month="chooseMonth"
      @update:month-end="chooseMonthEnd"
      @update:month-end-year="chooseMonthEndYear"
    />

    <view v-if="shop" class="fee-identity" data-testid="fee-identity">
      <view class="fee-identity__topline">
        <view class="fee-identity__pill fee-identity__pill--primary">
          <text>{{ shop.shop_no }}</text>
        </view>
        <view class="fee-identity__pill" :class="operationPillClass">
          <view class="fee-identity__pill-dot" />
          <text>{{ identityTag }}</text>
        </view>
        <text class="fee-identity__year">{{ year }} 年</text>
      </view>
      <text class="fee-identity__name">{{ shop.name }}</text>
      <text class="fee-identity__location">{{ identityLocation }}</text>
    </view>

    <view class="fee-summary" data-testid="fee-summary">
      <view class="summary-cell">
        <text class="summary-cell__label">应缴</text>
        <text class="summary-cell__value">{{ formatYuanGrouped(summary.payable) }}</text>
      </view>
      <view class="summary-cell">
        <text class="summary-cell__label">已缴</text>
        <text class="summary-cell__value summary-cell__value--paid">{{ formatYuanGrouped(summary.paid) }}</text>
      </view>
      <view class="summary-cell">
        <text class="summary-cell__label">未缴</text>
        <text class="summary-cell__value summary-cell__value--outstanding">{{ formatYuanGrouped(summary.outstanding) }}</text>
      </view>
    </view>

    <ShopBillingSection
      v-if="shopId"
      :shop-id="shopId"
      :area-sqm="shop?.area_sqm ?? null"
      :editable="scopeStore.hasPermission('shop_fee.record')"
      :generatable="true"
      :year="year"
      @success="reloadBills"
    />

    <view v-if="scopeStore.hasPermission('shop_fee.record')" class="fee-footer-spacer" />
  </RoomRegisterPageShell>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.fee-identity {
  display: flex;
  flex-direction: column;
  gap: 8rpx;
  padding: $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.fee-identity__topline {
  display: flex;
  align-items: center;
  gap: $spacing-1;
  flex-wrap: wrap;
}

.fee-identity__pill {
  display: flex;
  padding: 4rpx 16rpx;
  align-items: center;
  gap: 8rpx;
  font-size: $font-caption;
  font-weight: 700;
  border-radius: $radius-pill;
}

.fee-identity__pill-dot {
  flex: 0 0 auto;
  width: 10rpx;
  height: 10rpx;
  border-radius: 50%;
  background: currentColor;
}

.fee-identity__pill--primary {
  color: $color-primary-text;
  background: $color-primary-soft;
}

.fee-identity__pill--success {
  color: $color-success;
  background: $color-success-soft;
}

.fee-identity__pill--info {
  color: $color-info;
  background: $color-info-soft;
}

.fee-identity__pill--warning {
  color: $color-warning;
  background: $color-warning-soft;
}

.fee-identity__pill--neutral {
  color: $color-text-secondary;
  background: $color-surface-warm;
}

.fee-identity__year {
  margin-left: auto;
  color: $color-text-secondary;
  font-size: $font-small;
  font-weight: 550;
}

.fee-identity__name {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 750;
  line-height: 44rpx;
}

.fee-identity__location {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 34rpx;
}

.fee-summary {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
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

.summary-cell__value--paid {
  color: $color-success;
}

.summary-cell__value--outstanding {
  color: $color-error;
}

.fee-footer-spacer {
  height: 160rpx;
}
</style>
