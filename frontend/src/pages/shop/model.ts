import type {
  CreateShopInput,
  ShopBusinessType,
  ShopDetail,
  ShopOperationStatus,
  ShopStatus,
  ShopSubjectBindingData,
  ShopSubjectRelationType,
} from "@/services/shops";

export const OWNER_RELATION_OPTIONS: ReadonlyArray<{
  value: ShopSubjectRelationType;
  label: string;
}> = [{ value: "owner", label: "业主" }];

export const TENANT_RELATION_OPTIONS: ReadonlyArray<{
  value: ShopSubjectRelationType;
  label: string;
}> = [{ value: "tenant", label: "租户" }];

export function isShopTenantBinding(item: ShopSubjectBindingData): boolean {
  return item.relation_type === "tenant";
}

export function shopOwnerBindings(
  items: readonly ShopSubjectBindingData[],
): ShopSubjectBindingData[] {
  return items.filter((item) => item.relation_type === "owner");
}

export function shopTenantBindings(
  items: readonly ShopSubjectBindingData[],
): ShopSubjectBindingData[] {
  return items.filter(isShopTenantBinding);
}

export type ShopDraft = {
  buildingId: string;
  shopNo: string;
  name: string;
  floorNo: string;
  areaSqm: string;
  businessType: ShopBusinessType;
  operationStatus: ShopOperationStatus;
  contactName: string;
  contactPhone: string;
  businessHours: string;
  address: string;
  remark: string;
};

export type ShopDraftField =
  | "shopNo"
  | "name"
  | "floorNo"
  | "areaSqm"
  | "contactName"
  | "contactPhone"
  | "businessHours"
  | "address";
export type ShopDraftValidation =
  | { ok: true; value: CreateShopInput }
  | { ok: false; field: ShopDraftField; message: string };

export const SHOP_STATUS_OPTIONS = [
  { value: "", label: "全部资产" },
  { value: "active", label: "使用中" },
] as const;

export const SHOP_BUSINESS_OPTIONS = [
  { value: "retail", label: "零售" },
  { value: "catering", label: "餐饮" },
  { value: "service", label: "生活服务" },
  { value: "office", label: "办公" },
  { value: "warehouse", label: "仓储" },
  { value: "other", label: "其他" },
] as const;

export const SHOP_OPERATION_OPTIONS = [
  { value: "unverified", label: "待核验" },
  { value: "self_operated", label: "自营" },
  { value: "leased", label: "出租" },
  { value: "vacant", label: "空置" },
  { value: "renovating", label: "装修中" },
] as const;

export const SHOP_OPERATION_FILTER_OPTIONS = [
  { value: "", label: "全部经营状态" },
  ...SHOP_OPERATION_OPTIONS,
] as const;

export const SHOP_BUSINESS_FILTER_OPTIONS = [
  { value: "", label: "全部经营类型" },
  ...SHOP_BUSINESS_OPTIONS,
] as const;

export function shopStatusLabel(status: ShopStatus): string {
  return status === "active" ? "使用中" : status;
}

export function shopBusinessLabel(value: ShopBusinessType): string {
  return SHOP_BUSINESS_OPTIONS.find((item) => item.value === value)?.label ?? value;
}

export function shopOperationLabel(value: ShopOperationStatus): string {
  return SHOP_OPERATION_OPTIONS.find((item) => item.value === value)?.label ?? value;
}

const BUSINESS_TIME_PART = "(?:[01]\\d|2[0-3]):[0-5]\\d";
const BUSINESS_HOURS_RE = new RegExp(`^(${BUSINESS_TIME_PART})-(${BUSINESS_TIME_PART})$`);

/**
 * 解析 "HH:mm-HH:mm" 形式的营业时间为开始/结束时间；不符合格式返回 null。
 */
export function parseBusinessHours(value: string): { start: string; end: string } | null {
  const match = BUSINESS_HOURS_RE.exec(String(value ?? "").trim());
  if (!match) return null;
  return { start: match[1]!, end: match[2]! };
}

/**
 * 由开始/结束时间生成 "HH:mm-HH:mm" 字符串（两个时间点必须均已填写）。
 */
export function formatBusinessHours(start: string, end: string): string {
  return `${start}-${end}`;
}

/**
 * 商铺负责人/租户信息卡摘要：姓名与联系电话，多条以顿号连接。
 */
export function shopSubjectCardSummary(items: readonly ShopSubjectBindingData[]): string {
  return items
    .map((item) => {
      const name = item.subject.display_name.trim();
      const phones = item.subject.contacts
        .map((contact) => contact.full_value ?? contact.display_value)
        .filter(Boolean);
      const uniquePhones = [...new Set(phones)];
      const phoneText = uniquePhones.join(" · ");
      if (name && phoneText) return `${name} · ${phoneText}`;
      return name || phoneText;
    })
    .filter(Boolean)
    .join("、");
}

export type ShopRelationCopy = {
  value: string;
  sub: string;
  empty: boolean;
};

export function shopSubjectRelationCopy(
  items: readonly ShopSubjectBindingData[],
  role: "owner" | "tenant",
): ShopRelationCopy {
  const primary = items.find((item) => item.is_primary) ?? items[0];
  if (!primary) {
    return {
      value: "未登记",
      sub: role === "owner" ? "尚未登记业主" : "尚未登记租户",
      empty: true,
    };
  }
  const extra = items.length - 1;
  const roleLabel = role === "owner" ? "业主" : "租户";
  const rank = primary.is_primary ? `主${roleLabel}` : roleLabel;
  return {
    value: extra > 0 ? `${primary.subject.display_name} 等 ${items.length} 人` : primary.subject.display_name,
    sub: `${rank} · 已登记`,
    empty: false,
  };
}

/** 商铺费的待缴与应缴口径只有一处实现，详情卡与独立页都走这里。 */
export function shopFeeTotals(
  bills: readonly ShopBillData[],
): { payableCents: number; outstandingCents: number; count: number } {
  let payableCents = 0;
  let outstandingCents = 0;
  let count = 0;
  for (const bill of bills) {
    if (bill.status === "void") continue;
    count += 1;
    payableCents = addYuanCents(payableCents, bill.amount_payable);
    outstandingCents = addYuanCents(outstandingCents, bill.outstanding_amount);
  }
  return { payableCents, outstandingCents, count };
}

/** 最近一期已生效账单，按账期结束日比较。 */
export function shopLatestActiveBill(
  bills: readonly ShopBillData[],
): ShopBillData | null {
  return bills
    .filter((bill) => bill.status !== "void")
    .reduce<ShopBillData | null>(
      (latest, bill) =>
        !latest || bill.billing_period_end > latest.billing_period_end ? bill : latest,
      null,
    );
}

export function shopUtilityRelationCopy(
  meters: readonly { utility_type: "water" | "electricity"; status: string }[],
  records: readonly UtilityRecordData[],
): ShopRelationCopy {
  const activeMeters = meters.filter((meter) => meter.status === "active");
  const water = activeMeters.filter((meter) => meter.utility_type === "water").length;
  const electricity = activeMeters.filter((meter) => meter.utility_type === "electricity").length;
  const activeRecords = records.filter((record) => !isUtilitySuperseded(record));
  if (!activeMeters.length && !activeRecords.length) {
    return { value: "暂无表计", sub: "尚未登记水电", empty: true };
  }
  const latest = activeRecords.reduce((month, record) => Math.max(month, record.billing_month), 0);
  return {
    value: `水表 ${water} · 电表 ${electricity}`,
    sub: latest > 0 ? `${String(latest).padStart(2, "0")} 月已生效` : "已登记表计",
    empty: false,
  };
}

export function shopBillPeriodLabel(start: string, end: string): string {
  const startKey = start.slice(0, 7);
  const endKey = end.slice(0, 7);
  if (startKey === endKey) return startKey;
  const startYear = startKey.slice(0, 4);
  const endYear = endKey.slice(0, 4);
  if (startYear === endYear) return `${startYear}-${startKey.slice(5, 7)}–${endKey.slice(5, 7)}`;
  return `${startKey}–${endKey}`;
}

export function shopBillStatusLabel(status: string): string {
  if (status === "partially_paid") return "部分缴";
  if (status === "paid") return "已缴";
  if (status === "overdue") return "逾期";
  if (status === "void") return "已作废";
  return "待缴";
}

// 设计稿金额使用千分位分组（¥7,776.00）；非纯数字（负数流水等）原样返回。
export function formatYuanGrouped(value: string): string {
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(value.trim());
  if (!match) return `¥${value}`;
  const grouped = (match[1] ?? "").replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `¥${grouped}.${match[2] ?? "00"}`;
}

export function shopBillSubline(
  bill: Pick<ShopBillData, "amount_paid" | "due_date" | "status">,
): string {
  const paid = Number(bill.amount_paid);
  const due = `到期 ${bill.due_date}`;
  if (bill.status === "paid") return paid > 0 ? `已缴 ${formatYuanGrouped(bill.amount_paid)}` : due;
  if (paid > 0) return `已缴 ${formatYuanGrouped(bill.amount_paid)} · ${due}`;
  return due;
}

export type ShopNumberMode = "numeric" | "suffix_letter" | "prefix_letter";

export type ShopNumberRule = {
  mode: ShopNumberMode;
  /** numeric 与 prefix_letter 是起始数字，suffix_letter 是共用门牌号 */
  startNo: string;
  /** 递增间隔，suffix_letter 不使用 */
  step: string;
  /** suffix_letter 的起始字母，prefix_letter 的固定前缀 */
  letter: string;
  count: string;
};

export const SHOP_NUMBER_MODE_OPTIONS: ReadonlyArray<{ value: ShopNumberMode; label: string }> = [
  { value: "numeric", label: "纯数字" },
  { value: "suffix_letter", label: "数字+字母" },
  { value: "prefix_letter", label: "字母+数字" },
];

export function emptyShopNumberRule(): ShopNumberRule {
  return { mode: "numeric", startNo: "", step: "1", letter: "A", count: "1" };
}

/** A, B, ... Z, AA, AB，超过 Z 继续进位，不会跳回符号。 */
export function letterAt(index: number): string {
  let value = index;
  let out = "";
  do {
    out = String.fromCharCode(65 + (value % 26)) + out;
    value = Math.floor(value / 26) - 1;
  } while (value >= 0);
  return out;
}

function positiveInt(value: string, fallback: number): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return fallback;
  return Math.max(1, Math.floor(parsed));
}

function stepValue(value: string): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return 1;
  return Math.max(1, Math.floor(parsed));
}

/** 保留原数字的位数：09 + 2 -> 11 而不是 9 + 2 = 11 后丢掉前导零。 */
function incrementDigits(digits: string, offset: number): string {
  return String(Number(digits) + offset).padStart(digits.length, "0");
}

/**
 * 按规则展开门牌号段。三种编号方式：
 * - numeric：101 + 间隔 1 + 5 间 -> 101..105
 * - suffix_letter：101 + 从 A 起 + 3 间 -> 101A、101B、101C
 * - prefix_letter：前缀 A + 101 + 间隔 1 + 3 间 -> A101、A102、A103
 * 必填项为空时返回空数组，表单可以留空。
 */
/** 一次批量创建的上限：页面文案按这个数显示，实际生成也必须按它截断。 */
export const SHOP_BATCH_MAX = 50;

export function shopNoRange(rule: ShopNumberRule): string[] {
  const startNo = rule.startNo.trim();
  const count = Math.min(positiveInt(rule.count, 1), SHOP_BATCH_MAX);

  if (rule.mode === "suffix_letter") {
    if (!startNo) return [];
    const letter = (rule.letter.trim() || "A").toUpperCase();
    const baseIndex = letter.charCodeAt(0) - 65;
    const start = baseIndex >= 0 && baseIndex < 26 ? baseIndex : 0;
    return Array.from({ length: count }, (_, index) => `${startNo}${letterAt(start + index)}`);
  }

  if (rule.mode === "prefix_letter") {
    if (!startNo) return [];
    const prefix = rule.letter.trim();
    if (!prefix) return [];
    const matched = startNo.match(/^(.*?)(\d+)$/);
    if (!matched) return [];
    const head = matched[1] ?? "";
    const digits = matched[2] ?? "0";
    const step = stepValue(rule.step);
    return Array.from(
      { length: count },
      (_, index) => `${prefix}${head}${incrementDigits(digits, index * step)}`,
    );
  }

  if (!startNo) return [];
  const matched = startNo.match(/^(.*?)(\d+)$/);
  if (!matched) return [];
  const head = matched[1] ?? "";
  const digits = matched[2] ?? "0";
  const step = stepValue(rule.step);
  return Array.from(
    { length: count },
    (_, index) => `${head}${incrementDigits(digits, index * step)}`,
  );
}

export function emptyShopDraft(): ShopDraft {
  return {
    buildingId: "",
    shopNo: "",
    name: "",
    floorNo: "1",
    areaSqm: "",
    businessType: "retail",
    operationStatus: "vacant",
    contactName: "",
    contactPhone: "",
    businessHours: "",
    address: "",
    remark: "",
  };
}

export function validateShopDraft(draft: ShopDraft): ShopDraftValidation {
  const shopNo = String(draft.shopNo ?? "").trim().replace(/\s+/g, " ");
  if (!shopNo) return { ok: false, field: "shopNo", message: "请输入商户门牌号" };
  if (shopNo.length > 32) {
    return { ok: false, field: "shopNo", message: "商户门牌号不能超过 32 个字符" };
  }
  const floorText = String(draft.floorNo ?? "").trim();
  const floorNo = Number(floorText);
  if (!Number.isInteger(floorNo) || floorNo < -20 || floorNo > 200 || floorNo === 0) {
    return { ok: false, field: "floorNo", message: "楼层需为 -20 至 200，且不能为 0" };
  }
  const areaText = String(draft.areaSqm ?? "").trim();
  const area = Number(areaText);
  if (!Number.isFinite(area) || area <= 0) {
    return { ok: false, field: "areaSqm", message: "请输入大于 0 的商铺面积" };
  }
  if (!/^\d{1,8}(\.\d{1,2})?$/.test(areaText)) {
    return { ok: false, field: "areaSqm", message: "面积最多保留 2 位小数" };
  }
  const name = String(draft.name ?? "").trim() || null;
  if (name && name.length > 80) {
    return { ok: false, field: "name", message: "商铺名称不能超过 80 个字符" };
  }
  const contactName = String(draft.contactName ?? "").trim() || null;
  if (contactName && contactName.length > 80) {
    return { ok: false, field: "contactName", message: "联系人不能超过 80 个字符" };
  }
  const contactPhone = String(draft.contactPhone ?? "").replace(/\D/g, "") || null;
  if (contactPhone && !/^1[3-9]\d{9}$/.test(contactPhone)) {
    return { ok: false, field: "contactPhone", message: "请输入正确的 11 位手机号" };
  }
  const businessHours = String(draft.businessHours ?? "").trim() || null;
  if (businessHours && parseBusinessHours(businessHours) === null) {
    return { ok: false, field: "businessHours", message: "营业时间格式应为 HH:mm-HH:mm" };
  }
  const address = String(draft.address ?? "").trim() || null;
  if (address && address.length > 200) {
    return { ok: false, field: "address", message: "详细地址不能超过 200 个字符" };
  }
  return {
    ok: true,
    value: {
      building_id: String(draft.buildingId ?? "") || null,
      shop_no: shopNo,
      name,
      floor_no: floorNo,
      area_sqm: area.toFixed(2),
      business_type: draft.businessType,
      operation_status: draft.operationStatus,
      contact_name: contactName,
      contact_phone: contactPhone,
      business_hours: businessHours,
      address,
      remark: String(draft.remark ?? "").trim() || null,
    },
  };
}

const SHOP_EDITABLE_FIELDS: (keyof CreateShopInput)[] = [
  "building_id",
  "shop_no",
  "name",
  "floor_no",
  "area_sqm",
  "business_type",
  "operation_status",
  "contact_name",
  "contact_phone",
  "business_hours",
  "address",
  "remark",
];

/**
 * 返回相对当前详情实际变化的部分更新载荷；
 * 没有变化时返回 null，避免把未改动的手机号/备注当作“已变更”重复加密。
 */
export function buildShopUpdate(
  validation: CreateShopInput,
  detail: ShopDetail,
): Partial<CreateShopInput> | null {
  const changes: Partial<CreateShopInput> = {};
  for (const field of SHOP_EDITABLE_FIELDS) {
    const next = validation[field] ?? null;
    const current = detail[field] ?? null;
    if (next !== current) {
      (changes as Record<string, unknown>)[field] = next;
    }
  }
  return Object.keys(changes).length > 0 ? changes : null;
}

// ---------- 物业费 / 水电统计口径工具 ----------
// 金额用分整数相加（parseYuanToCents / formatCents），用量用字符串定点加总，
// 避免 JS 浮点误差；作废数据一律排除出合计。
import { formatCents, formatCentsPlain, parseYuanToCents } from "@/domain/assets/money";
import type { ShopBillData } from "@/services/billing";
import type { UtilityRecordData } from "@/services/utilities";

/** 作废与已被更正版本取代的记录都不代表当前读数，一律排除出合计。 */
export function isUtilitySuperseded(record: UtilityRecordData): boolean {
  return record.reading_status === "void" || record.reading_status === "corrected";
}

function addYuanCents(total: number, value: string | number | null | undefined): number {
  if (value === null || value === undefined || value === "") return total;
  const cents = parseYuanToCents(String(value));
  return cents === null ? total : total + cents;
}

// 用量：保留到 3 位小数的定点加法（千分位整数累加）
function addQuantityThousandths(total: number, value: string | number | null | undefined): number {
  if (value === null || value === undefined || value === "") return total;
  const normalized = String(value).trim();
  if (!/^\d+(?:\.\d{1,3})?$/.test(normalized)) return total;
  const [whole, frac = ""] = normalized.split(".");
  const scaled = Number(whole) * 1000 + Number(frac.padEnd(3, "0"));
  return total + scaled;
}

function formatQuantity(thousandths: number): string {
  const whole = Math.floor(thousandths / 1000);
  const frac = thousandths % 1000;
  if (frac === 0) return String(whole);
  return `${whole}.${String(frac).padStart(3, "0").replace(/0+$/, "")}`;
}

export type UtilityAggregate = {
  usage: string;
  avgPrice: string;
  payable: string;
  outstanding: string;
};

export function aggregateUtilityRecords(
  records: UtilityRecordData[],
): UtilityAggregate {
  let usageThousandths = 0;
  let payableCents = 0;
  let outstandingCents = 0;
  for (const record of records) {
    if (isUtilitySuperseded(record)) continue;
    usageThousandths = addQuantityThousandths(usageThousandths, record.usage_amount);
    payableCents = addYuanCents(payableCents, record.amount_payable);
    outstandingCents = addYuanCents(outstandingCents, record.outstanding_amount);
  }
  const usage = formatQuantity(usageThousandths);
  const avgPrice =
    usageThousandths > 0
      ? formatCents(Math.round((payableCents * 1000) / usageThousandths))
      : "—";
  return {
    usage,
    avgPrice,
    payable: formatCents(payableCents),
    outstanding: formatCents(outstandingCents),
  };
}

/** 三个金额是不带货币符号的元字符串，页面再用 formatYuanGrouped 补 ¥ 与千分位。 */
export type BillAggregate = {
  payable: string;
  paid: string;
  outstanding: string;
};

export function aggregateShopBills(bills: ShopBillData[]): BillAggregate {
  let payable = 0;
  let paid = 0;
  let outstanding = 0;
  for (const bill of bills) {
    if (bill.status === "void") continue;
    payable = addYuanCents(payable, bill.amount_payable);
    paid = addYuanCents(paid, bill.amount_paid);
    outstanding = addYuanCents(outstanding, bill.outstanding_amount);
  }
  return {
    payable: formatCentsPlain(payable),
    paid: formatCentsPlain(paid),
    outstanding: formatCentsPlain(outstanding),
  };
}
