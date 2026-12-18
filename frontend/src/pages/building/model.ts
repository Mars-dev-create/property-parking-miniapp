import type {
  BuildingGeneration,
  BuildingStatus,
  BuildingPlanInput,
  LivingStatus,
  NewSubjectInput,
  NewVehicleInput,
  PlateColor,
  SubjectContactLabel,
  SubjectData,
  SubjectSearchInput,
  SubjectType,
  RoomDetailData,
  RoomBillingStatus,
  RoomFeatureItemData,
  RoomGridItemData,
  RoomOwnerRegistrationStatus,
  RoomSubjectBindingData,
  RoomSubjectRelationType,
  RoomVehicleRelationType,
  UpdateSubjectInput,
  UpdateRoomInput,
  UsagePurpose,
  CustomerType,
  VehicleType,
  VehicleSearchInput,
  RoomFeatureCode,
} from "@/services/buildings";
import {
  ROOM_MARK_CODES,
  ROOM_MARK_COLORS,
  ROOM_MARK_HINTS,
  ROOM_MARK_LABELS,
  isRoomMarkCode,
  roomFeatureCodeToMark,
  roomMarkColor,
  roomMarkHint,
  roomMarkLabel,
} from "@/domain/people/room-marks";
import type { RoomMarkCode } from "@/domain/people/room-marks";

export {
  ROOM_MARK_CODES,
  ROOM_MARK_COLORS,
  ROOM_MARK_HINTS,
  ROOM_MARK_LABELS,
  isRoomMarkCode,
  roomFeatureCodeToMark,
  roomMarkColor,
  roomMarkHint,
  roomMarkLabel,
} from "@/domain/people/room-marks";
export type { RoomMarkCode } from "@/domain/people/room-marks";

export type BuildingDraft = {
  name: string;
  unitCount: string;
  startFloor: string;
  highestFloor: string;
  defaultRoomsPerFloor: string;
  skippedFloors: string;
  refugeFloors?: string;
  excludedRoomNumbers?: string;
};

export type BuildingDraftField = keyof BuildingDraft;

export type BuildingDraftValidation =
  | { ok: true; value: BuildingPlanInput }
  | { ok: false; field: BuildingDraftField; message: string };

export type RoomGridRow = {
  floorNo: string;
  rooms: RoomGridItemData[];
};

export type BuildingAction = "delete";

export type RoomDraft = {
  roomNo: string;
  /** 显示名：允许用户自定义，楼层不是标准 4 层制时（如 3A01）可自行覆盖自动拼出的名称。 */
  displayName: string;
  areaSqm: string;
  livingStatus: LivingStatus;
  roomTags: string;
  usagePurpose: UsagePurpose;
};

export function pickMarkToggleTargets(
  items: RoomFeatureItemData[],
  code: RoomMarkCode,
): RoomFeatureItemData[] {
  const related = items.filter((entry) => roomFeatureCodeToMark(entry.code) === code);
  const selected = related.filter((entry) => entry.presence === "present");
  if (selected.length) return selected;
  return related.slice(0, 1);
}

export function roomGridMarkCodes(room: RoomGridItemData): RoomMarkCode[] {
  const present = new Set<RoomMarkCode>();
  for (const item of room.feature_summary ?? []) {
    const mark = roomFeatureCodeToMark(item.code);
    if (mark) present.add(mark);
  }
  return ROOM_MARK_CODES.filter((code) => present.has(code));
}

export function defaultPropertyFeeYears(businessYear?: number | null): number[] {
  const current = businessYear && businessYear >= 2000 ? businessYear : new Date().getFullYear();
  return [current, current - 1, current - 2];
}

export function formatPropertyFeeAmount(amount: string): string {
  const numeric = Number(amount);
  if (!Number.isFinite(numeric)) return amount;
  return `¥${numeric.toFixed(2)}`;
}

export type PropertyFeeBillStatus = "issued" | "partially_paid" | "paid" | "overdue" | "void";

export type PropertyFeePeriodBill = {
  billId: string;
  periodStart: string;
  periodEnd: string;
  payable: string;
  paid: string;
  outstanding: string;
  status: PropertyFeeBillStatus;
  isOverdue?: boolean;
};

export type PropertyFeePeriodView = {
  title: string;
  feeText: string;
  paidText: string;
  outstandingText: string;
  statusLabel: string;
  overdue: boolean;
  recordedText: string;
  bills: PropertyFeePeriodCard[];
  cards: PropertyFeePeriodCard[];
};

export type PropertyFeePeriodCard = {
  billId: string;
  year: number;
  month: number;
  missing: boolean;
  periodLabel: string;
  statusLabel: string;
  overdue: boolean;
  canRegisterPayment: boolean;
  canVoid: boolean;
  payableText: string;
  paidText: string;
  outstandingText: string;
};

function propertyFeeMonthIndex(value: string): number | null {
  const match = /^(\d{4})-(\d{2})/.exec(value);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  if (!Number.isInteger(year) || month < 1 || month > 12) return null;
  return year * 12 + (month - 1);
}

function propertyFeeCents(value: string): number {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return 0;
  return Math.round(numeric * 100);
}

export function propertyFeeUnpaidTotalText(bills: Array<{ status: string; outstanding: string }>): string {
  const cents = bills.reduce((sum, bill) => {
    if (bill.status === "void") return sum;
    const outstanding = propertyFeeCents(bill.outstanding);
    return sum + Math.max(0, outstanding);
  }, 0);
  const yuan = Math.floor(cents / 100);
  const fen = cents % 100;
  return fen === 0 ? String(yuan) : `${yuan}.${String(fen).padStart(2, "0")}`;
}

function formatPropertyFeeCents(cents: number): string {
  const sign = cents < 0 ? "-" : "";
  const absolute = Math.abs(cents);
  return `${sign}¥${Math.floor(absolute / 100)}.${String(absolute % 100).padStart(2, "0")}`;
}

function propertyFeeSettlementLabel(bill: PropertyFeePeriodBill): string {
  if (bill.status === "void") return "已作废";
  const paid = propertyFeeCents(bill.paid);
  const payable = propertyFeeCents(bill.payable);
  if (bill.status === "paid" || paid >= payable) return "已缴清";
  if (bill.status === "partially_paid" || paid > 0) return "部分缴费";
  return "待缴";
}

export function propertyFeeBillActions(bill: PropertyFeePeriodBill): {
  canRegisterPayment: boolean;
  canVoid: boolean;
} {
  const label = propertyFeeSettlementLabel(bill);
  return {
    canRegisterPayment: label === "待缴" || label === "部分缴费",
    canVoid: label === "待缴",
  };
}

export function propertyFeeCanReversePayment(
  bill: { status: string },
  payment: { source: string; status: string },
): boolean {
  return bill.status !== "void" && payment.source === "manual" && payment.status === "succeeded";
}

export type PropertyFeeScriptLine = {
  periodStart: string;
  outstanding: string;
  status: string;
};

function propertyFeeScriptYuan(cents: number): string {
  const yuan = Math.floor(cents / 100);
  const fen = cents % 100;
  return fen === 0 ? String(yuan) : `${yuan}.${String(fen).padStart(2, "0")}`;
}

function propertyFeeMonthText(value: string): string {
  const match = /^(\d{4})-(\d{2})/.exec(value);
  if (!match) return value;
  return `${Number(match[1])}年${Number(match[2])}月`;
}

/** 同一张月账单只写一次月份；跨月账单才保留起止。 */
export function propertyFeePeriodLabel(periodStart: string, periodEnd: string): string {
  const start = propertyFeeMonthText(periodStart);
  const end = propertyFeeMonthText(periodEnd);
  return start === end ? start : `${start} 至 ${end}`;
}

/** 页面上填写「2026-09-30 14:30」，提交时补上本地时区。已带时区的值原样保留。 */
export function propertyFeePaidAtIso(value: string): string | null {
  const text = value.trim();
  if (!text) return null;
  const local = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?$/.exec(text);
  if (local) {
    const year = Number(local[1]);
    const month = Number(local[2]);
    const day = Number(local[3]);
    const hour = Number(local[4]);
    const minute = Number(local[5]);
    const second = Number(local[6] ?? "0");
    const date = new Date(year, month - 1, day, hour, minute, second);
    if (
      date.getFullYear() !== year ||
      date.getMonth() !== month - 1 ||
      date.getDate() !== day ||
      date.getHours() !== hour ||
      date.getMinutes() !== minute
    ) {
      return null;
    }
    const offset = -date.getTimezoneOffset();
    const sign = offset >= 0 ? "+" : "-";
    const offsetHour = String(Math.floor(Math.abs(offset) / 60)).padStart(2, "0");
    const offsetMinute = String(Math.abs(offset) % 60).padStart(2, "0");
    return `${local[1]}-${local[2]}-${local[3]}T${local[4]}:${local[5]}:${String(second).padStart(2, "0")}${sign}${offsetHour}:${offsetMinute}`;
  }
  if (!/(?:Z|[+-]\d{2}:\d{2})$/.test(text)) return null;
  return Number.isNaN(new Date(text).getTime()) ? null : text;
}

export function propertyFeeCollectionScript(input: {
  kind: "normal" | "urgent";
  community: string;
  houseLabel: string;
  lines: PropertyFeeScriptLine[];
}): string {
  const center = `${input.community}物业服务中心`;
  const unpaid = input.lines
    .filter((line) => line.status !== "void" && propertyFeeCents(line.outstanding) > 0)
    .slice()
    .sort((left, right) => (propertyFeeMonthIndex(left.periodStart) ?? 0) - (propertyFeeMonthIndex(right.periodStart) ?? 0));
  const byYear = new Map<number, PropertyFeeScriptLine[]>();
  unpaid.forEach((line) => {
    const index = propertyFeeMonthIndex(line.periodStart);
    const year = index == null ? 0 : Math.floor(index / 12);
    const group = byYear.get(year) ?? [];
    group.push(line);
    byYear.set(year, group);
  });
  const detail = unpaid.length
    ? [...byYear.entries()]
        .sort((left, right) => left[0] - right[0])
        .map(([year, lines]) => {
          const yearCents = lines.reduce((sum, line) => sum + propertyFeeCents(line.outstanding), 0);
          const months = lines
            .map((line) => `- ${propertyFeeMonthText(line.periodStart)} 未缴${propertyFeeScriptYuan(propertyFeeCents(line.outstanding))}元`)
            .join("\n");
          return `${year}年未缴${propertyFeeScriptYuan(yearCents)}元\n${months}`;
        })
        .join("\n")
    : "当前没有未缴物业费。";
  const total = propertyFeeUnpaidTotalText(input.lines);
  const opening =
    input.kind === "urgent"
      ? `紧急通知：您名下${input.houseLabel}物业费尚未缴清。`
      : `感谢您一直以来对${input.community}物业工作的支持。\n您名下${input.houseLabel}物业费未缴明细：`;
  const closing =
    input.kind === "urgent"
      ? "请您务必尽快缴清未缴金额。\n如有疑问，欢迎随时联系我们协商处理。"
      : "请您方便时尽快完成缴费。\n如有疑问，欢迎随时联系我们。";
  return `尊敬的业主您好！
${opening}
${detail}
未缴合计人民币${total}元。
${closing}
【${center}】`;
}

function propertyFeeBillOverdue(bill: PropertyFeePeriodBill): boolean {
  if (typeof bill.isOverdue === "boolean") return bill.isOverdue;
  return bill.status === "overdue" && propertyFeeSettlementLabel(bill) !== "已缴清";
}

export type PropertyFeeMonthSpan = {
  /** 起始年；区间跨年时 endYear 是结束年。 */
  year: number;
  start: number;
  end: number;
  endYear?: number;
};

/** 跨年区间的结束年；单年区间缺省等于起始年。 */
export function propertyFeeSpanEndYear(span: PropertyFeeMonthSpan): number {
  return span.endYear ?? span.year;
}

/** 与账单 periodStart/periodEnd 同一套的绝对月份序号，跨年可直接比较。 */
export function propertyFeeSpanIndexRange(span: PropertyFeeMonthSpan): { from: number; to: number } {
  return {
    from: span.year * 12 + (span.start - 1),
    to: propertyFeeSpanEndYear(span) * 12 + (span.end - 1),
  };
}

export type PropertyFeeShortcut = "all" | "h1" | "h2" | "quarter" | "recent12";

/** 快捷项直接对应一段连续月份。本季度和「今年以来」按当天所在年，不跟当前选中的年份。 */
export function propertyFeeShortcutSpan(key: PropertyFeeShortcut, year: number, today: Date): PropertyFeeMonthSpan {
  const currentYear = today.getFullYear();
  const currentMonth = today.getMonth() + 1;
  if (key === "all") return { year, start: 1, end: 12 };
  if (key === "h1") return { year, start: 1, end: 6 };
  if (key === "h2") return { year, start: 7, end: 12 };
  if (key === "quarter") {
    const start = Math.floor((currentMonth - 1) / 3) * 3 + 1;
    return { year: currentYear, start, end: start + 2 };
  }
  return { year: currentYear, start: 1, end: currentMonth };
}

/** 整年、半年优先于「今年以来」，避免 6 月或 12 月时两个快捷项抢同一个区间。 */
export function propertyFeeActiveShortcut(span: PropertyFeeMonthSpan, today: Date): PropertyFeeShortcut | null {
  if (propertyFeeSpanEndYear(span) !== span.year) return null;
  const currentYear = today.getFullYear();
  const currentMonth = today.getMonth() + 1;
  const quarterStart = Math.floor((currentMonth - 1) / 3) * 3 + 1;
  if (span.start === 1 && span.end === 12) return "all";
  if (span.start === 1 && span.end === 6) return "h1";
  if (span.start === 7 && span.end === 12) return "h2";
  if (span.year === currentYear && span.start === quarterStart && span.end === quarterStart + 2) return "quarter";
  if (span.year === currentYear && span.start === 1 && span.end === currentMonth) return "recent12";
  return null;
}

export function propertyFeeSpanLabel(span: PropertyFeeMonthSpan): string {
  const endYear = propertyFeeSpanEndYear(span);
  if (endYear !== span.year) return `${span.year} 年 ${span.start} 月 – ${endYear} 年 ${span.end} 月`;
  if (span.start === 1 && span.end === 12) return `${span.year} 年 · 整年`;
  if (span.start === span.end) return `${span.year} 年 · ${span.start} 月`;
  return `${span.year} 年 · ${span.start}-${span.end} 月`;
}

/** 概览卡上的紧凑标题：2026年 / 2026年3月 / 2026年3-6月 / 2026年10月-2027年3月。 */
export function propertyFeeSpanTitle(span: PropertyFeeMonthSpan): string {
  const endYear = propertyFeeSpanEndYear(span);
  if (endYear !== span.year) return `${span.year}年${span.start}月-${endYear}年${span.end}月`;
  if (span.start === 1 && span.end === 12) return `${span.year}年`;
  if (span.start === span.end) return `${span.year}年${span.start}月`;
  return `${span.year}年${span.start}-${span.end}月`;
}

export type PropertyFeeMonthAnchor = { year: number; month: number };

/** 第一次点某月作为起点；再点另一个月，框选两端之间的连续月份。点同一格则是单月，再点则重新开始。 */
export function propertyFeeApplyMonth(
  span: PropertyFeeMonthSpan,
  anchor: PropertyFeeMonthAnchor | null,
  picked: PropertyFeeMonthAnchor,
): { span: PropertyFeeMonthSpan; anchor: PropertyFeeMonthAnchor | null } {
  const single: PropertyFeeMonthSpan = { year: picked.year, start: picked.month, end: picked.month };
  if (anchor == null) return { span: single, anchor: picked };
  if (anchor.year === picked.year && anchor.month === picked.month) {
    return { span: single, anchor: null };
  }
  const anchorIndex = anchor.year * 12 + (anchor.month - 1);
  const pickedIndex = picked.year * 12 + (picked.month - 1);
  const from = Math.min(anchorIndex, pickedIndex);
  const to = Math.max(anchorIndex, pickedIndex);
  const startYear = Math.floor(from / 12);
  const endYear = Math.floor(to / 12);
  return {
    span: {
      year: startYear,
      start: (from % 12) + 1,
      end: (to % 12) + 1,
      ...(endYear === startYear ? {} : { endYear }),
    },
    anchor: null,
  };
}

function propertyFeeViewSpan(
  year: number,
  month: number | "all",
  monthEnd?: number,
  monthEndYear?: number,
): PropertyFeeMonthSpan {
  if (month === "all") return { year, start: 1, end: 12 };
  const end = monthEnd ?? month;
  const rawEndYear = monthEndYear ?? year;
  const from = year * 12 + (month - 1);
  const to = rawEndYear * 12 + (end - 1);
  const low = Math.min(from, to);
  const high = Math.max(from, to);
  const startYear = Math.floor(low / 12);
  const spanEndYear = Math.floor(high / 12);
  return {
    year: startYear,
    start: (low % 12) + 1,
    end: (high % 12) + 1,
    ...(spanEndYear === startYear ? {} : { endYear: spanEndYear }),
  };
}

function propertyFeeBillOverlaps(bill: PropertyFeePeriodBill, span: PropertyFeeMonthSpan): boolean {
  const start = propertyFeeMonthIndex(bill.periodStart);
  const end = propertyFeeMonthIndex(bill.periodEnd);
  if (start == null || end == null || end < start) return false;
  const { from, to } = propertyFeeSpanIndexRange(span);
  return start <= to && end >= from;
}

/** 户号物业费页：按所选年或月汇总账单金额和缴费状态。没有账单时只展示该年已登记金额。 */
export function propertyFeePeriodView(input: {
  year: number;
  month: number | "all";
  monthEnd?: number;
  monthEndYear?: number;
  recordedAmount: string | null;
  bills: PropertyFeePeriodBill[];
}): PropertyFeePeriodView {
  const span = propertyFeeViewSpan(input.year, input.month, input.monthEnd, input.monthEndYear);
  const wholeYear = span.start === 1 && span.end === 12 && propertyFeeSpanEndYear(span) === span.year;
  const title = propertyFeeSpanTitle(span);
  const active = input.bills.filter((bill) => bill.status !== "void" && propertyFeeBillOverlaps(bill, span));
  const payable = active.reduce((sum, bill) => sum + propertyFeeCents(bill.payable), 0);
  const paid = active.reduce((sum, bill) => sum + propertyFeeCents(bill.paid), 0);
  const outstanding = active.reduce((sum, bill) => sum + propertyFeeCents(bill.outstanding), 0);
  const statusLabel = !active.length
    ? "尚未出账"
    : active.some((bill) => propertyFeeSettlementLabel(bill) === "部分缴费")
      ? "部分缴费"
      : active.some((bill) => propertyFeeSettlementLabel(bill) === "待缴")
        ? "待缴"
        : "已缴清";
  const overdue = active.some((bill) => propertyFeeBillOverdue(bill));
  const recorded = wholeYear && input.recordedAmount ? formatPropertyFeeAmount(input.recordedAmount) : "";
  return {
    title,
    feeText: active.length ? formatPropertyFeeCents(payable) : recorded || "—",
    paidText: active.length ? formatPropertyFeeCents(paid) : "—",
    outstandingText: active.length ? formatPropertyFeeCents(outstanding) : "—",
    statusLabel,
    overdue,
    recordedText: !active.length && recorded ? recorded : "",
    bills: active
      .slice()
      .sort(
        (left, right) =>
          (propertyFeeMonthIndex(right.periodStart) ?? 0) - (propertyFeeMonthIndex(left.periodStart) ?? 0),
      )
      .map((bill) => propertyFeePeriodCard(bill)),
    cards: propertyFeePeriodCards(span, active),
  };
}

function propertyFeePeriodCard(bill: PropertyFeePeriodBill): PropertyFeePeriodCard {
  const actions = propertyFeeBillActions(bill);
  const index = propertyFeeMonthIndex(bill.periodStart);
  return {
    billId: bill.billId,
    year: index == null ? 0 : Math.floor(index / 12),
    month: index == null ? 1 : (index % 12) + 1,
    missing: false,
    periodLabel: propertyFeePeriodLabel(bill.periodStart, bill.periodEnd),
    statusLabel: propertyFeeSettlementLabel(bill),
    overdue: propertyFeeBillOverdue(bill),
    canRegisterPayment: actions.canRegisterPayment,
    canVoid: actions.canVoid,
    payableText: formatPropertyFeeAmount(bill.payable),
    paidText: formatPropertyFeeAmount(bill.paid),
    outstandingText: formatPropertyFeeAmount(bill.outstanding),
  };
}

/** 所选范围内没有未作废账单的月份补一张空月卡，已有账单的月份不重复。跨年时逐月跨过年度边界。 */
function propertyFeePeriodCards(span: PropertyFeeMonthSpan, bills: PropertyFeePeriodBill[]): PropertyFeePeriodCard[] {
  const { from, to } = propertyFeeSpanIndexRange(span);
  const cards: PropertyFeePeriodCard[] = [];
  for (let index = to; index >= from; index -= 1) {
    const year = Math.floor(index / 12);
    const month = (index % 12) + 1;
    const covering = bills.filter((bill) =>
      propertyFeeBillOverlaps(bill, { year, start: month, end: month }),
    );
    if (!covering.length) {
      cards.push({
        billId: `missing-${year}-${month}`,
        year,
        month,
        missing: true,
        periodLabel: `${year}年${month}月`,
        statusLabel: "尚未出账",
        overdue: false,
        canRegisterPayment: false,
        canVoid: false,
        payableText: "—",
        paidText: "—",
        outstandingText: "—",
      });
      continue;
    }
    covering
      .filter((bill) => propertyFeeMonthIndex(bill.periodStart) === index)
      .forEach((bill) => cards.push(propertyFeePeriodCard(bill)));
  }
  return cards;
}

export type CustomerNatureScore = 1 | 2 | 3 | 4 | 5;

export type CustomerNatureOption = {
  value: CustomerNatureScore;
  label: string;
  title: string;
  description: string;
  color: string;
};

export type CustomerTypeOption = {
  value: CustomerType;
  label: string;
  title: string;
  description: string;
  color: string;
};

export const CUSTOMER_NATURE_COLORS: Record<CustomerNatureScore, string> = {
  5: "#22c55e",
  4: "#3b82f6",
  3: "#94a3b8",
  2: "#f59e0b",
  1: "#ef4444",
};

export const CUSTOMER_TYPE_COLORS: Record<CustomerType, string> = {
  A: "#16a34a",
  B: "#2563eb",
  C: "#f59e0b",
  D: "#ef4444",
};

export const CUSTOMER_NATURE_OPTIONS: ReadonlyArray<CustomerNatureOption> = [
  {
    value: 5,
    title: "忠实客户",
    label: "5分 · 忠实客户",
    description: "影响力强，对物业服务持表扬态度，能影响较大范围业主",
    color: CUSTOMER_NATURE_COLORS[5],
  },
  {
    value: 4,
    title: "满意客户",
    label: "4分 · 满意客户",
    description: "对物业服务持肯定态度，但对其他业主无影响力",
    color: CUSTOMER_NATURE_COLORS[4],
  },
  {
    value: 3,
    title: "中立客户",
    label: "3分 · 中立客户",
    description: "对物业服务不褒不贬",
    color: CUSTOMER_NATURE_COLORS[3],
  },
  {
    value: 2,
    title: "一般负向客户",
    label: "2分 · 一般负向客户",
    description: "对物业服务持否定态度，但对其他业主无影响力",
    color: CUSTOMER_NATURE_COLORS[2],
  },
  {
    value: 1,
    title: "极其负向客户",
    label: "1分 · 极其负向客户",
    description: "影响力强，对物业服务持否定态度，能影响较大范围业主",
    color: CUSTOMER_NATURE_COLORS[1],
  },
];

export const CUSTOMER_TYPE_OPTIONS: ReadonlyArray<CustomerTypeOption> = [
  {
    value: "A",
    title: "重点客户",
    label: "A类 · 重点客户",
    description: "地产/集团领导、政府官员、媒介人士、社区意见领袖、VIP客户",
    color: CUSTOMER_TYPE_COLORS.A,
  },
  {
    value: "B",
    title: "优质客户",
    label: "B类 · 优质客户",
    description: "常提建设性建议、未习惯性欠费、支持物业工作",
    color: CUSTOMER_TYPE_COLORS.B,
  },
  {
    value: "C",
    title: "发展客户",
    label: "C类 · 发展客户",
    description: "有过投诉行为、对物业工作有较大意见",
    color: CUSTOMER_TYPE_COLORS.C,
  },
  {
    value: "D",
    title: "争取客户",
    label: "D类 · 争取客户",
    description: "参与/组织过群诉、长期欠费、被起诉过、易给品牌带来负面影响",
    color: CUSTOMER_TYPE_COLORS.D,
  },
];

export function customerNatureColor(score: number | null | undefined): string | null {
  if (score === 1 || score === 2 || score === 3 || score === 4 || score === 5) {
    return CUSTOMER_NATURE_COLORS[score];
  }
  return null;
}

export function customerTypeColor(type: CustomerType | null | undefined): string | null {
  if (!type) return null;
  return CUSTOMER_TYPE_COLORS[type] ?? null;
}

export function roomGridCustomerType(room: RoomGridItemData): CustomerType | null {
  return room.customer_type ?? null;
}

export type PendingRoomFee = {
  property_fee_mode: "prepay" | "arrears";
  property_fee_months: number;
  property_fee_monthly_fee: string;
  property_fee_period_start: string | null;
  property_fee_period_end: string | null;
};

export type PendingRoomFeature = {
  code: RoomFeatureCode;
  version: number;
  presence: RoomFeatureItemData["presence"];
  quantity: number | null;
  flag_value: boolean | null;
  note: string | null;
};

export type PendingRoomEdit = {
  roomId: string;
  version: number;
  room_no?: string;
  display_name?: string;
  area_sqm?: string | null;
  living_status?: LivingStatus;
  room_tags?: string[];
  usage_purpose?: UsagePurpose;
  customer_nature_score?: number | null;
  customer_type?: CustomerType | null;
  owner_voice?: string;
  fee?: PendingRoomFee;
  features?: PendingRoomFeature[];
  markCodes?: RoomMarkCode[];
};

export function pendingSubmitLabel(count: number): string {
  return `提交所有修改 (${count}项)`;
}

export function pendingRoomEditHasChanges(edit: PendingRoomEdit): boolean {
  return (
    edit.room_no !== undefined ||
    edit.area_sqm !== undefined ||
    edit.living_status !== undefined ||
    edit.room_tags !== undefined ||
    edit.usage_purpose !== undefined ||
    edit.customer_nature_score !== undefined ||
    edit.customer_type !== undefined ||
    edit.owner_voice !== undefined ||
    Boolean(edit.fee) ||
    Boolean(edit.features?.length)
  );
}

export function mergePendingRoomEdits(
  current: PendingRoomEdit | undefined,
  next: PendingRoomEdit,
): PendingRoomEdit {
  if (!current) {
    return next.features ? { ...next, features: [...next.features] } : { ...next };
  }
  const merged: PendingRoomEdit = {
    ...current,
    ...next,
    roomId: next.roomId,
    version: next.version,
  };
  const fee = next.fee ?? current.fee;
  if (fee) merged.fee = fee;
  else delete merged.fee;
  const features = next.features
    ? mergePendingFeatures(current.features, next.features)
    : current.features
      ? [...current.features]
      : undefined;
  if (features) merged.features = features;
  else delete merged.features;
  const markCodes = next.markCodes ?? current.markCodes;
  if (markCodes) merged.markCodes = markCodes;
  else delete merged.markCodes;
  return merged;
}

function mergePendingFeatures(
  current: PendingRoomFeature[] | undefined,
  next: PendingRoomFeature[],
): PendingRoomFeature[] {
  const byCode = new Map((current ?? []).map((item) => [item.code, item]));
  for (const item of next) byCode.set(item.code, item);
  return [...byCode.values()];
}

export function overlayRoomGridWithPending(
  room: RoomGridItemData,
  pending: PendingRoomEdit | undefined,
): RoomGridItemData {
  if (!pending) return room;
  const overlay: RoomGridItemData = {
    ...room,
    room_no: pending.room_no ?? room.room_no,
    display_name: pending.display_name ?? room.display_name,
    living_status: pending.living_status ?? room.living_status,
  };
  if (pending.customer_type !== undefined) overlay.customer_type = pending.customer_type;
  if (pending.markCodes) {
    overlay.feature_summary = pending.markCodes.map((code) => ({
      code,
      label: roomMarkLabel(code),
      quantity: 1,
      unit: null,
    }));
    overlay.feature_extra_count = 0;
  }
  return overlay;
}

export function applyPendingToRoomDetail(
  room: RoomDetailData,
  pending: PendingRoomEdit | undefined,
): RoomDetailData {
  if (!pending) return room;
  return {
    ...room,
    room_no: pending.room_no ?? room.room_no,
    display_name: pending.display_name ?? room.display_name,
    area_sqm: pending.area_sqm !== undefined ? pending.area_sqm : room.area_sqm,
    living_status: pending.living_status ?? room.living_status,
    room_tags: pending.room_tags ?? room.room_tags,
    usage_purpose: pending.usage_purpose ?? room.usage_purpose,
    customer_nature_score:
      pending.customer_nature_score !== undefined
        ? pending.customer_nature_score
        : room.customer_nature_score,
    customer_type:
      pending.customer_type !== undefined ? pending.customer_type : room.customer_type,
    owner_voice: pending.owner_voice ?? room.owner_voice,
    property_fee_mode: pending.fee?.property_fee_mode ?? room.property_fee_mode,
    property_fee_months: pending.fee?.property_fee_months ?? room.property_fee_months,
    property_fee_monthly_fee:
      pending.fee?.property_fee_monthly_fee ?? room.property_fee_monthly_fee,
    property_fee_period_start:
      pending.fee?.property_fee_period_start ?? room.property_fee_period_start,
    property_fee_period_end:
      pending.fee?.property_fee_period_end ?? room.property_fee_period_end,
  };
}

export function applyPendingToFeatures(
  items: RoomFeatureItemData[],
  pending: PendingRoomEdit | undefined,
): RoomFeatureItemData[] {
  if (!pending?.features?.length) return items;
  const byCode = new Map(pending.features.map((item) => [item.code, item]));
  return items.map((item) => {
    const next = byCode.get(item.code);
    if (!next) return item;
    return {
      ...item,
      presence: next.presence,
      quantity: next.quantity,
      flag_value: next.flag_value,
      note: next.note,
    };
  });
}

export function buildRoomUpdateFromPending(edit: PendingRoomEdit): UpdateRoomInput | null {
  const patch: UpdateRoomInput = { version: edit.version };
  if (edit.room_no !== undefined) patch.room_no = edit.room_no;
  if (edit.area_sqm !== undefined) patch.area_sqm = edit.area_sqm;
  if (edit.living_status !== undefined) patch.living_status = edit.living_status;
  if (edit.room_tags !== undefined) patch.room_tags = edit.room_tags;
  if (edit.usage_purpose !== undefined) patch.usage_purpose = edit.usage_purpose;
  if (edit.customer_nature_score !== undefined) {
    patch.customer_nature_score = edit.customer_nature_score;
  }
  if (edit.customer_type !== undefined) patch.customer_type = edit.customer_type;
  if (edit.owner_voice !== undefined) patch.owner_voice = edit.owner_voice;
  if (edit.fee) {
    patch.property_fee_mode = edit.fee.property_fee_mode;
    patch.property_fee_months = edit.fee.property_fee_months;
    patch.property_fee_monthly_fee = edit.fee.property_fee_monthly_fee;
    patch.property_fee_period_start = edit.fee.property_fee_period_start;
    patch.property_fee_period_end = edit.fee.property_fee_period_end;
  }
  return Object.keys(patch).length > 1 ? patch : null;
}

export type RoomDraftField = keyof RoomDraft;
export type RoomDraftValidation =
  | { ok: true; value: UpdateRoomInput }
  | { ok: false; field: RoomDraftField; message: string };

export type SubjectContactDraft = {
  value: string;
  label: SubjectContactLabel;
};

export type SubjectDraft = {
  subjectType: SubjectType;
  individualName: string;
  organizationName: string;
  creditCode: string;
  /** 身份证：个人主体专用，18 位，服务端加密存储。 */
  idCard: string;
  contacts: SubjectContactDraft[];
  note: string;
};

export type SubjectDraftField =
  | "individualName"
  | "organizationName"
  | "creditCode"
  | "idCard"
  | "contacts"
  | "note";
export type SubjectDraftValidation =
  | { ok: true; value: NewSubjectInput }
  | { ok: false; field: SubjectDraftField; message: string };
export type UpdateSubjectDraftValidation =
  | { ok: true; value: UpdateSubjectInput }
  | { ok: false; field: SubjectDraftField; message: string };

export type ExistingSubjectBindingDraft = {
  subjectId: string;
  relationType: RoomSubjectRelationType;
};

export type ExistingSubjectBindingValidation =
  | {
      ok: true;
      value: {
        subject_id: string;
        relation_type: RoomSubjectRelationType;
        source: "manual";
      };
    }
  | { ok: false; field: "subjectId"; message: string };

export type VehicleDraft = {
  plateNumber: string;
  plateColor: PlateColor;
  vehicleType: VehicleType;
  brand: string;
  relationType: RoomVehicleRelationType;
};

export type VehicleDraftField = "plateNumber" | "brand";
export type VehicleDraftValidation =
  | {
      ok: true;
      value: {
        vehicle: NewVehicleInput;
        relation_type: RoomVehicleRelationType;
        source: "manual";
      };
    }
  | { ok: false; field: VehicleDraftField; message: string };

export type ExistingVehicleBindingDraft = {
  vehicleId: string;
  relationType: RoomVehicleRelationType;
};

export type ExistingVehicleBindingValidation =
  | {
      ok: true;
      value: {
        vehicle_id: string;
        relation_type: RoomVehicleRelationType;
        source: "manual";
      };
    }
  | { ok: false; field: "vehicleId"; message: string };

export type SubjectSearchMode = "name" | "phone" | "credit_code";
export type VehicleSearchMode = "plate" | "brand";
export type BusinessSearchValidation<T> =
  | { ok: true; value: T }
  | { ok: false; message: string };

const STATUS_LABELS: Record<BuildingStatus, string> = {
  active: "使用中",
};

const ACTIONS_BY_STATUS: Record<BuildingStatus, BuildingAction[]> = {
  active: ["delete"],
};

export const LIVING_STATUS_COLORS: Record<LivingStatus, string> = {
  unknown: "#e7e2db",
  long_stay: "#0d9488",
  vacation: "#0891b2",
  rented: "#eab308",
  awaiting_rental: "#f97316",
  vacant: "#e7e2db",
  delivered: "#57534e",
  undelivered: "#e7e2db",
  renovating: "#dc2626",
};

export const LIVING_STATUS_OPTIONS: ReadonlyArray<{
  value: LivingStatus;
  label: string;
  color: string;
}> = [
  { value: "unknown", label: "未登记", color: LIVING_STATUS_COLORS.unknown },
  { value: "long_stay", label: "长住", color: LIVING_STATUS_COLORS.long_stay },
  { value: "vacation", label: "度假", color: LIVING_STATUS_COLORS.vacation },
  { value: "rented", label: "已租", color: LIVING_STATUS_COLORS.rented },
  { value: "awaiting_rental", label: "待租", color: LIVING_STATUS_COLORS.awaiting_rental },
  { value: "vacant", label: "空置", color: LIVING_STATUS_COLORS.vacant },
  { value: "delivered", label: "已收楼", color: LIVING_STATUS_COLORS.delivered },
  { value: "undelivered", label: "未收楼", color: LIVING_STATUS_COLORS.undelivered },
  { value: "renovating", label: "装修中", color: LIVING_STATUS_COLORS.renovating },
];

export function livingStatusColor(
  status: LivingStatus | string | null | undefined,
): string {
  if (!status) return LIVING_STATUS_COLORS.unknown;
  return LIVING_STATUS_COLORS[status as LivingStatus] ?? LIVING_STATUS_COLORS.unknown;
}

// The 未登记/未收楼/空置 chips are intentionally light (warm greige), so the
// grid cell text must flip to a dark color for those cells to stay readable.
export function isLivingStatusLight(
  status: LivingStatus | string | null | undefined,
): boolean {
  return status === "unknown" || status === "undelivered" || status === "vacant";
}

export function livingStatusLabel(
  status: LivingStatus | string | null | undefined,
): string {
  return (
    LIVING_STATUS_OPTIONS.find((item) => item.value === status)?.label ?? "未登记"
  );
}

export const LIVING_STATUS_GROUPS: ReadonlyArray<{
  label: string;
  options: ReadonlyArray<{ value: LivingStatus; label: string }>;
}> = [
  {
    label: "自住",
    options: [
      { value: "long_stay", label: "长住" },
      { value: "vacation", label: "度假" },
    ],
  },
  {
    label: "出租",
    options: [
      { value: "rented", label: "已租" },
      { value: "awaiting_rental", label: "待租" },
    ],
  },
  {
    label: "空置",
    options: [
      { value: "delivered", label: "已收楼" },
      { value: "undelivered", label: "未收楼" },
    ],
  },
  {
    label: "其他",
    options: [{ value: "renovating", label: "装修中" }],
  },
];

export const USAGE_PURPOSE_OPTIONS: ReadonlyArray<{
  value: UsagePurpose;
  label: string;
}> = [
  { value: "unknown", label: "未登记" },
  { value: "self_use", label: "自用" },
  { value: "investment", label: "投资" },
  { value: "tenant_use", label: "租户使用" },
];

export const SUBJECT_RELATION_OPTIONS: ReadonlyArray<{
  value: RoomSubjectRelationType;
  label: string;
}> = [
  { value: "primary_owner", label: "主业主" },
  { value: "co_owner", label: "共同业主" },
  { value: "tenant", label: "租户" },
  { value: "operator", label: "经营者" },
  { value: "user", label: "使用人" },
  { value: "contact", label: "联系人" },
];

export const SUBJECT_SEARCH_MODE_OPTIONS: ReadonlyArray<{
  value: SubjectSearchMode;
  label: string;
}> = [
  { value: "name", label: "按名称" },
  { value: "phone", label: "按手机号" },
  { value: "credit_code", label: "按信用代码" },
];

export const SUBJECT_CONTACT_LABEL_OPTIONS: ReadonlyArray<{
  value: SubjectContactLabel;
  label: string;
}> = [
  { value: "mobile", label: "手机" },
  { value: "home", label: "家庭电话" },
  { value: "work", label: "工作电话" },
  { value: "other", label: "其他" },
];

export const VEHICLE_PLATE_COLOR_OPTIONS: ReadonlyArray<{
  value: PlateColor;
  label: string;
}> = [
  { value: "blue", label: "蓝牌" },
  { value: "yellow", label: "黄牌" },
  { value: "green", label: "绿牌" },
  { value: "white", label: "白牌" },
  { value: "black", label: "黑牌" },
  { value: "other", label: "其他" },
];

export const VEHICLE_TYPE_OPTIONS: ReadonlyArray<{
  value: VehicleType;
  label: string;
}> = [
  { value: "small_car", label: "小型汽车" },
  { value: "large_car", label: "大型汽车" },
  { value: "motorcycle", label: "摩托车" },
  { value: "other", label: "其他车辆" },
];

export const VEHICLE_RELATION_OPTIONS: ReadonlyArray<{
  value: RoomVehicleRelationType;
  label: string;
}> = [
  { value: "resident", label: "住户车辆" },
  { value: "tenant", label: "租户车辆" },
  { value: "visitor", label: "访客车辆" },
  { value: "other", label: "其他关系" },
];

export const VEHICLE_SEARCH_MODE_OPTIONS: ReadonlyArray<{
  value: VehicleSearchMode;
  label: string;
}> = [
  { value: "plate", label: "按车牌" },
  { value: "brand", label: "按品牌" },
];

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function parseInteger(
  value: string,
  field: BuildingDraftField,
  label: string,
  minimum: number,
  maximum: number,
): { ok: true; value: number } | { ok: false; field: BuildingDraftField; message: string } {
  const normalized = value.trim();
  if (!/^\d+$/.test(normalized)) {
    return { ok: false, field, message: `${label}请输入整数` };
  }
  const parsed = Number(normalized);
  if (parsed < minimum || parsed > maximum) {
    return {
      ok: false,
      field,
      message: `${label}应在 ${minimum}–${maximum} 之间`,
    };
  }
  return { ok: true, value: parsed };
}

function parseFloor(value: string, label: string): { ok: true; value: number } | { ok: false; message: string } {
  const normalized = value.trim().toUpperCase();
  const basement = /^B(\d{1,2})$/.exec(normalized);
  const parsed = basement ? -Number(basement[1]) : /^-?\d+$/.test(normalized) ? Number(normalized) : NaN;
  if (!Number.isInteger(parsed) || parsed < -20 || parsed > 200 || parsed === 0) {
    return { ok: false, message: `${label}请输入 -20–200 的楼层，地下层可写 B1` };
  }
  return { ok: true, value: parsed };
}

function parseFloorList(
  value: string,
): { ok: true; value: number[] } | { ok: false; message: string } {
  const normalized = value.trim();
  if (!normalized) {
    return { ok: true, value: [] };
  }
  const parts = normalized.split(/[,，\s]+/).filter(Boolean);
  const floors: number[] = [];
  for (const part of parts) {
    const parsed = parseFloor(part, "跳过楼层");
    if (!parsed.ok) return parsed;
    floors.push(parsed.value);
  }
  if (new Set(floors).size !== floors.length) {
    return { ok: false, message: "跳过楼层不能重复" };
  }
  return { ok: true, value: floors.sort((a, b) => a - b) };
}

export function createDefaultBuildingDraft(): BuildingDraft {
  return {
    name: "",
    unitCount: "1",
    startFloor: "",
    highestFloor: "",
    defaultRoomsPerFloor: "",
    skippedFloors: "",
    refugeFloors: "",
    excludedRoomNumbers: "",
  };
}

export function validateBuildingDraft(draft: BuildingDraft): BuildingDraftValidation {
  const name = draft.name.trim().replace(/\s+/g, " ");
  if (!name) {
    return { ok: false, field: "name", message: "请输入楼栋名称" };
  }
  if (name.length > 50) {
    return { ok: false, field: "name", message: "楼栋名称不能超过 50 个字符" };
  }

  const unitCount = parseInteger(draft.unitCount, "unitCount", "单元数", 1, 99);
  if (!unitCount.ok) return unitCount;
  const startFloor = parseFloor(draft.startFloor, "起始楼层");
  if (!startFloor.ok) return { ok: false, field: "startFloor", message: startFloor.message };
  const highestFloor = parseFloor(draft.highestFloor, "最高楼层");
  if (!highestFloor.ok) return { ok: false, field: "highestFloor", message: highestFloor.message };
  if (highestFloor.value < startFloor.value) {
    return { ok: false, field: "highestFloor", message: "最高楼层不能低于起始楼层" };
  }
  const roomsPerFloor = parseInteger(
    draft.defaultRoomsPerFloor,
    "defaultRoomsPerFloor",
    "默认每层户数",
    1,
    50,
  );
  if (!roomsPerFloor.ok) return roomsPerFloor;

  const skippedFloors = parseFloorList(draft.skippedFloors);
  if (!skippedFloors.ok) {
    return { ok: false, field: "skippedFloors", message: skippedFloors.message };
  }
  if (
    skippedFloors.value.some(
      (floor) => floor < startFloor.value || floor > highestFloor.value,
    )
  ) {
    return {
      ok: false,
      field: "skippedFloors",
      message: "跳过楼层必须位于楼栋起止楼层范围内",
    };
  }

  const refugeFloors = parseFloorList(draft.refugeFloors ?? "");
  if (!refugeFloors.ok) return { ok: false, field: "refugeFloors", message: refugeFloors.message };
  if (refugeFloors.value.some((floor) => floor < startFloor.value || floor > highestFloor.value)) {
    return { ok: false, field: "refugeFloors", message: "避难层必须位于楼栋起止楼层范围内" };
  }
  if (refugeFloors.value.some((floor) => skippedFloors.value.includes(floor))) {
    return { ok: false, field: "refugeFloors", message: "避难层不能同时设置为剔除层" };
  }
  const excludedRoomNumbers = (draft.excludedRoomNumbers ?? "")
    .split(/[,，、;；\s\n]+/)
    .map((item) => item.trim().replace(/\s+/g, "").toUpperCase())
    .filter(Boolean);
  if (excludedRoomNumbers.some((item) => item.length > 16)) {
    return { ok: false, field: "excludedRoomNumbers", message: "剔除房号不能超过 16 个字符" };
  }
  if (new Set(excludedRoomNumbers).size !== excludedRoomNumbers.length) {
    return { ok: false, field: "excludedRoomNumbers", message: "剔除房号不能重复" };
  }

  return {
    ok: true,
    value: {
      name,
      start_floor: startFloor.value,
      highest_floor: highestFloor.value,
      default_rooms_per_floor: roomsPerFloor.value,
      numbering_style: "floor_dash_sequence",
      skipped_floors: skippedFloors.value,
      ...(excludedRoomNumbers.length ? { excluded_room_numbers: excludedRoomNumbers } : {}),
      units: Array.from({ length: unitCount.value }, (_, index) => ({
        unit_no: index + 1,
        name: `${index + 1}单元`,
      })),
      floor_overrides: refugeFloors.value.map((floor) => ({
        unit_no: null,
        start_floor: floor,
        end_floor: floor,
        usage: "refuge" as const,
        rooms_per_floor: 0,
      })),
    },
  };
}

export type BuildingDraftEstimate = {
  unitCount: number;
  floorCount: number;
  roomsPerFloor: number;
  roomCount: number;
  adjusted: boolean;
  firstRoom: string;
  lastRoom: string;
};

export function estimateBuildingDraft(draft: BuildingDraft): BuildingDraftEstimate | null {
  const plan = validateBuildingDraft(draft);
  if (!plan.ok || plan.value.units.length < 1) return null;
  const skipped = new Set(plan.value.skipped_floors);
  const refuge = new Set(
    plan.value.floor_overrides.filter((item) => item.usage === "refuge").map((item) => item.start_floor),
  );
  const floors: number[] = [];
  for (let floor = plan.value.start_floor; floor <= plan.value.highest_floor; floor += 1) {
    if (floor === 0 || skipped.has(floor)) continue;
    floors.push(floor);
  }
  if (!floors.length) return null;
  const excluded = new Set((plan.value.excluded_room_numbers ?? []).map((item) => item.toUpperCase()));
  const roomsPerFloor = plan.value.default_rooms_per_floor;
  const width = Math.max(2, String(roomsPerFloor).length);
  let perUnit = 0;
  let firstRoom = "";
  let lastRoom = "";
  for (const floor of floors) {
    if (refuge.has(floor)) continue;
    const label = floor < 0 ? `B${Math.abs(floor)}` : String(floor);
    for (let position = 1; position <= roomsPerFloor; position += 1) {
      const suffix = String(position).padStart(width, "0");
      const display = `${label}-${suffix}`;
      const canonical = display.replace(/[^0-9A-Z]/g, "");
      if (excluded.has(suffix) || excluded.has(display.toUpperCase()) || excluded.has(canonical)) continue;
      perUnit += 1;
      if (!firstRoom) firstRoom = display;
      lastRoom = display;
    }
  }
  const roomCount = perUnit * plan.value.units.length;
  if (roomCount < 1 || !firstRoom) return null;
  return {
    unitCount: plan.value.units.length,
    floorCount: floors.length,
    roomsPerFloor,
    roomCount,
    adjusted: skipped.size > 0 || refuge.size > 0 || excluded.size > 0,
    firstRoom,
    lastRoom,
  };
}


export function buildingStatusLabel(status: BuildingStatus): string {
  return STATUS_LABELS[status];
}

export function roomBillingStatusLabel(status: RoomBillingStatus): string {
  return {
    not_created: "未建账",
    unpaid: "待缴",
    partially_paid: "部分缴",
    overdue: "逾期",
    paid: "已缴",
  }[status];
}

export function roomOwnerRegistrationLabel(
  status: RoomOwnerRegistrationStatus,
): string {
  return status === "registered" ? "已登记" : "未登记";
}

export function availableBuildingActions(status: BuildingStatus): BuildingAction[] {
  return ACTIONS_BY_STATUS[status];
}

export function normalizeBuildingName(value: string): string | null {
  const normalized = value.trim().replace(/\s+/g, " ");
  return normalized.length > 0 && normalized.length <= 50 ? normalized : null;
}

export type BuildingFloorChoice = {
  floorNo: string;
  label: string;
};

export function buildingFloorChoices(
  generation: Pick<BuildingGeneration, "start_floor" | "highest_floor" | "skipped_floors">,
): BuildingFloorChoice[] {
  const skipped = new Set(generation.skipped_floors);
  const floors: BuildingFloorChoice[] = [];
  for (let floor = generation.start_floor; floor <= generation.highest_floor; floor += 1) {
    if (floor === 0 || skipped.has(floor)) continue;
    floors.push({
      floorNo: String(floor),
      label: floor < 0 ? `B${Math.abs(floor)}` : String(floor),
    });
  }
  return floors;
}

export type AdditionalUnitPreview = {
  nextNo: number;
  defaultName: string;
  roomCount: number;
  floorCount: number;
  floorRange: string;
  roomsPerFloorLabel: string;
  roomRule: string;
  empty: boolean;
};

function floorChoiceLabel(floorNo: number): string {
  return floorNo < 0 ? `B${Math.abs(floorNo)}` : String(floorNo);
}

function exclusionKeys(value: string): string[] {
  const normalized = value.toUpperCase();
  const canonical = normalized.replace(/[^0-9A-Z]/g, "");
  return canonical ? [normalized, canonical] : [normalized];
}

export function previewAdditionalUnit(
  generation: BuildingGeneration,
  existingUnitNos: number[],
): AdditionalUnitPreview | null {
  if (existingUnitNos.length < 1) return null;
  const nextNo = Math.max(...existingUnitNos) + 1;
  if (existingUnitNos.length >= 99 || nextNo > 99) return null;

  const skipped = new Set(generation.skipped_floors);
  const floors: number[] = [];
  for (let floor = generation.start_floor; floor <= generation.highest_floor; floor += 1) {
    if (floor === 0 || skipped.has(floor)) continue;
    floors.push(floor);
  }
  const excluded = new Set(
    (generation.excluded_room_numbers ?? []).flatMap((item) => exclusionKeys(item)),
  );
  const displays: string[] = [];
  const occupiedCounts: number[] = [];
  let sample: string[] = [];
  for (const floorNo of floors) {
    let unitOverride: BuildingGeneration["floor_overrides"][number] | null = null;
    let globalOverride: BuildingGeneration["floor_overrides"][number] | null = null;
    for (const override of generation.floor_overrides) {
      if (floorNo < override.start_floor || floorNo > override.end_floor) continue;
      if (override.unit_no === nextNo) unitOverride = override;
      else if (override.unit_no == null) globalOverride = override;
    }
    const override = unitOverride ?? globalOverride;
    const numbering = override?.numbering_style ?? generation.numbering_style;
    let roomNumbers: string[];
    if (override?.room_numbers?.length) {
      roomNumbers = [...override.room_numbers];
    } else {
      const roomsPerFloor = override?.rooms_per_floor ?? generation.default_rooms_per_floor;
      const width = Math.max(2, String(roomsPerFloor).length);
      roomNumbers = Array.from({ length: Math.max(0, roomsPerFloor) }, (_, index) => {
        const suffix = String(index + 1).padStart(width, "0");
        const label = floorChoiceLabel(floorNo);
        return numbering === "floor_sequence" ? `${label}${suffix}` : suffix;
      });
    }
    if (override?.usage === "refuge") roomNumbers = [];
    const floorDisplays = roomNumbers.flatMap((roomNo) => {
      const display = `${floorChoiceLabel(floorNo)}-${roomNo}`;
      const keys = new Set([...exclusionKeys(roomNo), ...exclusionKeys(display)]);
      return [...keys].some((key) => excluded.has(key)) ? [] : [display];
    });
    if (override?.usage !== "refuge") occupiedCounts.push(floorDisplays.length);
    if (floorDisplays.length > 0) sample = floorDisplays;
    displays.push(...floorDisplays);
  }

  const firstFloor = floors[0];
  const lastFloor = floors[floors.length - 1];
  const uniqueCounts = [...new Set(occupiedCounts)];
  const roomRule = sample.length <= 1
    ? (sample[0] ?? "")
    : `${sample[0]} … ${sample[sample.length - 1]}`;
  const floorRange = firstFloor === undefined || lastFloor === undefined
    ? "没有可生成的楼层"
    : firstFloor === lastFloor
      ? `${floorChoiceLabel(firstFloor)} 层`
      : `${floorChoiceLabel(firstFloor)} – ${floorChoiceLabel(lastFloor)} 层`;

  return {
    nextNo,
    defaultName: `${nextNo}单元`,
    roomCount: displays.length,
    floorCount: floors.length,
    floorRange,
    roomsPerFloorLabel: uniqueCounts.length === 0
      ? "0 户"
      : uniqueCounts.length === 1
        ? `${uniqueCounts[0]} 户`
        : `${Math.min(...uniqueCounts)}–${Math.max(...uniqueCounts)} 户`,
    roomRule,
    empty: displays.length < 1,
  };
}

export function manualRoomSuffix(floorLabel: string, value: string): string | null {
  const normalized = value.replace(/\s+/g, "").toUpperCase();
  if (!normalized) return null;
  const prefix = `${floorLabel.toUpperCase()}-`;
  const suffix = normalized.startsWith(prefix) ? normalized.slice(prefix.length) : normalized;
  if (!suffix || suffix.length > 16) return null;
  return suffix;
}

export function buildingListFocusAfterSave(buildingId: string): {
  statisticsBuildingId: string;
  selectedBuildingId: string;
  selectedFilter: "all";
} {
  return {
    statisticsBuildingId: "",
    selectedBuildingId: buildingId,
    selectedFilter: "all",
  };
}

export function buildingActionPayload(
  version: number,
  reason: string,
): { version: number; reason: string } {
  const normalizedReason = reason.trim().replace(/\s+/g, " ");
  return { version, reason: normalizedReason || "用户确认删除" };
}

/**
 * 楼层排序键：数字楼层按数值升序在前，J/3A/夹层这类非数字楼层按字符串升序在后。
 * 与后端 floors.floor_sort_key 保持一致。
 *
 * 服务端对纯数字楼层会输出 int（兼容旧版小程序），其余输出 str，
 * 所以这里统一先转成字符串再判断。
 */
export function floorSortKey(floorNo: string | number): [number, number, string] {
  const text = String(floorNo).trim();
  if (/^-?\d+$/.test(text)) return [0, Number(text), ""];
  return [1, 0, text];
}

export function compareFloorNo(
  left: string | number,
  right: string | number,
): number {
  const [leftKind, leftValue, leftText] = floorSortKey(left);
  const [rightKind, rightValue, rightText] = floorSortKey(right);
  if (leftKind !== rightKind) return leftKind - rightKind;
  if (leftKind === 0) return leftValue - rightValue;
  return leftText.localeCompare(rightText, "zh-CN", { numeric: true });
}

export function groupRoomGrid(items: RoomGridItemData[]): RoomGridRow[] {
  const grouped = new Map<string, RoomGridItemData[]>();
  for (const room of items) {
    // 服务端纯数字楼层输出 int，这里统一成字符串做分组键。
    const key = String(room.floor_no);
    const floorRooms = grouped.get(key) ?? [];
    floorRooms.push(room);
    grouped.set(key, floorRooms);
  }
  return [...grouped.entries()]
    .sort(([left], [right]) => compareFloorNo(left, right))
    .map(([floorNo, rooms]) => ({
      floorNo,
      rooms: rooms.sort((left, right) =>
        left.room_no.localeCompare(right.room_no, "zh-CN", { numeric: true }),
      ),
    }));
}

/** 户号网格不带单元号，合并多单元时由调用方补上，用于同层排序。 */
export type BuildingFloorRoom = RoomGridItemData & { unit_no?: number };

/** 物小业式楼层行：从低到高正序渲染，避难层输出间隔行，剔除层/无房且非避难层不显示。 */
export type BuildingFloorRow =
  | { kind: "rooms"; floorNo: string; rooms: BuildingFloorRoom[] }
  | { kind: "refuge"; floorNo: string };

export function buildingFloorRows(
  rooms: BuildingFloorRoom[],
  generation: {
    start_floor: number;
    highest_floor: number;
    skipped_floors?: number[];
    floor_overrides?: { start_floor: number; end_floor: number; usage: string }[];
  },
  options: { includeRefugeRows?: boolean } = {},
): BuildingFloorRow[] {
  const includeRefugeRows = options.includeRefugeRows ?? true;
  const grouped = new Map<string, BuildingFloorRoom[]>();
  for (const room of rooms) {
    const key = String(room.floor_no);
    const floorRooms = grouped.get(key) ?? [];
    floorRooms.push(room);
    grouped.set(key, floorRooms);
  }
  const refugeFloors = new Set<number>();
  for (const override of generation.floor_overrides ?? []) {
    if (override.usage !== "refuge") continue;
    // 同 start/highest：必须按数字递增，否则字符串拼接会死循环。
    const from = Number(override.start_floor);
    const to = Number(override.end_floor);
    if (!Number.isFinite(from) || !Number.isFinite(to)) continue;
    for (let floor = from; floor <= to; floor += 1) {
      refugeFloors.add(floor);
    }
  }
  const skipped = new Set(generation.skipped_floors ?? []);
  const rows: BuildingFloorRow[] = [];
  const sortRooms = (floorRooms: BuildingFloorRoom[]) =>
    floorRooms.sort(
      (left, right) =>
        (left.unit_no ?? 0) - (right.unit_no ?? 0) ||
        left.room_no.localeCompare(right.room_no, "zh-CN", { numeric: true }),
    );

  // 起止楼层必须按数字用：服务端偶发返回字符串或缺失值时，`floor += 1` 会变成
  // 字符串拼接（"1" -> "11" -> "111"…）导致死循环，整页卡在空白状态。
  const startFloor = Number(generation.start_floor);
  const highestFloor = Number(generation.highest_floor);
  const hasRange = Number.isFinite(startFloor) && Number.isFinite(highestFloor);

  // 数字楼层：按 generation 的起止范围逐层遍历，保留「无户号但属于避难层」的空行。
  if (hasRange) {
    for (let floor = startFloor; floor <= highestFloor; floor += 1) {
      if (skipped.has(floor)) continue;
      const key = String(floor);
      const floorRooms = grouped.get(key);
      if (floorRooms && floorRooms.length) {
        rows.push({ kind: "rooms", floorNo: key, rooms: sortRooms(floorRooms) });
        grouped.delete(key);
      } else if (includeRefugeRows && refugeFloors.has(floor)) {
        rows.push({ kind: "refuge", floorNo: key });
      }
    }
  }

  // 非数字楼层（J、Z、3A、夹层）不在数值区间里，按字符串序追加在数字楼层之后。
  const extras = [...grouped.entries()]
    .filter(([, floorRooms]) => floorRooms.length > 0)
    .sort(([left], [right]) => compareFloorNo(left, right));
  for (const [key, floorRooms] of extras) {
    rows.push({ kind: "rooms", floorNo: key, rooms: sortRooms(floorRooms) });
  }
  return rows;
}

/** 网络失败不把微信的 request:fail 原样展示给用户。 */
export function readableRequestFailure(
  error: { code?: string; message?: string } | null | undefined,
  fallback: string,
): string {
  const message = error?.message ?? "";
  if (!error || error.code === "NETWORK_ERROR" || message.startsWith("request:fail")) {
    return fallback;
  }
  return message || fallback;
}

export function roomSheetIdentity(
  room:
    | Pick<RoomDetailData, "building_name" | "display_name" | "floor_no" | "room_no">
    | null
    | undefined,
): { buildingName: string; roomNo: string } {
  const buildingName = room?.building_name.trim() || "楼栋";
  if (!room) return { buildingName, roomNo: "" };
  const storedNo = room.room_no.trim();
  const displayName = room.display_name.trim();
  const floorLabel = String(room.floor_no);
  const includesFloor =
    Boolean(floorLabel) &&
    storedNo.startsWith(floorLabel) &&
    storedNo.length > floorLabel.length + 1;
  const roomNo = includesFloor ? storedNo : displayName || storedNo;
  return { buildingName, roomNo };
}

export function formatPhoneForDisplay(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) return "";
  const digits = trimmed.replace(/[\s()\-]/g, "");
  const compact = digits.startsWith("+") ? digits : digits.replace(/^00/, "+");
  if (/^\+861[0-9]{10}$/.test(compact)) {
    return compact.slice(3);
  }
  if (/^861[0-9]{10}$/.test(compact)) {
    return compact.slice(2);
  }
  return trimmed;
}

export function roomSubjectContactSummary(item: RoomSubjectBindingData): string {
  const name = item.subject.display_name.trim();
  const phones = item.subject.contacts
    .map((contact) =>
      formatPhoneForDisplay(contact.full_value ?? contact.display_value),
    )
    .filter(Boolean);
  const uniquePhones = [...new Set(phones)];
  const phoneText = uniquePhones.join(" · ");
  if (name && phoneText) return `${name} · ${phoneText}`;
  return name || phoneText;
}

export function roomSubjectCardSummary(items: RoomSubjectBindingData[]): string {
  return items.map(roomSubjectContactSummary).filter(Boolean).join("、");
}

export function createRoomDraft(room: RoomDetailData): RoomDraft {
  return {
    roomNo: room.room_no,
    displayName: room.display_name,
    areaSqm: room.area_sqm ?? "",
    livingStatus: room.living_status,
    roomTags: room.room_tags.join("、"),
    usagePurpose: room.usage_purpose,
  };
}

export function validateRoomDraft(
  draft: RoomDraft,
  version: number,
): RoomDraftValidation {
  const roomNo = draft.roomNo.trim().replace(/\s+/g, "").toUpperCase();
  if (!roomNo || roomNo.length > 16) {
    return { ok: false, field: "roomNo", message: "房号应为 1-16 个字符" };
  }

  const areaSqm = draft.areaSqm.trim();
  if (areaSqm && !/^\d{1,8}(?:\.\d{1,2})?$/.test(areaSqm)) {
    return { ok: false, field: "areaSqm", message: "面积最多保留 2 位小数" };
  }
  if (areaSqm && Number(areaSqm) <= 0) {
    return { ok: false, field: "areaSqm", message: "面积必须大于 0" };
  }

  const roomTags = draft.roomTags
    .split(/[,，、;；\n]+/)
    .map((item) => item.trim().replace(/\s+/g, " "))
    .filter(Boolean);
  if (roomTags.length > 10) {
    return { ok: false, field: "roomTags", message: "标签最多填写 10 项" };
  }
  if (roomTags.some((item) => item.length > 30)) {
    return { ok: false, field: "roomTags", message: "单个标签不能超过 30 个字符" };
  }
  if (new Set(roomTags).size !== roomTags.length) {
    return { ok: false, field: "roomTags", message: "标签不能重复" };
  }

  // 显示名：留空表示沿用后端自动拼的「楼层-房号」；填了就按用户输入保存。
  const displayName = draft.displayName.trim().replace(/\s+/g, " ");
  if (displayName && displayName.length > 50) {
    return { ok: false, field: "displayName", message: "显示名不能超过 50 个字符" };
  }

  return {
    ok: true,
    value: {
      version,
      room_no: roomNo,
      ...(displayName ? { display_name: displayName } : {}),
      area_sqm: areaSqm || null,
      living_status: draft.livingStatus,
      room_tags: roomTags,
      usage_purpose: draft.usagePurpose,
    },
  };
}

export function subjectRelationLabel(relationType: RoomSubjectRelationType): string {
  return (
    SUBJECT_RELATION_OPTIONS.find((option) => option.value === relationType)?.label ??
    relationType
  );
}

export function subjectTypeLabel(subjectType: SubjectType): string {
  return subjectType === "organization" ? "企业主体" : "自然人";
}

export function createSubjectDraft(subject?: SubjectData): SubjectDraft {
  const contacts = subject?.contacts.map((contact) => ({
    value: formatPhoneForDisplay(contact.full_value ?? ""),
    label: contact.label,
  }));
  return {
    subjectType: subject?.subject_type ?? "individual",
    individualName: subject?.individual_name ?? "",
    organizationName: subject?.organization_name ?? "",
    creditCode: subject?.full_credit_code ?? "",
    // 明文只在有 building.write 时返回；没有就留空，编辑时不覆盖已有值。
    idCard: subject?.full_id_card ?? "",
    contacts: contacts?.length ? contacts : [{ value: "", label: "mobile" }],
    note: subject?.note ?? "",
  };
}

function normalizePhone(value: string): string | null {
  const digits = value.replace(/\D/g, "");
  const mobile = digits.startsWith("86") && digits.length === 13 ? digits.slice(2) : digits;
  return /^1\d{10}$/.test(mobile) ? `+86${mobile}` : null;
}

function normalizeCreditCode(value: string): string | null {
  const normalized = value.replace(/[\s-]/g, "").toUpperCase();
  return /^[0-9A-HJ-NPQRTUWXY]{18}$/.test(normalized) ? normalized : null;
}

/** GB 11643-1999 校验位：与服务端算法一致，前端先挡掉明显错误的号码。 */
export function normalizeIdCard(value: string): string | null {
  const normalized = value.replace(/[\s-]/g, "").toUpperCase();
  if (!/^[0-9]{17}[0-9X]$/.test(normalized)) return null;
  const weights = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2];
  const codes = "10X98765432";
  const total = weights.reduce((sum, weight, index) => sum + Number(normalized[index]) * weight, 0);
  return codes[total % 11] === normalized[17] ? normalized : null;
}

export function validateSubjectDraft(draft: SubjectDraft): SubjectDraftValidation {
  const individualName = draft.individualName.trim().replace(/\s+/g, " ");
  const organizationName = draft.organizationName.trim().replace(/\s+/g, " ");
  if (draft.subjectType === "individual") {
    if (!individualName) {
      return { ok: false, field: "individualName", message: "请输入姓名" };
    }
    if (individualName.length > 80) {
      return { ok: false, field: "individualName", message: "姓名不能超过 80 个字符" };
    }
  } else {
    if (!organizationName) {
      return { ok: false, field: "organizationName", message: "请输入企业名称" };
    }
    if (organizationName.length > 160) {
      return { ok: false, field: "organizationName", message: "企业名称不能超过 160 个字符" };
    }
  }

  const creditCode =
    draft.subjectType === "organization" ? normalizeCreditCode(draft.creditCode) : null;
  if (draft.subjectType === "organization" && !creditCode) {
    return { ok: false, field: "creditCode", message: "请输入 18 位统一社会信用代码" };
  }

  // 身份证只属于个人主体；填了就必须通过校验位，留空表示不登记。
  let idCard: string | null = null;
  if (draft.subjectType === "individual" && draft.idCard.trim()) {
    idCard = normalizeIdCard(draft.idCard);
    if (!idCard) {
      return { ok: false, field: "idCard", message: "请输入 18 位有效身份证号" };
    }
  }

  const nonEmptyContacts = draft.contacts.filter((contact) => contact.value.trim());
  if (nonEmptyContacts.length > 10) {
    return { ok: false, field: "contacts", message: "联系电话最多填写 10 个" };
  }
  const normalizedContacts: Array<{
    value: string;
    contact_type: "phone";
    label: SubjectContactLabel;
    is_primary: boolean;
  }> = [];
  for (const [index, contact] of nonEmptyContacts.entries()) {
    const value = normalizePhone(contact.value);
    if (!value) {
      return {
        ok: false,
        field: "contacts",
        message: `第 ${index + 1} 个联系电话必须是 11 位手机号`,
      };
    }
    normalizedContacts.push({
      value,
      contact_type: "phone",
      label: contact.label,
      is_primary: index === 0,
    });
  }
  if (
    new Set(normalizedContacts.map((contact) => contact.value)).size !==
    normalizedContacts.length
  ) {
    return { ok: false, field: "contacts", message: "联系电话不能重复" };
  }

  const note = draft.note.trim().replace(/\s+/g, " ");
  if (note.length > 500) {
    return { ok: false, field: "note", message: "备注不能超过 500 个字符" };
  }

  return {
    ok: true,
    value: {
      subject_type: draft.subjectType,
      individual_name: draft.subjectType === "individual" ? individualName : null,
      organization_name: draft.subjectType === "organization" ? organizationName : null,
      credit_code: draft.subjectType === "organization" ? creditCode : null,
      ...(idCard ? { id_card: idCard } : {}),
      contacts: normalizedContacts,
      note: note || null,
    },
  };
}

export function buildUpdateSubjectInput(
  draft: SubjectDraft,
  version: number,
): UpdateSubjectDraftValidation {
  const result = validateSubjectDraft(draft);
  if (!result.ok) return result;
  const value: UpdateSubjectInput = {
    version,
    contacts: result.value.contacts,
    note: result.value.note ?? null,
  };
  if (draft.subjectType === "individual") {
    value.individual_name = result.value.individual_name ?? null;
    // 更新时显式传 null 表示清除身份证，传值表示覆盖保存
    value.id_card = result.value.id_card ?? null;
  } else {
    value.organization_name = result.value.organization_name ?? null;
    value.credit_code = result.value.credit_code ?? null;
  }
  return { ok: true, value };
}

export function buildSubjectSearchInput(
  mode: SubjectSearchMode,
  query: string,
): BusinessSearchValidation<SubjectSearchInput> {
  const normalized = query.trim().replace(/\s+/g, " ");
  if (!normalized) return { ok: true, value: { page_size: 20 } };
  if (mode === "name") {
    if (normalized.length > 160) {
      return { ok: false, message: "名称搜索内容不能超过 160 个字" };
    }
    return {
      ok: true,
      value: { name: normalized, page_size: 20 },
    };
  }
  if (mode === "phone") {
    const phone = query.replace(/[\s()\-]/g, "");
    if (!/^\+?\d{8,15}$/.test(phone)) {
      return { ok: false, message: "请输入完整手机号或带国家码电话" };
    }
    return { ok: true, value: { phone, page_size: 20 } };
  }
  const creditCode = normalizeCreditCode(query);
  if (!creditCode) {
    return { ok: false, message: "请输入完整的 18 位统一社会信用代码" };
  }
  return { ok: true, value: { credit_code: creditCode, page_size: 20 } };
}

export function validateExistingSubjectBinding(
  draft: ExistingSubjectBindingDraft,
): ExistingSubjectBindingValidation {
  const subjectId = draft.subjectId.trim();
  if (!UUID_PATTERN.test(subjectId)) {
    return { ok: false, field: "subjectId", message: "请选择有效主体" };
  }
  return {
    ok: true,
    value: {
      subject_id: subjectId,
      relation_type: draft.relationType,
      source: "manual",
    },
  };
}

export function validateUnbindReason(
  value: string,
): { ok: true; value: string } | { ok: false; message: string } {
  const reason = value.trim().replace(/\s+/g, " ");
  if (reason.length < 2) {
    return { ok: false, message: "解除原因至少填写 2 个字符" };
  }
  if (reason.length > 500) {
    return { ok: false, message: "解除原因不能超过 500 个字符" };
  }
  return { ok: true, value: reason };
}

/** 车位主体/车辆解除原因选填；只保留长度上限。 */
export function validateOptionalUnbindReason(
  value: string,
): { ok: true; value: string } | { ok: false; message: string } {
  const reason = value.trim().replace(/\s+/g, " ");
  if (reason.length > 500) {
    return { ok: false, message: "解除原因不能超过 500 个字符" };
  }
  return { ok: true, value: reason };
}

export function vehiclePlateColorLabel(plateColor: PlateColor): string {
  return (
    VEHICLE_PLATE_COLOR_OPTIONS.find((option) => option.value === plateColor)?.label ??
    plateColor
  );
}

export function vehicleTypeLabel(vehicleType: VehicleType): string {
  return (
    VEHICLE_TYPE_OPTIONS.find((option) => option.value === vehicleType)?.label ??
    vehicleType
  );
}

export function vehicleRelationLabel(relationType: RoomVehicleRelationType): string {
  return (
    VEHICLE_RELATION_OPTIONS.find((option) => option.value === relationType)?.label ??
    relationType
  );
}

export function createVehicleDraft(): VehicleDraft {
  return {
    plateNumber: "",
    plateColor: "blue",
    vehicleType: "small_car",
    brand: "",
    relationType: "resident",
  };
}

function normalizeVehiclePlate(value: string): string | null {
  const normalized = value
    .normalize("NFKC")
    .trim()
    .toUpperCase()
    .replace(/[\s\-·•]+/g, "");
  return /^[A-Z0-9\u3400-\u4dbf\u4e00-\u9fff]{5,16}$/.test(normalized)
    ? normalized
    : null;
}

export function validateVehicleDraft(draft: VehicleDraft): VehicleDraftValidation {
  const plateNumber = normalizeVehiclePlate(draft.plateNumber);
  if (!plateNumber) {
    return {
      ok: false,
      field: "plateNumber",
      message: "车牌号应为 5–16 个中文、字母或数字",
    };
  }
  const brand = draft.brand.trim().replace(/\s+/g, " ");
  if (brand.length > 80) {
    return { ok: false, field: "brand", message: "车辆品牌不能超过 80 个字符" };
  }
  return {
    ok: true,
    value: {
      vehicle: {
        plate_number: plateNumber,
        plate_color: draft.plateColor,
        vehicle_type: draft.vehicleType,
        brand: brand || null,
      },
      relation_type: draft.relationType,
      source: "manual",
    },
  };
}

export function buildVehicleSearchInput(
  mode: VehicleSearchMode,
  query: string,
): BusinessSearchValidation<VehicleSearchInput> {
  const normalized = query.trim().replace(/\s+/g, " ");
  if (!normalized) return { ok: true, value: { page_size: 20 } };
  if (mode === "brand") {
    if (normalized.length > 80) {
      return { ok: false, message: "品牌搜索内容不能超过 80 个字" };
    }
    return {
      ok: true,
      value: { brand: normalized, page_size: 20 },
    };
  }
  const plateNumber = normalizeVehiclePlate(query);
  if (!plateNumber) {
    return { ok: false, message: "请输入完整车牌号" };
  }
  return {
    ok: true,
    value: { plate_number: plateNumber, page_size: 20 },
  };
}

export type RoomMeterKind = "manual" | "fixed" | "property";

export const ROOM_METER_KIND_OPTIONS: ReadonlyArray<{
  value: RoomMeterKind;
  title: string;
  description: string;
}> = [
  {
    value: "manual",
    title: "业主表 / 手工表",
    description: "物业抄表后向业主收取水电费",
  },
  {
    value: "fixed",
    title: "固定水厂表",
    description: "供水或供电单位直接向住户计费",
  },
  {
    value: "property",
    title: "物业自用表",
    description: "物业办公或公共用水电，费用不向业主分摊",
  },
];

export function defaultRoomMeterKind(
  meters: ReadonlyArray<{ status: string; meter_kind: RoomMeterKind }>,
): RoomMeterKind {
  return meters.find((item) => item.status === "active")?.meter_kind ?? "manual";
}

export type UtilityReadingSource = {
  utility_type: "water" | "electricity";
  billing_year: number;
  billing_month: number;
  previous_reading: string;
  current_reading: string;
  reading_status: string;
};

export function utilityPeriodReadings(
  records: ReadonlyArray<UtilityReadingSource>,
  utilityType: "water" | "electricity",
  year: number,
  month: number,
): { previous: string; current: string } {
  const issued = records.filter(
    (item) =>
      item.utility_type === utilityType &&
      item.reading_status !== "void" &&
      item.reading_status !== "corrected",
  );
  const currentMatches = issued.filter(
    (item) => item.billing_year === year && item.billing_month === month,
  );
  const current = currentMatches[currentMatches.length - 1];
  if (current) {
    return { previous: current.previous_reading, current: current.current_reading };
  }
  const previousMonth = month === 1 ? { year: year - 1, month: 12 } : { year, month: month - 1 };
  const previousMatches = issued.filter(
    (item) =>
      item.billing_year === previousMonth.year && item.billing_month === previousMonth.month,
  );
  const previous = previousMatches[previousMatches.length - 1];
  return { previous: previous?.current_reading ?? "", current: "" };
}

export function meterInitialReading(previous: string, current: string): string {
  const next = current.trim() || previous.trim();
  return next || "0.000";
}

export function validateExistingVehicleBinding(
  draft: ExistingVehicleBindingDraft,
): ExistingVehicleBindingValidation {
  const vehicleId = draft.vehicleId.trim();
  if (!UUID_PATTERN.test(vehicleId)) {
    return { ok: false, field: "vehicleId", message: "请输入有效的 Vehicle ID" };
  }
  return {
    ok: true,
    value: {
      vehicle_id: vehicleId,
      relation_type: draft.relationType,
      source: "manual",
    },
  };
}
