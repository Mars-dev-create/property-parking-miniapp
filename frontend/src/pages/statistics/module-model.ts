import type { StatisticsDataType } from "@/services/statistics";

export type StatisticsOverviewModule =
  | "building_utilities"
  | "property_fee"
  | "parking"
  | "shop";

export type StatisticsModuleCardType = Exclude<StatisticsDataType, "all">;

export type StatisticsModuleCardSpec = {
  type: StatisticsModuleCardType;
  title: string;
  icon: string;
  tone: string;
};

export type StatisticsModuleConfig = {
  key: StatisticsOverviewModule;
  title: string;
  entryLabel: string;
  description: string;
  cards: readonly StatisticsModuleCardSpec[];
};

const MODULE_CONFIGS: Record<StatisticsOverviewModule, StatisticsModuleConfig> = {
  building_utilities: {
    key: "building_utilities",
    title: "楼栋与水电",
    entryLabel: "水电费",
    description: "",
    cards: [
      { type: "structure", title: "楼栋数据", icon: "楼", tone: "structure" },
      { type: "utilities", title: "水电费统计", icon: "水", tone: "utilities" },
    ],
  },
  property_fee: {
    key: "property_fee",
    title: "物业费",
    entryLabel: "物业",
    description: "",
    cards: [{ type: "property_fee", title: "物业费统计", icon: "费", tone: "property_fee" }],
  },
  parking: {
    key: "parking",
    title: "车位",
    entryLabel: "车位",
    description: "",
    cards: [{ type: "parking", title: "车位统计", icon: "车", tone: "parking" }],
  },
  shop: {
    key: "shop",
    title: "商铺",
    entryLabel: "商铺",
    description: "",
    cards: [
      { type: "shop", title: "商铺数据", icon: "铺", tone: "shop" },
      { type: "shop_fee", title: "商铺缴费", icon: "缴", tone: "shop_fee" },
    ],
  },
};

export function getStatisticsModuleConfig(module: StatisticsOverviewModule): StatisticsModuleConfig {
  return MODULE_CONFIGS[module];
}

export function statisticsModuleRoute(module: StatisticsOverviewModule): string {
  return {
    building_utilities: "/pages/statistics/building-utilities/index",
    property_fee: "/pages/statistics/property-fee/index",
    parking: "/pages/statistics/parking/index",
    shop: "/pages/statistics/shop/index",
  }[module];
}

export function statisticsModuleCardIsLocked(
  card: unknown,
): boolean {
  return card === null || card === undefined;
}

export function statisticsDetailRoute(input: {
  type: StatisticsModuleCardType;
  year: number;
  month?: number;
  buildingId?: string;
  parkingLedgerId?: string;
}): string {
  const query = [`type=${encodeURIComponent(input.type)}`, `year=${input.year}`];
  if (input.month) query.push(`month=${input.month}`);
  if (input.buildingId) query.push(`building_id=${encodeURIComponent(input.buildingId)}`);
  if (input.parkingLedgerId) query.push(`parking_ledger_id=${encodeURIComponent(input.parkingLedgerId)}`);
  return `/pages/statistics/detail/index?${query.join("&")}`;
}

export function statisticsArrearsRoute(input: {
  year: number;
  month?: number;
  buildingId?: string;
}): string {
  const query = [`year=${input.year}`];
  if (input.month) query.push(`month=${input.month}`);
  if (input.buildingId) query.push(`building_id=${encodeURIComponent(input.buildingId)}`);
  return `/pages/statistics/arrears/index?${query.join("&")}`;
}

export function statisticsRoomFeaturesRoute(input: {
  featureCode?: string;
  buildingId?: string;
} = {}): string {
  const query = [`feature_code=${encodeURIComponent(input.featureCode || "pet")}`];
  if (input.buildingId) query.push(`building_id=${encodeURIComponent(input.buildingId)}`);
  return `/pages/statistics/room-features/index?${query.join("&")}`;
}
