import type {
  BuildingListData,
  LivingStatus,
  RoomBillingStatus,
  RoomDetailData,
  RoomGridItemData,
} from "@/services/buildings";
import type { ParkingLedgerListData } from "@/services/parking";
import type { ShopFilters, ShopListData } from "@/services/shops";
import type {
  PropertyFeeArrearsData,
  StatisticsDashboardData,
  StatisticsFilterOptions,
} from "@/services/statistics";

export function shouldUsePreviewData(input: {
  developmentPreview: boolean;
  authenticated: boolean;
  /** 游客浏览：未登录也可看演示数据（微信审核要求「先体验功能再授权登录」）。 */
  guestBrowseEnabled?: boolean;
}): boolean {
  if (input.authenticated) return false;
  return input.developmentPreview || Boolean(input.guestBrowseEnabled);
}

const PREVIEW_BUILDINGS: BuildingListData = {
  items: [
    {
      building_id: "00000000-0000-4000-8000-000000000101",
      name: "1 栋",
      status: "active",
      unit_count: 2,
      room_count: 48,
      completeness_status: "incomplete",
      overdue_count: 3,
      version: 1,
    },
    {
      building_id: "00000000-0000-4000-8000-000000000102",
      name: "2 栋",
      status: "active",
      unit_count: 3,
      room_count: 72,
      completeness_status: "incomplete",
      overdue_count: 1,
      version: 1,
    },
    {
      building_id: "00000000-0000-4000-8000-000000000103",
      name: "3 栋（资料完善中）",
      status: "active",
      unit_count: 1,
      room_count: 24,
      completeness_status: "incomplete",
      overdue_count: 0,
      version: 1,
    },
  ],
  next_cursor: null,
  has_more: false,
};

export function getPreviewBuildingList(): BuildingListData {
  return {
    ...PREVIEW_BUILDINGS,
    items: PREVIEW_BUILDINGS.items.map((item) => ({ ...item })),
  };
}

type PreviewRoomSeed = {
  floor: number;
  no: string;
  living: LivingStatus;
  billing: RoomBillingStatus;
};

const PREVIEW_ROOM_SEEDS: PreviewRoomSeed[] = [
  { floor: 1, no: "101", living: "long_stay", billing: "paid" },
  { floor: 1, no: "102", living: "rented", billing: "paid" },
  { floor: 1, no: "103", living: "vacant", billing: "not_created" },
  { floor: 1, no: "104", living: "renovating", billing: "unpaid" },
  { floor: 2, no: "201", living: "vacation", billing: "paid" },
  { floor: 2, no: "202", living: "awaiting_rental", billing: "partially_paid" },
  { floor: 2, no: "203", living: "delivered", billing: "paid" },
  { floor: 2, no: "204", living: "long_stay", billing: "overdue" },
  { floor: 3, no: "301", living: "undelivered", billing: "not_created" },
  { floor: 3, no: "302", living: "unknown", billing: "not_created" },
  { floor: 3, no: "303", living: "long_stay", billing: "paid" },
  { floor: 3, no: "304", living: "rented", billing: "overdue" },
];

function previewRoomId(buildingId: string, floor: number, no: string): string {
  const suffix = buildingId.slice(-4);
  return `00000000-0000-4000-8000-${suffix}${String(floor).padStart(2, "0")}${no}`;
}

export function getPreviewRoomGrid(buildingId: string): RoomGridItemData[] {
  const building = PREVIEW_BUILDINGS.items.find((item) => item.building_id === buildingId);
  const floorCap = building?.room_count && building.room_count < 48 ? 1 : building?.room_count && building.room_count < 72 ? 2 : 3;
  return PREVIEW_ROOM_SEEDS.filter((seed) => seed.floor <= floorCap).map((seed) => ({
    room_id: previewRoomId(buildingId, seed.floor, seed.no),
    floor_no: String(seed.floor),
    room_no: seed.no,
    display_name: seed.no,
    status: "active",
    living_status: seed.living,
    owner_registration_status: seed.living === "unknown" ? "not_registered" : "registered",
    billing_year: 2026,
    // 演示数据也走真实口径：后端不会产出 billing_status="overdue"，逾期是独立的 is_overdue。
    billing_status: seed.billing === "overdue" ? "unpaid" : seed.billing,
    is_overdue: seed.billing === "overdue",
    customer_type: seed.living === "long_stay" ? "A" : seed.living === "rented" ? "B" : null,
    version: 1,
  }));
}

export function getPreviewRoomDetail(roomId: string): RoomDetailData | null {
  for (const building of PREVIEW_BUILDINGS.items) {
    const room = getPreviewRoomGrid(building.building_id).find((item) => item.room_id === roomId);
    if (!room) continue;
    return {
      room_id: room.room_id,
      tenant_id: "00000000-0000-4000-8000-000000000001",
      community_id: "00000000-0000-4000-8000-000000000011",
      building_id: building.building_id,
      building_name: building.name,
      unit_id: "00000000-0000-4000-8000-000000000111",
      unit_no: 1,
      unit_name: "1单元",
      floor_no: String(room.floor_no),
      room_no: room.room_no,
      display_name: room.display_name,
      status: "active",
      version: room.version,
      area_sqm: "89.20",
      living_status: room.living_status,
      room_tags: [],
      usage_purpose: room.living_status === "rented" ? "tenant_use" : "self_use",
      customer_nature_score: null,
      customer_type: room.customer_type ?? null,
      property_fee_mode: "prepay",
      property_fee_months: 12,
      property_fee_monthly_fee: "0.00",
      property_fee_period_start: null,
      property_fee_period_end: null,
      move_in_date: null,
      resident_count: null,
      owner_voice: "",
    };
  }
  return null;
}

const PREVIEW_SHOPS: ShopListData = {
  items: [
    {
      shop_id: "00000000-0000-4000-8000-000000000201",
      building_id: "00000000-0000-4000-8000-000000000101",
      building_name: "1 栋",
      shop_no: "A101",
      name: "老王社区便利店",
      floor_no: 1,
      area_sqm: "86.50",
      business_type: "retail",
      operation_status: "self_operated",
      contact_name: "王建国",
      contact_phone: "13800138000",
      business_hours: "07:30-22:30",
      address: "1 栋一层 A101 铺，紧邻小区南门",
      status: "active",
      version: 1,
      has_remark: true,
    },
    {
      shop_id: "00000000-0000-4000-8000-000000000202",
      building_id: "00000000-0000-4000-8000-000000000102",
      building_name: "2 栋",
      shop_no: "B203",
      name: "川味小厨",
      floor_no: 2,
      area_sqm: "128.00",
      business_type: "catering",
      operation_status: "leased",
      contact_name: "李秀英",
      contact_phone: "13966665678",
      business_hours: "10:00-21:30",
      address: "2 栋二层 B203 铺",
      status: "active",
      version: 2,
      has_remark: false,
    },
    {
      shop_id: "00000000-0000-4000-8000-000000000203",
      building_id: null,
      building_name: null,
      shop_no: "街铺-03",
      name: "邻里生活服务中心",
      floor_no: 1,
      area_sqm: "42.00",
      business_type: "service",
      operation_status: "vacant",
      contact_name: "",
      contact_phone: "",
      business_hours: "",
      address: "",
      status: "active",
      version: 1,
      has_remark: false,
    },
  ],
  next_cursor: null,
  has_more: false,
};

export function getPreviewShopList(filters: ShopFilters = {}): ShopListData {
  const keyword = filters.keyword?.trim().toLowerCase();
  const items = PREVIEW_SHOPS.items.filter((item) => {
    if (filters.building_id && item.building_id !== filters.building_id) return false;
    if (filters.operation_status && item.operation_status !== filters.operation_status) return false;
    if (filters.business_type && item.business_type !== filters.business_type) return false;
    if (
      keyword &&
      !`${item.shop_no} ${item.name ?? ""} ${item.contact_name ?? ""} ${
        item.building_name ?? "独立商铺"
      }`
        .toLowerCase()
        .includes(keyword)
    ) {
      return false;
    }
    return true;
  });
  return { items: items.map((item) => ({ ...item })), next_cursor: null, has_more: false };
}

const PREVIEW_PARKING: ParkingLedgerListData = {
  items: [
    {
      ledger_id: "00000000-0000-4000-8000-000000000301",
      name: "地下车库一期",
      generation_mode: "rules",
      total_spaces: 120,
      registered_spaces: 96,
      occupied_spaces: 72,
      vacant_spaces: 24,
      arrears_spaces: 5,
      status: "active",
      version: 3,
    },
    {
      ledger_id: "00000000-0000-4000-8000-000000000302",
      name: "地面访客车位",
      generation_mode: "explicit",
      total_spaces: 18,
      registered_spaces: 12,
      occupied_spaces: 6,
      vacant_spaces: 6,
      arrears_spaces: 0,
      status: "active",
      version: 1,
    },
  ],
  next_cursor: null,
  has_more: false,
};

export function getPreviewParkingLedgerList(): ParkingLedgerListData {
  return {
    ...PREVIEW_PARKING,
    items: PREVIEW_PARKING.items.map((item) => ({ ...item })),
  };
}

export function getPreviewStatisticsDashboard(year: number): StatisticsDashboardData {
  const safeYear = Number.isFinite(year) && year > 2000 ? year : 2026;
  return {
    year: safeYear,
    selected_month: new Date().getMonth() + 1,
    data_type: "all",
    selected_building_id: null,
    selected_parking_ledger_id: null,
    cards: [
      { key: "structure", total_buildings: 3, active_buildings: 2, total_rooms: 144, completed_rooms: 118, uncompleted_rooms: 26 },
      { key: "property_fee", billed_households: 144, paid_households: 106, unpaid_households: 38, overdue_households: 6, overdue_amount: "1860.00", building_breakdown: [] },
      { key: "shop", total_count: 3, leased_count: 2, rate: "66.7" },
      { key: "shop_fee", billed_shops: 3, paid_shops: 2, unpaid_shops: 1, overdue_shops: 1, overdue_amount: "320.00" },
      { key: "parking", total_count: 138, registered_count: 96, rate: "69.6" },
      { key: "utilities", amount_payable: "2100.00", amount_paid: "900.00", arrears_amount: "1200.00", water_amount: "1000.00", electricity_amount: "1100.00", paid_records: 18, overdue_records: 3 },
    ],
    utility_trends: null,
    utility_source_labels: ["演示数据"],
    filters: { year: safeYear },
    summary: { metrics: [{ code: "building_rooms", label: "住宅户号" }] },
    payment_status: { items: [{ status: "paid" }, { status: "overdue" }, { status: "pending" }, { status: "paid" }, { status: "pending" }] },
    fee_trends: { series: [{ key: "property_fee" }] },
    asset_trends: { series: [{ key: "structure" }] },
  };
}

export function getPreviewStatisticsArrears(year: number): PropertyFeeArrearsData {
  const safeYear = Number.isFinite(year) && year > 2000 ? year : 2026;
  const items: PropertyFeeArrearsData["items"] = [
    {
      bill_id: "00000000-0000-4000-8000-000000000401",
      room_id: "00000000-0000-4000-8000-000000000301",
      building_name: "1 栋",
      unit_name: "1单元",
      room_name: "101",
      billing_year: safeYear,
      amount_payable: "320.00",
      amount_paid: "0.00",
      arrears_amount: "320.00",
      due_date: `${safeYear}-09-20`,
      status: "unpaid",
    },
    {
      bill_id: "00000000-0000-4000-8000-000000000402",
      room_id: "00000000-0000-4000-8000-000000000302",
      building_name: "1 栋",
      unit_name: "1单元",
      room_name: "102",
      billing_year: safeYear,
      amount_payable: "320.00",
      amount_paid: "0.00",
      arrears_amount: "320.00",
      due_date: `${safeYear}-09-20`,
      status: "unpaid",
    },
    {
      bill_id: "00000000-0000-4000-8000-000000000403",
      room_id: "00000000-0000-4000-8000-000000000303",
      building_name: "1 栋",
      unit_name: "2单元",
      room_name: "201",
      billing_year: safeYear,
      amount_payable: "320.00",
      amount_paid: "0.00",
      arrears_amount: "320.00",
      due_date: `${safeYear}-08-01`,
      status: "overdue",
    },
    {
      bill_id: "00000000-0000-4000-8000-000000000404",
      room_id: "00000000-0000-4000-8000-000000000304",
      building_name: "2 栋",
      unit_name: "1单元",
      room_name: "301",
      billing_year: safeYear,
      amount_payable: "480.00",
      amount_paid: "0.00",
      arrears_amount: "480.00",
      due_date: `${safeYear}-07-01`,
      status: "overdue",
    },
  ];
  return {
    year: safeYear,
    summary: { households: items.length, amount: "1440.00" },
    items,
    total: items.length,
    page: 1,
    page_size: 50,
  };
}

export function getPreviewStatisticsFilterOptions(year: number): StatisticsFilterOptions {
  const safeYear = Number.isFinite(year) && year > 2000 ? year : 2026;
  return {
    years: [safeYear],
    buildings: PREVIEW_BUILDINGS.items.map((item) => ({ id: item.building_id, label: item.name })),
    parking_ledgers: PREVIEW_PARKING.items.map((item) => ({ id: item.ledger_id, label: item.name })),
    data_types: ["all", "structure", "property_fee", "shop", "shop_fee", "parking", "utilities"],
    available_export_keys: [],
  };
}
