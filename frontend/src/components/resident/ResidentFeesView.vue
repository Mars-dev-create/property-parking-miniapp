<script setup lang="ts">
import { computed } from "vue";

import AppNotice from "@/components/base/AppNotice.vue";
import {
  type ResidentAssetType,
  type ResidentBillData,
  type ResidentDashboardData,
  type ResidentUtilityData,
} from "@/services/resident";

const props = defineProps<{
  dashboard: ResidentDashboardData;
}>();

const settledCents = computed(
  () =>
    props.dashboard.bills.reduce((sum, item) => sum + item.amount_paid_cents, 0) +
    props.dashboard.utilities.reduce((sum, item) => sum + item.amount_paid_cents, 0),
);

function formatMoney(cents: number): string {
  return `¥${(cents / 100).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function assetTypeLabel(assetType: ResidentAssetType): string {
  if (assetType === "shop") return "商铺";
  if (assetType === "parking") return "车位";
  return "房屋";
}

function billStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    issued: "待缴",
    partially_paid: "部分缴纳",
    paid: "已缴清",
    overdue: "已逾期",
  };
  return labels[status] ?? status;
}

function utilityTypeLabel(utilityType: string): string {
  return utilityType === "water" ? "水费" : "电费";
}

function billMeta(item: ResidentBillData): string {
  return `${item.billing_year} 年 · 应缴 ${formatMoney(item.amount_payable_cents)} · 到期 ${item.due_date}`;
}

function utilityMeta(item: ResidentUtilityData): string {
  return `${item.billing_year} 年 ${item.billing_month} 月 · 用量 ${item.usage_amount} · 到期 ${item.due_date}`;
}
</script>

<template>
  <view class="resident-fees">
    <view class="resident-fees__summary" data-testid="resident-fees-summary">
      <view class="resident-fees__metric resident-fees__metric--wide">
        <text class="resident-fees__label">当前待缴</text>
        <text
          class="resident-fees__value"
          :class="{ 'resident-fees__value--danger': dashboard.outstanding_cents > 0 }"
        >
          {{ formatMoney(dashboard.outstanding_cents) }}
        </text>
        <text class="resident-fees__meta">仅汇总本人资产已发布且仍需缴纳的费用</text>
      </view>
      <view class="resident-fees__metric">
        <text class="resident-fees__label">累计已缴</text>
        <text class="resident-fees__value resident-fees__value--small">
          {{ formatMoney(settledCents) }}
        </text>
        <text class="resident-fees__meta">当前返回记录中的实缴金额</text>
      </view>
      <view class="resident-fees__metric">
        <text class="resident-fees__label">费用记录</text>
        <text class="resident-fees__value resident-fees__value--small">
          {{ dashboard.bills.length + dashboard.utilities.length }}
        </text>
        <text class="resident-fees__meta">账单与已发布水电记录</text>
      </view>
    </view>

    <AppNotice
      class="resident-fees__notice"
      tone="info"
      title="缴费状态只读"
      description="本页用于核对费用事实。账单调整、关系变更或线下缴费登记请联系物业。"
    />

    <view class="resident-fees__section" data-testid="resident-fees-bills">
      <view class="resident-fees__heading">
        <text class="resident-fees__title">物业与资产账单</text>
        <text class="resident-fees__count">{{ dashboard.bills.length }} 笔</text>
      </view>
      <view class="resident-fees__list">
        <view
          v-for="bill in dashboard.bills"
          :key="bill.bill_id"
          class="resident-fees__row"
        >
          <view class="resident-fees__copy">
            <text class="resident-fees__row-title">
              {{ assetTypeLabel(bill.asset_type) }} · {{ bill.asset_label }}
            </text>
            <text class="resident-fees__row-meta">{{ billMeta(bill) }}</text>
          </view>
          <view class="resident-fees__aside">
            <text
              class="resident-fees__amount"
              :class="{ 'resident-fees__amount--danger': bill.outstanding_cents > 0 }"
            >
              {{ bill.outstanding_cents ? `待缴 ${formatMoney(bill.outstanding_cents)}` : "已结清" }}
            </text>
            <text class="resident-fees__state">{{ billStatusLabel(bill.status) }}</text>
          </view>
        </view>
        <view v-if="!dashboard.bills.length" class="resident-fees__empty">
          暂无已发布账单
        </view>
      </view>
    </view>

    <view class="resident-fees__section" data-testid="resident-fees-utilities">
      <view class="resident-fees__heading">
        <text class="resident-fees__title">水电记录</text>
        <text class="resident-fees__count">{{ dashboard.utilities.length }} 笔</text>
      </view>
      <view class="resident-fees__list">
        <view
          v-for="utility in dashboard.utilities"
          :key="utility.record_id"
          class="resident-fees__row"
        >
          <view class="resident-fees__copy">
            <text class="resident-fees__row-title">
              {{ utilityTypeLabel(utility.utility_type) }} · {{ utility.asset_label }}
            </text>
            <text class="resident-fees__row-meta">{{ utilityMeta(utility) }}</text>
          </view>
          <view class="resident-fees__aside">
            <text
              class="resident-fees__amount"
              :class="{ 'resident-fees__amount--danger': utility.outstanding_cents > 0 }"
            >
              {{ utility.outstanding_cents ? `待缴 ${formatMoney(utility.outstanding_cents)}` : "已结清" }}
            </text>
            <text class="resident-fees__state">已发布</text>
          </view>
        </view>
        <view v-if="!dashboard.utilities.length" class="resident-fees__empty">
          暂无已发布水电记录
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.resident-fees__summary {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-1-5;
}

.resident-fees__metric {
  display: flex;
  min-height: 152rpx;
  padding: $spacing-1-5;
  flex-direction: column;
  gap: $spacing-half;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.resident-fees__metric--wide { grid-column: 1 / -1; }
.resident-fees__label, .resident-fees__meta { color: $color-text-muted; }
.resident-fees__label { font-size: $font-small; }
.resident-fees__meta { font-size: $font-caption; line-height: 34rpx; }
.resident-fees__value { color: $color-text-primary; font-size: 40rpx; font-weight: 780; line-height: 52rpx; }
.resident-fees__value--small { font-size: 34rpx; }
.resident-fees__value--danger { color: $color-error; }
.resident-fees__notice { margin-top: $spacing-2; }
.resident-fees__section { margin-top: $spacing-3; }
.resident-fees__heading { display: flex; min-height: $touch-min; align-items: center; justify-content: space-between; gap: $spacing-2; }
.resident-fees__title { color: $color-text-primary; font-size: $font-body-large; font-weight: 700; }
.resident-fees__count { color: $color-text-muted; font-size: $font-small; }
.resident-fees__list { background: $color-surface; border-top: 2rpx solid $color-border; border-bottom: 2rpx solid $color-border; }
.resident-fees__row { display: flex; min-height: 128rpx; padding: $spacing-1-5 $spacing-half; align-items: center; justify-content: space-between; gap: $spacing-2; border-bottom: 2rpx solid $color-border-subtle; }
.resident-fees__row:last-child { border-bottom: 0; }
.resident-fees__copy, .resident-fees__aside { display: flex; min-width: 0; flex-direction: column; gap: $spacing-half; }
.resident-fees__copy { flex: 1; }
.resident-fees__aside { flex: 0 0 auto; align-items: flex-end; text-align: right; }
.resident-fees__row-title { color: $color-text-primary; font-size: $font-small; font-weight: 720; line-height: 38rpx; }
.resident-fees__row-meta, .resident-fees__state { color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }
.resident-fees__amount { color: $color-success; font-size: $font-caption; font-weight: 720; }
.resident-fees__amount--danger { color: $color-error; }
.resident-fees__empty { padding: $spacing-3 $spacing-2; color: $color-text-muted; font-size: $font-small; text-align: center; }

@media (max-width: 360px) {
  .resident-fees__summary { grid-template-columns: 1fr; }
  .resident-fees__metric--wide { grid-column: auto; }
  .resident-fees__row { align-items: flex-start; flex-direction: column; }
  .resident-fees__aside { align-items: flex-start; text-align: left; }
}
</style>
