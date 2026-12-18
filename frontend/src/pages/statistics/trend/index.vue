<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFilterStatusBar from "@/components/base/AppFilterStatusBar.vue";
import AppPage from "@/components/base/AppPage.vue";
import StatisticsFilterPanel from "@/components/statistics/StatisticsFilterPanel.vue";
import StatisticsTrendChart from "@/components/statistics/StatisticsTrendChart.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { statisticsApi, toTrendChartModel, type StatisticsFilterOptions, type StatisticsFilters, type StatisticsTrendType, type TrendChartModel } from "@/services/statistics";
import { useScopeStore } from "@/stores/scope";
import { useStatisticsStore } from "@/stores/statistics";

const scopeStore = useScopeStore();
const statisticsStore = useStatisticsStore();
const year = ref(new Date().getFullYear());
const type = ref<StatisticsTrendType>("utilities");
const buildingId = ref("");
const parkingLedgerId = ref("");
const trend = ref<TrendChartModel | null>(null);
const status = ref<"loading" | "ready" | "empty" | "error" | "no-permission">("loading");
const errorMessage = ref("");
const options: readonly { value: StatisticsTrendType; label: string }[] = [
  { value: "structure", label: "楼栋数据" }, { value: "property_fee", label: "物业费" }, { value: "shop", label: "商铺数据" }, { value: "shop_fee", label: "商铺缴费" }, { value: "parking", label: "车位统计" }, { value: "utilities", label: "水电费" },
];
const optionIndex = computed(() => Math.max(0, options.findIndex((item) => item.value === type.value)));
const periodMode = ref<"month" | "year">("month");
const yearSummary = computed(() => {
  const model = trend.value;
  if (!model) return [];
  return model.series.map((series) => {
    const values = model.items.map((item) => Number(item.values[series.key] ?? 0));
    const active = values.filter((value) => value > 0);
    const total = active.reduce((sum, value) => sum + value, 0);
    const peak = values.length ? Math.max(...values) : 0;
    const peakMonth = values.indexOf(peak) + 1;
    return { key: series.key, label: series.label, total, average: active.length ? total / active.length : 0, peak, peakMonth };
  });
});
const filterOptions = computed<StatisticsFilterOptions>(() => statisticsStore.filterOptions ?? { years: [year.value], buildings: [], parking_ledgers: [], data_types: ["all", "structure", "property_fee", "shop", "shop_fee", "parking", "utilities"], available_export_keys: [] });
const filters = computed<StatisticsFilters>(() => ({ year: year.value, data_type: type.value, building_id: buildingId.value || undefined, parking_ledger_id: parkingLedgerId.value || undefined }));
const hasActiveScopeFilters = computed(() => Boolean(buildingId.value || parkingLedgerId.value));
const activeFilterSummary = computed(() => {
  const parts: string[] = [];
  const building = filterOptions.value.buildings.find(
    (item) => item.id === buildingId.value,
  )?.label;
  if (building && buildingId.value) parts.push(`楼栋：${building}`);
  const ledger = filterOptions.value.parking_ledgers.find(
    (item) => item.id === parkingLedgerId.value,
  )?.label;
  if (ledger && parkingLedgerId.value) parts.push(`车库：${ledger}`);
  return parts.join(" · ");
});

useProtectedPage({ onReady: initialize });

async function initialize(): Promise<void> {
  try {
    if (!statisticsStore.filterOptions) await statisticsStore.loadFilterOptions();
    await load();
  } catch (error) {
    status.value = error instanceof ApiClientError && error.statusCode === 403 ? "no-permission" : "error";
    errorMessage.value = error instanceof ApiClientError || error instanceof Error ? error.message : "趋势加载失败";
  }
}
async function load(): Promise<void> {
  status.value = "loading";
  errorMessage.value = "";
  try {
    const response = await statisticsApi.getTrend(type.value, year.value, { buildingId: buildingId.value || undefined, parkingLedgerId: parkingLedgerId.value || undefined });
    trend.value = toTrendChartModel(type.value, response);
    status.value = trend.value.has_data ? "ready" : "empty";
  } catch (error) {
    trend.value = null;
    status.value = error instanceof ApiClientError && error.statusCode === 403 ? "no-permission" : "error";
    errorMessage.value = error instanceof ApiClientError || error instanceof Error ? error.message : "趋势加载失败";
  }
}
function changeType(event: { detail: { value: number | string } }): void { const next = options[Number(event.detail.value)]; if (next) { type.value = next.value; void load(); } }
function applyFilters(change: Partial<StatisticsFilters>): void {
  if (change.year !== undefined) year.value = change.year;
  if (change.building_id !== undefined) buildingId.value = change.building_id ?? "";
  if (change.parking_ledger_id !== undefined) parkingLedgerId.value = change.parking_ledger_id ?? "";
  if (change.data_type && change.data_type !== "all") type.value = change.data_type as StatisticsTrendType;
  void load();
}
function clearScopeFilters(): void {
  buildingId.value = "";
  parkingLedgerId.value = "";
  statisticsStore.filters = {
    ...statisticsStore.filters,
    building_id: undefined,
    parking_ledger_id: undefined,
  };
  void load();
}
onLoad((options: { year?: string; type?: string; building_id?: string; parking_ledger_id?: string } = {}) => { year.value = Number(options.year) || scopeStore.businessYear || new Date().getFullYear(); buildingId.value = options.building_id ?? ""; parkingLedgerId.value = options.parking_ledger_id ?? ""; const candidate = options.type as StatisticsTrendType; if (["structure", "property_fee", "shop", "shop_fee", "parking", "utilities"].includes(candidate)) type.value = candidate; statisticsStore.filters = { ...statisticsStore.filters, year: year.value, data_type: type.value, building_id: buildingId.value || undefined, parking_ledger_id: parkingLedgerId.value || undefined }; });
</script>

<template>
  <AppPage :show-scope-switcher="false" :show-scope-context="false" :state="status === 'ready' || (status === 'empty' && hasActiveScopeFilters) ? null : status" :state-title="status === 'loading' ? '正在加载趋势' : status === 'empty' ? '当前范围暂无趋势数据' : status === 'no-permission' ? '无权查看趋势' : '趋势加载失败'" :state-description="errorMessage" :hide-state-description="status === 'empty'" :state-action-label="status === 'error' ? '重新加载' : ''" @state-action="load">
    <view class="trend-page">
      <StatisticsFilterPanel :filters="filters" :options="filterOptions" :loading="status === 'loading'" @change="applyFilters" />
      <AppFilterStatusBar
        v-if="status === 'empty' && hasActiveScopeFilters"
        class="trend-filter-status"
        :summary="activeFilterSummary"
        @clear="clearScopeFilters"
      />
      <view class="trend-selector section-card"><view class="section-heading"><view><text class="section-title">趋势类型</text><text class="section-caption">{{ year }} 年{{ periodMode === 'year' ? '全年汇总' : '月度快照' }}</text></view><AppButton variant="ghost" :block="false" :loading="status === 'loading'" @click="load">刷新</AppButton></view><picker mode="selector" :range="options" range-key="label" :value="optionIndex" :disabled="status === 'loading'" @change="changeType"><view class="trend-picker"><text>{{ options[optionIndex]?.label }}</text><text>⌄</text></view></picker><view class="period-switch" data-testid="trend-period-switch"><button v-for="option in [{ key: 'month', label: '按月' }, { key: 'year', label: '按年' }]" :key="option.key" class="period-switch__option" :class="{ 'period-switch__option--active': periodMode === option.key }" @click="periodMode = option.key as 'month' | 'year'">{{ option.label }}</button></view></view>
      <StatisticsTrendChart v-if="trend" :trends="trend" />
      <view v-if="status === 'empty' && hasActiveScopeFilters" class="trend-empty">
        当前筛选范围暂无趋势数据。
      </view>
      <view v-if="yearSummary.length" class="trend-summary" data-testid="trend-key-numbers">
        <view v-for="item in yearSummary" :key="item.key" class="trend-summary__cell">
          <text class="trend-summary__label">{{ item.label }}</text>
          <text class="trend-summary__value">合计 {{ item.total }}</text>
          <text class="trend-summary__meta">月均 {{ item.average.toFixed(1) }} · 峰值 {{ item.peakMonth }}月 {{ item.peak }}</text>
        </view>
      </view>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.trend-page { display: flex; flex-direction: column; gap: $spacing-2; padding-bottom: $spacing-3; }.trend-empty { padding: $spacing-3 0; color: $color-text-secondary; font-size: $font-small; text-align: center; }.section-card { padding: $spacing-1-5; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }.section-heading { display: flex; align-items: center; justify-content: space-between; gap: $spacing-1; }.section-title { display: block; color: $color-text-primary; font-size: $font-body-large; font-weight: 750; }.section-caption { display: block; margin-top: 6rpx; color: $color-text-muted; font-size: $font-caption; }.trend-picker { display: flex; min-height: $touch-min; margin-top: $spacing-1; padding: 0 $spacing-1-5; align-items: center; justify-content: space-between; color: $color-text-primary; background: $color-surface-subtle; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; font-size: $font-body; }.period-switch { display: flex; margin-top: $spacing-1; padding: 4rpx; background: $color-surface-subtle; border-radius: $radius-pill; }.period-switch__option { flex: 1; min-height: 56rpx; margin: 0; padding: 0 $spacing-1; color: $color-text-secondary; font-size: $font-caption; font-weight: 700; background: transparent; border: 0; border-radius: $radius-pill; }.period-switch__option::after { border: 0; }.period-switch__option--active { color: $color-text-primary; background: $color-surface; box-shadow: 0 2rpx 8rpx rgb(0 0 0 / 8%); }.trend-summary { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-1; }.trend-summary__cell { display: flex; padding: $spacing-1-5; flex-direction: column; gap: 4rpx; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }.trend-summary__label { color: $color-text-secondary; font-size: $font-caption; }.trend-summary__value { color: $color-text-primary; font-size: 30rpx; font-weight: 800; font-variant-numeric: tabular-nums; }.trend-summary__meta { color: $color-text-muted; font-size: $font-caption; font-variant-numeric: tabular-nums; }
</style>
