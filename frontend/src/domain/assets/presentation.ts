import type {
  AssetStatus,
  FeeSummaryStatus,
  ParkingDisplayStatus,
  ParkingLocationType,
  ParkingMechanicalLevel,
  ParkingSpaceType,
  ShopOperationStatus,
} from "./types";

export type StatusTone = "blue" | "green" | "orange" | "red" | "gray";

export const ASSET_STATUS_LABELS: Record<AssetStatus, string> = {
  active: "使用中",
};

export const SHOP_OPERATION_LABELS: Record<ShopOperationStatus, string> = {
  vacant: "空置",
  operating: "经营中",
  paused: "暂停经营",
};

export const FEE_STATUS_LABELS: Record<FeeSummaryStatus, string> = {
  none: "暂无账单",
  paid: "已缴清",
  overdue: "欠费",
};

export const PARKING_DISPLAY_LABELS: Record<ParkingDisplayStatus, string> = {
  vacant: "空位",
  reserved: "已预留",
  registered: "已登记",
  overdue: "欠费",
  inactive: "不可用",
};

export const PARKING_LOCATION_LABELS: Record<ParkingLocationType, string> = {
  underground: "地下",
  ground: "地上",
  mixed: "混合",
};

export const PARKING_SPACE_TYPE_LABELS: Record<ParkingSpaceType, string> = {
  normal: "普通车位",
  tandem: "子母车位",
  accessible: "无障碍车位",
  mechanical: "机械车位",
};

export const PARKING_MECHANICAL_LEVEL_LABELS: Record<ParkingMechanicalLevel, string> = {
  upper: "上层",
  middle: "中层",
  lower: "下层",
};

export function parkingSpaceGradeLabel(space: {
  spaceType?: ParkingSpaceType;
  mechanicalLevel?: ParkingMechanicalLevel | null;
}): string {
  const spaceType = space.spaceType ?? "normal";
  const label = PARKING_SPACE_TYPE_LABELS[spaceType];
  if (spaceType !== "mechanical" || !space.mechanicalLevel) return label;
  return `${label} · ${PARKING_MECHANICAL_LEVEL_LABELS[space.mechanicalLevel]}`;
}

export function assetStatusTone(status: AssetStatus): StatusTone {
  return status === "active" ? "blue" : "gray";
}

export function shopOperationTone(status: ShopOperationStatus): StatusTone {
  if (status === "operating") return "green";
  if (status === "paused") return "orange";
  return "gray";
}

export function feeStatusTone(status: FeeSummaryStatus): StatusTone {
  if (status === "overdue") return "red";
  if (status === "paid") return "green";
  return "gray";
}

export function parkingDisplayTone(status: ParkingDisplayStatus): StatusTone {
  if (status === "registered") return "green";
  if (status === "overdue") return "red";
  if (status === "reserved") return "blue";
  return "gray";
}

export function formatArea(value: number | null): string {
  return value === null ? "未填写" : `${value.toFixed(1)} ㎡`;
}
