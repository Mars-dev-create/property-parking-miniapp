<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { onShareAppMessage, onShow } from "@dcloudio/uni-app";
import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { appConfig } from "@/config/env";
import { usePullDownRefresh } from "@/composables/usePullDownRefresh";
import { getNativeNavigationStyle } from "@/services/navigation-layout";
import { getPreviewStatisticsArrears, getPreviewStatisticsDashboard, getPreviewStatisticsFilterOptions, shouldUsePreviewData } from "@/preview/demo-data";
import { createExport, getExportCatalog, type ExportCatalogData, type ExportJobData, type WorkbookSheetType } from "@/services/exports";
import { statisticsApi, type PropertyFeeArrearsItem, type RoomStatisticsDetailItem, type StatisticsDashboardCard, type StatisticsFilterOptions, type StatisticsFilters } from "@/services/statistics";
import { getStatisticsModuleConfig, statisticsArrearsRoute, statisticsModuleRoute, statisticsRoomFeaturesRoute, type StatisticsOverviewModule } from "@/pages/statistics/module-model";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";
import { useStatisticsStore } from "@/stores/statistics";
import { buildPaymentArrearsRoomGroups, buildResidenceRemarkSearchItems, buildStatisticsPaymentAnalysis, defaultPaymentArrearsExpandedKey, normalizeResidenceRemarkKeyword, STATISTICS_HOMEPAGE_ARREARS_PAGE_SIZE, STATISTICS_HOMEPAGE_REMARK_SEARCH_PAGE_SIZE, type PaymentArrearsRoomGroupKey, type ResidenceRemarkSearchItem } from "@/pages/statistics/model";

type PageStatus = "loading" | "ready" | "error" | "no-permission";
const scopeStore = useScopeStore();
const sessionStore = useSessionStore();
const statisticsStore = useStatisticsStore();

// 微信右上角转发：统计页按当前业务年度分享，接收方打开后按自己的权限加载。
onShareAppMessage(() => ({
  title: `${scopeStore.displayCommunityName || "物业管理助手"} · ${currentYear.value} 年统计`,
  path: "/pages/statistics/index",
}));
const nativeNavigationStyle = getNativeNavigationStyle();
const status = ref<PageStatus>("loading");
const errorMessage = ref("");
const exportCatalog = ref<ExportCatalogData | null>(null);
const exportMenuOpen = ref(false);
const exportLoading = ref(false);
const exportJobs = ref<ExportJobData[]>([]);
const selectedExportTypes = ref<WorkbookSheetType[]>([]);
const monthOptions = Array.from({ length: 12 }, (_, index) => `${index + 1}月`);

const previewMode = computed(() => shouldUsePreviewData({
  developmentPreview: sessionStore.developmentPreview,
  authenticated: sessionStore.isAuthenticated,
  guestBrowseEnabled: appConfig.guestBrowseEnabled,
}));
const currentYear = computed(() => scopeStore.businessYear || new Date().getFullYear());
const currentMonth = ref(new Date().getMonth() + 1);
const scopeOpen = ref(false);
const homeView = ref<"overview" | "detail">("overview");
const filters = computed<StatisticsFilters>(() => statisticsStore.filters);
const filterOptions = computed<StatisticsFilterOptions>(() => statisticsStore.filterOptions ?? {
  years: [currentYear.value],
  buildings: [],
  parking_ledgers: [],
  data_types: ["all", "structure", "property_fee", "shop", "shop_fee", "parking", "utilities"],
  available_export_keys: [],
});
const modules = computed(() => (Object.keys({
  building_utilities: true,
  property_fee: true,
  parking: true,
  shop: true,
}) as StatisticsOverviewModule[]).map((key) => getStatisticsModuleConfig(key)));
const availableModules = computed(() => modules.value.filter((module) => {
  const types = new Set(filterOptions.value.data_types);
  return module.cards.some((card) => types.has(card.type));
}));
const buildingOptions = computed(() => [{ id: "", label: "全部楼栋" }, ...filterOptions.value.buildings]);
const selectedBuildingLabel = computed(() => buildingOptions.value.find((item) => item.id === (filters.value.building_id ?? ""))?.label ?? "全部楼栋");
const buildingPickerIndex = computed(() => Math.max(0, buildingOptions.value.findIndex((item) => item.id === (filters.value.building_id ?? ""))));
const exportItems = computed(() => (exportCatalog.value?.types ?? []).filter((item) => item.available));
const propertyFeeCard = computed(() => statisticsStore.dashboard?.cards.find((card): card is Extract<StatisticsDashboardCard, { key: "property_fee" }> => card.key === "property_fee") ?? null);
const shopCard = computed(() => statisticsStore.dashboard?.cards.find((card): card is Extract<StatisticsDashboardCard, { key: "shop" }> => card.key === "shop") ?? null);
const structureCard = computed(() => statisticsStore.dashboard?.cards.find((card): card is Extract<StatisticsDashboardCard, { key: "structure" }> => card.key === "structure") ?? null);
const paymentAnalysis = computed(() => {
  const card = propertyFeeCard.value;
  if (!card) return null;
  return buildStatisticsPaymentAnalysis({
    billedHouseholds: card.billed_households,
    paidHouseholds: card.paid_households,
    unpaidHouseholds: card.unpaid_households,
    overdueHouseholds: card.overdue_households,
  });
});
const paymentBarSegments = computed(() => {
  const analysis = paymentAnalysis.value;
  if (!analysis) return [];
  const items = [
    { key: "paid" as const, value: analysis.paidHouseholds, color: "#13783a" },
    // 后端的 unpaid 已包含 overdue；条带要三段相加等于已出账，必须用剔除逾期后的正常未缴。
    { key: "unpaid" as const, value: analysis.normalHouseholds, color: "#c9c3be" },
    { key: "overdue" as const, value: analysis.overdueHouseholds, color: "#c9363d" },
  ];
  const total = items.reduce((sum, item) => sum + item.value, 0);
  if (!total) {
    return items.map((item) => ({ ...item, flexGrow: item.key === "unpaid" ? 1 : 0 }));
  }
  return items.map((item) => ({ ...item, flexGrow: item.value }));
});
const paymentLegend = computed(() => {
  const analysis = paymentAnalysis.value;
  if (!analysis) return [];
  return [
    { key: "paid" as const, label: "已缴", value: analysis.paidHouseholds, color: "#13783a" },
    { key: "unpaid" as const, label: "未缴", value: analysis.normalHouseholds, color: "#c9c3be" },
    { key: "overdue" as const, label: "逾期", value: analysis.overdueHouseholds, color: "#c9363d" },
  ];
});
const hasBilledHouseholds = computed(() => (paymentAnalysis.value?.totalHouseholds ?? 0) > 0);
const arrearsItems = ref<readonly PropertyFeeArrearsItem[]>([]);
const expandedArrearsKey = ref<PaymentArrearsRoomGroupKey | null>(null);
const arrearsGroups = computed(() => buildPaymentArrearsRoomGroups(arrearsItems.value));
function formatArrearsMonths(value: number): string {
  return `${Math.max(1, value)}个月`;
}
function arrearsFilters() {
  return {
    ...(filters.value.building_id ? { buildingId: filters.value.building_id } : {}),
    month: currentMonth.value,
  };
}
async function loadArrearsRooms(): Promise<void> {
  if (previewMode.value) {
    arrearsItems.value = getPreviewStatisticsArrears(filters.value.year).items;
    expandedArrearsKey.value = defaultPaymentArrearsExpandedKey(buildPaymentArrearsRoomGroups(arrearsItems.value));
    return;
  }
  try {
    const year = filters.value.year;
    const scope = arrearsFilters();
    const first = await statisticsApi.getArrears(year, 1, STATISTICS_HOMEPAGE_ARREARS_PAGE_SIZE, scope);
    const items = [...first.items];
    let page = 1;
    while (items.length < first.total && page < 10) {
      page += 1;
      const next = await statisticsApi.getArrears(year, page, STATISTICS_HOMEPAGE_ARREARS_PAGE_SIZE, scope);
      if (!next.items.length) break;
      items.push(...next.items);
    }
    arrearsItems.value = items;
    expandedArrearsKey.value = defaultPaymentArrearsExpandedKey(buildPaymentArrearsRoomGroups(items));
  } catch {
    arrearsItems.value = [];
    expandedArrearsKey.value = null;
  }
}
function toggleArrearsGroup(key: PaymentArrearsRoomGroupKey): void {
  expandedArrearsKey.value = expandedArrearsKey.value === key ? null : key;
}
function openArrearsRoom(roomId: string): void {
  uni.navigateTo({ url: `/pages/building-extra/room/index?room_id=${encodeURIComponent(roomId)}` });
}
function selectPaymentLegend(key: "paid" | "unpaid" | "overdue"): void {
  if (key === "paid") return;
  if (arrearsGroups.value.some((group) => group.key === key)) {
    homeView.value = "detail";
    toggleArrearsGroup(key);
  }
}
const residenceTotal = computed(() => structureCard.value?.total_rooms ?? 0);
const residenceLegend = computed(() => {
  const card = structureCard.value;
  if (!card) return [];
  const total = card.total_rooms;
  return [
    { key: "bound" as const, label: "已绑定住户", value: card.completed_rooms, color: "#13783a", percent: total ? formatPercent(card.completed_rooms / total * 100) : "—" },
    { key: "unbound" as const, label: "未绑定住户", value: card.uncompleted_rooms, color: "#c9c3be", percent: total ? formatPercent(card.uncompleted_rooms / total * 100) : "—" },
  ];
});
const residenceStackSegments = computed(() => residenceLegend.value.map((item) => ({ ...item, flexGrow: item.value })));
const overviewMetrics = computed(() => [
  { value: structureCard.value ? String(structureCard.value.total_rooms) : "—", label: "总户数", tone: "ink" },
  { value: shopCard.value ? formatPercent(Number(shopCard.value.rate)) : "—", label: "出租率", tone: "info" },
  { value: propertyFeeCard.value && propertyFeeCard.value.billed_households ? formatPercent(propertyFeeCard.value.paid_households / propertyFeeCard.value.billed_households * 100) : "—", label: "收缴率", tone: "success" },
  { value: structureCard.value && structureCard.value.total_rooms ? formatPercent(structureCard.value.completed_rooms / structureCard.value.total_rooms * 100) : "—", label: "入住率", tone: "primary" },
]);
function formatPercent(value: number): string {
  const rounded = Math.round(value * 10) / 10;
  return Number.isInteger(rounded) ? `${rounded}%` : `${rounded.toFixed(1)}%`;
}

const remarkKeyword = ref("");
const remarkSearchStatus = ref<"idle" | "loading" | "ready" | "empty" | "error">("idle");
const remarkSearchError = ref("");
const remarkSearchItems = ref<ResidenceRemarkSearchItem[]>([]);
const previewRemarkRooms: readonly RoomStatisticsDetailItem[] = [
  { building_name: "1 栋", unit_name: "1单元", floor_no: 1, room_no: "101", display_name: "1-1-101", area_sqm: null, status: "active", living_status: "occupied", customer_nature: "自住", customer_type: "个人", room_tags: ["老人", "重点关注"] },
  { building_name: "2 栋", unit_name: "1单元", floor_no: 2, room_no: "201", display_name: "2-1-201", area_sqm: null, status: "active", living_status: "occupied", customer_nature: "自住", customer_type: "个人", room_tags: ["在售"] },
];

function onRemarkKeywordInput(event: Event | { detail: { value: string } }): void {
  const value = (event as { detail?: { value?: string } }).detail?.value ?? "";
  remarkKeyword.value = value;
  if (!normalizeResidenceRemarkKeyword(value)) {
    remarkSearchStatus.value = "idle";
    remarkSearchError.value = "";
    remarkSearchItems.value = [];
  }
}

async function searchResidenceRemarks(): Promise<void> {
  const keyword = normalizeResidenceRemarkKeyword(remarkKeyword.value);
  remarkKeyword.value = keyword;
  if (!keyword) {
    remarkSearchStatus.value = "idle";
    remarkSearchError.value = "";
    remarkSearchItems.value = [];
    return;
  }
  remarkSearchStatus.value = "loading";
  remarkSearchError.value = "";
  try {
    if (previewMode.value) {
      const matched = previewRemarkRooms.filter((item) => {
        const haystack = [...(item.room_tags ?? []), item.display_name, item.room_no, item.building_name].join("、");
        return haystack.includes(keyword);
      });
      remarkSearchItems.value = buildResidenceRemarkSearchItems(matched);
      remarkSearchStatus.value = matched.length ? "ready" : "empty";
      return;
    }
    const data = await statisticsApi.getRoomDetails(1, STATISTICS_HOMEPAGE_REMARK_SEARCH_PAGE_SIZE, {
      ...(filters.value.building_id ? { buildingId: filters.value.building_id } : {}),
      keyword,
    });
    remarkSearchItems.value = buildResidenceRemarkSearchItems(data.items);
    remarkSearchStatus.value = data.items.length ? "ready" : "empty";
  } catch (error) {
    remarkSearchItems.value = [];
    remarkSearchStatus.value = "error";
    remarkSearchError.value = error instanceof ApiClientError || error instanceof Error ? error.message : "备注搜索失败";
  }
}

useProtectedPage({ onReady: initialize });

async function initialize() {
  status.value = "loading";
  errorMessage.value = "";
  try {
    const year = currentYear.value;
    const month = statisticsStore.filters.month ?? currentMonth.value;
    currentMonth.value = month;
    if (previewMode.value) {
      statisticsStore.filterOptions = getPreviewStatisticsFilterOptions(year);
    } else if (!statisticsStore.filterOptions) {
      await statisticsStore.loadFilterOptions();
    }
    statisticsStore.filters = {
      ...statisticsStore.filters,
      year,
      month,
      data_type: "all",
    };
    if (previewMode.value) statisticsStore.dashboard = getPreviewStatisticsDashboard(year);
    else await statisticsStore.loadDashboard(statisticsStore.filters);
    await loadArrearsRooms();
    if (normalizeResidenceRemarkKeyword(remarkKeyword.value)) await searchResidenceRemarks();
    status.value = "ready";
  } catch (error) {
    status.value = error instanceof ApiClientError && error.statusCode === 403 ? "no-permission" : "error";
    errorMessage.value = error instanceof ApiClientError || error instanceof Error ? error.message : "统计筛选条件加载失败，请稍后重试";
  }
}

// 切换小区后旧楼栋/车库筛选和旧筛选项都不再属于当前数据范围：
// 清空 store 后按新小区重新加载筛选项、仪表盘与欠费明细。
watch(
  () => [scopeStore.tenantId, scopeStore.communityId] as const,
  (next, previous) => {
    if (!previous || (next[0] === previous[0] && next[1] === previous[1])) return;
    statisticsStore.resetForScopeChange();
    homeView.value = "overview";
    arrearsItems.value = [];
    expandedArrearsKey.value = null;
    remarkKeyword.value = "";
    remarkSearchItems.value = [];
    remarkSearchStatus.value = "idle";
    remarkSearchError.value = "";
    void initialize();
  },
);

async function applyHomepageFilters(change: Partial<StatisticsFilters>): Promise<void> {
  const next = {
    ...statisticsStore.filters,
    ...change,
    data_type: "all" as const,
  };
  if (next.month) currentMonth.value = next.month;
  statisticsStore.filters = next;
  if (previewMode.value) {
    statisticsStore.dashboard = getPreviewStatisticsDashboard(next.year);
    await loadArrearsRooms();
    if (normalizeResidenceRemarkKeyword(remarkKeyword.value)) await searchResidenceRemarks();
    return;
  }
  await statisticsStore.loadDashboard(next);
  await loadArrearsRooms();
  if (normalizeResidenceRemarkKeyword(remarkKeyword.value)) await searchResidenceRemarks();
}

function changeYear(event: { detail: { value: number | string } }) {
  const year = filterOptions.value.years[Number(event.detail.value)];
  if (year !== undefined) void applyHomepageFilters({ year });
}

function changeBuilding(event: { detail: { value: number | string } }) {
  const selected = buildingOptions.value[Number(event.detail.value)];
  if (selected) void applyHomepageFilters({ building_id: selected.id || undefined });
}

function changeMonth(event: { detail: { value: number | string } }) {
  void applyHomepageFilters({ month: Number(event.detail.value) + 1 });
}

function toggleScope(): void {
  scopeOpen.value = !scopeOpen.value;
}

function selectHomeView(view: "overview" | "detail"): void {
  homeView.value = view;
}

function openBillGeneration(): void {
  if (filters.value.building_id) {
    uni.navigateTo({ url: `/pages/building-extra/detail/index?building_id=${encodeURIComponent(filters.value.building_id)}` });
    return;
  }
  uni.navigateTo({ url: "/pages/building/index" });
}

function openModule(module: StatisticsOverviewModule) {
  uni.navigateTo({ url: `${statisticsModuleRoute(module)}?year=${filters.value.year}${filters.value.building_id ? `&building_id=${encodeURIComponent(filters.value.building_id)}` : ""}&month=${currentMonth.value}` });
}

function openArrears() {
  uni.navigateTo({
    url: statisticsArrearsRoute({
      year: filters.value.year,
      month: currentMonth.value,
      ...(filters.value.building_id ? { buildingId: filters.value.building_id } : {}),
    }),
  });
}
function openTrend() { uni.navigateTo({ url: `/pages/statistics/trend/index?year=${filters.value.year}` }); }
function openPets() {
  uni.navigateTo({
    url: statisticsRoomFeaturesRoute({
      featureCode: "pet",
      ...(filters.value.building_id ? { buildingId: filters.value.building_id } : {}),
    }),
  });
}

async function openExports() {
  if (previewMode.value) {
    uni.showToast({ title: "演示模式不创建导出任务", icon: "none" });
    return;
  }
  exportLoading.value = true;
  try {
    exportCatalog.value = await getExportCatalog();
    selectedExportTypes.value = exportItems.value.slice(0, 1).map((item) => item.export_type);
    exportMenuOpen.value = exportItems.value.length > 0;
  } catch (error) {
    uni.showToast({ title: error instanceof ApiClientError ? error.message : "导出目录加载失败", icon: "none" });
  } finally {
    exportLoading.value = false;
  }
}

function toggleExportType(value: WorkbookSheetType) {
  selectedExportTypes.value = selectedExportTypes.value.includes(value)
    ? selectedExportTypes.value.filter((item) => item !== value)
    : [...selectedExportTypes.value, value];
}

async function submitExports() {
  if (!selectedExportTypes.value.length) {
    uni.showToast({ title: "至少勾选一个导出模块", icon: "none" });
    return;
  }
  const parkingTypes = new Set<WorkbookSheetType>([
    "parking_spaces",
    "vehicles",
    "annual_parking_fees",
    "parking_utilities",
  ]);
  if (
    filters.value.building_id
    && selectedExportTypes.value.some((item) => parkingTypes.has(item))
  ) {
    uni.showToast({ title: "按楼栋筛选时不能同时导出车位模块", icon: "none" });
    return;
  }
  try {
    const created = await createExport({
      export_type: "statistics_workbook",
      export_types: selectedExportTypes.value,
      output_format: "xlsx",
      year: filters.value.year,
      month: currentMonth.value,
      ...(filters.value.building_id ? { building_id: filters.value.building_id } : {}),
    });
    exportJobs.value = [created.job, ...exportJobs.value];
    exportMenuOpen.value = false;
    uni.showToast({ title: "组合工作簿任务已创建", icon: "success" });
  } catch (error) {
    uni.showToast({ title: error instanceof ApiClientError ? error.message : "导出任务创建失败", icon: "none" });
  }
}

onShow(() => { if (status.value === "error") void initialize(); });

usePullDownRefresh(initialize);
</script>

<template>
  <view class="statistics-page" :style="nativeNavigationStyle">
  <view class="page-nav-header"><text class="page-nav-header__title">统计</text></view>
  <AppPage :show-scope-switcher="false" :show-scope-context="false" :state="status === 'ready' ? null : status" :state-title="status === 'loading' ? '正在加载统计入口' : status === 'no-permission' ? '无权查看统计' : '统计入口加载失败'" :state-description="errorMessage" :state-action-label="status === 'error' ? '重新加载' : ''" @state-action="initialize">
    <view class="statistics-home">
      <view class="home-view-switch" data-testid="statistics-view-switch">
        <button
          v-for="option in [{ key: 'overview', label: '概览' }, { key: 'detail', label: '明细' }]"
          :key="option.key"
          class="home-view-switch__option"
          :class="{ 'home-view-switch__option--active': homeView === option.key }"
          data-testid="statistics-view-switch-option"
          @click="selectHomeView(option.key as 'overview' | 'detail')"
        >{{ option.label }}</button>
      </view>

      <view v-if="homeView === 'overview'" class="overview-metrics" data-testid="statistics-overview-metrics"><view v-for="metric in overviewMetrics" :key="metric.label" class="overview-metric"><text class="overview-metric__value" :class="`overview-metric__value--${metric.tone}`">{{ metric.value }}</text><text class="overview-metric__label">{{ metric.label }}</text></view></view>

      <view class="statistics-modules" data-testid="statistics-modules">
        <text class="statistics-modules__title">统计对象</text>
        <view class="module-grid">
          <button v-for="module in availableModules" :key="module.key" class="module-entry" :data-testid="`statistics-module-${module.key}`" @click="openModule(module.key)">
            <text class="module-entry__title">{{ module.entryLabel }}</text>
            <text class="module-entry__arrow">›</text>
          </button>
        </view>
        <AppNotice v-if="!availableModules.length" tone="info" title="暂无可用统计模块" description="请确认当前账号权限和小区数据范围。" />
      </view>

      <template v-if="homeView === 'overview'">
      <view v-if="structureCard" class="residence-analysis" data-testid="statistics-residence-analysis">
        <view class="residence-analysis__heading">
          <text class="residence-analysis__title">居住状态分布</text>
          <text class="residence-analysis__sub">{{ residenceTotal }}户</text>
        </view>
        <view class="residence-analysis__stack" data-testid="statistics-residence-stack">
          <view
            v-for="segment in residenceStackSegments"
            :key="segment.key"
            class="residence-analysis__stack-seg"
            :style="{ flexGrow: segment.flexGrow, background: segment.color }"
          />
        </view>
        <view class="residence-analysis__legend">
          <view v-for="item in residenceLegend" :key="item.key" class="residence-analysis__legend-item">
            <view class="residence-analysis__dot" :style="{ background: item.color }" />
            <text class="residence-analysis__legend-label">{{ item.label }}</text>
            <text class="residence-analysis__legend-count">{{ item.value }}户</text>
            <text class="residence-analysis__legend-percent">{{ item.percent }}</text>
          </view>
        </view>
      </view>

      <view v-if="propertyFeeCard" class="payment-analysis" data-testid="statistics-payment-analysis">
        <view class="payment-analysis__heading">
          <text class="payment-analysis__title">缴费情况分析</text>
          <picker
            class="payment-analysis__building"
            mode="selector"
            :range="buildingOptions"
            range-key="label"
            :value="buildingPickerIndex"
            data-testid="statistics-payment-building"
            @change="changeBuilding"
          >
            <view class="payment-analysis__building-picker">
              <text>{{ selectedBuildingLabel }}</text>
              <text>⌄</text>
            </view>
          </picker>
        </view>
        <template v-if="hasBilledHouseholds">
          <view class="payment-analysis__chart" data-testid="statistics-payment-chart">
            <view class="payment-analysis__bar">
              <view
                v-for="segment in paymentBarSegments"
                :key="segment.key"
                class="payment-analysis__bar-segment"
                :style="{ flexGrow: segment.flexGrow, background: segment.color }"
              />
            </view>
            <text class="payment-analysis__total-line">已出账 {{ paymentAnalysis?.totalHouseholds ?? 0 }} 户</text>
          </view>
          <view class="payment-analysis__legend">
            <view
              v-for="item in paymentLegend"
              :key="item.key"
              class="payment-analysis__legend-item"
              :class="{ 'payment-analysis__legend-item--active': item.key !== 'paid' && expandedArrearsKey === item.key }"
              @click="selectPaymentLegend(item.key)"
            >
              <view class="payment-analysis__dot" :style="{ background: item.color }" />
              <text>{{ item.label }} {{ item.value }}户</text>
            </view>
          </view>
        </template>
        <view v-else class="payment-analysis__empty" data-testid="statistics-payment-empty">
          <text class="payment-analysis__empty-title">本月暂无账单</text>
          <button class="pill-action payment-analysis__empty-action" data-testid="statistics-payment-generate" @click="openBillGeneration">生成账单 ›</button>
        </view>
      </view>
      </template>

      <template v-else>
        <view class="detail-card" data-testid="statistics-detail-rooms">
          <text class="detail-card__title">欠费明细</text>
          <view v-if="arrearsGroups.length" class="payment-rooms" data-testid="statistics-payment-rooms">
            <view v-for="group in arrearsGroups" :key="group.key" class="payment-rooms__group">
              <button class="payment-rooms__toggle" :aria-expanded="expandedArrearsKey === group.key ? 'true' : 'false'" @click="toggleArrearsGroup(group.key)">
                <text class="payment-rooms__title">{{ group.key === 'unpaid' ? '未缴' : '逾期' }}</text>
                <text class="payment-rooms__count">{{ group.count }}户</text>
                <text class="payment-rooms__chevron" :class="{ 'payment-rooms__chevron--open': expandedArrearsKey === group.key }">⌄</text>
              </button>
              <view v-if="expandedArrearsKey === group.key" class="payment-rooms__panel">
                <text class="payment-rooms__panel-title">{{ group.title }}</text>
                <view
                  v-for="room in group.rooms"
                  :key="room.roomId"
                  class="payment-rooms__row"
                  role="button"
                  :aria-label="`查看 ${room.roomLabel} 户详情并登记缴费`"
                  @click="openArrearsRoom(room.roomId)"
                >
                  <text class="payment-rooms__room">{{ room.roomLabel }}</text>
                  <text class="payment-rooms__months">{{ formatArrearsMonths(room.overdueMonths) }}</text>
                </view>
              </view>
            </view>
          </view>
          <text v-else class="detail-card__empty">本月没有未缴或逾期账单</text>
        </view>
        <view class="remark-card" data-testid="statistics-remark-search">
          <text class="remark-card__title">居住备注搜索</text>
          <view class="remark-card__search">
            <AppIcon name="magnifying-glass" tone="muted" size="xs" decorative />
            <input
              class="remark-card__input"
              confirm-type="search"
              :value="remarkKeyword"
              placeholder="搜索备注..."
              :maxlength="80"
              data-testid="statistics-residence-search"
              @input="onRemarkKeywordInput"
              @confirm="searchResidenceRemarks"
            />
          </view>
          <view v-if="remarkSearchStatus !== 'idle'" class="residence-search" data-testid="statistics-residence-search-results">
            <text v-if="remarkSearchStatus === 'loading'" class="residence-search__status">正在搜索备注</text>
            <text v-else-if="remarkSearchStatus === 'empty'" class="residence-search__status">没有匹配的备注</text>
            <text v-else-if="remarkSearchStatus === 'error'" class="residence-search__status residence-search__status--error">{{ remarkSearchError }}</text>
            <view v-else class="residence-search__list">
              <view v-for="item in remarkSearchItems" :key="item.key" class="residence-search__row">
                <text class="residence-search__room">{{ item.roomLabel }}</text>
                <text v-if="item.remark" class="residence-search__remark">{{ item.remark }}</text>
              </view>
            </view>
          </view>
        </view>
      </template>

      <view class="filter-card" data-testid="statistics-scope">
        <button class="filter-card__toggle" :aria-expanded="scopeOpen ? 'true' : 'false'" data-testid="statistics-scope-toggle" @click="toggleScope">
          <text class="filter-card__title">统计范围</text>
          <text class="filter-card__chevron" :class="{ 'filter-card__chevron--open': scopeOpen }">⌄</text>
        </button>
        <view v-if="scopeOpen" class="filter-card__body" data-testid="statistics-scope-panel">
          <view class="filter-grid">
            <view class="filter-field"><text class="filter-label">年份</text><picker mode="selector" :range="filterOptions.years" :value="Math.max(0, filterOptions.years.indexOf(filters.year))" @change="changeYear"><view class="filter-picker"><text>{{ filters.year }}年</text><text>⌄</text></view></picker></view>
            <view class="filter-field"><text class="filter-label">月份</text><picker mode="selector" :range="monthOptions" :value="currentMonth - 1" @change="changeMonth"><view class="filter-picker"><text>{{ currentMonth }}月</text><text>⌄</text></view></picker></view>
            <view class="filter-field filter-field--wide"><text class="filter-label">楼栋</text><picker mode="selector" :range="buildingOptions" range-key="label" :value="buildingPickerIndex" @change="changeBuilding"><view class="filter-picker"><text>{{ selectedBuildingLabel }}</text><text>⌄</text></view></picker></view>
          </view>
        </view>
      </view>

      <view class="quick-actions" data-testid="statistics-quick-actions">
        <button class="pill-action quick-actions__pill" data-testid="statistics-quick-arrears" @click="openArrears">欠费明细</button>
        <button class="pill-action quick-actions__pill" data-testid="statistics-quick-trend" @click="openTrend">趋势分析</button>
        <button class="pill-action quick-actions__pill" data-testid="statistics-quick-features" @click="openPets">居住特征</button>
        <button class="pill-action quick-actions__pill quick-actions__pill--primary" data-testid="statistics-quick-export" :disabled="exportLoading" @click="openExports">勾选导出</button>
      </view>
    </view>

    <view v-if="exportMenuOpen" class="export-menu"><view class="export-menu__backdrop" @click="exportMenuOpen = false" /><view class="export-menu__sheet"><view class="export-menu__header"><view><text class="export-menu__title">勾选导出模块</text></view><view class="export-menu__close" role="button" aria-label="关闭导出" data-testid="export-menu-close" @click="exportMenuOpen = false">×</view></view><scroll-view class="export-menu__list" scroll-y><button v-for="item in exportItems" :key="item.export_type" class="export-item" @click="toggleExportType(item.export_type)"><text class="export-item__check" :class="{ 'export-item__check--selected': selectedExportTypes.includes(item.export_type) }">{{ selectedExportTypes.includes(item.export_type) ? '✓' : '' }}</text><view><text class="export-item__title">{{ item.label }}</text></view></button></scroll-view><AppButton :disabled="!selectedExportTypes.length" @click="submitExports">生成一个工作簿</AppButton></view></view>
  </AppPage>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.statistics-page {
  padding-top: var(--native-navigation-top, #{$spacing-half});
}
.statistics-page :deep(.app-page) {
  padding-top: $spacing-half;
}
.page-nav-header {
  display: flex;
  min-height: var(--native-navigation-height, 88rpx);
  align-items: center;
  justify-content: center;
}
.page-nav-header__title {
  overflow: hidden;
  max-width: 58%;
  color: $color-text-primary;
  font-size: 36rpx;
  font-weight: 780;
  line-height: 48rpx;
  text-align: center;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.statistics-home { display: flex; padding-bottom: $spacing-3; flex-direction: column; gap: $spacing-2; }
.overview-metrics { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-1; }
.overview-metric { display: flex; min-height: 168rpx; padding: $spacing-2 $spacing-1; align-items: center; justify-content: center; flex-direction: column; background: $color-surface; border: 0; border-radius: $radius-card-v2; box-shadow: $shadow-card-soft; }
.overview-metric__value { color: $color-text-primary; font-size: 56rpx; font-weight: 800; line-height: 1.1; font-variant-numeric: tabular-nums; }
.overview-metric__value--info { color: $color-info; }
.overview-metric__value--success { color: $color-success; }
.overview-metric__value--primary { color: $color-primary; }
.overview-metric__label { margin-top: 10rpx; color: $color-text-muted; font-size: 22rpx; }
.home-view-switch { display: flex; padding: 6rpx; background: $color-surface-warm; border-radius: 20rpx; }
.home-view-switch__option { flex: 1; min-height: $touch-min; margin: 0; padding: 0 $spacing-1; color: $color-text-secondary; font-size: $font-small; font-weight: 700; background: transparent; border: 0; border-radius: 16rpx; }
.home-view-switch__option::after { border: 0; }
.home-view-switch__option--active { color: $color-text-inverse; background: $color-primary; box-shadow: none; }
.statistics-modules { display: flex; padding: $spacing-1-5; flex-direction: column; gap: $spacing-1; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }
.statistics-modules__title { display: block; color: $color-text-primary; font-size: $font-title-small; font-weight: 800; line-height: 44rpx; }
.filter-card { padding: 0; overflow: hidden; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }
.filter-label { display: block; color: $color-text-muted; font-size: $font-caption; }
.filter-card__toggle { display: flex; width: 100%; min-height: $touch-min; margin: 0; padding: $spacing-1-5; align-items: center; justify-content: space-between; gap: $spacing-1; text-align: left; background: transparent; border: 0; }
.filter-card__toggle::after { border: 0; }
.filter-card__title { color: $color-text-primary; font-size: 36rpx; font-weight: 700; line-height: 48rpx; }
.filter-card__chevron { flex: 0 0 auto; color: $color-text-muted; font-size: 36rpx; line-height: 1; transform: rotate(0deg); }
.filter-card__chevron--open { transform: rotate(180deg); }
.filter-card__body { padding: 0 $spacing-1-5 $spacing-1-5; }
.filter-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-1; }
.filter-field--wide { grid-column: 1 / -1; }
.filter-picker { display: flex; min-height: $touch-min; margin-top: $spacing-half; padding: 0 $spacing-1; align-items: center; justify-content: space-between; color: $color-text-primary; background: $color-surface-subtle; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; font-size: $font-small; }
.residence-analysis { padding: 28rpx $spacing-1-5 $spacing-1-5; background: $color-surface; border: 0; border-radius: 28rpx; }
.residence-analysis__heading { display: flex; align-items: center; justify-content: space-between; gap: $spacing-1; }
.residence-analysis__title { flex: 0 0 auto; color: $color-text-primary; font-size: $font-title-small; font-weight: 800; line-height: 44rpx; }
.residence-analysis__sub { flex: 0 0 auto; color: $color-text-muted; font-size: $font-caption; font-variant-numeric: tabular-nums; }
.residence-analysis__stack { display: flex; width: 100%; height: 28rpx; margin-top: $spacing-1-5; overflow: hidden; background: $color-surface-warm; border-radius: $radius-pill; }
.residence-analysis__stack-seg { min-width: 0; }
.residence-analysis__legend { display: flex; margin-top: $spacing-1; flex-wrap: wrap; gap: $spacing-1-5; }
.residence-analysis__legend-item { display: flex; min-height: $touch-min; align-items: center; gap: 8rpx; color: $color-text-secondary; font-size: $font-small; }
.residence-analysis__dot { width: 18rpx; height: 18rpx; border-radius: 50%; }
.residence-analysis__legend-count { font-variant-numeric: tabular-nums; }
.residence-analysis__legend-percent { color: $color-text-muted; font-variant-numeric: tabular-nums; }
.residence-search { margin-top: $spacing-1-5; }
.residence-search__status { display: block; color: $color-text-muted; font-size: $font-caption; }
.residence-search__status--error { color: $color-error; }
.residence-search__list { display: flex; flex-direction: column; gap: $spacing-half; }
.residence-search__row { display: flex; min-height: 72rpx; padding: 0 $spacing-1; align-items: center; justify-content: space-between; gap: $spacing-1; background: $color-surface-subtle; border-radius: $radius-control; }
.residence-search__room { min-width: 0; overflow: hidden; color: $color-text-primary; font-size: $font-body; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.residence-search__remark { flex: 0 0 auto; max-width: 46%; overflow: hidden; color: $color-text-secondary; font-size: $font-small; text-overflow: ellipsis; white-space: nowrap; }
.module-grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: $spacing-1; }
.module-entry { display: flex; min-height: $touch-min; margin: 0; padding: $spacing-1 $spacing-1-5; align-items: center; justify-content: space-between; gap: $spacing-1; text-align: left; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }
.module-entry::after { border: 0; }
.module-entry:active { background: $color-primary-soft; }
.module-entry__title { color: $color-text-primary; font-size: $font-body; font-weight: 700; }
.module-entry__arrow { color: $color-text-muted; font-size: 36rpx; }
.payment-analysis { padding: $spacing-2 $spacing-1-5; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }
.payment-analysis__heading { display: flex; align-items: center; justify-content: space-between; gap: $spacing-1; }
.payment-analysis__title { min-width: 0; color: $color-text-primary; font-size: 36rpx; font-weight: 750; line-height: 48rpx; }
.payment-analysis__building { flex: 0 0 auto; max-width: 52%; }
.payment-analysis__building-picker { display: flex; min-height: $touch-min; padding: 0 $spacing-1; align-items: center; justify-content: space-between; gap: $spacing-half; color: $color-text-primary; background: $color-surface-subtle; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; font-size: $font-small; }
.payment-analysis__chart { display: flex; margin-top: $spacing-1-5; flex-direction: column; gap: 12rpx; }
.payment-analysis__bar { display: flex; width: 100%; height: 28rpx; overflow: hidden; background: $color-surface-warm; border-radius: $radius-pill; }
.payment-analysis__bar-segment { min-width: 0; }
.payment-analysis__total-line { color: $color-text-secondary; font-size: $font-caption; font-variant-numeric: tabular-nums; }
.payment-analysis__legend { display: flex; margin-top: $spacing-1; flex-wrap: wrap; justify-content: flex-start; gap: $spacing-1; }
.payment-analysis__legend-item { display: flex; min-height: $touch-min; padding: 0 $spacing-half; align-items: center; gap: 8rpx; color: $color-text-secondary; font-size: $font-small; }
.payment-analysis__legend-item--active { color: $color-text-primary; }
.payment-analysis__dot { width: 18rpx; height: 18rpx; border-radius: 50%; }
.payment-analysis__empty { display: flex; margin-top: $spacing-1-5; padding: $spacing-2 0; align-items: center; justify-content: space-between; gap: $spacing-1; }
.payment-analysis__empty-title { color: $color-text-secondary; font-size: $font-body; }
.payment-analysis__empty-action { flex: 0 0 auto; margin: 0; }
.payment-analysis__empty-action::after { border: 0; }
.detail-card, .remark-card { display: flex; padding: $spacing-2 $spacing-1-5; flex-direction: column; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }
.detail-card__title, .remark-card__title { display: block; color: $color-text-primary; font-size: $font-title-small; font-weight: 800; line-height: 44rpx; }
.detail-card__empty { display: block; margin-top: $spacing-1; color: $color-text-muted; font-size: $font-caption; }
.remark-card__search { display: flex; height: 56rpx; margin-top: $spacing-1-5; padding: 0 $spacing-1; align-items: center; gap: 8rpx; background: $color-surface-subtle; border-radius: 999rpx; }
.remark-card__input { min-width: 0; height: 56rpx; flex: 1; padding: 0; color: $color-text-primary; background: transparent; border: 0; font-size: $font-caption; }
.payment-rooms { display: flex; margin-top: $spacing-1-5; flex-direction: column; gap: $spacing-1; }
.payment-rooms__group { overflow: hidden; background: $color-surface-subtle; border-radius: $radius-card; }
.payment-rooms__toggle { display: flex; width: 100%; min-height: $touch-min; margin: 0; padding: $spacing-1 $spacing-1-5; align-items: center; gap: $spacing-1; text-align: left; background: transparent; border: 0; }
.payment-rooms__toggle::after { border: 0; }
.payment-rooms__title { color: $color-text-primary; font-size: $font-small; font-weight: 700; }
.payment-rooms__count { margin-left: auto; color: $color-text-secondary; font-size: $font-small; font-variant-numeric: tabular-nums; }
.payment-rooms__chevron { color: $color-text-muted; font-size: 32rpx; line-height: 1; }
.payment-rooms__row[role="button"]:active { opacity: 0.7; }
.payment-rooms__chevron--open { transform: rotate(180deg); }
.payment-rooms__panel { padding: 0 $spacing-1-5 $spacing-1-5; }
.payment-rooms__panel-title { display: block; margin-bottom: $spacing-1; color: $color-text-secondary; font-size: $font-caption; }
.payment-rooms__row { display: flex; min-height: 72rpx; padding: 0 $spacing-1; align-items: center; justify-content: space-between; gap: $spacing-1; background: $color-surface; border-radius: $radius-control; }
.payment-rooms__row + .payment-rooms__row { margin-top: $spacing-half; }
.payment-rooms__room { min-width: 0; overflow: hidden; color: $color-text-primary; font-size: $font-body; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.payment-rooms__months { flex: 0 0 auto; color: $color-error; font-size: $font-small; font-weight: 700; font-variant-numeric: tabular-nums; }
.quick-actions { display: flex; flex-wrap: wrap; gap: $spacing-1; }
.quick-actions__pill { flex: 1 1 auto; margin: 0; }
.quick-actions__pill::after { border: 0; }
.quick-actions__pill--primary { color: $color-text-inverse; background: $color-primary; border-color: $color-primary; }
.quick-actions__pill[disabled] { opacity: 0.6; }
.export-menu { position: fixed; z-index: 1000; inset: 0; }.export-menu__backdrop { position: absolute; inset: 0; background: rgb(20 33 61 / 36%); }.export-menu__sheet { position: absolute; right: 0; bottom: 0; left: 0; display: flex; max-height: 70vh; max-height: 70dvh; padding: $spacing-2; padding-bottom: calc($spacing-2 + constant(safe-area-inset-bottom)); padding-bottom: calc($spacing-2 + env(safe-area-inset-bottom)); overflow: hidden; flex-direction: column; background: $color-background; border-radius: $radius-xl $radius-xl 0 0; }.export-menu__header { display: flex; align-items: center; justify-content: space-between; }.export-menu__title { display: block; font-size: $font-title-small; font-weight: 750; }.export-menu__close { display: flex; width: $touch-min; min-width: $touch-min; height: $touch-min; min-height: $touch-min; align-items: center; justify-content: center; font-size: 40rpx; line-height: 1; }.export-menu__list { min-height: 0; max-height: none; margin: $spacing-1-5 0; flex: 1; overflow-y: auto; }.export-item { display: flex; width: 100%; min-height: $touch-min; margin-top: $spacing-half; padding: $spacing-1; align-items: center; gap: $spacing-1; text-align: left; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; }.export-item::after { border: 0; }.export-item__check { display: grid; width: 40rpx; height: 40rpx; place-items: center; color: $color-text-inverse; border: 2rpx solid $color-border; border-radius: $radius-sm; }.export-item__check--selected { background: $color-primary; border-color: $color-primary; }.export-item__title { display: block; color: $color-text-primary; font-size: $font-small; font-weight: 700; }
@media (max-width: 440px) { .module-grid { grid-template-columns: 1fr; } }
</style>
