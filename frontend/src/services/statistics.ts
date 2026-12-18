import { request, requestCancelable } from "@/api/request";
import {
  createExport,
  type ExportFormat,
  type ExportMutationData,
  type ExportType,
} from "@/services/exports";

export type StatisticsDataType =
  | "all"
  | "structure"
  | "property_fee"
  | "shop"
  | "shop_fee"
  | "parking"
  | "utilities";
export type StatisticsTrendType = Exclude<StatisticsDataType, "all">;
export type StatisticsPaymentType = "property_fee" | "shop_fee" | "parking_fee" | "utilities";
export type StatisticsPaymentStatus = "paid" | "overdue" | "pending";
export type StatisticsExportKey =
  | "rooms"
  | "residents"
  | "owners"
  | "property_fee_arrears"
  | "property_fee_paid"
  | "room_utilities"
  | "shops"
  | "shop_fee_arrears"
  | "shop_fee_paid"
  | "shop_utilities"
  | "parking_spaces"
  | "vehicles"
  | "annual_parking_fees"
  | "parking_utilities";

export type StatisticsNamedOption = { id: string; label: string };
export type StatisticsFilterOptions = {
  years: readonly number[];
  buildings: readonly StatisticsNamedOption[];
  parking_ledgers: readonly StatisticsNamedOption[];
  data_types: readonly StatisticsDataType[];
  available_export_keys: readonly StatisticsExportKey[];
};
export type StatisticsFilters = {
  year: number;
  month?: number;
  building_id?: string | undefined;
  parking_ledger_id?: string | undefined;
  data_type: StatisticsDataType;
};
export type StatisticsExportFilters = { buildingId?: string | undefined; parkingLedgerId?: string | undefined };
export type RoomStatisticsDetailFilters = StatisticsExportFilters & { keyword?: string | undefined };

export type StructureStatisticsCard = {
  key: "structure";
  total_buildings: number;
  active_buildings: number;
  total_rooms: number;
};
export type PropertyFeeBuildingBreakdown = {
  building_id: string;
  building_name: string;
  room_count: number;
  overdue_households: number;
};
export type PropertyFeeStatisticsCard = {
  key: "property_fee";
  billed_households: number;
  paid_households: number;
  unpaid_households: number;
  overdue_households: number;
  overdue_amount: string;
  building_breakdown: readonly PropertyFeeBuildingBreakdown[];
};
export type ShopStatisticsCard = { key: "shop"; total_count: number; leased_count: number; rate: string };
export type ShopFeeStatisticsCard = { key: "shop_fee"; billed_shops: number; paid_shops: number; unpaid_shops: number; overdue_shops: number; overdue_amount: string };
export type ParkingStatisticsCard = { key: "parking"; total_count: number; registered_count: number; rate: string };
export type ParkingFeeStatisticsCard = { key: "parking_fee"; billed_spaces: number; paid_spaces: number; unpaid_spaces: number; overdue_spaces: number; overdue_amount: string };
export type StatisticsCard = StructureStatisticsCard | PropertyFeeStatisticsCard | ShopStatisticsCard | ShopFeeStatisticsCard | ParkingStatisticsCard | ParkingFeeStatisticsCard;
export type StatisticsSummary = { year: number; cards: readonly StatisticsCard[] };

export type StructureDashboardCard = StructureStatisticsCard & { completed_rooms: number; uncompleted_rooms: number };
export type UtilityStatisticsCard = {
  key: "utilities";
  amount_payable: string;
  amount_paid: string;
  arrears_amount: string;
  water_amount: string;
  electricity_amount: string;
  paid_records: number;
  overdue_records: number;
};
export type UtilityMonthlyTrendPoint = { month: number; water_amount: string; electricity_amount: string };
export type UtilityMonthlyTrends = { year: number; has_data: boolean; items: readonly UtilityMonthlyTrendPoint[]; scope_note?: string | null };
export type StatisticsDashboardCard = StructureDashboardCard | PropertyFeeStatisticsCard | ShopStatisticsCard | ShopFeeStatisticsCard | ParkingStatisticsCard | UtilityStatisticsCard;
export type StatisticsDashboard = {
  year: number;
  selected_month: number | null;
  data_type: StatisticsDataType;
  selected_building_id: string | null;
  selected_parking_ledger_id: string | null;
  cards: readonly StatisticsDashboardCard[];
  utility_trends: UtilityMonthlyTrends | null;
  utility_source_labels: readonly string[];
  filters?: { year: number };
  summary?: { metrics: readonly unknown[] };
  payment_status?: { items: readonly unknown[] };
  fee_trends?: { series: readonly unknown[] };
  asset_trends?: { series: readonly unknown[] };
};

export type StatisticsPaymentAnalysisBucket = { status: StatisticsPaymentStatus; count: number; amount: string };
export type StatisticsPaymentAnalysis = {
  year: number;
  payment_type: StatisticsPaymentType;
  selected_building_id: string | null;
  has_data: boolean;
  total_count: number;
  total_amount: string;
  items: readonly StatisticsPaymentAnalysisBucket[];
  scope_note?: string | null;
};
export type StatisticsOverview = {
  year: number;
  selected_building_id: string | null;
  total_rooms: number;
  property_fee_collection_rate: string | null;
  registered_parking_spaces: number | null;
  occupied_rooms: number;
  room_occupancy_rate: string | null;
  parking_scope_note?: string | null;
  payment_analysis: StatisticsPaymentAnalysis | null;
};

export type ShopStatisticsDetailItem = { building_name: string; shop_no: string; floor_no: number | null; area_sqm: string | null; business_type: string; operation_status: string; status: string };
export type ShopStatisticsDetailData = { items: readonly ShopStatisticsDetailItem[]; total: number; page: number; page_size: number };
export type RoomStatisticsDetailItem = { building_name: string; unit_name: string; floor_no: number; room_no: string; display_name: string; area_sqm: string | null; status: string; living_status: string; customer_nature: string; customer_type: string; room_tags?: readonly string[] };
export type RoomStatisticsDetailData = { items: readonly RoomStatisticsDetailItem[]; total: number; page: number; page_size: number };
export type PropertyFeeStatisticsDetailItem = { bill_id: string; room_id: string; building_name: string; unit_name: string; room_name: string; billing_year: number; amount_payable: string; amount_paid: string; arrears_amount: string; due_date: string; status: "paid" | "unpaid" | "overdue" };
export type PropertyFeeStatisticsDetailData = { items: readonly PropertyFeeStatisticsDetailItem[]; total: number; page: number; page_size: number };
export type ShopFeeStatisticsDetailItem = { bill_id: string; shop_id: string; building_name: string; shop_no: string; floor_no: number | null; billing_year: number; amount_payable: string; amount_paid: string; arrears_amount: string; due_date: string; status: "paid" | "unpaid" | "overdue" };
export type ShopFeeStatisticsDetailData = { items: readonly ShopFeeStatisticsDetailItem[]; total: number; page: number; page_size: number };
export type UtilityStatisticsDetailItem = { record_id: string; asset_type: "room" | "shop" | "parking"; asset_name: string; billing_month: number; utility_type: "water" | "electricity"; amount_payable: string; amount_paid: string; arrears_amount: string; due_date: string; status: "paid" | "unpaid" | "overdue" };
export type UtilityStatisticsDetailData = { items: readonly UtilityStatisticsDetailItem[]; total: number; page: number; page_size: number };
export type ParkingStatisticsDetailItem = { ledger_name: string; location_type: string; space_no: string; floor_no: number; zone_code: string | null; space_type: string; charging_capability: string; occupancy_status: string; status: string };
export type ParkingStatisticsDetailData = { items: readonly ParkingStatisticsDetailItem[]; total: number; page: number; page_size: number };

export type PropertyFeeArrearsItem = PropertyFeeStatisticsDetailItem & { status: "unpaid" | "overdue" };
export type PropertyFeeArrearsData = { year: number; summary: { households: number; amount: string }; items: readonly PropertyFeeArrearsItem[]; total: number; page: number; page_size: number };
export type ShopFeeArrearsItem = ShopFeeStatisticsDetailItem & { status: "overdue" };
export type ShopFeeArrearsData = { year: number; summary: { shops: number; amount: string }; items: readonly ShopFeeArrearsItem[]; total: number; page: number; page_size: number };
export type PropertyFeeTrendPoint = { month: number; amount_payable: string; amount_paid: string; arrears_amount: string };
export type PropertyFeeTrends = { year: number; has_data?: boolean; items: readonly PropertyFeeTrendPoint[]; scope_note?: string | null };
export type ShopFeeTrends = PropertyFeeTrends;
export type RoomUtilityTrends = { year: number; items: readonly PropertyFeeTrendPoint[] };
export type StatisticsTrendSeries = { key: string; label: string };
export type StatisticsTrends = { trend_type: StatisticsTrendType; year: number; has_data: boolean; series: readonly StatisticsTrendSeries[]; items: readonly { month: number; values: Readonly<Record<string, string>> }[]; scope_note?: string | null };
export type TrendChartModel = { year: number; has_data: boolean; title: string; scope_note?: string | null | undefined; series: readonly { key: string; label: string; color: string }[]; items: readonly { month: number; values: Readonly<Record<string, string>> }[] };
export type OccupancyStatistics = { shop: { total_count: number; leased_count: number; rate: string }; parking_space: { total_count: number; registered_count: number; rate: string } };

export type StatisticsRoomGroupCode = "property_unbilled" | "property_due" | "property_partial" | "property_overdue" | "property_paid" | "room_status_pending" | "care_households";
export type RoomFeatureCode = "elderly" | "child" | "disabled" | "party_member" | "low_income_household" | "pet" | "pet_cat" | "pet_dog" | "pet_other" | "for_sale" | "vehicle";
export type StatisticsRoomFeatureRoomData = { room_id: string; building_id: string; building_name: string; unit_id: string; unit_name: string; room_no: string; room_display_name: string; floor_no: number; quantity: number | null; flag_value: boolean | null; verified_at: string };
export type StatisticsRoomFeatureRoomListData = { feature_code: RoomFeatureCode; feature_label: string; value_kind: "quantity" | "flag"; unit: string | null; definition: string; items: StatisticsRoomFeatureRoomData[]; next_cursor: string | null; has_more: boolean };
export type StatisticsRoomSettlementStatus = "unbilled" | "due" | "partial" | "paid" | "overdue" | "pending";
export type StatisticsRoomGroupRoomData = { room_id: string; building_id: string; building_name: string; unit_id: string; unit_name: string; room_no: string; room_display_name: string; floor_no: number; reason: string; payment_status: StatisticsRoomSettlementStatus | null; is_overdue?: boolean; usage_status: string | null };
export type StatisticsRoomGroupRoomListData = { group_code: StatisticsRoomGroupCode; group_label: string; definition: string; items: StatisticsRoomGroupRoomData[]; next_cursor: string | null; has_more: boolean };

function assertYear(year: number): void {
  if (!Number.isInteger(year) || year < 2000 || year > 2100) throw new RangeError("统计年份必须在 2000 到 2100 之间");
}
function assertMonth(month: number): void {
  if (!Number.isInteger(month) || month < 1 || month > 12) throw new RangeError("统计月份必须在 1 到 12 之间");
}
function assertPage(page: number, pageSize: number, label: string): void {
  if (!Number.isInteger(page) || page < 1 || !Number.isInteger(pageSize) || pageSize < 1 || pageSize > 50) throw new RangeError(`${label}分页参数无效`);
}
function exportQuery(filters?: StatisticsExportFilters): Record<string, string> {
  const query: Record<string, string> = {};
  if (filters?.buildingId) query.building_id = filters.buildingId;
  if (filters?.parkingLedgerId) query.parking_ledger_id = filters.parkingLedgerId;
  return query;
}
function queryString(values: Record<string, string | number | boolean | undefined>): string {
  const parts = Object.entries(values).filter(([, value]) => value !== undefined && value !== "").map(([key, value]) => `${key}=${encodeURIComponent(String(value))}`);
  return parts.length ? `?${parts.join("&")}` : "";
}
async function get<T>(path: `/${string}`): Promise<T> {
  return (await request<T>({ path })).data;
}

export function toTrendChartModel(type: StatisticsTrendType, trends: StatisticsTrends): TrendChartModel {
  const titles: Record<StatisticsTrendType, string> = { structure: "楼栋数据趋势", property_fee: "物业费趋势", shop: "商铺数据趋势", shop_fee: "商铺缴费趋势", parking: "车位统计趋势", utilities: "水电费趋势" };
  const palette = ["#2094f3", "#35a77a", "#d55454"];
  return { year: trends.year, has_data: trends.has_data && trends.items.length > 0, title: titles[type], scope_note: trends.scope_note, series: trends.series.map((series, index) => ({ ...series, color: palette[index] ?? palette[0]! })), items: trends.items };
}

export function createStatisticsExport(key: StatisticsExportKey, filters: StatisticsExportFilters = {}, year?: number, month?: number, outputFormat: ExportFormat = "xlsx"): Promise<ExportMutationData> {
  if (year !== undefined) assertYear(year);
  if (month !== undefined) {
    assertMonth(month);
    if (year === undefined) throw new RangeError("按月份导出时必须选择统计年份");
  }
  const input: { export_type: ExportType; output_format: ExportFormat; year?: number; month?: number; building_id?: string; parking_ledger_id?: string } = { export_type: key as ExportType, output_format: outputFormat };
  if (year !== undefined) input.year = year;
  if (month !== undefined) input.month = month;
  if (filters.buildingId) input.building_id = filters.buildingId;
  if (filters.parkingLedgerId) input.parking_ledger_id = filters.parkingLedgerId;
  return createExport(input);
}

export type StatisticsApi = {
  getFilterOptions(): Promise<StatisticsFilterOptions>;
  getDashboard(filters: StatisticsFilters): Promise<StatisticsDashboard>;
  getOverview(year: number, paymentType: StatisticsPaymentType, filters?: StatisticsExportFilters): Promise<StatisticsOverview>;
  getSummary(year: number): Promise<StatisticsSummary>;
  getArrears(year: number, page?: number, pageSize?: number, filters?: StatisticsExportFilters & { month?: number }): Promise<PropertyFeeArrearsData>;
  getFeeTrends(year: number, filters?: StatisticsExportFilters): Promise<RoomUtilityTrends>;
  getTrend(type: StatisticsTrendType, year: number, filters?: StatisticsExportFilters): Promise<StatisticsTrends>;
  getPropertyFeeTrends(year: number, filters?: StatisticsExportFilters): Promise<PropertyFeeTrends>;
  getOccupancy(): Promise<OccupancyStatistics>;
  getShopSummary(year: number): Promise<ShopStatisticsCard>;
  getShopDetails(page?: number, pageSize?: number, filters?: StatisticsExportFilters): Promise<ShopStatisticsDetailData>;
  getRoomDetails(page?: number, pageSize?: number, filters?: RoomStatisticsDetailFilters): Promise<RoomStatisticsDetailData>;
  getPropertyFeeDetails(year: number, month: number, page?: number, pageSize?: number, filters?: StatisticsExportFilters): Promise<PropertyFeeStatisticsDetailData>;
  getShopArrears(year: number, page?: number, pageSize?: number, filters?: StatisticsExportFilters): Promise<ShopFeeArrearsData>;
  getShopFeeDetails(year: number, month: number, page?: number, pageSize?: number, filters?: StatisticsExportFilters): Promise<ShopFeeStatisticsDetailData>;
  getUtilityDetails(year: number, month: number, page?: number, pageSize?: number, filters?: StatisticsExportFilters): Promise<UtilityStatisticsDetailData>;
  getShopFeeTrends(year: number, filters?: StatisticsExportFilters): Promise<ShopFeeTrends>;
  getParkingSummary(year: number): Promise<ParkingStatisticsCard>;
  getParkingDetails(page?: number, pageSize?: number, filters?: StatisticsExportFilters): Promise<ParkingStatisticsDetailData>;
};

export const statisticsApi: StatisticsApi = {
  getFilterOptions: () => get<StatisticsFilterOptions>("/statistics/filter-options"),
  getDashboard: (filters) => { assertYear(filters.year); if (filters.month !== undefined) assertMonth(filters.month); return get<StatisticsDashboard>(`/statistics/dashboard${queryString({ year: filters.year, month: filters.month, data_type: filters.data_type, building_id: filters.building_id, parking_ledger_id: filters.parking_ledger_id })}`); },
  getOverview: (year, paymentType, filters) => { assertYear(year); return get<StatisticsOverview>(`/statistics/overview${queryString({ year, payment_type: paymentType, ...exportQuery(filters) })}`); },
  getSummary: (year) => { assertYear(year); return get<StatisticsSummary>(`/statistics/summary${queryString({ year })}`); },
  getArrears: (year, page = 1, pageSize = 20, filters) => { assertYear(year); assertPage(page, pageSize, "欠费明细"); if (filters?.month !== undefined) assertMonth(filters.month); return get<PropertyFeeArrearsData>(`/statistics/arrears${queryString({ year, page, page_size: pageSize, month: filters?.month, ...exportQuery(filters) })}`); },
  getFeeTrends: (year, filters) => { assertYear(year); return get<RoomUtilityTrends>(`/statistics/fee-trends${queryString({ year, ...exportQuery(filters) })}`); },
  getTrend: (type, year, filters) => { assertYear(year); return get<StatisticsTrends>(`/statistics/trends${queryString({ trend_type: type, year, ...exportQuery(filters) })}`); },
  getPropertyFeeTrends: (year, filters) => { assertYear(year); return get<PropertyFeeTrends>(`/statistics/property-fee-trends${queryString({ year, ...exportQuery(filters) })}`); },
  getOccupancy: () => get<OccupancyStatistics>("/statistics/occupancy"),
  getShopSummary: (year) => { assertYear(year); return get<ShopStatisticsCard>(`/statistics/shop-summary${queryString({ year })}`); },
  getShopDetails: (page = 1, pageSize = 20, filters) => { assertPage(page, pageSize, "商铺统计详情"); return get<ShopStatisticsDetailData>(`/statistics/shop-details${queryString({ page, page_size: pageSize, ...exportQuery(filters) })}`); },
  getRoomDetails: (page = 1, pageSize = 20, filters) => { assertPage(page, pageSize, "楼栋统计详情"); return get<RoomStatisticsDetailData>(`/statistics/room-details${queryString({ page, page_size: pageSize, ...exportQuery(filters), keyword: filters?.keyword })}`); },
  getPropertyFeeDetails: (year, month, page = 1, pageSize = 20, filters) => { assertYear(year); assertMonth(month); assertPage(page, pageSize, "物业费统计详情"); return get<PropertyFeeStatisticsDetailData>(`/statistics/property-fee-details${queryString({ year, month, page, page_size: pageSize, ...exportQuery(filters) })}`); },
  getShopArrears: (year, page = 1, pageSize = 20, filters) => { assertYear(year); assertPage(page, pageSize, "商铺费欠费明细"); return get<ShopFeeArrearsData>(`/statistics/shop-arrears${queryString({ year, page, page_size: pageSize, ...exportQuery(filters) })}`); },
  getShopFeeDetails: (year, month, page = 1, pageSize = 20, filters) => { assertYear(year); assertMonth(month); assertPage(page, pageSize, "商铺缴费统计详情"); return get<ShopFeeStatisticsDetailData>(`/statistics/shop-fee-details${queryString({ year, month, page, page_size: pageSize, ...exportQuery(filters) })}`); },
  getUtilityDetails: (year, month, page = 1, pageSize = 20, filters) => { assertYear(year); assertMonth(month); assertPage(page, pageSize, "水电统计详情"); return get<UtilityStatisticsDetailData>(`/statistics/utility-details${queryString({ year, month, page, page_size: pageSize, ...exportQuery(filters) })}`); },
  getShopFeeTrends: (year, filters) => { assertYear(year); return get<ShopFeeTrends>(`/statistics/shop-fee-trends${queryString({ year, ...exportQuery(filters) })}`); },
  getParkingSummary: (year) => { assertYear(year); return get<ParkingStatisticsCard>(`/statistics/parking-summary${queryString({ year })}`); },
  getParkingDetails: (page = 1, pageSize = 20, filters) => { assertPage(page, pageSize, "车位统计详情"); return get<ParkingStatisticsDetailData>(`/statistics/parking-details${queryString({ page, page_size: pageSize, ...exportQuery(filters) })}`); },
};

export async function listStatisticsRoomFeatureRooms(filters: { feature_code: RoomFeatureCode; building_id?: string; cursor?: string; page_size?: number }): Promise<StatisticsRoomFeatureRoomListData> {
  return get<StatisticsRoomFeatureRoomListData>(`/statistics/room-features/${filters.feature_code}/rooms${queryString({ building_id: filters.building_id, cursor: filters.cursor, page_size: filters.page_size ?? 30 })}`);
}
export async function listStatisticsRoomGroupRooms(filters: { group_code: StatisticsRoomGroupCode; building_id?: string; year: number; cursor?: string; page_size?: number }): Promise<StatisticsRoomGroupRoomListData> {
  assertYear(filters.year);
  return get<StatisticsRoomGroupRoomListData>(`/statistics/room-groups/${filters.group_code}/rooms${queryString({ year: filters.year, building_id: filters.building_id, cursor: filters.cursor, page_size: filters.page_size ?? 30 })}`);
}

export type StatisticsDashboardRequest = { promise: Promise<StatisticsDashboard>; abort: () => void };
export function getStatisticsDashboard(filters: { year: number; month?: number; building_id?: string; asset_type?: string; include_room_features?: boolean; data_type?: StatisticsDataType }): StatisticsDashboardRequest {
  const dataType = filters.data_type ?? (filters.asset_type === "utility" ? "utilities" : filters.asset_type === "property" ? "property_fee" : filters.asset_type === "shop" ? "shop" : filters.asset_type === "parking" ? "parking" : "all");
  const operation = requestCancelable<StatisticsDashboard>({ path: `/statistics/dashboard${queryString({ year: filters.year, month: filters.month, data_type: dataType, building_id: filters.building_id })}` });
  return { promise: operation.promise.then((response) => response.data), abort: operation.abort };
}

// Legacy names retained only so preview fixtures can be migrated independently.
export type StatisticsDashboardData = StatisticsDashboard & {
  filters: { year: number };
  summary: { metrics: readonly unknown[] };
  payment_status: { items: readonly unknown[] };
  fee_trends: { series: readonly unknown[] };
  asset_trends: { series: readonly unknown[] };
};
