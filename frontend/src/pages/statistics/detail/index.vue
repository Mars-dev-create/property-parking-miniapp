<script setup lang="ts">
import { onLoad, onReachBottom } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppPage from "@/components/base/AppPage.vue";
import StatisticsTrendChart from "@/components/statistics/StatisticsTrendChart.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { createStatisticsExport, statisticsApi, toTrendChartModel, type ParkingStatisticsDetailData, type PropertyFeeStatisticsDetailData, type RoomStatisticsDetailData, type ShopFeeStatisticsDetailData, type ShopStatisticsDetailData, type StatisticsDashboardCard, type StatisticsDataType, type TrendChartModel, type UtilityStatisticsDetailData } from "@/services/statistics";
import { useScopeStore } from "@/stores/scope";

type DetailType = Exclude<StatisticsDataType, "all">;
type PageOptions = { type?: string; year?: string; month?: string; building_id?: string; parking_ledger_id?: string };
type DetailData = RoomStatisticsDetailData | PropertyFeeStatisticsDetailData | ShopStatisticsDetailData | ShopFeeStatisticsDetailData | ParkingStatisticsDetailData | UtilityStatisticsDetailData;

const scopeStore = useScopeStore();
const type = ref<DetailType>("shop");
const year = ref(new Date().getFullYear());
const month = ref(new Date().getMonth() + 1);
const buildingId = ref("");
const parkingLedgerId = ref("");
const page = ref(1);
const pageSize = 20;
const status = ref<"loading" | "ready" | "empty" | "error" | "no-permission">("loading");
const errorMessage = ref("");
const data = ref<DetailData | null>(null);
const summaryCard = ref<StatisticsDashboardCard | null>(null);
const trend = ref<TrendChartModel | null>(null);

const title = computed(() => ({ structure: "楼栋数据详情", property_fee: "物业费统计详情", shop: "商铺统计详情", shop_fee: "商铺缴费详情", parking: "车位统计详情", utilities: "水电费统计详情" }[type.value]));
const items = computed(() => data.value?.items ?? []);
const total = computed(() => data.value?.total ?? 0);
const hasMore = computed(() => page.value * pageSize < total.value);
const hasPrevious = computed(() => page.value > 1);

useProtectedPage({ onReady: loadPage });

function parseType(value: string | undefined): DetailType { return value === "structure" || value === "property_fee" || value === "shop" || value === "shop_fee" || value === "parking" || value === "utilities" ? value : "shop"; }
function filters() { return { ...(buildingId.value ? { buildingId: buildingId.value } : {}), ...(parkingLedgerId.value ? { parkingLedgerId: parkingLedgerId.value } : {}) }; }
async function loadSummary(): Promise<void> {
  summaryCard.value = null;
  trend.value = null;
  try {
    const dashboard = await statisticsApi.getDashboard({ year: year.value, month: month.value, data_type: type.value, building_id: buildingId.value || undefined, parking_ledger_id: parkingLedgerId.value || undefined });
    summaryCard.value = dashboard.cards[0] ?? null;
  } catch {
    // 明细请求仍可独立展示，摘要失败不阻断列表。
  }
  if (!["property_fee", "shop_fee", "utilities"].includes(type.value)) return;
  try { trend.value = toTrendChartModel(type.value, await statisticsApi.getTrend(type.value, year.value, filters())); } catch { trend.value = null; }
}
async function loadPage(nextPage = 1): Promise<void> {
  status.value = "loading";
  errorMessage.value = "";
  try {
    if (nextPage === 1) await loadSummary();
    let next: DetailData;
    if (type.value === "structure") next = await statisticsApi.getRoomDetails(nextPage, pageSize, filters());
    else if (type.value === "property_fee") next = await statisticsApi.getPropertyFeeDetails(year.value, month.value, nextPage, pageSize, filters());
    else if (type.value === "shop") next = await statisticsApi.getShopDetails(nextPage, pageSize, filters());
    else if (type.value === "shop_fee") next = await statisticsApi.getShopFeeDetails(year.value, month.value, nextPage, pageSize, filters());
    else if (type.value === "parking") next = await statisticsApi.getParkingDetails(nextPage, pageSize, filters());
    else next = await statisticsApi.getUtilityDetails(year.value, month.value, nextPage, pageSize, filters());
    data.value = next;
    page.value = nextPage;
    status.value = next.items.length ? "ready" : "empty";
    uni.setNavigationBarTitle({ title: title.value });
  } catch (error) {
    data.value = null;
    status.value = error instanceof ApiClientError && error.statusCode === 403 ? "no-permission" : "error";
    errorMessage.value = error instanceof ApiClientError || error instanceof Error ? error.message : "统计详情加载失败";
  }
}
function amount(value: unknown): string { return `¥${Number(value ?? 0).toFixed(2)}`; }
function statusLabel(value: string): string { return { paid: "已缴", unpaid: "待缴", overdue: "逾期", issued: "已出账", active: "使用中", leased: "已出租", vacant: "空置", occupied: "已占用", registered: "已登记" }[value] ?? value; }
function statusTone(value: string): string { return value === "overdue" || value === "unpaid" ? "detail-chip--danger" : value === "paid" || value === "active" || value === "leased" || value === "occupied" ? "detail-chip--success" : ""; }
function rowTitle(item: Record<string, unknown>): string { return String(item.display_name ?? item.room_name ?? item.shop_no ?? item.space_no ?? item.asset_name ?? "统计记录"); }
function rowSubtitle(item: Record<string, unknown>): string { return [item.building_name, item.unit_name, item.floor_no ? `${item.floor_no}层` : null].filter(Boolean).join(" · "); }
function rowKey(item: Record<string, unknown>): string { return String(item.bill_id ?? item.room_id ?? item.shop_id ?? item.record_id ?? item.space_no ?? `${item.building_name}-${item.unit_name ?? ""}-${item.room_no ?? item.display_name ?? item.shop_no ?? ""}`); }
function rowMeta(item: Record<string, unknown>): string {
  if ("customer_nature" in item) return `客户性质：${String(item.customer_nature || "未设置")} · 客户类型：${String(item.customer_type || "未设置")}`;
  if ("amount_payable" in item) return `应收 ${amount(item.amount_payable)} · 实收 ${amount(item.amount_paid)} · 欠费 ${amount(item.arrears_amount)}`;
  if ("operation_status" in item) return `${String(item.business_type || "未分类业态")} · ${statusLabel(String(item.operation_status))}`;
  if ("occupancy_status" in item) return `${String(item.space_type || "未分类车位")} · ${statusLabel(String(item.occupancy_status))}`;
  if ("utility_type" in item) return `${String(item.billing_month)}月 · ${item.utility_type === "water" ? "水费" : "电费"} · 应收 ${amount(item.amount_payable)}`;
  return "";
}
function rowStatus(item: Record<string, unknown>): string { return statusLabel(String(item.status ?? item.operation_status ?? item.occupancy_status ?? "")); }
function rowStatusTone(item: Record<string, unknown>): string { return statusTone(String(item.status ?? item.operation_status ?? item.occupancy_status ?? "")); }
function rowAmount(item: Record<string, unknown>): string { return amount(item.arrears_amount); }
function summaryText(card: StatisticsDashboardCard | null): { label: string; value: string; meta: string } {
  if (!card) return { label: "当前筛选范围", value: `${total.value} 条`, meta: "" };
  if (card.key === "structure") return { label: "授权户号", value: `${card.total_rooms} 户`, meta: `${card.total_buildings} 栋 · 已完善 ${card.completed_rooms} 户 · 未完善 ${card.uncompleted_rooms} 户` };
  if (card.key === "property_fee") return { label: "物业费已缴户数", value: `${card.paid_households} 户`, meta: `已出账 ${card.billed_households} 户 · 未缴 ${card.unpaid_households} 户 · 逾期 ${card.overdue_households} 户` };
  if (card.key === "shop") return { label: "当前商铺", value: `${card.total_count} 间`, meta: `已出租 ${card.leased_count} 间 · 出租率 ${Number(card.rate).toFixed(1)}%` };
  if (card.key === "shop_fee") return { label: "商铺逾期金额", value: amount(card.overdue_amount), meta: `已缴 ${card.paid_shops} 间 · 逾期 ${card.overdue_shops} 间` };
  if (card.key === "parking") return { label: "当前车位", value: `${card.total_count} 个`, meta: `已登记 ${card.registered_count} 个 · 登记率 ${Number(card.rate).toFixed(1)}%` };
  return { label: "水电应缴金额", value: amount(card.amount_payable), meta: `水费 ${amount(card.water_amount)} · 电费 ${amount(card.electricity_amount)}` };
}
const summary = computed(() => summaryText(summaryCard.value));
async function exportCurrent(): Promise<void> {
  const key = ({ structure: "rooms", property_fee: "property_fee_arrears", shop: "shops", shop_fee: "shop_fee_arrears", parking: "parking_spaces", utilities: "room_utilities" } as const)[type.value];
  const isMonthly = ["property_fee", "shop_fee", "utilities"].includes(type.value);
  try { await createStatisticsExport(key, filters(), isMonthly ? year.value : undefined, isMonthly ? month.value : undefined); uni.showToast({ title: "导出任务已创建", icon: "success" }); }
  catch (error) { uni.showToast({ title: error instanceof ApiClientError ? error.message : "导出失败", icon: "none" }); }
}
onLoad((options: PageOptions = {}) => { type.value = parseType(options.type); year.value = Number(options.year) || scopeStore.businessYear || new Date().getFullYear(); month.value = Math.min(12, Math.max(1, Number(options.month) || new Date().getMonth() + 1)); buildingId.value = options.building_id ?? ""; parkingLedgerId.value = options.parking_ledger_id ?? ""; });
onReachBottom(() => { if (hasMore.value && status.value !== "loading") void loadPage(page.value + 1); });
</script>

<template>
  <AppPage :show-scope-switcher="false" :show-scope-context="false" :title="title" :state="status === 'ready' ? null : status" :state-title="status === 'loading' ? '正在加载统计详情' : status === 'empty' ? '当前范围暂无明细' : status === 'no-permission' ? '无权查看统计详情' : '统计详情加载失败'" :state-description="errorMessage" :state-action-label="status === 'error' ? '重新加载' : ''" @state-action="loadPage(1)">
    <view class="detail-page">
      <view class="detail-toolbar"><view><text class="detail-toolbar__count">共 {{ total }} 条</text><text class="detail-toolbar__hint">{{ ["property_fee", "shop_fee", "utilities"].includes(type) ? `${year}年${month}月` : "当前实时明细" }}</text></view><AppButton variant="secondary" :block="false" @click="exportCurrent">导出 Excel</AppButton></view>
      <view class="detail-summary"><text class="detail-summary__label">{{ summary.label }}</text><text class="detail-summary__value">{{ summary.value }}</text><text v-if="summary.meta" class="detail-summary__meta">{{ summary.meta }}</text></view>
      <StatisticsTrendChart v-if="trend" :trends="trend" />
      <view v-if="items.length" class="detail-list"><view v-for="item in items" :key="rowKey(item)" class="detail-row"><view class="detail-row__main"><text class="detail-row__title">{{ rowTitle(item) }}</text><text class="detail-row__subtitle">{{ rowSubtitle(item) }}</text><text v-if="rowMeta(item)" class="detail-row__meta">{{ rowMeta(item) }}</text></view><view class="detail-row__side"><text v-if="rowStatus(item)" class="detail-chip" :class="rowStatusTone(item)">{{ rowStatus(item) }}</text><text v-if="rowMeta(item).includes('应收')" class="detail-row__amount">{{ rowAmount(item) }}</text></view></view></view>
      <view v-if="total" class="detail-pagination"><AppButton variant="secondary" :block="false" :disabled="!hasPrevious || status === 'loading'" @click="loadPage(page - 1)">上一页</AppButton><text>第 {{ page }} 页 · 共 {{ total }} 条</text><AppButton variant="secondary" :block="false" :disabled="!hasMore || status === 'loading'" @click="loadPage(page + 1)">下一页</AppButton></view>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.detail-page { display: flex; flex-direction: column; gap: $spacing-2; padding-bottom: $spacing-3; }.detail-toolbar { display: flex; min-height: $touch-min; align-items: center; justify-content: space-between; gap: $spacing-1; }.detail-toolbar__count, .detail-toolbar__hint { display: block; }.detail-toolbar__count { color: $color-text-primary; font-size: $font-body-large; font-weight: 720; }.detail-toolbar__hint { margin-top: 4rpx; color: $color-text-muted; font-size: $font-caption; }.detail-summary { padding: $spacing-1-5; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }.detail-summary__label, .detail-summary__value, .detail-summary__meta { display: block; }.detail-summary__label, .detail-summary__meta { color: $color-text-muted; font-size: $font-small; }.detail-summary__value { margin: 6rpx 0; color: $color-text-primary; font-size: $font-title; font-weight: 760; font-variant-numeric: tabular-nums; }.detail-list { display: flex; flex-direction: column; gap: $spacing-1; }.detail-row { display: flex; min-width: 0; padding: $spacing-1-5; align-items: center; justify-content: space-between; gap: $spacing-1; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }.detail-row__main { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: 6rpx; }.detail-row__title { color: $color-text-primary; font-size: $font-body-large; font-weight: 720; overflow-wrap: anywhere; }.detail-row__subtitle, .detail-row__meta { color: $color-text-secondary; font-size: $font-small; line-height: 34rpx; }.detail-row__meta { color: $color-text-muted; font-size: $font-caption; }.detail-row__side { display: flex; flex: 0 0 auto; flex-direction: column; align-items: flex-end; gap: 6rpx; }.detail-row__amount { color: $color-error; font-size: $font-small; font-weight: 700; }.detail-chip { padding: 4rpx 10rpx; color: $color-primary-text; background: $color-primary-soft; border-radius: $radius-pill; font-size: 20rpx; }.detail-chip--danger { color: $color-error; background: $color-error-soft; }.detail-chip--success { color: $color-success; background: $color-success-soft; }.detail-pagination { display: flex; align-items: center; justify-content: space-between; gap: $spacing-half; color: $color-text-muted; font-size: $font-caption; }.detail-pagination .app-button { min-height: 76rpx; padding-right: $spacing-1; padding-left: $spacing-1; font-size: $font-small; }
@media (max-width: 440px) { .detail-row { align-items: flex-start; }.detail-row__side { align-items: flex-end; }.detail-pagination text { display: none; } }
</style>
