export const STATISTICS_ROOM_FEATURE_CHIPS = [
  { code: "elderly", label: "老人" },
  { code: "child", label: "小孩" },
  { code: "pet", label: "宠物" },
  { code: "disabled", label: "残障" },
  { code: "party_member", label: "党员" },
  { code: "low_income_household", label: "低保" },
  { code: "for_sale", label: "在售" },
  { code: "vehicle", label: "车辆" },
] as const;

export type StatisticsRoomFeatureChipCode =
  (typeof STATISTICS_ROOM_FEATURE_CHIPS)[number]["code"];

const STATISTICS_ROOM_FEATURE_CHIP_CODES = new Set<string>(
  STATISTICS_ROOM_FEATURE_CHIPS.map((item) => item.code),
);

export function isStatisticsRoomFeatureChipCode(
  value: unknown,
): value is StatisticsRoomFeatureChipCode {
  return STATISTICS_ROOM_FEATURE_CHIP_CODES.has(String(value));
}

export function resolveStatisticsRoomFeatureCode(
  raw: unknown,
): StatisticsRoomFeatureChipCode {
  return isStatisticsRoomFeatureChipCode(raw) ? raw : "pet";
}

export function statisticsRoomFeaturePageTitle(
  code: StatisticsRoomFeatureChipCode,
): string {
  const chip = STATISTICS_ROOM_FEATURE_CHIPS.find((item) => item.code === code);
  return `${chip?.label ?? "宠物"}户号`;
}

export function statisticsRoomFeatureValueLabel(input: {
  chipCode: StatisticsRoomFeatureChipCode;
  valueKind: "flag" | "quantity";
  quantity: number | null;
  flagValue: boolean | null;
  unit?: string | null;
}): string {
  if (input.chipCode === "pet") return "已确认";
  if (input.valueKind === "flag") return input.flagValue ? "已确认" : "否";
  return `${input.quantity ?? 0}${input.unit ?? ""}`;
}

export type StatisticsLoadContext =
  | { ready: true; businessYear: number }
  | { ready: false; errorMessage: string };

export type StatisticsLifecycleEvent = "hide" | "unload";

export type StatisticsLifecycleEffects = {
  cancelRequest: boolean;
  stopPolling: boolean;
};

export type StatisticsDonutInput = {
  status: string;
  ratioBasisPoints: number | null;
};

export type StatisticsDonutSegment = {
  status: string;
  startBasisPoints: number;
  endBasisPoints: number;
};

export type StatisticsDonutValueInput = {
  status: string;
  value: number | null;
};

export type StatisticsPaymentAnalysisInput = {
  billedHouseholds: number;
  paidHouseholds: number;
  unpaidHouseholds: number;
  overdueHouseholds: number;
};

export type StatisticsPaymentAnalysis = {
  totalHouseholds: number;
  paidHouseholds: number;
  unpaidHouseholds: number;
  overdueHouseholds: number;
  normalHouseholds: number;
};

export function buildStatisticsPaymentAnalysis(
  input: StatisticsPaymentAnalysisInput,
): StatisticsPaymentAnalysis {
  const billedHouseholds = Math.max(0, input.billedHouseholds);
  const paidHouseholds = Math.max(0, input.paidHouseholds);
  const unpaidHouseholds = Math.max(0, input.unpaidHouseholds);
  const overdueHouseholds = Math.max(0, input.overdueHouseholds);
  return {
    totalHouseholds: billedHouseholds,
    paidHouseholds,
    unpaidHouseholds,
    overdueHouseholds,
    normalHouseholds: Math.max(0, unpaidHouseholds - overdueHouseholds),
  };
}

export const STATISTICS_HOMEPAGE_ARREARS_PAGE_SIZE = 50;

export type PaymentArrearsSourceItem = {
  room_id: string;
  building_name: string;
  unit_name: string;
  room_name: string;
  due_date: string;
  status: "unpaid" | "overdue";
};

export type PaymentArrearsRoomItem = {
  roomId: string;
  roomLabel: string;
  overdueMonths: number;
  status: "unpaid" | "overdue";
};

export type PaymentArrearsRoomGroupKey = "unpaid" | "overdue";

export type PaymentArrearsRoomGroup = {
  key: PaymentArrearsRoomGroupKey;
  title: string;
  count: number;
  rooms: PaymentArrearsRoomItem[];
};

function parseIsoDate(value: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (!year || month < 1 || month > 12 || day < 1 || day > 31) return null;
  return new Date(year, month - 1, day);
}

export function countArrearsMonths(dueDate: string, today: Date): number {
  const due = parseIsoDate(dueDate);
  if (!due) return 1;
  const current = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  if (current < due) return 1;
  const months =
    (current.getFullYear() - due.getFullYear()) * 12 + (current.getMonth() - due.getMonth());
  return Math.max(1, months);
}

export function formatPaymentArrearsRoomLabel(item: PaymentArrearsSourceItem): string {
  const buildingName = item.building_name.trim();
  const roomName = item.room_name.trim();
  if (buildingName && roomName) return `${buildingName} · ${roomName}`;
  if (roomName) return roomName;
  return [buildingName, item.unit_name].filter((part) => part.trim()).join(" · ");
}

function comparePaymentArrearsRooms(
  left: PaymentArrearsRoomItem,
  right: PaymentArrearsRoomItem,
): number {
  if (right.overdueMonths !== left.overdueMonths) return right.overdueMonths - left.overdueMonths;
  return left.roomLabel.localeCompare(right.roomLabel, "zh-CN");
}

export function buildPaymentArrearsRoomGroups(
  items: readonly PaymentArrearsSourceItem[],
  today: Date = new Date(),
): PaymentArrearsRoomGroup[] {
  const rooms = new Map<string, PaymentArrearsRoomItem>();
  for (const item of items) {
    const overdueMonths = countArrearsMonths(item.due_date, today);
    const existing = rooms.get(item.room_id);
    rooms.set(item.room_id, {
      roomId: item.room_id,
      roomLabel: formatPaymentArrearsRoomLabel(item),
      overdueMonths: existing ? Math.max(existing.overdueMonths, overdueMonths) : overdueMonths,
      status: existing?.status === "overdue" || item.status === "overdue" ? "overdue" : "unpaid",
    });
  }
  const unpaid = [...rooms.values()]
    .filter((item) => item.status === "unpaid")
    .sort(comparePaymentArrearsRooms);
  const overdue = [...rooms.values()]
    .filter((item) => item.status === "overdue")
    .sort(comparePaymentArrearsRooms);
  return [
    { key: "unpaid" as const, title: "未缴 · 房号列表", count: unpaid.length, rooms: unpaid },
    { key: "overdue" as const, title: "逾期 · 房号列表", count: overdue.length, rooms: overdue },
  ].filter((group) => group.count > 0);
}

export function defaultPaymentArrearsExpandedKey(
  groups: readonly PaymentArrearsRoomGroup[],
): PaymentArrearsRoomGroupKey | null {
  return groups[0]?.key ?? null;
}

export const STATISTICS_HOMEPAGE_REMARK_SEARCH_PAGE_SIZE = 20;

export type ResidenceRemarkSearchSourceItem = {
  building_name: string;
  unit_name: string;
  floor_no: number;
  room_no: string;
  display_name: string;
  room_tags?: readonly string[];
};

export type ResidenceRemarkSearchItem = {
  key: string;
  roomLabel: string;
  remark: string;
};

export function normalizeResidenceRemarkKeyword(value: string): string {
  return value.trim();
}

export function buildResidenceRemarkSearchItems(
  items: readonly ResidenceRemarkSearchSourceItem[],
): ResidenceRemarkSearchItem[] {
  return items.map((item) => {
    const roomName = item.display_name.trim() || item.room_no.trim();
    const buildingName = item.building_name.trim();
    return {
      key: [buildingName, item.unit_name, String(item.floor_no), item.room_no]
        .filter((part) => String(part).trim())
        .join("-"),
      roomLabel: buildingName && roomName ? `${buildingName} · ${roomName}` : roomName || buildingName,
      remark: (item.room_tags ?? []).filter((tag) => tag.trim()).join("、"),
    };
  });
}

export type StatisticsAssetTrendPointInput = {
  snapshotMonth: string;
  primaryRatioBasisPoints: number | null;
  secondaryRatioBasisPoints?: number | null;
};

export type StatisticsAssetTrendConnector = {
  horizontalTopPercent: number;
  verticalTopPercent: number;
  verticalHeightPercent: number;
};

export type StatisticsAssetTrendChartPoint = StatisticsAssetTrendPointInput & {
  key: string;
  label: string;
  shortLabel: string;
  primaryTopPercent: number | null;
  secondaryTopPercent: number | null;
  primaryConnector: StatisticsAssetTrendConnector | null;
  secondaryConnector: StatisticsAssetTrendConnector | null;
  missingMonthsAfter: number;
};

export type StatisticsAssetTrendPresentation = "empty" | "list" | "chart";

export function resolveStatisticsLoadContext(
  businessYear: number | null,
): StatisticsLoadContext {
  if (!businessYear) {
    return {
      ready: false,
      errorMessage: "当前小区业务年度尚未就绪，请重新加载或重新选择小区",
    };
  }
  return { ready: true, businessYear };
}

export function statisticsLifecycleEffects(
  event: StatisticsLifecycleEvent,
): StatisticsLifecycleEffects {
  return {
    cancelRequest: event === "unload",
    stopPolling: true,
  };
}

export function buildStatisticsDonutSegments(
  items: StatisticsDonutInput[],
): StatisticsDonutSegment[] {
  const weights = items.map((item) =>
    Math.max(0, Math.min(10_000, item.ratioBasisPoints ?? 0)),
  );
  const totalWeight = weights.reduce((total, weight) => total + weight, 0);
  if (totalWeight === 0) {
    return items.map((item) => ({
      status: item.status,
      startBasisPoints: 0,
      endBasisPoints: 0,
    }));
  }

  let lastPositiveIndex = -1;
  weights.forEach((weight, index) => {
    if (weight > 0) lastPositiveIndex = index;
  });
  let cursor = 0;
  return items.map((item, index) => {
    const startBasisPoints = cursor;
    if (weights[index] === 0) {
      return {
        status: item.status,
        startBasisPoints,
        endBasisPoints: startBasisPoints,
      };
    }

    cursor =
      index === lastPositiveIndex
        ? 10_000
        : cursor + (weights[index]! / totalWeight) * 10_000;
    return {
      status: item.status,
      startBasisPoints,
      endBasisPoints: cursor,
    };
  });
}

export function buildStatisticsDonutSegmentsFromValues(
  items: StatisticsDonutValueInput[],
): StatisticsDonutSegment[] {
  const values = items.map((item) => Math.max(0, item.value ?? 0));
  const totalValue = values.reduce((total, value) => total + value, 0);
  return buildStatisticsDonutSegments(
    items.map((item, index) => ({
      status: item.status,
      ratioBasisPoints:
        totalValue > 0 ? (values[index]! / totalValue) * 10_000 : 0,
    })),
  );
}

export function statisticsRelativeBarPercent(
  value: number | null,
  maximum: number,
): number {
  if (value === null || value <= 0 || maximum <= 0) return 0;
  return Math.min(100, (value / maximum) * 100);
}

function parseSnapshotMonth(value: string): { year: number; month: number } | null {
  const match = /^(\d{4})-(\d{2})-\d{2}$/.exec(value);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  if (!year || month < 1 || month > 12) return null;
  return { year, month };
}

function monthOrdinal(value: string): number | null {
  const parsed = parseSnapshotMonth(value);
  return parsed ? parsed.year * 12 + parsed.month - 1 : null;
}

function ratioTopPercent(value: number | null | undefined): number | null {
  if (value === null || value === undefined) return null;
  return 100 - Math.max(0, Math.min(10_000, value)) / 100;
}

function connector(
  currentTop: number | null,
  nextTop: number | null,
  missingMonthsAfter: number,
): StatisticsAssetTrendConnector | null {
  if (currentTop === null || nextTop === null || missingMonthsAfter > 0) return null;
  return {
    horizontalTopPercent: currentTop,
    verticalTopPercent: Math.min(currentTop, nextTop),
    verticalHeightPercent: Math.abs(currentTop - nextTop),
  };
}

export function statisticsAssetTrendPresentation(
  points: StatisticsAssetTrendPointInput[],
): StatisticsAssetTrendPresentation {
  if (!points.length) return "empty";
  return points.filter((point) => point.primaryRatioBasisPoints !== null).length >= 4
    ? "chart"
    : "list";
}

export function buildStatisticsAssetTrendChart(
  points: StatisticsAssetTrendPointInput[],
): StatisticsAssetTrendChartPoint[] {
  const sorted = [...points].sort((left, right) =>
    left.snapshotMonth.localeCompare(right.snapshotMonth),
  );
  return sorted.map((point, index) => {
    const parsed = parseSnapshotMonth(point.snapshotMonth);
    const next = sorted[index + 1];
    const currentOrdinal = monthOrdinal(point.snapshotMonth);
    const nextOrdinal = next ? monthOrdinal(next.snapshotMonth) : null;
    const missingMonthsAfter =
      currentOrdinal !== null && nextOrdinal !== null
        ? Math.max(0, nextOrdinal - currentOrdinal - 1)
        : 0;
    const primaryTopPercent = ratioTopPercent(point.primaryRatioBasisPoints);
    const secondaryTopPercent = ratioTopPercent(point.secondaryRatioBasisPoints);
    const nextPrimaryTopPercent = ratioTopPercent(next?.primaryRatioBasisPoints);
    const nextSecondaryTopPercent = ratioTopPercent(next?.secondaryRatioBasisPoints);
    return {
      ...point,
      key: point.snapshotMonth,
      label: parsed ? `${parsed.year}年${parsed.month}月` : point.snapshotMonth,
      shortLabel: parsed ? `${parsed.month}月` : point.snapshotMonth,
      primaryTopPercent,
      secondaryTopPercent,
      primaryConnector: connector(
        primaryTopPercent,
        nextPrimaryTopPercent,
        missingMonthsAfter,
      ),
      secondaryConnector: connector(
        secondaryTopPercent,
        nextSecondaryTopPercent,
        missingMonthsAfter,
      ),
      missingMonthsAfter,
    };
  });
}
