<script setup lang="ts">
import { onLoad, onReachBottom } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { countArrearsMonths } from "@/pages/statistics/model";
import { createStatisticsExport, statisticsApi, type PropertyFeeArrearsData, type PropertyFeeArrearsItem } from "@/services/statistics";
import { useScopeStore } from "@/stores/scope";

const scopeStore = useScopeStore();
const year = ref(new Date().getFullYear());
const month = ref<number | undefined>(undefined);
const buildingId = ref("");
const data = ref<PropertyFeeArrearsData | null>(null);
const status = ref<"loading" | "ready" | "empty" | "error" | "no-permission">("loading");
const errorMessage = ref("");
const loadingMore = ref(false);
const exportLoading = ref(false);
const exportPaidLoading = ref(false);
const hasMore = computed(() => Boolean(data.value && data.value.items.length < data.value.total));
const isExporting = computed(() => exportLoading.value || exportPaidLoading.value);
const summaryLabel = computed(() => month.value ? `${year.value} 年${month.value}月欠费户数` : `${year.value} 年欠费户数`);

useProtectedPage({ onReady: () => loadPage(1) });

function formatAmount(value: string): string { return Number(value).toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
function itemKey(item: PropertyFeeArrearsItem): string { return item.bill_id; }
function itemStatus(item: PropertyFeeArrearsItem): string { return item.status === "overdue" ? "逾期" : "未缴"; }
function itemMonths(item: PropertyFeeArrearsItem): string {
  const months = countArrearsMonths(item.due_date, new Date());
  return months > 0 ? `${months} 个月` : "本月到期";
}
function openRoom(roomId: string): void {
  uni.navigateTo({ url: `/pages/building-extra/room/index?room_id=${encodeURIComponent(roomId)}` });
}
function arrearsFilters() { return { ...(buildingId.value ? { buildingId: buildingId.value } : {}), ...(month.value ? { month: month.value } : {}) }; }
async function loadPage(page = 1): Promise<void> {
  const initial = page === 1 && !data.value;
  if (initial) { status.value = "loading"; errorMessage.value = ""; } else loadingMore.value = true;
  try {
    const next = await statisticsApi.getArrears(year.value, page, 20, arrearsFilters());
    data.value = page === 1 || !data.value ? next : { ...next, items: [...data.value.items, ...next.items] };
    status.value = data.value.items.length ? "ready" : "empty";
  } catch (error) {
    if (initial) { status.value = error instanceof ApiClientError && error.statusCode === 403 ? "no-permission" : "error"; errorMessage.value = error instanceof ApiClientError || error instanceof Error ? error.message : "欠费明细加载失败"; }
    else uni.showToast({ title: error instanceof ApiClientError ? error.message : "更多欠费明细加载失败", icon: "none" });
  } finally { loadingMore.value = false; }
}
function loadMore(): void { if (data.value && hasMore.value && !loadingMore.value) void loadPage(data.value.page + 1); }
async function exportExcel(paid = false): Promise<void> {
  if (isExporting.value) return;
  if (paid) exportPaidLoading.value = true; else exportLoading.value = true;
  try { await createStatisticsExport(paid ? "property_fee_paid" : "property_fee_arrears", buildingId.value ? { buildingId: buildingId.value } : {}, year.value, month.value); uni.showToast({ title: paid ? "已缴明细导出任务已创建" : "欠费导出任务已创建", icon: "success" }); }
  catch (error) { uni.showToast({ title: error instanceof ApiClientError ? error.message : "导出失败", icon: "none" }); }
  finally { exportLoading.value = false; exportPaidLoading.value = false; }
}
onLoad((options: { year?: string; month?: string; building_id?: string } = {}) => {
  year.value = Number(options.year) || scopeStore.businessYear || new Date().getFullYear();
  const nextMonth = Number(options.month);
  month.value = Number.isInteger(nextMonth) && nextMonth >= 1 && nextMonth <= 12 ? nextMonth : undefined;
  buildingId.value = options.building_id ?? "";
});
onReachBottom(loadMore);
</script>

<template>
  <AppPage :show-scope-switcher="false" :show-scope-context="false" :state="status === 'ready' ? null : status" :state-title="status === 'loading' ? '正在加载欠费明细' : status === 'empty' ? '当前范围没有欠费账单' : status === 'no-permission' ? '无权查看欠费明细' : '欠费明细加载失败'" :state-description="errorMessage" :hide-state-description="status === 'empty'" :state-action-label="status === 'error' ? '重新加载' : ''" @state-action="loadPage(1)">
    <view class="arrears-page">
      <view v-if="data" class="arrears-summary"><view><text class="arrears-summary__label">{{ summaryLabel }}</text><text class="arrears-summary__value">{{ data.summary.households }} 户</text></view><view class="arrears-summary__amount"><text class="arrears-summary__label">欠费金额</text><text class="arrears-summary__value arrears-summary__value--danger">¥{{ formatAmount(data.summary.amount) }}</text></view><view class="arrears-summary__actions"><AppButton variant="danger" :block="false" :loading="exportLoading" :disabled="isExporting" @click="exportExcel(false)">导出欠费</AppButton><AppButton variant="secondary" :block="false" :loading="exportPaidLoading" :disabled="isExporting" @click="exportExcel(true)">导出已缴</AppButton></view></view>
      <view v-if="data?.items.length" class="arrears-list"><view v-for="item in data.items" :key="itemKey(item)" class="arrears-item" role="button" :aria-label="`查看 ${item.building_name} · ${item.room_name} 户详情并登记缴费`" @click="openRoom(item.room_id)"><view class="arrears-item__main"><text class="arrears-item__room">{{ item.building_name }} · {{ item.unit_name }} · {{ item.room_name }}</text><text class="arrears-item__meta">{{ item.billing_year }} 年 · 到期 {{ item.due_date }}</text><text class="arrears-item__meta">应收 {{ formatAmount(item.amount_payable) }} · 实收 {{ formatAmount(item.amount_paid) }}</text></view><view class="arrears-item__amount"><text class="arrears-item__value">¥{{ formatAmount(item.arrears_amount) }}</text><text class="arrears-item__status" :class="{ 'arrears-item__status--unpaid': item.status !== 'overdue' }">{{ itemStatus(item) }} · {{ itemMonths(item) }}</text><button class="pill-action arrears-item__urge" @click.stop="openRoom(item.room_id)">催缴 ›</button></view></view><AppButton v-if="hasMore" variant="secondary" :loading="loadingMore" @click="loadMore">{{ loadingMore ? '正在加载…' : '加载更多' }}</AppButton><text v-else class="arrears-list__end">已加载全部 {{ data.total }} 笔欠费账单</text></view>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.arrears-page { display: flex; flex-direction: column; gap: $spacing-2; padding-bottom: $spacing-3; }.arrears-summary { display: flex; padding: $spacing-1-5; align-items: flex-start; gap: $spacing-2; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }.arrears-summary__label, .arrears-summary__value { display: block; }.arrears-summary__label { color: $color-text-muted; font-size: $font-caption; }.arrears-summary__value { margin-top: 6rpx; color: $color-text-primary; font-size: $font-title-small; font-weight: 760; font-variant-numeric: tabular-nums; }.arrears-summary__value--danger, .arrears-item__value, .arrears-item__status { color: $color-error; }.arrears-item__status--unpaid { color: $color-text-secondary; }.arrears-summary__amount { margin-left: auto; text-align: right; }.arrears-summary__actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: $spacing-half; }.arrears-summary__actions .app-button { min-height: 76rpx; padding-right: $spacing-1; padding-left: $spacing-1; font-size: $font-small; }.arrears-list { display: flex; flex-direction: column; gap: $spacing-1; }.arrears-item { display: flex; min-width: 0; padding: $spacing-1-5; align-items: center; justify-content: space-between; gap: $spacing-1; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }.arrears-item__main { min-width: 0; flex: 1; }.arrears-item__room { display: block; overflow: hidden; color: $color-text-primary; font-size: $font-body; font-weight: 720; text-overflow: ellipsis; white-space: nowrap; }.arrears-item__meta { display: block; margin-top: 6rpx; color: $color-text-secondary; font-size: $font-caption; line-height: 34rpx; }.arrears-item__amount { flex: 0 0 auto; text-align: right; }.arrears-item__value { display: block; font-size: $font-body-large; font-weight: 760; }.arrears-item__status { display: block; margin-top: 6rpx; font-size: $font-caption; }.arrears-item__urge { display: inline-flex; height: 52rpx; margin-top: 10rpx; padding: 0 20rpx; font-size: 22rpx; }.arrears-item__urge::after { border: 0; }.arrears-list__end { display: block; padding: $spacing-half 0 $spacing-1; color: $color-text-muted; font-size: $font-caption; text-align: center; }
@media (max-width: 520px) { .arrears-summary { align-items: stretch; flex-direction: column; gap: $spacing-1; }.arrears-summary__amount { margin-left: 0; text-align: left; }.arrears-summary__actions { justify-content: flex-start; }.arrears-item { align-items: flex-start; }.arrears-item__room { white-space: normal; }.arrears-item__amount { padding-top: 4rpx; } }
</style>
