<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import { downloadFile } from "@/api/download";
import { chooseSingleImage, type SelectedImage } from "@/api/files";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSelectField from "@/components/base/AppSelectField.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import { defaultUtilityUnitPrice } from "@/config/utility-pricing";
import {
  correctUtilityRecord,
  createParkingUtilityMeter,
  createParkingUtilityRecord,
  createRoomUtilityMeter,
  createRoomUtilityRecord,
  createShopUtilityMeter,
  createShopUtilityRecord,
  listParkingUtilityMeters,
  listParkingUtilityRecords,
  listRoomUtilityMeters,
  listRoomUtilityRecords,
  listShopUtilityMeters,
  listShopUtilityRecords,
  listUtilityPayments,
  recordUtilityPayment,
  replaceUtilityMeter,
  reverseUtilityPayment,
  setUtilityMeterKind,
  uploadUtilityPaymentProof,
  utilityPaymentProofContentPath,
  voidUtilityRecord,
  type UtilityMeterData,
  type UtilityMeterKind,
  type UtilityPaymentData,
  type UtilityPaymentMethod,
  type UtilityRecordData,
  type UtilityType,
} from "@/services/utilities";
import { useScopeStore } from "@/stores/scope";

type SectionStatus = "loading" | "ready" | "error" | "no-permission";
type OperationMode =
  | "meter-create"
  | "meter-edit"
  | "meter-replace"
  | "record-create"
  | "record-correct"
  | "record-void"
  | "record-payment"
  | "payment-history"
  | "payment-reverse"
  | null;

const props = withDefaults(
  defineProps<{
    roomId?: string;
    shopId?: string;
    parkingSpaceId?: string;
    editable: boolean;
    hideHeading?: boolean;
    year?: number;
    /** 页面级水电切换：传入后由父级持有当前类型，组件内的切换通过 update:type 通知。 */
    type?: UtilityType;
  }>(),
  {
    hideHeading: false,
  },
);
const scopeStore = useScopeStore();

const emit = defineEmits<{
  "summary-change": [value: { summary: string; hasData: boolean }];
  "update:type": [value: UtilityType];
}>();

const assetKind = computed(() =>
  props.parkingSpaceId ? "parking" : props.shopId ? "shop" : "room",
);
const assetId = computed(
  () => props.parkingSpaceId || props.shopId || props.roomId || "",
);

const status = ref<SectionStatus>("loading");
const fallbackType = ref<UtilityType>("water");
const selectedType = computed<UtilityType>({
  get: () => props.type ?? fallbackType.value,
  set: (value) => {
    fallbackType.value = value;
    emit("update:type", value);
  },
});
const meters = ref<UtilityMeterData[]>([]);
const records = ref<UtilityRecordData[]>([]);
const errorMessage = ref("");
const operationMode = ref<OperationMode>(null);
const operationError = ref("");
const activeRecord = ref<UtilityRecordData | null>(null);
const activePayment = ref<UtilityPaymentData | null>(null);
const payments = ref<UtilityPaymentData[]>([]);
const paymentsLoading = ref(false);
const openingProofId = ref("");
const submitting = ref(false);
const selectedProof = ref<(SelectedImage & { proofFileId: string | null }) | null>(null);

const meterDraft = reactive({
  meterNumber: "",
  installedOn: "",
  initialReading: "",
  meterKind: "fixed" as UtilityMeterKind,
});
const recordDraft = reactive({
  billingYear: "",
  billingMonth: "",
  currentReading: "",
  unitPrice: defaultUtilityUnitPrice("water"),
  dueDate: "",
});
const replacementDraft = reactive({
  newMeterNumber: "",
  replacedAt: new Date().toISOString(),
  oldFinalReading: "",
  newInitialReading: "0.000",
  reason: "",
});
const reasonDraft = ref("");
const paymentDraft = reactive({
  amount: "",
  method: "cash" as UtilityPaymentMethod,
  paidAt: "",
});
const paymentMethodOptions = [
  { value: "cash", label: "现金" },
  { value: "bank_transfer", label: "银行转账" },
  { value: "wechat", label: "微信线下收款" },
  { value: "other", label: "其他" },
] as const;
const meterKindOptions = (["manual", "fixed", "property"] as const).map((kind) => ({
  value: kind,
  label: meterKindLabel(kind),
}));

const currentMeter = computed(
  () =>
    meters.value.find(
      (meter) =>
        meter.utility_type === selectedType.value && meter.status === "active",
    ) ?? null,
);
const utilitySummary = computed(() => {
  const active = meters.value.filter((meter) => meter.status === "active");
  const water = active.filter((meter) => meter.utility_type === "water").length;
  const electric = active.filter((meter) => meter.utility_type === "electricity").length;
  const parts = [
    water ? `水表 ${water}` : "",
    electric ? `电表 ${electric}` : "",
  ].filter(Boolean);
  return parts.join(" · ");
});
const utilityHasData = computed(() =>
  meters.value.some((meter) => meter.status === "active"),
);

watch(
  utilitySummary,
  (value) => {
    emit("summary-change", { summary: value, hasData: utilityHasData.value });
  },
  { immediate: true },
);
const selectedRecords = computed(() =>
  records.value
    .filter((record) => record.utility_type === selectedType.value)
    .sort(
      (left, right) =>
        right.billing_year - left.billing_year ||
        right.billing_month - left.billing_month ||
        right.version - left.version,
    ),
);
const latestRecord = computed(
  () => selectedRecords.value.find((record) => record.reading_status === "issued") ?? null,
);
const operationTitle = computed(() => {
  const titles: Record<Exclude<OperationMode, null>, string> = {
    "meter-create": `登记${typeLabel(selectedType.value)}表`,
    "meter-edit": `修改${typeLabel(selectedType.value)}表信息`,
    "meter-replace": `更换${typeLabel(selectedType.value)}表`,
    "record-create": `录入${typeLabel(selectedType.value)}表读数`,
    "record-correct": "创建更正版本",
    "record-void": "作废读数记录",
    "record-payment": "人工登记水电缴费",
    "payment-history": "缴费与冲正流水",
    "payment-reverse": "冲正水电缴费",
  };
  return operationMode.value ? titles[operationMode.value] : "";
});

function monthEndDate(year: number, month: number): string {
  const date = new Date(Date.UTC(year, month, 0));
  const monthLabel = String(month).padStart(2, "0");
  const day = String(date.getUTCDate()).padStart(2, "0");
  return `${year}-${monthLabel}-${day}`;
}

function typeLabel(type: UtilityType): string {
  return type === "water" ? "水" : "电";
}

function unitLabel(type: UtilityType): string {
  return type === "water" ? "吨" : "度";
}

function meterKindLabel(kind: UtilityMeterKind): string {
  const labels: Record<UtilityMeterKind, string> = {
    fixed: "固定水厂表",
    manual: "业主表 / 手工表",
    property: "物业自用表",
  };
  return labels[kind];
}

function readingStatusLabel(statusValue: UtilityRecordData["reading_status"]): string {
  const labels: Record<UtilityRecordData["reading_status"], string> = {
    issued: "已生效",
    corrected: "已更正",
    void: "已作废",
  };
  return labels[statusValue];
}

function paymentStatusLabel(statusValue: UtilityRecordData["payment_status"]): string {
  const labels: Record<UtilityRecordData["payment_status"], string> = {
    unpaid: "待缴",
    partially_paid: "部分缴费",
    paid: "已缴",
  };
  return labels[statusValue];
}

function periodLabel(record: UtilityRecordData): string {
  return `${record.billing_year}年${record.billing_month}月`;
}

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function replaceRecord(next: UtilityRecordData) {
  const index = records.value.findIndex(
    (record) => record.record_id === next.record_id,
  );
  if (index >= 0) records.value.splice(index, 1, next);
  else records.value.unshift(next);
}

async function loadUtilities() {
  if (!assetId.value) return;
  status.value = "loading";
  errorMessage.value = "";
  try {
    const loaders = {
      room: [listRoomUtilityMeters, listRoomUtilityRecords],
      shop: [listShopUtilityMeters, listShopUtilityRecords],
      parking: [listParkingUtilityMeters, listParkingUtilityRecords],
    } as const;
    const [loadMeters, loadRecords] = loaders[assetKind.value];
    const [meterResult, recordResult] = await Promise.all([
      loadMeters(assetId.value),
      loadRecords(assetId.value, props.year),
    ]);
    meters.value = meterResult.items;
    records.value = recordResult.items;
    status.value = "ready";
  } catch (error) {
    meters.value = [];
    records.value = [];
    status.value =
      error instanceof ApiClientError && error.statusCode === 403
        ? "no-permission"
        : "error";
    errorMessage.value = readableError(error, "水电数据加载失败，请稍后重试");
  }
}

function selectType(type: UtilityType) {
  selectedType.value = type;
  closeOperation();
}
function closeOperation() {
  operationMode.value = null;
  operationError.value = "";
  activeRecord.value = null;
  activePayment.value = null;
  payments.value = [];
  reasonDraft.value = "";
  selectedProof.value = null;
}

function openCreateMeter() {
  closeOperation();
  if (!scopeStore.businessDate) {
    uni.showToast({ title: "小区业务日期尚未同步，请稍后重试", icon: "none" });
    return;
  }
  meterDraft.meterNumber = "";
  meterDraft.meterKind = "fixed";
  meterDraft.installedOn = "";
  meterDraft.initialReading = "";
  operationMode.value = "meter-create";
}

function openEditMeter() {
  const meter = currentMeter.value;
  if (!meter) return;
  closeOperation();
  meterDraft.meterNumber = meter.meter_number ?? "";
  meterDraft.meterKind = meter.meter_kind;
  operationMode.value = "meter-edit";
}

function openCreateRecord() {
  closeOperation();
  const businessDate = scopeStore.businessDate;
  const businessYear = scopeStore.businessYear;
  if (!businessDate || !businessYear) {
    uni.showToast({ title: "小区业务日期尚未同步，请稍后重试", icon: "none" });
    return;
  }
  const businessMonth = Number(businessDate.slice(5, 7));
  recordDraft.billingYear = String(businessYear);
  recordDraft.billingMonth = String(businessMonth);
  recordDraft.currentReading = "";
  recordDraft.unitPrice = defaultUtilityUnitPrice(selectedType.value);
  recordDraft.dueDate = monthEndDate(businessYear, businessMonth);
  operationMode.value = "record-create";
}

function openCorrectRecord(record: UtilityRecordData) {
  closeOperation();
  activeRecord.value = record;
  recordDraft.currentReading = record.current_reading;
  recordDraft.unitPrice = record.unit_price;
  recordDraft.dueDate = record.due_date;
  operationMode.value = "record-correct";
}

function localIsoNow(): string {
  const now = new Date();
  const offset = -now.getTimezoneOffset();
  const sign = offset >= 0 ? "+" : "-";
  const hours = String(Math.floor(Math.abs(offset) / 60)).padStart(2, "0");
  const minutes = String(Math.abs(offset) % 60).padStart(2, "0");
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000)
    .toISOString()
    .slice(0, 19);
  return `${local}${sign}${hours}:${minutes}`;
}

function openPayment(record: UtilityRecordData) {
  closeOperation();
  activeRecord.value = record;
  paymentDraft.amount = record.outstanding_amount;
  paymentDraft.method = "cash";
  paymentDraft.paidAt = localIsoNow();
  operationMode.value = "record-payment";
}

async function openPaymentHistory(record: UtilityRecordData) {
  closeOperation();
  activeRecord.value = record;
  operationMode.value = "payment-history";
  paymentsLoading.value = true;
  try {
    payments.value = (await listUtilityPayments(record.record_id)).items;
  } catch (error) {
    operationError.value = readableError(error, "缴费流水加载失败，请稍后重试");
  } finally {
    paymentsLoading.value = false;
  }
}

function openReversePayment(payment: UtilityPaymentData) {
  activePayment.value = payment;
  reasonDraft.value = "";
  operationMode.value = "payment-reverse";
}

function openVoidRecord(record: UtilityRecordData) {
  closeOperation();
  activeRecord.value = record;
  operationMode.value = "record-void";
}

function openReplaceMeter() {
  const meter = currentMeter.value;
  if (!meter) return;
  closeOperation();
  replacementDraft.newMeterNumber = "";
  replacementDraft.replacedAt = new Date().toISOString();
  replacementDraft.oldFinalReading =
    latestRecord.value?.current_reading ?? meter.initial_reading;
  replacementDraft.newInitialReading = "0.000";
  replacementDraft.reason = "";
  operationMode.value = "meter-replace";
}

function validDate(value: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(value);
}

function validReading(value: string): boolean {
  return /^\d{1,11}(\.\d{1,3})?$/.test(value.trim());
}

function validPrice(value: string): boolean {
  return /^\d{1,8}(\.\d{1,4})?$/.test(value.trim()) && Number(value) > 0;
}

async function submitMeter() {
  const meterNumber = meterDraft.meterNumber.trim();
  if (!meterNumber) {
    operationError.value = "请填写表名";
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    const input = {
      utility_type: selectedType.value,
      meter_kind: meterDraft.meterKind,
      meter_number: meterNumber,
      initial_reading: "0.000",
    };
    const creators = {
      room: createRoomUtilityMeter,
      shop: createShopUtilityMeter,
      parking: createParkingUtilityMeter,
    } as const;
    const meter = await creators[assetKind.value](assetId.value, input);
    meters.value.unshift(meter);
    closeOperation();
    uni.showToast({ title: "表计已登记", icon: "success" });
  } catch (error) {
    operationError.value = readableError(error, "表计登记失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

async function submitMeterEdit() {
  const meter = currentMeter.value;
  if (!meter || submitting.value) return;
  const meterNumber = meterDraft.meterNumber.trim();
  if (meterDraft.meterKind !== "property" && !meterNumber) {
    operationError.value = "请填写表号";
    return;
  }
  const kindChanged = meterDraft.meterKind !== meter.meter_kind;
  const numberChanged =
    meterDraft.meterKind !== "property" && meterNumber !== (meter.meter_number ?? "").trim();
  if (!kindChanged && !numberChanged) {
    closeOperation();
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    const updated = await setUtilityMeterKind(meter.meter_id, {
      version: meter.version,
      meter_kind: meterDraft.meterKind,
      ...(meterDraft.meterKind === "property" ? {} : { meter_number: meterNumber }),
    });
    const index = meters.value.findIndex((item) => item.meter_id === meter.meter_id);
    if (index >= 0) meters.value.splice(index, 1, updated);
    closeOperation();
    uni.showToast({ title: "表计已更新", icon: "success" });
  } catch (error) {
    operationError.value = readableError(error, "表计信息保存失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

function recordPayloadValid(includePeriod: boolean): boolean {
  if (includePeriod) {
    const year = Number(recordDraft.billingYear);
    const month = Number(recordDraft.billingMonth);
    if (!Number.isInteger(year) || year < 2000 || year > 2100 || month < 1 || month > 12) {
      operationError.value = "账期应为有效的年份和月份";
      return false;
    }
  }
  if (!validReading(recordDraft.currentReading)) {
    operationError.value = "本期读数最多保留 3 位小数";
    return false;
  }
  if (!validPrice(recordDraft.unitPrice)) {
    operationError.value = "单价必须大于 0，最多保留 4 位小数";
    return false;
  }
  if (!validDate(recordDraft.dueDate)) {
    operationError.value = "到期日格式应为 YYYY-MM-DD";
    return false;
  }
  return true;
}

async function submitRecord() {
  if (!recordPayloadValid(true)) return;
  submitting.value = true;
  operationError.value = "";
  try {
    const input = {
      utility_type: selectedType.value,
      billing_year: Number(recordDraft.billingYear),
      billing_month: Number(recordDraft.billingMonth),
      current_reading: recordDraft.currentReading.trim(),
      unit_price: recordDraft.unitPrice.trim(),
      due_date: recordDraft.dueDate,
    };
    const creators = {
      room: createRoomUtilityRecord,
      shop: createShopUtilityRecord,
      parking: createParkingUtilityRecord,
    } as const;
    const record = await creators[assetKind.value](assetId.value, input);
    replaceRecord(record);
    closeOperation();
    uni.showToast({ title: "读数已生效", icon: "success" });
  } catch (error) {
    operationError.value = readableError(error, "读数保存失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}


async function submitCorrection() {
  const record = activeRecord.value;
  if (!record || !recordPayloadValid(false) || reasonDraft.value.trim().length < 2) {
    if (!operationError.value) operationError.value = "请填写至少 2 个字符的更正原因";
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    replaceRecord(
      await correctUtilityRecord(record.record_id, {
        version: record.version,
        current_reading: recordDraft.currentReading.trim(),
        unit_price: recordDraft.unitPrice.trim(),
        due_date: recordDraft.dueDate,
        reason: reasonDraft.value.trim(),
      }),
    );
    const original = records.value.find((item) => item.record_id === record.record_id);
    if (original) original.reading_status = "corrected";
    closeOperation();
    uni.showToast({ title: "更正版本已创建", icon: "success" });
  } catch (error) {
    operationError.value = readableError(error, "更正版本创建失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}


async function submitVoid() {
  const record = activeRecord.value;
  if (!record || reasonDraft.value.trim().length < 2) {
    operationError.value = "请填写至少 2 个字符的作废原因";
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    replaceRecord(
      await voidUtilityRecord(record.record_id, {
        version: record.version,
        reason: reasonDraft.value.trim(),
      }),
    );
    closeOperation();
    uni.showToast({ title: "读数记录已作废", icon: "success" });
  } catch (error) {
    operationError.value = readableError(error, "读数作废失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

function moneyIsValid(value: string): boolean {
  return /^\d{1,10}(?:\.\d{1,2})?$/.test(value.trim()) && Number(value) > 0;
}

function proofSize(sizeBytes: number): string {
  if (sizeBytes < 1024) return `${sizeBytes} B`;
  if (sizeBytes < 1024 * 1024) return `${(sizeBytes / 1024).toFixed(1)} KB`;
  return `${(sizeBytes / 1024 / 1024).toFixed(1)} MB`;
}

async function choosePaymentProof() {
  operationError.value = "";
  try {
    const image = await chooseSingleImage("未读取到所选缴费凭证", "选择缴费凭证失败");
    if (!image) return;
    if (image.sizeBytes > 5 * 1024 * 1024) {
      operationError.value = "缴费凭证不能超过 5MB";
      return;
    }
    selectedProof.value = { ...image, proofFileId: null };
  } catch (error) {
    operationError.value = error instanceof Error ? error.message : "选择缴费凭证失败";
  }
}

async function submitPayment() {
  const record = activeRecord.value;
  if (!record || !moneyIsValid(paymentDraft.amount)) {
    operationError.value = "缴费金额必须大于 0，最多保留 2 位小数";
    return;
  }
  if (!paymentDraft.paidAt.trim()) {
    operationError.value = "请填写包含时区的缴费时间";
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    if (selectedProof.value && !selectedProof.value.proofFileId) {
      const proof = await uploadUtilityPaymentProof(
        record.record_id,
        selectedProof.value.filePath,
      );
      selectedProof.value.proofFileId = proof.proof_file_id;
    }
    const input = {
      version: record.version,
      amount: paymentDraft.amount.trim(),
      method: paymentDraft.method,
      paid_at: paymentDraft.paidAt.trim(),
    };
    const proofFileId = selectedProof.value?.proofFileId;
    const data = await recordUtilityPayment(
      record.record_id,
      proofFileId ? { ...input, proof_file_id: proofFileId } : input,
    );
    replaceRecord(data.record);
    closeOperation();
    uni.showToast({ title: "水电缴费已登记", icon: "success" });
  } catch (error) {
    operationError.value = readableError(error, "水电缴费登记失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

async function submitReversePayment() {
  const record = activeRecord.value;
  const payment = activePayment.value;
  if (!record || !payment || reasonDraft.value.trim().length < 2) {
    operationError.value = "请填写至少 2 个字符的冲正原因";
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    const data = await reverseUtilityPayment(payment.payment_id, {
      bill_version: record.version,
      reason: reasonDraft.value.trim(),
    });
    replaceRecord(data.record);
    activeRecord.value = data.record;
    payments.value = (await listUtilityPayments(data.record.record_id)).items;
    operationMode.value = "payment-history";
    activePayment.value = null;
    reasonDraft.value = "";
    uni.showToast({ title: "水电缴费已冲正", icon: "success" });
  } catch (error) {
    operationError.value = readableError(error, "水电缴费冲正失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

function paymentMethodLabel(value: UtilityPaymentMethod): string {
  const labels: Record<UtilityPaymentMethod, string> = {
    cash: "现金",
    bank_transfer: "银行转账",
    wechat: "微信线下收款",
    other: "其他",
  };
  return labels[value];
}

async function openPaymentProof(payment: UtilityPaymentData) {
  if (!payment.proof_file_id || openingProofId.value) return;
  openingProofId.value = payment.proof_file_id;
  operationError.value = "";
  try {
    const filePath = await downloadFile({
      path: utilityPaymentProofContentPath(payment.proof_file_id),
    });
    await new Promise<void>((resolve, reject) => {
      uni.previewImage({
        current: filePath,
        urls: [filePath],
        success: () => resolve(),
        fail: (error) => reject(new Error(error.errMsg || "缴费凭证预览失败")),
      });
    });
  } catch (error) {
    operationError.value = readableError(error, "缴费凭证打开失败，请稍后重试");
  } finally {
    openingProofId.value = "";
  }
}

async function submitReplacement() {
  const meter = currentMeter.value;
  if (!meter) return;
  if (!replacementDraft.newMeterNumber.trim()) {
    operationError.value = "请填写新表号";
    return;
  }
  if (
    !validReading(replacementDraft.oldFinalReading) ||
    !validReading(replacementDraft.newInitialReading) ||
    replacementDraft.reason.trim().length < 2
  ) {
    operationError.value = "请检查终止读数、初始读数和换表原因";
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    const result = await replaceUtilityMeter(meter.meter_id, {
      version: meter.version,
      new_meter_number: replacementDraft.newMeterNumber.trim(),
      replaced_at: replacementDraft.replacedAt,
      old_final_reading: replacementDraft.oldFinalReading.trim(),
      new_initial_reading: replacementDraft.newInitialReading.trim(),
      reason: replacementDraft.reason.trim(),
    });
    const oldIndex = meters.value.findIndex((item) => item.meter_id === meter.meter_id);
    if (oldIndex >= 0) meters.value.splice(oldIndex, 1, result.old_meter);
    meters.value.unshift(result.new_meter);
    closeOperation();
    uni.showToast({ title: "换表记录已保存", icon: "success" });
  } catch (error) {
    operationError.value = readableError(error, "换表失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

// 页面级切换水电类型时收起正在编辑的表单，避免把水的读数写进电的账期。
watch(
  () => props.type,
  (next, previous) => {
    if (next && next !== previous) closeOperation();
  },
);

watch(
  () => [assetId.value, props.year] as const,
  () => {
    void loadUtilities();
  },
  { immediate: true },
);
</script>

<template>
  <view
    class="utilities-section"
    :class="{ 'utilities-section--embedded': hideHeading }"
    data-testid="utilities-section"
  >
    <view v-if="!hideHeading" class="utilities-heading">
      <view class="utilities-heading__copy">
        <text class="utilities-heading__title">水电表计</text>
      </view>
      <text
        v-if="status === 'ready' && editable && currentMeter"
        class="utilities-heading__pill"
        role="button"
        @click="openCreateRecord"
      >录入读数</text>
    </view>

    <AppStatePanel
      v-if="status !== 'ready'"
      class="utilities-state"
      :kind="status === 'loading' ? 'loading' : status === 'no-permission' ? 'no-permission' : 'error'"
      :title="status === 'loading' ? '正在加载水电数据' : status === 'no-permission' ? '无权查看水电数据' : '水电数据加载失败'"
      :description="errorMessage"
      :action-label="status === 'error' ? '重新加载' : ''"
      @action="loadUtilities"
    />

    <template v-else>
      <view class="utility-segment" aria-label="水电类型">
        <button
          v-for="type in (['water', 'electricity'] as UtilityType[])"
          :key="type"
          class="utility-segment__button"
          :class="{ 'utility-segment__button--active': selectedType === type }"
          @click="selectType(type)"
        >
          {{ typeLabel(type) }}表
        </button>
      </view>

      <view v-if="currentMeter" class="meter-card">
        <view class="meter-card__top">
          <view class="meter-card__identity">
            <view class="meter-card__mark">{{ typeLabel(selectedType) }}</view>
            <view class="meter-card__copy">
              <text class="meter-card__number" data-testid="current-meter-number">{{ currentMeter.meter_number || "未填写表名" }}</text>
              <text class="meter-card__meta">
                {{ meterKindLabel(currentMeter.meter_kind) }}
              </text>
            </view>
          </view>
          <text class="status-tag status-tag--success">使用中</text>
        </view>

        <view v-if="latestRecord" class="meter-reading">
          <view>
            <text class="meter-reading__label">最近账期</text>
            <text class="meter-reading__value">{{ periodLabel(latestRecord) }}</text>
          </view>
          <view>
            <text class="meter-reading__label">最新读数</text>
            <text class="meter-reading__value">{{ latestRecord.current_reading }}</text>
          </view>
          <view>
            <text class="meter-reading__label">本期金额</text>
            <text class="meter-reading__value meter-reading__value--primary">¥{{ latestRecord.amount_payable }}</text>
          </view>
        </view>
        <view v-else class="meter-card__empty">表计已登记，尚未录入月度读数。</view>

        <view v-if="editable" class="meter-card__actions">
          <button class="meter-card__edit" data-testid="edit-utility-meter" @click="openEditMeter">
            修改表号
          </button>
          <button class="meter-card__replace" data-testid="replace-utility-meter" @click="openReplaceMeter">
            更换表计
          </button>
        </view>
      </view>

      <view v-else class="meter-empty">
        <view class="meter-empty__icon" aria-hidden="true">
          <AppIcon name="map-pin" tone="primary" :size="32" decorative />
        </view>
        <text class="meter-empty__title">尚未登记{{ typeLabel(selectedType) }}表</text>
        <text
          v-if="editable"
          class="meter-empty__action"
          role="button"
          data-testid="create-utility-meter"
          @click="openCreateMeter"
        >登记表计 ›</text>
      </view>

      <view v-if="operationMode" class="utility-operation" data-testid="utility-operation">
        <view class="utility-operation__heading">
          <text class="utility-operation__title">{{ operationTitle }}</text>
          <view
            class="utility-operation__close"
            :class="{ 'utility-operation__close--disabled': submitting }"
            role="button"
            aria-label="取消"
            data-testid="utility-operation-cancel"
            @click="submitting ? undefined : closeOperation()"
          >
            取消
          </view>
        </view>

        <template v-if="operationMode === 'meter-create'">
          <view class="utility-form-grid">
            <AppSelectField v-model="meterDraft.meterKind" label="表计类型" :options="[{ value: 'fixed', label: '固定水厂表' }, { value: 'property', label: '物业自用表' }]" :disabled="submitting" />
            <AppFormField v-model="meterDraft.meterNumber" label="表名" placeholder="如 1号楼水表" :disabled="submitting" />
          </view>
          <AppNotice tone="info" title="读数单独登记" description="表档案只保存表名和类型，初始读数、到期日和上次读数在登记流水中维护。" />
          <AppButton data-testid="submit-utility-operation" :loading="submitting" @click="submitMeter">保存表计</AppButton>
        </template>

        <template v-else-if="operationMode === 'meter-edit'">
          <view class="utility-form-grid">
            <AppSelectField v-model="meterDraft.meterKind" label="表计类型" :options="meterKindOptions" :disabled="submitting" />
            <AppFormField v-if="meterDraft.meterKind !== 'property'" v-model="meterDraft.meterNumber" label="表号" placeholder="如 W-2026-001" :disabled="submitting" />
          </view>
          <AppNotice tone="info" title="只影响后续账单" description="表号用于抄表对账，修改后已出账单和缴费记录保持不变。" />
          <AppButton data-testid="submit-utility-operation" :loading="submitting" @click="submitMeterEdit">保存表计信息</AppButton>
        </template>

        <template v-else-if="operationMode === 'record-create'">
          <view class="utility-form-grid">
            <AppFormField v-model="recordDraft.billingYear" label="账单年度" input-type="number" :disabled="submitting" />
            <AppFormField v-model="recordDraft.billingMonth" label="账单月份" input-type="number" :disabled="submitting" />
          </view>
          <view class="utility-form-grid">
            <AppFormField v-model="recordDraft.currentReading" label="本期读数" input-type="digit" :disabled="submitting" />
            <AppFormField v-model="recordDraft.unitPrice" :label="`单价（元/${unitLabel(selectedType)}）`" input-type="digit" :disabled="submitting" />
          </view>
          <AppFormField v-model="recordDraft.dueDate" label="到期日" placeholder="YYYY-MM-DD" :disabled="submitting" />
          <AppButton data-testid="submit-utility-operation" :loading="submitting" @click="submitRecord">创建并生效</AppButton>
        </template>

      <template v-else-if="operationMode === 'record-correct'">
          <view class="utility-form-grid">
            <AppFormField v-model="recordDraft.currentReading" label="本期读数" input-type="digit" :disabled="submitting" />
            <AppFormField v-model="recordDraft.unitPrice" :label="`单价（元/${unitLabel(selectedType)}）`" input-type="digit" :disabled="submitting" />
          </view>
          <AppFormField v-model="recordDraft.dueDate" label="到期日" placeholder="YYYY-MM-DD" :disabled="submitting" />
          <AppFormField v-if="operationMode === 'record-correct'" v-model="reasonDraft" label="更正原因" placeholder="说明原记录为何需要更正" :maxlength="500" :disabled="submitting" />
          <AppButton data-testid="submit-utility-operation" :loading="submitting" @click="submitCorrection">
            创建更正版本
          </AppButton>
        </template>

        <template v-else-if="operationMode === 'record-void'">
          <AppFormField v-model="reasonDraft" label="作废原因" placeholder="至少 2 个字符" :maxlength="500" :disabled="submitting" />
          <AppButton data-testid="submit-utility-operation" variant="danger" :loading="submitting" @click="submitVoid">确认作废</AppButton>
        </template>

        <template v-else-if="operationMode === 'record-payment'">
          <AppNotice
            tone="info"
            title="人工登记，不发起在线支付"
            :description="`当前未缴 ¥${activeRecord?.outstanding_amount || '0.00'}，登记后实时重算水电欠费。`"
          />
          <view class="utility-form-grid">
            <AppFormField v-model="paymentDraft.amount" label="本次缴费（元）" input-type="digit" :disabled="submitting" />
            <AppSelectField v-model="paymentDraft.method" label="付款方式" :options="paymentMethodOptions" :disabled="submitting" />
          </view>
          <AppFormField v-model="paymentDraft.paidAt" label="缴费时间" help="ISO 8601，必须包含时区" :disabled="submitting" />
          <view class="payment-proof">
            <view class="payment-proof__copy">
              <text class="payment-proof__label">缴费凭证（可选）</text>
              <text v-if="selectedProof" class="payment-proof__value">{{ selectedProof.fileName }} · {{ proofSize(selectedProof.sizeBytes) }}</text>
              <text v-else class="payment-proof__hint">支持 JPG、PNG，最大 5MB</text>
            </view>
            <AppButton variant="secondary" :block="false" :disabled="submitting" data-testid="choose-utility-payment-proof" @click="choosePaymentProof">
              {{ selectedProof ? "重新选择" : "选择图片" }}
            </AppButton>
          </view>
          <AppButton data-testid="submit-utility-operation" :loading="submitting" @click="submitPayment">登记缴费</AppButton>
        </template>

        <template v-else-if="operationMode === 'payment-history'">
          <view v-if="paymentsLoading" class="payment-history__empty">正在加载缴费流水…</view>
          <view v-else-if="payments.length" class="payment-history">
            <view v-for="payment in payments" :key="payment.payment_id" class="payment-row">
              <view class="payment-row__copy">
                <text class="payment-row__amount" :class="{ 'payment-row__amount--reversal': payment.source === 'reversal' }">¥{{ payment.amount }}</text>
                <text class="payment-row__meta">{{ payment.source === 'reversal' ? '冲正' : paymentMethodLabel(payment.method) }} · {{ payment.paid_at }}</text>
                <text v-if="payment.reason" class="payment-row__reason">{{ payment.reason }}</text>
              </view>
              <AppButton
                v-if="editable && payment.source === 'manual' && payment.status === 'succeeded'"
                variant="secondary"
                :block="false"
                @click="openReversePayment(payment)"
              >冲正</AppButton>
              <AppButton
                v-if="payment.proof_file_id"
                variant="secondary"
                :block="false"
                :loading="openingProofId === payment.proof_file_id"
                data-testid="open-utility-payment-proof"
                @click="openPaymentProof(payment)"
              >凭证</AppButton>
            </view>
          </view>
          <view v-else class="payment-history__empty">暂无缴费或冲正流水。</view>
        </template>

        <template v-else-if="operationMode === 'payment-reverse'">
          <AppNotice tone="warning" title="冲正不会删除原流水" description="系统将保留原缴费并创建等额负数流水；冲正到实缴为 0 后才可更正读数。" />
          <AppFormField v-model="reasonDraft" label="冲正原因" placeholder="至少 2 个字符" :maxlength="500" :disabled="submitting" />
          <AppButton data-testid="submit-utility-operation" variant="danger" :loading="submitting" @click="submitReversePayment">确认冲正</AppButton>
        </template>

        <template v-else-if="operationMode === 'meter-replace'">
          <AppNotice tone="warning" title="换表会停用旧表" description="月度读数倒退不能直接录入，必须保留旧表终止读数和新表初始读数。" />
          <AppFormField v-model="replacementDraft.newMeterNumber" label="新表号" placeholder="如 W-2026-002" :disabled="submitting" />
          <view class="utility-form-grid">
            <AppFormField v-model="replacementDraft.oldFinalReading" label="旧表终止读数" input-type="digit" :disabled="submitting" />
            <AppFormField v-model="replacementDraft.newInitialReading" label="新表初始读数" input-type="digit" :disabled="submitting" />
          </view>
          <AppFormField v-model="replacementDraft.reason" label="换表原因" placeholder="至少 2 个字符" :maxlength="500" :disabled="submitting" />
          <AppButton data-testid="submit-utility-operation" :loading="submitting" @click="submitReplacement">确认换表</AppButton>
        </template>

        <AppNotice v-if="operationError" tone="error" title="操作未完成" :description="operationError" />
      </view>

      <AppNotice v-else-if="operationError" tone="error" title="操作未完成" :description="operationError" />

      <view v-if="selectedRecords.length" class="utility-history">
        <view class="utility-history__heading">
          <text class="utility-history__title">月度记录</text>
          <text class="utility-history__count">{{ selectedRecords.length }} 条</text>
        </view>

        <view v-if="selectedRecords.length" class="utility-history__list">
          <view v-for="record in selectedRecords" :key="record.record_id" class="utility-record" :data-testid="`utility-record-${record.record_id}`">
            <view class="utility-record__main">
              <view class="utility-record__title-line">
                <text class="utility-record__period">{{ periodLabel(record) }}</text>
                <text class="status-tag" :class="`status-tag--${record.reading_status}`">
                  {{ readingStatusLabel(record.reading_status) }}
                </text>
              </view>
              <text class="utility-record__reading">
                {{ record.previous_reading }} → {{ record.current_reading }} {{ unitLabel(record.utility_type) }}，用量 {{ record.usage_amount }}
              </text>
              <text class="utility-record__meta">单价 ¥{{ record.unit_price }}，到期 {{ record.due_date }}</text>
              <view v-if="record.reading_status === 'issued'" class="utility-record__settlement">
                <text>应付 ¥{{ record.amount_payable }}</text>
                <text>已缴 ¥{{ record.amount_paid }}</text>
                <text class="utility-record__outstanding">未缴 ¥{{ record.outstanding_amount }}</text>
              </view>
            </view>
            <view class="utility-record__end">
              <text class="utility-record__amount">¥{{ record.amount_payable }}</text>
              <text v-if="record.reading_status === 'issued'" class="utility-record__payment" :class="`utility-record__payment--${record.payment_status}`">
                {{ paymentStatusLabel(record.payment_status) }}
              </text>
            </view>
            <view v-if="record.reading_status === 'issued'" class="utility-record__actions">
              <button v-if="editable && record.reading_status === 'issued' && Number(record.amount_paid) === 0" class="utility-record__danger" @click="openVoidRecord(record)">作废</button>
              <button v-if="editable && record.reading_status === 'issued' && Number(record.outstanding_amount) > 0" data-testid="record-utility-payment" @click="openPayment(record)">缴费</button>
              <button v-if="record.reading_status === 'issued'" @click="openPaymentHistory(record)">流水</button>
              <button v-if="editable && record.reading_status === 'issued' && Number(record.amount_paid) === 0" @click="openCorrectRecord(record)">更正</button>
            </view>
          </view>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.utilities-section {
  display: flex;
  margin-top: $spacing-3;
  padding-top: $spacing-3;
  flex-direction: column;
  gap: $spacing-2;
  border-top: 2rpx solid $color-border;
}
.utilities-section--embedded { margin-top: 0; padding-top: 0; border-top: 0; }

.utilities-heading,
.utility-history__heading,
.utility-operation__heading,
.meter-card__top,
.meter-card__identity,
.utility-record__title-line,
.utility-record__actions {
  display: flex;
  align-items: center;
}

.utilities-heading,
.utility-history__heading,
.utility-operation__heading,
.meter-card__top {
  justify-content: space-between;
  gap: $spacing-2;
}

.utilities-heading__copy,
.meter-card__copy,
.meter-empty__copy,
.utility-record__main {
  display: flex;
  min-width: 0;
  flex-direction: column;
}

.utilities-heading__copy { gap: $spacing-half; }
.utilities-heading__title,
.utility-history__title,
.utility-operation__title { color: $color-text-primary; font-size: $font-title-small; font-weight: 700; }
.utility-history__count { color: $color-text-secondary; font-size: $font-small; }

.utilities-heading__pill {
  display: inline-flex;
  height: 56rpx;
  padding: 0 24rpx;
  align-items: center;
  justify-content: center;
  color: #c2410c;
  font-size: 23rpx;
  font-weight: 800;
  background: #fff1e6;
  border: 1rpx solid #f5c9a8;
  border-radius: $radius-pill;
  white-space: nowrap;
}

.utilities-state { min-height: 240rpx; }

.utility-segment {
  display: flex;
  padding: 6rpx;
  background: $color-tag-neutral;
  border-radius: $radius-control;
}

.utility-segment__button {
  min-height: $touch-min;
  margin: 0;
  flex: 1;
  color: $color-text-secondary;
  font-size: $font-body;
  font-weight: 600;
  background: transparent;
  border: 0;
  border-radius: $radius-input;
}
.utility-segment__button::after { border: 0; }
.utility-segment__button--active { color: $color-text-primary; background: $color-surface; box-shadow: $shadow-segment; }

.meter-card,
.meter-empty,
.utility-operation {
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.meter-card { padding: $spacing-2; }
.meter-card__identity { min-width: 0; gap: $spacing-1-5; }
.meter-card__mark,
.meter-empty__mark {
  display: flex;
  width: 80rpx;
  height: 80rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: $color-primary;
  font-size: $font-title-small;
  font-weight: 750;
  background: $color-primary-soft;
  border-radius: $radius-control;
}
.meter-card__copy { gap: $spacing-half; }
.meter-card__number { overflow: hidden; font-size: $font-body-large; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.meter-card__meta { color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }

.status-tag {
  display: inline-flex;
  min-height: 40rpx;
  padding: 2rpx 16rpx;
  align-items: center;
  flex: 0 0 auto;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 650;
  background: $color-tag-neutral;
  border-radius: $radius-pill;
}
.status-tag--success,
.status-tag--issued { color: $color-success; background: $color-success-soft; }
.status-tag--corrected,
.status-tag--void { color: $color-text-muted; background: $color-tag-neutral; }

.meter-reading {
  display: grid;
  margin-top: $spacing-2;
  padding: $spacing-1-5 0;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border-top: 2rpx solid $color-border-subtle;
  border-bottom: 2rpx solid $color-border-subtle;
}
.meter-reading > view { display: flex; min-width: 0; padding: 0 $spacing-1; flex-direction: column; gap: $spacing-half; border-right: 2rpx solid $color-border-subtle; }
.meter-reading > view:first-child { padding-left: 0; }
.meter-reading > view:last-child { padding-right: 0; border-right: 0; }
.meter-reading__label { color: $color-text-muted; font-size: $font-caption; }
.meter-reading__value { overflow: hidden; font-size: $font-small; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.meter-reading__value--primary { color: $color-primary; }
.meter-card__empty { margin-top: $spacing-2; padding: $spacing-1-5 0; color: $color-text-muted; font-size: $font-small; border-top: 2rpx solid $color-border-subtle; }
.meter-card__actions { display: flex; margin-top: $spacing-1; align-items: center; gap: $spacing-2; }
.meter-card__edit,
.meter-card__replace,
.utility-operation__close { min-width: $touch-min; min-height: $touch-min; margin: 0; padding: 0; color: $color-primary; font-size: $font-small; font-weight: 650; background: transparent; border: 0; }
.meter-card__edit,
.meter-card__replace { flex: 1; text-align: left; }
.meter-card__edit::after,
.meter-card__replace::after,
.utility-operation__close::after { border: 0; }
.utility-operation__close {
  display: flex;
  flex: 0 0 auto;
  padding: 0 $spacing-1;
  align-items: center;
  justify-content: center;
  color: $color-primary-text;
  font-size: $font-body-large;
  font-weight: 700;
  line-height: 44rpx;
}
.utility-operation__close--disabled { color: $color-text-muted; pointer-events: none; }

.meter-empty {
  display: flex;
  min-height: 112rpx;
  padding: 0 28rpx;
  align-items: center;
  gap: 20rpx;
}
.meter-empty__icon {
  display: flex;
  width: 56rpx;
  height: 56rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: #f7f2ee;
  border-radius: 18rpx;
}
.meter-empty__title {
  flex: 1;
  min-width: 0;
  color: #8b6d64;
  font-size: 25rpx;
  line-height: 36rpx;
}
.meter-empty__action {
  flex: 0 0 auto;
  color: #c2410c;
  font-size: 25rpx;
  font-weight: 800;
  line-height: 44rpx;
  white-space: nowrap;
}

.utility-operation {
  display: flex;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-2;
  border-color: $color-primary-border;
}
.utility-form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-2; }
.payment-proof { display: flex; padding: $spacing-1-5; align-items: center; justify-content: space-between; gap: $spacing-2; background: $color-surface-subtle; border: 2rpx solid $color-border-subtle; border-radius: $radius-input; }
.payment-proof__copy { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: $spacing-half; }
.payment-proof__label { font-size: $font-small; font-weight: 650; }
.payment-proof__value, .payment-proof__hint { overflow: hidden; color: $color-text-secondary; font-size: $font-caption; text-overflow: ellipsis; white-space: nowrap; }
.payment-history { display: flex; flex-direction: column; border: 2rpx solid $color-border-subtle; border-radius: $radius-input; overflow: hidden; }
.payment-row { display: flex; min-height: $touch-min; padding: $spacing-1-5; align-items: center; justify-content: space-between; gap: $spacing-2; background: $color-surface; border-bottom: 2rpx solid $color-border-subtle; }
.payment-row:last-child { border-bottom: 0; }
.payment-row__copy { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: $spacing-half; }
.payment-row__amount { font-size: $font-body; font-weight: 750; }
.payment-row__amount--reversal { color: $color-error; }
.payment-row__meta, .payment-row__reason, .payment-history__empty { color: $color-text-secondary; font-size: $font-caption; line-height: 34rpx; }
.payment-history__empty { padding: $spacing-2; text-align: center; background: $color-surface-subtle; border-radius: $radius-input; }

.utility-history { display: flex; flex-direction: column; gap: $spacing-1-5; }
.utility-history__list { background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; overflow: hidden; }
.utility-record { display: grid; padding: $spacing-2; grid-template-columns: minmax(0, 1fr) auto; gap: $spacing-1; border-bottom: 2rpx solid $color-border-subtle; }
.utility-record:last-child { border-bottom: 0; }
.utility-record__main { gap: $spacing-half; }
.utility-record__title-line { gap: $spacing-1; }
.utility-record__period { font-size: $font-body; font-weight: 700; }
.utility-record__reading,
.utility-record__meta { color: $color-text-secondary; font-size: $font-caption; line-height: 34rpx; }
.utility-record__meta { color: $color-text-muted; }
.utility-record__settlement { display: flex; flex-wrap: wrap; gap: $spacing-1-5; color: $color-text-secondary; font-size: $font-caption; line-height: 34rpx; }
.utility-record__outstanding { color: $color-warning; font-weight: 650; }
.utility-record__end { display: flex; align-items: flex-end; flex-direction: column; gap: $spacing-half; }
.utility-record__amount { font-size: $font-body-large; font-weight: 750; }
.utility-record__payment { color: $color-warning; font-size: $font-caption; font-weight: 650; }
.utility-record__payment--paid { color: $color-success; }
.utility-record__payment--partially_paid { color: $color-primary; }
.utility-record__actions { grid-column: 1 / -1; flex-wrap: wrap; gap: $spacing-1; }
.utility-record__actions button { min-height: $touch-min; margin: 0; padding: 0 $spacing-1-5; color: $color-primary; font-size: $font-small; font-weight: 650; background: $color-primary-soft; border: 0; border-radius: $radius-input; }
.utility-record__actions button::after { border: 0; }
.utility-record__actions .utility-record__danger { color: $color-error; background: $color-error-soft; }

@media (max-width: 360px) {
  .utilities-heading,
  .meter-empty { align-items: flex-start; }
  .meter-empty { flex-wrap: wrap; }
  .payment-proof, .payment-row { align-items: stretch; flex-direction: column; }
  .utility-form-grid { grid-template-columns: 1fr; }
  .meter-reading { grid-template-columns: 1fr; }
  .meter-reading > view { min-height: 64rpx; padding: $spacing-1 0; justify-content: space-between; flex-direction: row; border-right: 0; border-bottom: 2rpx solid $color-border-subtle; }
  .meter-reading > view:last-child { border-bottom: 0; }
  .utility-record { grid-template-columns: 1fr; }
  .utility-record__end { align-items: flex-start; flex-direction: row; }
}
</style>
