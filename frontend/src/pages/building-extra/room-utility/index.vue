<script setup lang="ts">
import { onLoad, onShow } from "@dcloudio/uni-app";
import { computed, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import PageBackButton from "@/components/base/PageBackButton.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { showOperationError } from "@/utils/feedback";
import { usePullDownRefresh } from "@/composables/usePullDownRefresh";
import { roomSheetIdentity } from "@/pages/building/model";
import { getNativeNavigationStyle } from "@/services/navigation-layout";
import { getRoom, type RoomDetailData } from "@/services/buildings";
import {
  chargeFormForKind,
  nextFixedReading,
  planUtilityPeriod,
  readingCharge,
  readingOnTop,
  utilityYearChoices,
  type UtilityChargeForm,
} from "@/pages/building-extra/room-utility/period";
import {
  correctUtilityRecord,
  createRoomUtilityMeter,
  createRoomUtilityRecord,
  listRoomUtilityMeters,
  listRoomUtilityRecords,
  listUtilityPayments,
  recordUtilityPayment,
  reverseUtilityPayment,
  setUtilityMeterKind,
  voidUtilityRecord,
  type UtilityMeterData,
  type UtilityMeterKind,
  type UtilityRecordData,
  type UtilityType,
} from "@/services/utilities";
import { useScopeStore } from "@/stores/scope";

useProtectedPage();

type Panel = "meter" | "issue" | "edit" | null;

const KIND_OPTIONS: ReadonlyArray<{ value: UtilityMeterKind; label: string }> = [
  { value: "manual", label: "业主表 / 手工表 — 物业抄表后向业主收取" },
  { value: "fixed", label: "固定水厂表 — 供水或供电单位直接计费" },
  { value: "property", label: "物业自用表 — 公区用水电，不向业主分摊" },
];
const kindLabels = KIND_OPTIONS.map((item) => item.label);
const monthLabels = Array.from({ length: 12 }, (_, index) => `${index + 1}月`);

const scopeStore = useScopeStore();
const nativeNavigationStyle = getNativeNavigationStyle();
const roomId = ref("");
const room = ref<RoomDetailData | null>(null);
const meters = ref<UtilityMeterData[]>([]);
const records = ref<UtilityRecordData[]>([]);
const loading = ref(true);
const submitting = ref(false);
const errorMessage = ref("");
const panelType = ref<UtilityType | null>(null);
const panel = ref<Panel>(null);
const activeRecord = ref<UtilityRecordData | null>(null);
const activeType = ref<UtilityType>("water");
const historyYear = ref("");
const historyMonth = ref("");
const draft = reactive({
  kind: "manual" as UtilityMeterKind,
  meterNumber: "",
  year: "",
  month: "",
  currentReading: "",
  initialReading: "0",
  unitPrice: "",
  amount: "",
});

const identity = computed(() => {
  const next = roomSheetIdentity(room.value);
  return next.roomNo ? `${next.buildingName} · ${next.roomNo}` : next.buildingName;
});
const pageState = computed(() => {
  if (loading.value) return "loading" as const;
  if (errorMessage.value && !room.value) return "error" as const;
  if (!scopeStore.hasPermission("utility_fee.write")) return "no-permission" as const;
  return null;
});
const canWrite = computed(() => scopeStore.hasPermission("utility_fee.write"));
const selectedKindLabel = computed(
  () => KIND_OPTIONS.find((item) => item.value === draft.kind)?.label ?? "",
);
const sections = computed(() =>
  (["water", "electricity"] as const).map((type) => {
    const issued = issuedRecords(type);
    return {
      type,
      name: type === "water" ? "水费" : "电费",
      mark: type === "water" ? "💧" : "⚡",
      meter: activeMeter(type),
      chip: meterChip(type),
      latest: issued[0] ?? null,
      unit: unitLabel(type),
      priceUnit: priceLabel(type),
      previous: previousReading(type),
    };
  }),
);
/** 一页只渲染一种费用，另一类通过顶部切换进入。 */
const visibleSections = computed(() =>
  sections.value.filter((item) => item.type === activeType.value),
);
const typeRecords = computed(() => issuedRecords(activeType.value));
const historyYearOptions = computed(() =>
  Array.from(new Set(typeRecords.value.map((item) => item.billing_year))).sort(
    (left, right) => right - left,
  ),
);
const historyYearLabels = computed(() =>
  ["全部年份", ...historyYearOptions.value.map((year) => `${year}年`)],
);
const historyMonthLabels = computed(() => ["全部月份", ...monthLabels]);
const historyYearLabel = computed(() =>
  historyYear.value ? `${historyYear.value}年` : "全部年份",
);
const historyMonthLabel = computed(() =>
  historyMonth.value ? `${Number(historyMonth.value)}月` : "全部月份",
);
const historyRecords = computed(() =>
  typeRecords.value.filter(
    (record) =>
      (!historyYear.value || String(record.billing_year) === historyYear.value) &&
      (!historyMonth.value || String(record.billing_month) === historyMonth.value),
  ),
);
const historySummary = computed(() => {
  const sum = (pick: (record: UtilityRecordData) => string) =>
    historyRecords.value.reduce((total, record) => total + (Number(pick(record)) || 0), 0);
  return {
    count: historyRecords.value.length,
    payable: sum((record) => record.amount_payable),
    paid: sum((record) => record.amount_paid),
    outstanding: sum((record) => record.outstanding_amount),
  };
});

function switchUtilityType(type: UtilityType) {
  if (activeType.value === type) return;
  activeType.value = type;
  historyYear.value = "";
  historyMonth.value = "";
  closePanel();
}

function onHistoryYearChange(event: { detail?: { value?: string } }) {
  const index = Number(event.detail?.value);
  historyYear.value = index > 0 ? String(historyYearOptions.value[index - 1]) : "";
}

function onHistoryMonthChange(event: { detail?: { value?: string } }) {
  const index = Number(event.detail?.value);
  historyMonth.value = index > 0 ? String(index) : "";
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function kindLabel(kind: UtilityMeterKind): string {
  if (kind === "fixed") return "固定水厂表";
  if (kind === "property") return "物业自用表";
  return "业主表 / 手工表";
}

function unitLabel(type: UtilityType): string {
  return type === "water" ? "吨" : "度";
}

function priceLabel(type: UtilityType): string {
  return type === "water" ? "元/吨" : "元/度";
}

function money(value: string): string {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return `¥${amount.toFixed(2)}`;
}

function statusLabel(record: UtilityRecordData | null): string {
  if (!record) return "";
  if (record.payment_status === "paid") return "已缴清";
  if (record.payment_status === "partially_paid") return "部分缴费";
  return "未缴费";
}

function statusTone(record: UtilityRecordData | null): string {
  return record?.payment_status === "paid" ? "paid" : "unpaid";
}

function usageLine(record: UtilityRecordData, unit: string): string {
  return `${record.usage_amount}${unit}`;
}

function priceLine(record: UtilityRecordData, unit: string): string {
  const price = Number(record.unit_price);
  const text = Number.isFinite(price) ? String(price) : record.unit_price;
  return `¥${text}/${unit}`;
}

function openRecordMenu(type: UtilityType, record: UtilityRecordData) {
  if (!canWrite.value || submitting.value) return;
  uni.showActionSheet({
    itemList: ["删除账单"],
    success: (result) => {
      if (result.tapIndex === 0) void confirmVoid(record);
    },
    fail: () => undefined,
  });
}

function activeMeter(type: UtilityType): UtilityMeterData | null {
  return meters.value.find((item) => item.utility_type === type && item.status === "active") ?? null;
}

function issuedRecords(type: UtilityType): UtilityRecordData[] {
  return records.value
    .filter((item) => item.utility_type === type && item.reading_status === "issued")
    .sort(
      (left, right) =>
        right.billing_year - left.billing_year ||
        right.billing_month - left.billing_month ||
        right.version - left.version,
    );
}

function latestRecord(type: UtilityType): UtilityRecordData | null {
  return issuedRecords(type)[0] ?? null;
}

function previousReading(type: UtilityType): string {
  return latestRecord(type)?.current_reading ?? activeMeter(type)?.initial_reading ?? "0";
}

function meterChip(type: UtilityType): string {
  const meter = activeMeter(type);
  if (!meter) return "未登记";
  const number = meter.meter_number?.trim();
  return number ? `${kindLabel(meter.meter_kind)} · ${number}` : kindLabel(meter.meter_kind);
}

function issueKindNotice(type: UtilityType): string {
  if (periodPlan(type).mode === "create") {
    return "保存后，这个房间以后新增账单也按所选类型填写。";
  }
  return "只改变本张账单的计费方式，不更换已登记表计。";
}

function issuedBills(type: UtilityType) {
  return issuedRecords(type).map((record) => ({
    record_id: record.record_id,
    billing_year: record.billing_year,
    billing_month: record.billing_month,
    previous_reading: record.previous_reading,
    current_reading: record.current_reading,
    unit_price: record.unit_price,
    amount_paid: record.amount_paid,
  }));
}

function periodPlan(type: UtilityType) {
  const year = Number(draft.year);
  const month = Number(draft.month);
  const period =
    Number.isInteger(year) && month >= 1 && month <= 12 ? { year, month } : currentPeriod();
  return planUtilityPeriod({
    bills: issuedBills(type),
    year: period.year,
    month: period.month,
    initialReading: activeMeter(type)?.initial_reading ?? "0",
    fallbackPrice: type === "water" ? "5" : "0.8",
  });
}

function usageDraft(value: string): string {
  return Number(value) > 0 ? value : "";
}

function applyPeriod(type: UtilityType) {
  const plan = periodPlan(type);
  const bill = issuedRecords(type).find((item) => item.record_id === plan.recordId);
  draft.unitPrice = plan.price;
  draft.currentReading = bill ? usageDraft(bill.usage_amount) : "";
  draft.amount = bill && Number(bill.amount_payable) > 0 ? bill.amount_payable : "";
}

function chargeForm(type: UtilityType): UtilityChargeForm {
  const kind =
    panel.value && panelType.value === type
      ? draft.kind
      : (activeMeter(type)?.meter_kind ?? draft.kind);
  return chargeFormForKind(kind);
}

function chargeHint(type: UtilityType): string {
  const form = chargeForm(type);
  if (form === "amount") {
    return priceValid(draft.amount) ? `金额 ${money(draft.amount)}` : "";
  }
  if (form !== "reading") return "";
  const charge = readingCharge(draft.currentReading, draft.unitPrice);
  if (charge) return `用量 ${charge.usage} ${unitLabel(type)} · ${charge.amount} 元`;
  return draft.currentReading.trim() ? "本期用量需大于 0" : "";
}

function currentPeriod(): { year: number; month: number } {
  const businessDate = scopeStore.businessDate;
  if (businessDate && /^\d{4}-\d{2}/.test(businessDate)) {
    const [year = 0, month = 0] = businessDate.slice(0, 7).split("-").map(Number);
    return { year, month };
  }
  const now = new Date();
  return { year: now.getFullYear(), month: now.getMonth() + 1 };
}

function monthEnd(year: number, month: number): string {
  const date = new Date(Date.UTC(year, month, 0));
  return `${year}-${String(month).padStart(2, "0")}-${String(date.getUTCDate()).padStart(2, "0")}`;
}

function yearOptions(): number[] {
  return utilityYearChoices(currentPeriod().year);
}

function monthOptions(): number[] {
  return Array.from({ length: 12 }, (_, index) => index + 1);
}

function readable(value: string): boolean {
  return /^\d{1,11}(?:\.\d{1,3})?$/.test(value.trim());
}

function priceValid(value: string): boolean {
  return /^\d{1,8}(?:\.\d{1,4})?$/.test(value.trim()) && Number(value) > 0;
}

function resetDraft(type: UtilityType) {
  const period = currentPeriod();
  const meter = activeMeter(type);
  const latest = latestRecord(type);
  draft.kind = meter?.meter_kind ?? "manual";
  draft.meterNumber = meter?.meter_number ?? "";
  draft.year = String(period.year);
  draft.month = String(period.month);
  draft.currentReading = "";
  draft.initialReading = "0";
  draft.unitPrice = latest?.unit_price ?? (type === "water" ? "5" : "0.8");
  draft.amount = "";
}

function openRecord(type: UtilityType, next: Panel, record: UtilityRecordData | null) {
  if (record) openPanel(type, next, record);
}

function openPanel(type: UtilityType, next: Panel, record?: UtilityRecordData) {
  if (!canWrite.value || submitting.value) return;
  if (panelType.value === type && panel.value === next && activeRecord.value?.record_id === record?.record_id) {
    closePanel();
    return;
  }
  panelType.value = type;
  panel.value = next;
  activeRecord.value = record ?? null;
  resetDraft(type);
  if (next === "issue") applyPeriod(type);
  if (record && next === "edit") {
    draft.year = String(record.billing_year);
    draft.month = String(record.billing_month);
    draft.currentReading = usageDraft(record.usage_amount);
    draft.unitPrice = record.unit_price;
    draft.amount = Number(record.amount_payable) > 0 ? record.amount_payable : "";
  }
  errorMessage.value = "";
}

async function submitMeter(type: UtilityType) {
  if (submitting.value) return;
  if (draft.kind !== "property" && !draft.meterNumber.trim()) {
    errorMessage.value = type === "water" ? "请输入水表表号" : "请输入电表表号";
    return;
  }
  if (!readable(draft.initialReading) && draft.initialReading.trim() !== "") {
    errorMessage.value = "初始读数最多保留三位小数";
    return;
  }
  submitting.value = true;
  errorMessage.value = "";
  try {
    const meter = await createRoomUtilityMeter(roomId.value, {
      utility_type: type,
      meter_kind: draft.kind,
      ...(draft.kind === "property" ? {} : { meter_number: draft.meterNumber.trim() }),
      initial_reading: draft.initialReading.trim() || "0.000",
    });
    meters.value.unshift(meter);
    closePanel();
    uni.showToast({ title: "表计已登记", icon: "success" });
  } catch (error) {
    reportOperationFailure(errorText(error, "表计登记失败，请稍后重试"));
  } finally {
    submitting.value = false;
  }
}

function closePanel() {
  panel.value = null;
  panelType.value = null;
  activeRecord.value = null;
  errorMessage.value = "";
}

async function load() {
  if (!roomId.value) {
    loading.value = false;
    errorMessage.value = "缺少户号编号，无法加载水电费";
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  try {
    const [nextRoom, meterList, recordList] = await Promise.all([
      getRoom(roomId.value),
      listRoomUtilityMeters(roomId.value),
      listRoomUtilityRecords(roomId.value),
    ]);
    room.value = nextRoom;
    meters.value = meterList.items;
    records.value = recordList.items;
  } catch (error) {
    room.value = null;
    meters.value = [];
    records.value = [];
    errorMessage.value = errorText(error, "水电信息加载失败，请稍后重试");
  } finally {
    loading.value = false;
  }
}

function replaceRecord(record: UtilityRecordData) {
  const index = records.value.findIndex((item) => item.record_id === record.record_id);
  if (index >= 0) records.value.splice(index, 1, record);
  else records.value.unshift(record);
}

async function ensureMeter(type: UtilityType): Promise<UtilityMeterData | null> {
  const existing = activeMeter(type);
  const number = draft.meterNumber.trim();
  if (existing) {
    const kindChanged = existing.meter_kind !== draft.kind;
    const numberChanged =
      draft.kind !== "property" && number !== (existing.meter_number ?? "").trim();
    if (!kindChanged && !numberChanged) return existing;
    if (draft.kind !== "property" && !number) {
      errorMessage.value = type === "water" ? "请输入水表表号" : "请输入电表表号";
      return null;
    }
    const updated = await setUtilityMeterKind(existing.meter_id, {
      version: existing.version,
      meter_kind: draft.kind,
      ...(numberChanged ? { meter_number: number } : {}),
    });
    const index = meters.value.findIndex((item) => item.meter_id === existing.meter_id);
    if (index >= 0) meters.value.splice(index, 1, updated);
    else meters.value.unshift(updated);
    return updated;
  }
  if (draft.kind !== "property" && !number) {
    errorMessage.value = type === "water" ? "请输入水表表号" : "请输入电表表号";
    return null;
  }
  const meter = await createRoomUtilityMeter(roomId.value, {
    utility_type: type,
    meter_kind: draft.kind,
    ...(draft.kind === "property" ? {} : { meter_number: number }),
    initial_reading: "0.000",
  });
  meters.value.unshift(meter);
  return meter;
}

function chargeError(type: UtilityType): string {
  if (chargeForm(type) === "amount") return "请填写大于 0 的账单金额，最多四位小数";
  if (draft.currentReading.trim() && !readable(draft.currentReading)) return "本期用量最多保留三位小数";
  if (!priceValid(draft.unitPrice)) return "单价必须大于 0，最多保留四位小数";
  return "本期用量需大于 0";
}

function pricedReading(
  type: UtilityType,
  previous: string,
): { currentReading: string; unitPrice: string } | null {
  const form = chargeForm(type);
  if (form === "amount") {
    if (!priceValid(draft.amount)) return null;
    return { currentReading: nextFixedReading(previous), unitPrice: draft.amount.trim() };
  }
  const charge = form === "reading" ? readingCharge(draft.currentReading, draft.unitPrice) : null;
  if (charge) {
    return { currentReading: readingOnTop(previous, charge.usage), unitPrice: draft.unitPrice.trim() };
  }
  return null;
}

async function submitIssue(type: UtilityType) {
  if (submitting.value) return;
  const year = Number(draft.year);
  const month = Number(draft.month);
  if (!Number.isInteger(year) || month < 1 || month > 12) {
    errorMessage.value = "请选择有效账期";
    return;
  }
  const plan = periodPlan(type);
  if (plan.mode === "blocked" || plan.needsReversal) {
    errorMessage.value = plan.notice;
    return;
  }
  if (chargeForm(type) === "none") {
    errorMessage.value = "物业自用表不向业主收取";
    return;
  }
  const priced = pricedReading(type, plan.previous);
  if (!priced) {
    errorMessage.value = chargeError(type);
    return;
  }
  submitting.value = true;
  errorMessage.value = "";
  try {
    if (plan.mode === "correct" && plan.recordId) {
      const original = records.value.find((item) => item.record_id === plan.recordId);
      if (!original || original.reading_status !== "issued") {
        errorMessage.value = "这张账单已变化，请重新打开后再修改";
        return;
      }
      const meter = await ensureMeter(type);
      if (!meter) return;
      const created = await correctUtilityRecord(original.record_id, {
        version: original.version,
        current_reading: priced.currentReading,
        unit_price: priced.unitPrice,
        due_date: original.due_date,
        reason: "修改账单",
      });
      original.reading_status = "corrected";
      replaceRecord(created);
      closePanel();
      uni.showToast({ title: "已更正", icon: "success" });
      return;
    }
    const meter = await ensureMeter(type);
    if (!meter) return;
    const record = await createRoomUtilityRecord(roomId.value, {
      utility_type: type,
      billing_year: year,
      billing_month: month,
      current_reading: priced.currentReading,
      unit_price: priced.unitPrice,
      due_date: monthEnd(year, month),
    });
    replaceRecord(record);
    closePanel();
    uni.showToast({ title: "已出账", icon: "success" });
  } catch (error) {
    reportOperationFailure(errorText(error, "出账失败，请稍后重试"));
  } finally {
    submitting.value = false;
  }
}

function askConfirm(title: string, content: string): Promise<boolean> {
  return new Promise((resolve) => {
    uni.showModal({
      title,
      content,
      confirmColor: "#ea580c",
      success: (result) => resolve(Boolean(result.confirm)),
      fail: () => resolve(false),
    });
  });
}

async function submitEdit() {
  const record = activeRecord.value;
  if (!record || submitting.value) return;
  if (chargeForm(record.utility_type) === "none") {
    errorMessage.value = "物业自用表不向业主收取";
    return;
  }
  const priced = pricedReading(record.utility_type, record.previous_reading);
  if (!priced) {
    errorMessage.value = chargeError(record.utility_type);
    return;
  }
  submitting.value = true;
  errorMessage.value = "";
  try {
    const created = await correctUtilityRecord(record.record_id, {
      version: record.version,
      current_reading: priced.currentReading,
      unit_price: priced.unitPrice,
      due_date: record.due_date,
      reason: "修改账单",
    });
    const original = records.value.find((item) => item.record_id === record.record_id);
    if (original) original.reading_status = "corrected";
    replaceRecord(created);
    closePanel();
    uni.showToast({ title: "已更正", icon: "success" });
  } catch (error) {
    reportOperationFailure(errorText(error, "更正失败，请稍后重试"));
  } finally {
    submitting.value = false;
  }
}

async function confirmVoid(record: UtilityRecordData | null) {
  if (!record || submitting.value) return;
  const confirmed = await askConfirm("删除账单", "确认删除这张未缴费账单？已缴费账单需要先撤销缴费。");
  if (!confirmed) return;
  submitting.value = true;
  errorMessage.value = "";
  try {
    replaceRecord(
      await voidUtilityRecord(record.record_id, {
        version: record.version,
        reason: "删除账单",
      }),
    );
    closePanel();
    uni.showToast({ title: "账单已作废", icon: "success" });
  } catch (error) {
    reportOperationFailure(errorText(error, "作废失败，请稍后重试"));
  } finally {
    submitting.value = false;
  }
}

async function markPaid(record: UtilityRecordData | null) {
  if (!record || submitting.value || Number(record.outstanding_amount) <= 0) return;
  const confirmed = await new Promise<boolean>((resolve) => {
    uni.showModal({
      title: "标记已缴",
      content: `确认登记现金缴费 ${money(record.outstanding_amount)}？`,
      confirmColor: "#ea580c",
      success: (result) => resolve(Boolean(result.confirm)),
      fail: () => resolve(false),
    });
  });
  if (!confirmed) return;
  submitting.value = true;
  errorMessage.value = "";
  try {
    const paid = await recordUtilityPayment(record.record_id, {
      version: record.version,
      amount: record.outstanding_amount,
      method: "cash",
      paid_at: new Date().toISOString(),
    });
    replaceRecord(paid.record);
    uni.showToast({ title: "已登记缴费", icon: "success" });
  } catch (error) {
    reportOperationFailure(errorText(error, "登记缴费失败，请稍后重试"));
  } finally {
    submitting.value = false;
  }
}

async function confirmReverse(record: UtilityRecordData | null) {
  if (!record || submitting.value) return;
  const confirmed = await askConfirm("撤销缴费", "确认撤销最近一笔缴费？");
  if (!confirmed) return;
  submitting.value = true;
  errorMessage.value = "";
  try {
    const payments = await listUtilityPayments(record.record_id);
    const payment = payments.items.find((item) => item.status === "succeeded" && item.source === "manual");
    if (!payment) {
      errorMessage.value = "没有可冲正的缴费";
      return;
    }
    const reversed = await reverseUtilityPayment(payment.payment_id, {
      bill_version: record.version,
      reason: "撤销缴费",
    });
    replaceRecord(reversed.record);
    closePanel();
    uni.showToast({ title: "已撤销缴费", icon: "success" });
  } catch (error) {
    reportOperationFailure(errorText(error, "撤销缴费失败，请稍后重试"));
  } finally {
    submitting.value = false;
  }
}

function onKindChange(event: { detail?: { value?: string } }) {
  const option = KIND_OPTIONS[Number(event.detail?.value)];
  if (!option || !panelType.value) return;
  const type = panelType.value;
  const carried =
    chargeFormForKind(draft.kind) === "reading"
      ? readingCharge(draft.currentReading, draft.unitPrice)?.amount
      : priceValid(draft.amount)
        ? Number(draft.amount).toFixed(2)
        : "";
  draft.kind = option.value;
  if (option.value === "manual") draft.unitPrice = type === "water" ? "5" : "0.8";
  if (option.value === "fixed" && carried) draft.amount = carried;
}

function onYearChange(event: { detail?: { value?: string } }) {
  const year = yearOptions()[Number(event.detail?.value)];
  if (!year || !panelType.value) return;
  draft.year = String(year);
  if (panel.value === "issue") applyPeriod(panelType.value);
}

function onMonthChange(event: { detail?: { value?: string } }) {
  const month = monthOptions()[Number(event.detail?.value)];
  if (!month || !panelType.value) return;
  draft.month = String(month);
  if (panel.value === "issue") applyPeriod(panelType.value);
}

onLoad((options) => {
  roomId.value = typeof options?.room_id === "string" ? options.room_id : "";
  const requested = options?.utility_type;
  if (requested === "water" || requested === "electricity") activeType.value = requested;
});

/** 写操作失败：弹层里的 inline 文案保留，同时弹窗——弹层盖住页面，顶部 notice 根本看不见。 */
function reportOperationFailure(message: string) {
  errorMessage.value = message;
  showOperationError(message);
}

function goBack() {
  uni.navigateBack();
}

onShow(() => {
  void load();
});

usePullDownRefresh(load);
</script>

<template>
  <view class="utility-page" :style="nativeNavigationStyle">
    <view class="utility-page__header">
      <PageBackButton class="utility-page__back" @click="goBack" />
      <text class="utility-page__title">水电费</text>
    </view>
    <AppPage
      :show-scope-switcher="false"
      :show-scope-context="false"
      :state="pageState"
      state-title="正在准备水电费"
      :state-description="errorMessage || '当前账号无权登记水电。'"
      state-action-label="重新加载"
      @state-action="load"
    >
      <text v-if="identity" class="utility-page__identity">{{ identity }}</text>
      <view class="utility-type-switch" data-testid="utility-type-switch">
        <text
          v-for="option in ([{ value: 'water', label: '水费' }, { value: 'electricity', label: '电费' }] as const)"
          :key="option.value"
          class="utility-type-switch__item"
          :class="{ 'utility-type-switch__item--active': activeType === option.value }"
          role="button"
          @click="switchUtilityType(option.value)"
        >{{ option.label }}</text>
      </view>
      <AppNotice
        v-if="errorMessage && room"
        tone="error"
        title="操作未完成"
        :description="errorMessage"
      />

      <view v-for="section in visibleSections" :key="section.type" class="utility-section">
        <view class="utility-section__head">
          <view class="utility-section__identity">
            <text class="utility-section__name">{{ section.mark }} {{ section.name }}</text>
            <text class="utility-section__meter">{{ section.chip }}</text>
          </view>
          <view
            v-if="section.meter"
            class="utility-section__head-action"
            role="button"
            @tap.stop="openPanel(section.type, 'issue')"
          >+ 录入读数</view>
        </view>

        <view v-if="!section.meter" class="utility-meter-empty">
          <view class="utility-meter-empty__copy">
            <text class="utility-meter-empty__title">
              {{ section.type === "water" ? "水表尚未登记" : "电表尚未登记" }}
            </text>
          </view>
          <view
            class="utility-meter-empty__action"
            role="button"
            @tap.stop="openPanel(section.type, 'meter')"
          >
            {{ section.type === "water" ? "新增水表" : "新增电表" }}
          </view>
        </view>

        <view
          v-if="section.latest"
          class="bill-card bill-card--latest"
          :data-testid="`utility-latest-${section.type}`"
          role="button"
          @click="openRecord(section.type, 'edit', section.latest)"
        >
          <view class="bill-card__top">
            <text class="bill-card__period">
              {{ section.latest.billing_year }}年{{ section.latest.billing_month }}月
            </text>
            <text class="bill-card__status" :class="`bill-card__status--${statusTone(section.latest)}`">
              {{ statusLabel(section.latest) }}
            </text>
          </view>
          <text class="bill-card__amount">{{ money(section.latest.amount_payable) }}</text>
          <text class="bill-card__meta">
            {{ usageLine(section.latest, section.unit) }} · {{ priceLine(section.latest, section.unit) }}
          </text>
          <view class="bill-card__actions" @click.stop>
            <text
              v-if="Number(section.latest.outstanding_amount) > 0"
              class="bill-card__pay"
              @click="markPaid(section.latest)"
            >
              标记已缴
            </text>
            <text v-else class="bill-card__reverse" @click="confirmReverse(section.latest)">
              撤销缴费
            </text>
            <text class="bill-card__edit" @click="openRecord(section.type, 'edit', section.latest)">编辑</text>
            <text
              class="bill-card__more"
              role="button"
              aria-label="更多账单操作"
              @click="openRecordMenu(section.type, section.latest)"
            >⋯</text>
          </view>
        </view>

        <view
          v-if="panelType === section.type && panel === 'meter'"
          class="utility-sheet-backdrop"
          @tap="closePanel"
        >
          <view class="issue-card utility-sheet" @tap.stop>
            <view class="utility-sheet__grabber" />
            <text class="issue-card__title">{{ section.type === "water" ? "登记水表" : "登记电表" }}</text>
            <text class="issue-card__label">表计类型</text>
            <picker mode="selector" :range="kindLabels" @change="onKindChange">
              <view class="issue-card__picker"><text>{{ selectedKindLabel }}</text><text class="issue-card__chevron">⌄</text></view>
            </picker>
            <view v-if="draft.kind !== 'property'" class="issue-card__field">
              <text class="issue-card__label">{{ section.type === "water" ? "水表表号" : "电表表号" }}</text>
              <input v-model="draft.meterNumber" class="issue-card__input" :disabled="submitting" placeholder="请输入表号" />
            </view>
            <view class="issue-card__field">
              <text class="issue-card__label">初始读数（{{ section.unit }}）</text>
              <input v-model="draft.initialReading" class="issue-card__input" type="digit" :disabled="submitting" placeholder="默认 0" />
            </view>
            <view class="issue-card__actions">
              <text class="issue-card__cancel" @tap.stop="closePanel">取消</text>
              <text class="issue-card__confirm" @tap.stop="submitMeter(section.type)">{{ submitting ? "登记中" : "确认登记" }}</text>
            </view>
          </view>
        </view>
        <view
          v-if="panelType === section.type && panel === 'issue'"
          class="utility-sheet-backdrop"
          @tap="closePanel"
        >
          <view class="issue-card utility-sheet" :data-testid="`utility-issue-${section.type}`" @tap.stop>
            <view class="utility-sheet__grabber" />
            <text class="issue-card__title">{{ periodPlan(section.type).mode === "correct" ? "修改" : "新增" }}{{ section.name }}账单</text>
            <text class="issue-card__brought">{{ periodPlan(section.type).notice }}</text>
            <text class="issue-card__label">表计类型</text>
            <picker mode="selector" :range="kindLabels" @change="onKindChange">
              <view class="issue-card__picker"><text>{{ selectedKindLabel }}</text><text class="issue-card__chevron">⌄</text></view>
            </picker>
            <text v-if="section.meter" class="issue-card__brought">{{ issueKindNotice(section.type) }}</text>
            <view v-if="draft.kind !== 'property'" class="issue-card__field">
              <text class="issue-card__label">{{ section.type === "water" ? "水表表号" : "电表表号" }}</text>
              <input v-model="draft.meterNumber" class="issue-card__input" :disabled="submitting" placeholder="请输入表号" />
            </view>
            <view class="issue-card__period">
              <view class="issue-card__field">
                <text class="issue-card__label">账期年份</text>
                <picker mode="selector" :range="yearOptions()" @change="onYearChange">
                  <view class="issue-card__picker"><text>{{ draft.year }}年</text><text class="issue-card__chevron">⌄</text></view>
                </picker>
              </view>
              <view class="issue-card__field">
                <text class="issue-card__label">账期月份</text>
                <picker mode="selector" :range="monthLabels" @change="onMonthChange">
                  <view class="issue-card__picker"><text>{{ draft.month }}月</text><text class="issue-card__chevron">⌄</text></view>
                </picker>
              </view>
            </view>
            <template v-if="chargeForm(section.type) === 'reading'">
              <view class="issue-card__field">
                <text class="issue-card__label">本期用量（{{ section.unit }}）</text>
                <input v-model="draft.currentReading" class="issue-card__input" type="digit" :disabled="submitting || periodPlan(section.type).mode === 'blocked' || periodPlan(section.type).needsReversal" />
              </view>
              <view class="issue-card__field">
                <text class="issue-card__label">单价（{{ section.priceUnit }}）</text>
                <input v-model="draft.unitPrice" class="issue-card__input" type="digit" :disabled="submitting || periodPlan(section.type).mode === 'blocked' || periodPlan(section.type).needsReversal" />
              </view>
            </template>
            <template v-else-if="chargeForm(section.type) === 'amount'">
              <text class="issue-card__brought">按账单金额出账，不按读数差计算。</text>
              <view class="issue-card__field">
                <text class="issue-card__label">账单金额（元）</text>
                <input v-model="draft.amount" class="issue-card__input" type="digit" :disabled="submitting || periodPlan(section.type).mode === 'blocked' || periodPlan(section.type).needsReversal" />
              </view>
            </template>
            <text v-else class="issue-card__brought">物业自用表不向业主收取。</text>
            <text v-if="chargeHint(section.type)" class="issue-card__preview">{{ chargeHint(section.type) }}</text>
            <view class="issue-card__actions">
              <text class="issue-card__cancel" @click="closePanel">取消</text>
              <text
                v-if="chargeForm(section.type) !== 'none' && periodPlan(section.type).mode !== 'blocked' && !periodPlan(section.type).needsReversal"
                class="issue-card__confirm"
                @click="submitIssue(section.type)"
              >{{ submitting ? "提交中" : periodPlan(section.type).mode === "correct" ? "保存修改" : "确认出账" }}</text>
            </view>
          </view>
        </view>
        <view v-if="panelType === section.type && panel === 'edit'" class="utility-sheet-backdrop" @tap="closePanel">
          <view class="issue-card utility-sheet" @tap.stop>
            <view class="utility-sheet__grabber" />
            <text class="issue-card__title">编辑账单</text>
            <text class="issue-card__brought">只改变本张账单的计费方式，不更换已登记表计。</text>
            <text class="issue-card__label">表计类型</text>
            <picker mode="selector" :range="kindLabels" @change="onKindChange">
              <view class="issue-card__picker"><text>{{ selectedKindLabel }}</text><text class="issue-card__chevron">⌄</text></view>
            </picker>
            <view v-if="activeMeter(section.type)?.meter_number?.trim()" class="issue-card__field">
              <text class="issue-card__label">{{ section.type === "water" ? "水表表号" : "电表表号" }}</text>
              <view class="issue-card__readonly">{{ activeMeter(section.type)?.meter_number }}</view>
            </view>
            <template v-if="chargeForm(section.type) === 'reading'">
              <view class="issue-card__field">
                <text class="issue-card__label">本期用量（{{ section.unit }}）</text>
                <input v-model="draft.currentReading" class="issue-card__input" type="digit" :disabled="submitting" />
              </view>
              <view class="issue-card__field">
                <text class="issue-card__label">单价（{{ section.priceUnit }}）</text>
                <input v-model="draft.unitPrice" class="issue-card__input" type="digit" :disabled="submitting" />
              </view>
            </template>
            <template v-else-if="chargeForm(section.type) === 'amount'">
              <text class="issue-card__brought">按账单金额出账，不按读数差计算。</text>
              <view class="issue-card__field">
                <text class="issue-card__label">账单金额（元）</text>
                <input v-model="draft.amount" class="issue-card__input" type="digit" :disabled="submitting" />
              </view>
            </template>
            <text v-else class="issue-card__brought">物业自用表不向业主收取。</text>
            <text v-if="chargeHint(section.type)" class="issue-card__preview">{{ chargeHint(section.type) }}</text>
            <view class="issue-card__actions">
              <text class="issue-card__cancel" @click="closePanel">取消</text>
              <text v-if="chargeForm(section.type) !== 'none'" class="issue-card__confirm" @click="submitEdit">{{ submitting ? "提交中" : "保存修改" }}</text>
            </view>
          </view>
        </view>

        <view class="utility-history" data-testid="utility-history">
          <view class="utility-history__head">
            <text class="utility-history__title">账单记录</text>
            <view class="utility-history__filters">
              <picker mode="selector" :range="historyYearLabels" @change="onHistoryYearChange">
                <view class="utility-history__filter">{{ historyYearLabel }}<text class="issue-card__chevron">⌄</text></view>
              </picker>
              <picker mode="selector" :range="historyMonthLabels" @change="onHistoryMonthChange">
                <view class="utility-history__filter">{{ historyMonthLabel }}<text class="issue-card__chevron">⌄</text></view>
              </picker>
            </view>
          </view>
          <view class="utility-history__summary">
            <text class="utility-history__count">共 {{ historySummary.count }} 期</text>
            <text class="utility-history__total">合计应缴 ¥{{ historySummary.payable.toFixed(2) }}</text>
            <text class="utility-history__sub">已缴 ¥{{ historySummary.paid.toFixed(2) }} · 待缴 ¥{{ historySummary.outstanding.toFixed(2) }}</text>
          </view>
          <view v-if="historyRecords.length" class="utility-section__history-list">
            <view
              v-for="record in historyRecords"
              :key="record.record_id"
              class="bill-card"
              role="button"
              @click="openRecord(section.type, 'edit', record)"
            >
              <view class="bill-card__top">
                <text class="bill-card__period">{{ record.billing_year }}年{{ record.billing_month }}月</text>
                <text class="bill-card__status" :class="`bill-card__status--${statusTone(record)}`">
                  {{ statusLabel(record) }}
                </text>
              </view>
              <text class="bill-card__amount">{{ money(record.amount_payable) }}</text>
              <text class="bill-card__meta">
                {{ usageLine(record, section.unit) }} · {{ priceLine(record, section.unit) }}
              </text>
              <view class="bill-card__actions" @click.stop>
                <text
                  v-if="Number(record.outstanding_amount) > 0"
                  class="bill-card__pay"
                  @click="markPaid(record)"
                >
                  标记已缴
                </text>
                <text v-else class="bill-card__reverse" @click="confirmReverse(record)">撤销缴费</text>
                <text class="bill-card__edit" @click="openRecord(section.type, 'edit', record)">编辑</text>
                <text
                  class="bill-card__more"
                  role="button"
                  aria-label="更多账单操作"
                  @click="openRecordMenu(section.type, record)"
                >⋯</text>
              </view>
            </view>
          </view>
          <view v-else class="utility-history__empty">该时间段暂无账单</view>
        </view>
      </view>
    </AppPage>
  </view>
</template>

<style scoped lang="scss">
.utility-page {
  min-height: 100vh;
  padding-top: var(--native-navigation-top, 16rpx);
  background: #fff;
}
.utility-page__header {
  display: flex;
  align-items: center;
  gap: 16rpx;
  padding: 8rpx 32rpx 16rpx;
  border-bottom: 2rpx solid #f0ddd3;
}
.utility-page__back {
  /* 触控区放大到 44px，靠负外边距让箭头视觉位置不变 */
  margin-left: -18rpx;
}
.utility-page__title {
  color: #351b16;
  font-size: 32rpx;
  font-weight: 700;
  line-height: 48rpx;
}
.utility-page :deep(.app-page) {
  padding-top: 0;
  background: #fff;
}
.utility-page__identity {
  color: #8b6d64;
  font-size: 22rpx;
  line-height: 32rpx;
}
.utility-type-switch { display: flex; margin-top: 12rpx; padding: 6rpx; gap: 6rpx; background: #f5f0eb; border-radius: 999rpx; }
.utility-type-switch__item { flex: 1 1 0; padding: 14rpx 0; color: #6e625d; font-size: 26rpx; font-weight: 650; text-align: center; border-radius: 999rpx; }
.utility-type-switch__item--active { color: #fff; background: #ea580c; }
.utility-section {
  display: flex;
  flex-direction: column;
  gap: 20rpx;
  padding: 28rpx 0 24rpx;
  border-top: 2rpx solid #f0ddd3;
}
.utility-section__head,
.bill-card__top,
.bill-card__actions,
.issue-card__actions,
.issue-card__period {
  display: flex;
  align-items: center;
}
.utility-section__head,
.bill-card__top,
.issue-card__actions {
  justify-content: space-between;
}
.utility-section__identity {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4rpx;
}
.utility-section__name {
  color: #351b16;
  font-size: 30rpx;
  font-weight: 800;
}
.utility-section__meter {
  color: #8b6d64;
  font-size: 22rpx;
}
.bill-card__period,
.bill-card__actions {
  color: #8b6d64;
  font-size: 22rpx;
}
.bill-card__actions {
  gap: 12rpx;
}
.utility-section__head-action {
  padding: 12rpx 24rpx;
  flex: 0 0 auto;
  color: #fff;
  font-size: 24rpx;
  font-weight: 700;
  background: #ea580c;
  border-radius: 999rpx;
}
.bill-card {
  display: flex;
  padding: 16rpx 24rpx;
  flex-direction: column;
  gap: 8rpx;
  background: #fff;
  border: 2rpx solid #f0ddd3;
  border-radius: 16rpx;
}
.bill-card--latest {
  padding: 24rpx 28rpx;
  border-color: #f7c7c9;
  border-radius: 24rpx;
}
.bill-card__status {
  padding: 2rpx 14rpx;
  font-size: 20rpx;
  font-weight: 700;
  border-radius: 999rpx;
}
.bill-card__status--unpaid { color: #c9363d; background: #fdecec; }
.bill-card__status--paid { color: #13783a; background: #e8f6ee; }
.bill-card__amount {
  color: #351b16;
  font-size: 48rpx;
  font-weight: 800;
  line-height: 72rpx;
}
.bill-card__meta { color: #8b6d64; font-size: 22rpx; }
.bill-card__edit { margin-left: auto; color: #2f71bf; font-size: 24rpx; font-weight: 650; }
.bill-card__more { padding: 0 8rpx; color: #8b6d64; font-size: 30rpx; line-height: 1; }
.bill-card__pay {
  padding: 14rpx 24rpx;
  color: #fff;
  font-size: 22rpx;
  font-weight: 700;
  background: #ea580c;
  border-radius: 16rpx;
}
.bill-card__reverse {
  padding: 10rpx 24rpx;
  color: #6e625d;
  font-size: 22rpx;
  background: #fff;
  border: 2rpx solid #f0ddd3;
  border-radius: 16rpx;
}
/* 弹层底部的主次按键按 44px 触控底线做，原来只有 26~30px 高 */
.issue-card__confirm,
.issue-card__cancel {
  display: flex;
  min-height: 88rpx;
  padding: 0 24rpx;
  align-items: center;
  justify-content: center;
  font-size: 26rpx;
  border-radius: 16rpx;
}
.issue-card__confirm {
  color: #fff;
  font-weight: 700;
  background: #ea580c;
}
.issue-card__cancel {
  color: #6e625d;
  background: #fff;
  border: 2rpx solid #f0ddd3;
}
.utility-meter-empty {
  display: flex;
  align-items: stretch;
  justify-content: center;
  gap: 20rpx;
  flex-direction: column;
  padding: 24rpx;
  background: #fffaf6;
  border: 2rpx solid #f0ddd3;
  border-radius: 20rpx;
}
.utility-meter-empty__copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 6rpx;
}
.utility-meter-empty__title {
  color: #351b16;
  font-size: 26rpx;
  font-weight: 750;
}
.utility-meter-empty__action {
  padding: 18rpx 20rpx;
  color: #fff;
  font-size: 26rpx;
  font-weight: 700;
  text-align: center;
  background: #ea580c;
  border: 2rpx solid #ea580c;
  border-radius: 16rpx;
}
.utility-history { display: flex; margin-top: 8rpx; flex-direction: column; gap: 16rpx; }
.utility-history__head { display: flex; align-items: center; justify-content: space-between; gap: 16rpx; }
.utility-history__title { color: #351b16; font-size: 26rpx; font-weight: 750; }
.utility-history__filters { display: flex; align-items: center; gap: 12rpx; }
.utility-history__filter { display: flex; padding: 8rpx 18rpx; align-items: center; gap: 6rpx; color: #6e625d; font-size: 22rpx; background: #f5f0eb; border-radius: 999rpx; }
.utility-history__summary { display: flex; padding: 18rpx 22rpx; flex-direction: column; gap: 6rpx; background: #fffaf6; border: 2rpx solid #f0ddd3; border-radius: 16rpx; }
.utility-history__count { color: #8b6d64; font-size: 22rpx; }
.utility-history__total { color: #351b16; font-size: 30rpx; font-weight: 800; }
.utility-history__sub { color: #8b6d64; font-size: 22rpx; }
.utility-history__empty { padding: 40rpx 20rpx; color: #8b6d64; font-size: 24rpx; text-align: center; background: #fffaf6; border-radius: 16rpx; }
.utility-section__history-list { display: flex; flex-direction: column; gap: 12rpx; }
.utility-sheet-backdrop {
  position: fixed;
  z-index: 20;
  inset: 0;
  display: flex;
  align-items: flex-end;
  background: rgba(25, 18, 14, 0.46);
}
.issue-card {
  display: flex;
  padding: 24rpx;
  flex-direction: column;
  gap: 12rpx;
  background: #fff;
  border: 2rpx solid #f0ddd3;
  border-radius: 20rpx;
}
.utility-sheet {
  width: 100%;
  max-height: 82vh;
  padding-bottom: calc(24rpx + env(safe-area-inset-bottom));
  overflow-y: auto;
  border: 0;
  border-radius: 28rpx 28rpx 0 0;
  box-shadow: 0 -8rpx 28rpx rgba(54, 32, 22, 0.16);
}
.utility-sheet__grabber {
  width: 72rpx;
  height: 8rpx;
  margin: 0 auto 6rpx;
  background: #ded3cc;
  border-radius: 999rpx;
}
.issue-card__title { color: #351b16; font-size: 30rpx; font-weight: 800; }
.issue-card__label,
.issue-card__brought,
.issue-card__locked,
.issue-card__preview { color: #8b6d64; font-size: 22rpx; line-height: 34rpx; }
.issue-card__period { gap: 16rpx; }
.issue-card__field { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: 8rpx; }
.issue-card__input,
.issue-card__picker,
.issue-card__readonly {
  min-height: 72rpx;
  padding: 0 20rpx;
  color: #351b16;
  font-size: 26rpx;
  line-height: 72rpx;
  background: #fff;
  border: 2rpx solid #f0ddd3;
  border-radius: 16rpx;
}
.issue-card__picker {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.issue-card__chevron {
  color: #8b6d64;
  font-size: 28rpx;
  line-height: 1;
}
.issue-card__readonly {
  color: #6e625d;
  background: #f7f5f3;
}
.issue-card__actions { gap: 16rpx; margin-top: 8rpx; }
.issue-card__cancel,
.issue-card__confirm { flex: 1; text-align: center; }
.issue-card__cancel {
  color: #554b46;
  border: 2rpx solid #a79b94;
}
</style>
