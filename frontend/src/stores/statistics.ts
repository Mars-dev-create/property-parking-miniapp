import { defineStore } from "pinia";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import {
  statisticsApi,
  type OccupancyStatistics,
  type PropertyFeeTrends,
  type StatisticsDashboard,
  type StatisticsFilters,
  type StatisticsFilterOptions,
  type StatisticsOverview,
  type StatisticsPaymentType,
  type StatisticsSummary,
  type RoomUtilityTrends,
  type ShopFeeTrends,
} from "@/services/statistics";

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiClientError || error instanceof Error ? error.message : fallback;
}
function exportFilters(filters: StatisticsFilters): { buildingId?: string; parkingLedgerId?: string } {
  const value: { buildingId?: string; parkingLedgerId?: string } = {};
  if (filters.building_id) value.buildingId = filters.building_id;
  if (filters.parking_ledger_id) value.parkingLedgerId = filters.parking_ledger_id;
  return value;
}

export const useStatisticsStore = defineStore("statistics", () => {
  const filterOptions = ref<StatisticsFilterOptions | null>(null);
  const filterOptionsLoading = ref(false);
  const filterOptionsError = ref<string | null>(null);
  const filters = ref<StatisticsFilters>({ year: new Date().getFullYear(), month: new Date().getMonth() + 1, data_type: "all" });
  const dashboard = ref<StatisticsDashboard | null>(null);
  const dashboardLoading = ref(false);
  const dashboardError = ref<string | null>(null);
  const summary = ref<StatisticsSummary | null>(null);
  const summaryLoading = ref(false);
  const summaryError = ref<string | null>(null);
  const overview = ref<StatisticsOverview | null>(null);
  const overviewLoading = ref(false);
  const overviewError = ref<string | null>(null);
  const paymentType = ref<StatisticsPaymentType>("property_fee");
  const occupancy = ref<OccupancyStatistics | null>(null);
  const occupancyLoading = ref(false);
  const occupancyError = ref<string | null>(null);
  const feeTrends = ref<PropertyFeeTrends | null>(null);
  const feeTrendsLoading = ref(false);
  const feeTrendsError = ref<string | null>(null);
  const roomUtilityTrends = ref<RoomUtilityTrends | null>(null);
  const roomUtilityTrendsLoading = ref(false);
  const roomUtilityTrendsError = ref<string | null>(null);
  const shopFeeTrends = ref<ShopFeeTrends | null>(null);
  const shopFeeTrendsLoading = ref(false);
  const shopFeeTrendsError = ref<string | null>(null);

  async function loadFilterOptions(): Promise<void> {
    filterOptionsLoading.value = true;
    filterOptionsError.value = null;
    try {
      filterOptions.value = await statisticsApi.getFilterOptions();
      const firstYear = filterOptions.value.years[0];
      if (firstYear !== undefined && !filterOptions.value.years.includes(filters.value.year)) {
        filters.value = { ...filters.value, year: firstYear };
      }
      // 楼栋/车库可能在别处被删：标签会回落成“全部”，但请求仍带着失效 id。
      const buildingExists =
        !filters.value.building_id ||
        filterOptions.value.buildings.some((item) => item.id === filters.value.building_id);
      const ledgerExists =
        !filters.value.parking_ledger_id ||
        filterOptions.value.parking_ledgers.some(
          (item) => item.id === filters.value.parking_ledger_id,
        );
      if (!buildingExists || !ledgerExists) {
        const next = { ...filters.value };
        if (!buildingExists) delete next.building_id;
        if (!ledgerExists) delete next.parking_ledger_id;
        filters.value = next;
      }
    } catch (error) {
      filterOptions.value = null;
      filterOptionsError.value = errorMessage(error, "统计筛选项加载失败");
    } finally {
      filterOptionsLoading.value = false;
    }
  }

  async function loadDashboard(nextFilters: StatisticsFilters = filters.value): Promise<void> {
    filters.value = { ...nextFilters };
    dashboardLoading.value = true;
    dashboardError.value = null;
    try {
      dashboard.value = await statisticsApi.getDashboard(filters.value);
    } catch (error) {
      dashboard.value = null;
      dashboardError.value = errorMessage(error, "统计仪表盘加载失败");
    } finally {
      dashboardLoading.value = false;
    }
  }

  /**
   * 切小区后旧筛选条件（尤其楼栋、车库）属于上一个小区的数据范围，必须清掉；
   * 筛选项和仪表盘也一起作废，由页面重新按新小区加载。
   */
  function resetForScopeChange(): void {
    const { year, month } = filters.value;
    filters.value = {
      year,
      ...(month !== undefined ? { month } : {}),
      data_type: "all",
    };
    filterOptions.value = null;
    filterOptionsError.value = null;
    dashboard.value = null;
    dashboardError.value = null;
  }

  async function loadSummary(year = filters.value.year): Promise<void> {
    summaryLoading.value = true;
    summaryError.value = null;
    try {
      summary.value = await statisticsApi.getSummary(year);
    } catch (error) {
      summary.value = null;
      summaryError.value = errorMessage(error, "统计汇总加载失败");
    } finally {
      summaryLoading.value = false;
    }
  }

  async function loadOverview(nextPaymentType = paymentType.value): Promise<void> {
    paymentType.value = nextPaymentType;
    overviewLoading.value = true;
    overviewError.value = null;
    try {
      overview.value = await statisticsApi.getOverview(filters.value.year, nextPaymentType, exportFilters(filters.value));
    } catch (error) {
      overview.value = null;
      overviewError.value = errorMessage(error, "统计总览加载失败");
    } finally {
      overviewLoading.value = false;
    }
  }

  async function loadAll(nextFilters: StatisticsFilters = filters.value): Promise<void> {
    filters.value = { ...nextFilters };
    await Promise.all([loadDashboard(filters.value), loadSummary(filters.value.year), loadOverview(paymentType.value)]);
  }

  async function loadOccupancy(): Promise<void> {
    occupancyLoading.value = true;
    occupancyError.value = null;
    try { occupancy.value = await statisticsApi.getOccupancy(); }
    catch (error) { occupancy.value = null; occupancyError.value = errorMessage(error, "商铺与车位统计加载失败"); }
    finally { occupancyLoading.value = false; }
  }

  async function loadFeeTrends(): Promise<void> {
    feeTrendsLoading.value = true;
    feeTrendsError.value = null;
    try { feeTrends.value = await statisticsApi.getPropertyFeeTrends(filters.value.year, exportFilters(filters.value)); }
    catch (error) { feeTrends.value = null; feeTrendsError.value = errorMessage(error, "物业费趋势加载失败"); }
    finally { feeTrendsLoading.value = false; }
  }

  async function loadRoomUtilityTrends(): Promise<void> {
    roomUtilityTrendsLoading.value = true;
    roomUtilityTrendsError.value = null;
    try { roomUtilityTrends.value = await statisticsApi.getFeeTrends(filters.value.year, exportFilters(filters.value)); }
    catch (error) { roomUtilityTrends.value = null; roomUtilityTrendsError.value = errorMessage(error, "水电趋势加载失败"); }
    finally { roomUtilityTrendsLoading.value = false; }
  }

  async function loadShopFeeTrends(): Promise<void> {
    shopFeeTrendsLoading.value = true;
    shopFeeTrendsError.value = null;
    try { shopFeeTrends.value = await statisticsApi.getShopFeeTrends(filters.value.year, exportFilters(filters.value)); }
    catch (error) { shopFeeTrends.value = null; shopFeeTrendsError.value = errorMessage(error, "商铺费趋势加载失败"); }
    finally { shopFeeTrendsLoading.value = false; }
  }

  const selectedBuildingLabel = computed(() => filterOptions.value?.buildings.find((item) => item.id === filters.value.building_id)?.label ?? "全部楼栋");
  const selectedParkingLedgerLabel = computed(() => filterOptions.value?.parking_ledgers.find((item) => item.id === filters.value.parking_ledger_id)?.label ?? "全部车库");

  return {
    filterOptions, filterOptionsLoading, filterOptionsError, filters,
    dashboard, dashboardLoading, dashboardError, summary, summaryLoading, summaryError,
    overview, overviewLoading, overviewError, paymentType,
    occupancy, occupancyLoading, occupancyError, feeTrends, feeTrendsLoading, feeTrendsError,
    roomUtilityTrends, roomUtilityTrendsLoading, roomUtilityTrendsError,
    shopFeeTrends, shopFeeTrendsLoading, shopFeeTrendsError,
    selectedBuildingLabel, selectedParkingLedgerLabel,
    loadFilterOptions, loadDashboard, loadSummary, loadOverview, loadAll,
    resetForScopeChange,
    loadOccupancy, loadFeeTrends, loadRoomUtilityTrends, loadShopFeeTrends,
  };
});
