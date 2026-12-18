<script setup lang="ts">
import { computed, ref } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { onHide, onUnload } from "@dcloudio/uni-app";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppPage from "@/components/base/AppPage.vue";
import StatisticsFilterPanel from "@/components/statistics/StatisticsFilterPanel.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { appConfig } from "@/config/env";
import { getPreviewStatisticsDashboard, getPreviewStatisticsFilterOptions, shouldUsePreviewData } from "@/preview/demo-data";
import {
  statisticsApi,
  type StatisticsDashboard,
  type StatisticsDashboardCard,
  type StatisticsDataType,
  type StatisticsFilterOptions,
  type StatisticsFilters,
} from "@/services/statistics";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";
import {
  getStatisticsModuleConfig,
  statisticsDetailRoute,
  type StatisticsModuleCardSpec,
  type StatisticsModuleCardType,
  type StatisticsOverviewModule,
  statisticsModuleCardIsLocked,
} from "@/pages/statistics/module-model";

type PageStatus = "loading" | "ready" | "empty" | "error" | "no-permission";

const props = defineProps<{ module: StatisticsOverviewModule }>();
const scopeStore = useScopeStore();
const sessionStore = useSessionStore();
const config = computed(() => getStatisticsModuleConfig(props.module));
const previewMode = computed(() => shouldUsePreviewData({
  developmentPreview: sessionStore.developmentPreview,
  authenticated: sessionStore.isAuthenticated,
  guestBrowseEnabled: appConfig.guestBrowseEnabled,
}));
const currentYear = scopeStore.businessYear || new Date().getFullYear();
const filters = ref<StatisticsFilters>({ year: currentYear, month: new Date().getMonth() + 1, data_type: "all" });
const filterOptions = ref<StatisticsFilterOptions>({
  years: [currentYear],
  buildings: [],
  parking_ledgers: [],
  data_types: ["all", "structure", "property_fee", "shop", "shop_fee", "parking", "utilities"],
  available_export_keys: [],
});
const dashboard = ref<StatisticsDashboard | null>(null);
const status = ref<PageStatus>("loading");
const errorMessage = ref("");
const filterLoading = ref(false);
let initialized = false;
let loadGeneration = 0;

if (previewMode.value) filterOptions.value = getPreviewStatisticsFilterOptions(currentYear);

const visibleSpecs = computed(() => {
  if (filters.value.data_type === "all") return config.value.cards;
  return config.value.cards.filter((spec) => spec.type === filters.value.data_type);
});
const visibleCards = computed(() => visibleSpecs.value.map((spec) => ({
  spec,
  card: dashboard.value?.cards.find((item) => item.key === spec.type) ?? null,
  locked: statisticsModuleCardIsLocked(dashboard.value?.cards.find((item) => item.key === spec.type)),
})));

useProtectedPage({ onReady: initialize });
onLoad((options: { year?: string; month?: string; building_id?: string; parking_ledger_id?: string } = {}) => {
  const year = Number(options.year);
  const month = Number(options.month);
  filters.value = {
    ...filters.value,
    ...(Number.isInteger(year) && year >= 2000 ? { year } : {}),
    ...(Number.isInteger(month) && month >= 1 && month <= 12 ? { month } : {}),
    building_id: options.building_id || undefined,
    parking_ledger_id: options.parking_ledger_id || undefined,
  };
});
onHide(() => { loadGeneration += 1; });
onUnload(() => { loadGeneration += 1; });

async function initialize(): Promise<void> {
  if (initialized) {
    await loadDashboard();
    return;
  }
  initialized = true;
  status.value = "loading";
  errorMessage.value = "";
  if (!previewMode.value) await loadFilterOptions();
  await loadDashboard();
}

async function loadFilterOptions(): Promise<void> {
  filterLoading.value = true;
  try {
    const options = await statisticsApi.getFilterOptions();
    filterOptions.value = options;
    if (!options.years.includes(filters.value.year) && options.years[0] !== undefined) {
      filters.value = { ...filters.value, year: options.years[0] };
    }
  } catch (error) {
    filterOptions.value = { ...filterOptions.value, years: [filters.value.year] };
    if (error instanceof ApiClientError && error.statusCode === 403) {
      errorMessage.value = "当前账号无权读取统计筛选条件";
    }
  } finally {
    filterLoading.value = false;
  }
}

async function loadDashboard(): Promise<void> {
  const generation = ++loadGeneration;
  status.value = "loading";
  errorMessage.value = "";
  try {
    const next = previewMode.value
      ? getPreviewStatisticsDashboard(filters.value.year)
      : await statisticsApi.getDashboard(filters.value);
    if (generation !== loadGeneration) return;
    dashboard.value = next;
    status.value = visibleSpecs.value.length ? "ready" : "empty";
  } catch (error) {
    if (generation !== loadGeneration) return;
    if (error instanceof ApiClientError && error.statusCode === 403) {
      dashboard.value = null;
      status.value = "ready";
      errorMessage.value = "";
      return;
    }
    dashboard.value = null;
    status.value = "error";
    errorMessage.value = error instanceof ApiClientError || error instanceof Error ? error.message : "统计模块加载失败";
  }
}

function applyFilters(change: Partial<StatisticsFilters>): void {
  filters.value = { ...filters.value, ...change };
  void loadDashboard();
}

function formatAmount(value: string | number): string {
  return Number(value).toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function cardLabel(card: StatisticsDashboardCard): string {
  return {
    structure: "授权范围户号",
    property_fee: "已缴户数",
    shop: "当前商铺数",
    shop_fee: "已缴商铺",
    parking: "当前车位数",
    utilities: "水电应缴金额",
  }[card.key];
}

function cardValue(card: StatisticsDashboardCard): string {
  if (card.key === "structure") return `${card.total_rooms} 户`;
  if (card.key === "property_fee") return `${card.paid_households} 户`;
  if (card.key === "shop") return `${card.total_count} 间`;
  if (card.key === "shop_fee") return `${card.paid_shops} 间`;
  if (card.key === "parking") return `${card.total_count} 个`;
  return `¥${formatAmount(card.amount_payable)}`;
}

function cardMetrics(card: StatisticsDashboardCard): readonly { label: string; value: string; danger?: boolean }[] {
  if (card.key === "structure") return [
    { label: "楼栋", value: `${card.total_buildings} 栋` },
    { label: "已完善", value: `${card.completed_rooms} 户` },
    { label: "未完善", value: `${card.uncompleted_rooms} 户` },
  ];
  if (card.key === "property_fee") return [
    { label: "已出账", value: `${card.billed_households} 户` },
    { label: "未缴", value: `${card.unpaid_households} 户` },
    { label: "逾期", value: `${card.overdue_households} 户`, danger: true },
  ];
  if (card.key === "shop") return [
    { label: "已出租", value: `${card.leased_count} 间` },
    { label: "出租率", value: `${Number(card.rate).toFixed(1)}%` },
  ];
  if (card.key === "shop_fee") return [
    { label: "已缴", value: `${card.paid_shops} 间` },
    { label: "未缴", value: `${card.unpaid_shops} 间` },
    { label: "逾期", value: `${card.overdue_shops} 间`, danger: true },
  ];
  if (card.key === "parking") return [
    { label: "已登记", value: `${card.registered_count} 个` },
    { label: "登记率", value: `${Number(card.rate).toFixed(1)}%` },
  ];
  return [
    { label: "已缴金额", value: `¥${formatAmount(card.amount_paid)}` },
    { label: "欠费金额", value: `¥${formatAmount(card.arrears_amount)}`, danger: true },
    { label: "逾期记录", value: `${card.overdue_records} 笔`, danger: true },
  ];
}

function scopeNotice(type: StatisticsModuleCardType): string {
  const notices: string[] = [];
  if (filters.value.parking_ledger_id && ["structure", "property_fee", "shop", "shop_fee"].includes(type)) notices.push("车库条件不适用");
  if (filters.value.building_id && type === "parking") notices.push("楼栋条件不适用");
  return notices.join(" · ");
}

function openCard(spec: StatisticsModuleCardSpec, card: StatisticsDashboardCard | null): void {
  if (!card) {
    uni.showToast({ title: "请升级套餐", icon: "none" });
    return;
  }
  if (previewMode.value) {
    uni.showToast({ title: "演示模式仅展示统计卡片", icon: "none" });
    return;
  }
  uni.navigateTo({ url: statisticsDetailRoute({
    type: spec.type,
    year: filters.value.year,
    ...(filters.value.month ? { month: filters.value.month } : {}),
    ...(filters.value.building_id ? { buildingId: filters.value.building_id } : {}),
    ...(filters.value.parking_ledger_id ? { parkingLedgerId: filters.value.parking_ledger_id } : {}),
  }) });
}
</script>

<template>
  <AppPage
    :show-scope-switcher="false"
    :show-scope-context="false"
    :title="config.title"
    :state="status === 'ready' || status === 'empty' ? null : status"
    :state-title="status === 'loading' ? '正在加载统计模块' : status === 'no-permission' ? '无权查看统计模块' : '统计模块加载失败'"
    :state-description="errorMessage"
    :state-action-label="status === 'error' ? '重新加载' : ''"
    @state-action="loadDashboard"
  >
    <view class="module-page">
      <StatisticsFilterPanel :filters="filters" :options="filterOptions" :loading="status === 'loading' || filterLoading" @change="applyFilters" />
      <view v-if="visibleCards.length" class="module-card-grid">
        <button
          v-for="item in visibleCards"
          :key="item.spec.type"
          class="module-card"
          :class="{ 'module-card--locked': item.locked }"
          :data-testid="`statistics-module-card-${item.spec.type}`"
          hover-class="module-card--pressed"
          @click="openCard(item.spec, item.card)"
        >
          <view class="module-card__header">
            <view class="module-card__icon" :class="`module-card__icon--${item.spec.tone}`">{{ item.spec.icon }}</view>
            <text class="module-card__title">{{ item.spec.title }}</text>
            <text class="module-card__chevron">›</text>
          </view>
          <template v-if="item.card">
            <text class="module-card__label">{{ cardLabel(item.card) }}</text>
            <text class="module-card__value">{{ cardValue(item.card) }}</text>
            <text v-if="scopeNotice(item.spec.type)" class="module-card__scope">{{ scopeNotice(item.spec.type) }}</text>
            <view class="module-card__metrics">
              <view v-for="metric in cardMetrics(item.card)" :key="metric.label" class="module-card__metric">
                <text>{{ metric.label }}</text>
                <text :class="{ 'module-card__metric--danger': metric.danger }">{{ metric.value }}</text>
              </view>
            </view>
          </template>
          <template v-else>
            <text class="module-card__locked-title">当前套餐暂未开通</text>
            <text class="module-card__locked-copy">点击查看升级提示</text>
          </template>
        </button>
      </view>
      <view v-else class="module-empty">当前数据类型不适用于此模块</view>
      <AppButton v-if="previewMode" variant="ghost" :block="false" disabled>演示数据仅用于页面预览</AppButton>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.module-page { display: flex; flex-direction: column; gap: $spacing-2; padding-bottom: $spacing-3; }
.module-card-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-1; }
.module-card { display: flex; min-width: 0; min-height: 288rpx; margin: 0; padding: $spacing-1-5; flex-direction: column; align-items: stretch; text-align: left; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; transition: transform $transition-fast, border-color $transition-fast; }
.module-card::after { border: 0; }
.module-card--pressed { transform: translateY(2rpx); border-color: $color-primary-border; }
.module-card--locked { background: $color-surface-subtle; border-style: dashed; }
.module-card__header { display: flex; min-width: 0; align-items: center; gap: $spacing-half; }
.module-card__icon { display: flex; width: 40rpx; height: 40rpx; flex: 0 0 40rpx; align-items: center; justify-content: center; border-radius: $radius-sm; font-size: 21rpx; font-weight: 760; }
.module-card__icon--structure, .module-card__icon--utilities { color: $color-info; background: $color-info-soft; }
.module-card__icon--property_fee { color: $color-warning; background: $color-warning-soft; }
.module-card__icon--shop { color: $color-success; background: $color-success-soft; }
.module-card__icon--shop_fee { color: $color-membership-strong; background: $color-membership-soft; }
.module-card__icon--parking { color: $color-primary-text; background: $color-primary-soft; }
.module-card__title { overflow: hidden; flex: 1; color: $color-text-primary; font-size: $font-small; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.module-card__chevron { color: $color-text-muted; font-size: 34rpx; line-height: 1; }
.module-card__label, .module-card__value, .module-card__locked-title, .module-card__locked-copy { display: block; }
.module-card__label { margin-top: $spacing-1-5; color: $color-text-muted; font-size: 20rpx; }
.module-card__value { overflow: hidden; margin-top: 6rpx; color: $color-text-primary; font-size: $font-title-small; font-weight: 760; font-variant-numeric: tabular-nums; text-overflow: ellipsis; white-space: nowrap; }
.module-card__scope { display: block; margin-top: 6rpx; color: $color-warning; font-size: 18rpx; }
.module-card__metrics { display: flex; margin-top: $spacing-1-5; padding-top: $spacing-1; flex-direction: column; gap: 8rpx; border-top: 2rpx solid $color-border-subtle; }
.module-card__metric { display: flex; justify-content: space-between; gap: $spacing-half; color: $color-text-muted; font-size: 20rpx; }
.module-card__metric text:last-child { overflow: hidden; color: $color-text-secondary; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.module-card__metric--danger { color: $color-error !important; }
.module-card__locked-title { margin-top: $spacing-2; color: $color-text-secondary; font-size: $font-body; font-weight: 700; }
.module-card__locked-copy { margin-top: $spacing-half; color: $color-membership-strong; font-size: $font-caption; }
.module-empty { padding: $spacing-3 $spacing-1-5; color: $color-text-muted; font-size: $font-small; text-align: center; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }
@media (max-width: 440px) { .module-card-grid { grid-template-columns: 1fr; } }
@media (min-width: 760px) { .module-card-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
</style>
