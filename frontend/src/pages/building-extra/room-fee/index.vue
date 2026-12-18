<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, reactive, ref } from "vue";

import { chooseSingleImage, type SelectedImage } from "@/api/files";
import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSelectField from "@/components/base/AppSelectField.vue";
import PeriodPicker from "@/components/base/PeriodPicker.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { usePullDownRefresh } from "@/composables/usePullDownRefresh";
import RoomRegisterPageShell from "@/pages/building/components/RoomRegisterPageShell.vue";
import {
  propertyFeeCanReversePayment,
  propertyFeePaidAtIso,
  propertyFeePeriodView,
  roomSheetIdentity,
} from "@/pages/building/model";
import { propertyFeePeriod } from "@/pages/building-extra/room-fee/period";
import { showOperationError } from "@/utils/feedback";
import {
  generatePropertyBills,
  listPayments,
  listRoomBills,
  recordPayment,
  reversePayment,
  settleRoomArrears,
  uploadPaymentProof,
  voidBill,
  type GeneratePropertyBillsInput,
  type PaymentData,
  type PaymentMethod,
  type PricingMethod,
  type PropertyBillData,
} from "@/services/billing";
import {
  getRoom,
  listRoomPropertyFeeYears,
  updateRoom,
  type RoomDetailData,
  type RoomPropertyFeeYearData,
} from "@/services/buildings";
import { useScopeStore } from "@/stores/scope";

useProtectedPage();

type OperationMode = "payment" | "void" | "reverse" | "create" | null;

const scopeStore = useScopeStore();
const roomId = ref("");
const room = ref<RoomDetailData | null>(null);
const loading = ref(true);
const errorMessage = ref("");
const selectedYear = ref(new Date().getFullYear());
const selectedMonth = ref(1);
const selectedMonthEnd = ref(12);
const selectedMonthEndYear = ref(new Date().getFullYear());
const periodTouched = ref(false);
const recordedAmounts = ref<Record<number, string>>({});
const bills = ref<PropertyBillData[]>([]);
const operationMode = ref<OperationMode>(null);
const createWholeYear = ref(false);
/** 已有账单时的处理策略：默认 abort（整批失败），由「跳过 / 覆盖」按钮改写。 */
const conflictPolicy = ref<"abort" | "skip" | "overwrite">("abort");
/** 从户号详情「按面积生成账单」带进来的预选计费方式，打开生成弹层时消费一次。 */
const pendingPricing = ref<"" | "area">("");

// ---- 跨年欠费合并缴纳 ----
const settleOpen = ref(false);
const settleAmount = ref("");
const settleDiscount = ref("0.00");
const settleMethod = ref<PaymentMethod>("cash");
const settleNote = ref("");
const activeBillId = ref("");
const activePayment = ref<PaymentData | null>(null);
const payments = ref<PaymentData[]>([]);
const paymentsBillId = ref("");
const paymentsLoadingBillId = ref("");
const paymentsRequestId = ref(0);
const operationError = ref("");
const submitting = ref(false);
const reason = ref("");
const selectedProof = ref<(SelectedImage & { proofFileId: string | null }) | null>(null);
const paymentDraft = reactive({
  amount: "",
  method: "cash" as PaymentMethod,
  paidAt: "",
});
const createTarget = ref<{ year: number; month: number } | null>(null);
const createDraft = reactive({
  pricingMethod: "fixed" as PricingMethod,
  // 不预填金额：全年生成会复制同一笔金额 12 次，必须由用户确认每月金额。
  amount: "",
  unitPrice: "2.50",
  // 建筑面积可直接在此填写：档案未登记面积时也能按面积计费，
  // 填了与档案不同的值会同步回户号档案，避免每次重填。
  areaSqm: "",
  discountAmount: "0.00",
});

const paymentMethodOptions = [
  { value: "cash", label: "现金" },
  { value: "bank_transfer", label: "银行转账" },
  { value: "wechat", label: "微信线下收款" },
  { value: "other", label: "其他" },
] as const;
const pricingOptions = [
  { value: "fixed", label: "固定金额" },
  { value: "area", label: "按建筑面积" },
  { value: "custom", label: "自定义金额" },
] as const;

const identity = computed(() => {
  const next = roomSheetIdentity(room.value);
  return next.roomNo ? `${next.buildingName} · ${next.roomNo}` : next.buildingName;
});
const canOperate = computed(
  () => room.value?.status === "active" && scopeStore.hasPermission("property_fee.record"),
);
const pageState = computed(() => {
  if (loading.value) return "loading" as const;
  if (errorMessage.value && !room.value) return "error" as const;
  if (!scopeStore.hasPermission("property_fee.record")) return "no-permission" as const;
  return null;
});
const periodBills = computed(() =>
  bills.value.map((bill) => ({
    billId: bill.bill_id,
    periodStart: bill.billing_period_start,
    periodEnd: bill.billing_period_end,
    payable: bill.amount_payable,
    paid: bill.amount_paid,
    outstanding: bill.outstanding_amount,
    status: bill.status,
    isOverdue: Boolean(bill.is_overdue),
  })),
);
const period = computed(() =>
  propertyFeePeriodView({
    year: selectedYear.value,
    month: selectedMonth.value,
    monthEnd: selectedMonthEnd.value,
    monthEndYear: selectedMonthEndYear.value,
    recordedAmount: recordedAmounts.value[selectedYear.value] ?? null,
    bills: periodBills.value,
  }),
);
const activeBill = computed(
  () => bills.value.find((bill) => bill.bill_id === activeBillId.value) ?? null,
);
	const operationTitle = computed(() => {
	  if (operationMode.value === "payment") return "人工登记缴费";
	  if (operationMode.value === "void") return "作废账单";
	  if (operationMode.value === "reverse") return "撤销人工缴费";
	  if (operationMode.value === "create" && createTarget.value) {
	    return createWholeYear.value
	      ? `生成${createTarget.value.year}年全年账单`
	      : `生成${createTarget.value.year}年${createTarget.value.month}月账单`;
	  }
	  return "";
	});
	const submitLabel = computed(() => {
	  if (submitting.value) return "正在提交…";
	  if (operationMode.value === "create") return "确认生成";
	  if (operationMode.value === "payment") return "确认登记";
	  return "确认提交";
	});
	const sheetBodyStyle = computed(() => ({
	  height: operationMode.value === "void" || operationMode.value === "reverse" ? "420rpx" : "720rpx",
	}));
	/**
	 * 全年生成会按同一笔月金额复制 12 次：提交前把“每月 × 12”的合计直接算给用户看。
	 * 面积计费的每月金额由「面积 × 单价 − 减免」得出，同样可以算出全年合计。
	 */
	const createMonthlyPreview = computed(() => {
	  if (!createWholeYear.value) return null;
	  if (!moneyIsValid(createDraft.discountAmount, true)) return null;
	  let monthlyCents = 0;
	  if (createDraft.pricingMethod === "area") {
	    const area = Number(createDraft.areaSqm.trim());
	    if (!createDraft.areaSqm.trim() || !Number.isFinite(area) || area <= 0) return null;
	    if (!moneyIsValid(createDraft.unitPrice)) return null;
	    // 后端 area_amount_to_cents 按 half_up 取整到分，这里保持一致。
	    monthlyCents = Math.round(area * Number(createDraft.unitPrice) * 100);
	  } else {
	    if (!moneyIsValid(createDraft.amount)) return null;
	    monthlyCents = Math.round(Number(createDraft.amount) * 100);
	  }
	  const discountCents = Math.round(Number(createDraft.discountAmount || 0) * 100);
	  if (discountCents > monthlyCents) return null;
	  const netMonthlyCents = monthlyCents - discountCents;
	  const totalCents = netMonthlyCents * 12;
	  return {
	    text: `每月 ¥${(netMonthlyCents / 100).toFixed(2)} × 12 个月 = 合计 ¥${(totalCents / 100).toFixed(2)}`,
	    discountText:
	      discountCents > 0 ? `每月减免 ¥${(discountCents / 100).toFixed(2)}，合计按减免后金额计算。` : "",
	  };
	});

	/** 面积单价下方的即时反馈：算出每月应缴，避免用户只看到单价不知道总额。 */
	const areaMonthlyPreview = computed(() => {
	  const area = Number(createDraft.areaSqm.trim());
	  if (!createDraft.areaSqm.trim() || !Number.isFinite(area) || area <= 0) return "";
	  if (!moneyIsValid(createDraft.unitPrice)) return "";
	  const monthlyCents = Math.round(area * Number(createDraft.unitPrice) * 100);
	  const discountCents = moneyIsValid(createDraft.discountAmount, true)
	    ? Math.round(Number(createDraft.discountAmount || 0) * 100)
	    : 0;
	  const netCents = Math.max(0, monthlyCents - discountCents);
	  return (netCents / 100).toFixed(2);
	});

	function fieldDetail(error: ApiClientError): string {
	  if (!Array.isArray(error.details)) return "";
	  return error.details
	    .flatMap((item) => {
	      const field = typeof item.field === "string" ? item.field : "";
	      const message = typeof item.message === "string" ? item.message : "";
	      if (!field && !message) return [];
	      return [field && message ? `${field}：${message}` : field || message];
	    })
	    .join("；");
	}

	function errorText(error: unknown, fallback: string): string {
	  if (!(error instanceof ApiClientError)) return fallback;
	  const detail = fieldDetail(error);
	  const message = error.message || fallback;
	  return detail ? `${message}（${detail}）` : message;
	}

function feeChipClass(label: string): string {
  if (label === "部分缴费") return "fee-chip--partial";
  if (label === "已缴清") return "fee-chip--paid";
  if (label === "已作废") return "fee-chip--void";
  if (label === "待缴") return "fee-chip--due";
  return "fee-chip--empty";
}

function recordedAmountMap(items: RoomPropertyFeeYearData[]): Record<number, string> {
  const next: Record<number, string> = {};
  items.forEach((item) => {
    if (item.amount) next[item.year] = item.amount;
  });
  return next;
}

function moneyIsValid(value: string, allowZero = false): boolean {
  if (!/^\d{1,10}(?:\.\d{1,2})?$/.test(value.trim())) return false;
  return allowZero ? Number(value) >= 0 : Number(value) > 0;
}

function localDateTimeText(now = new Date()): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}`;
}

/** 逾期本身就已经表明没缴：同一行再挂一枚「待缴」是重复信息，还会把动作位挤掉。 */
function showsStatusChip(mark: { statusLabel: string; overdue: boolean }): boolean {
  return !(mark.overdue && mark.statusLabel === "待缴");
}

function feeCardClass(card: { missing: boolean; statusLabel: string }): string {
  if (card.missing) return "fee-row--missing";
  if (card.statusLabel === "已缴清") return "fee-row--paid";
  if (card.statusLabel === "部分缴费") return "fee-row--partial";
  return "fee-row--due";
}

function owesMoney(text: string): boolean {
  return text !== "—" && text !== "¥0.00";
}

/** 月份明细行的金额：未出账没有账单金额，未缴清的显示待缴，已缴清显示应付。 */
function cardAmountText(card: {
  missing: boolean;
  payableText: string;
  outstandingText: string;
}): string {
  if (card.missing) return "—";
  return owesMoney(card.outstandingText) ? card.outstandingText : card.payableText;
}

/**
 * 全部欠费（跨年跨月）：合并缴纳按这个总额分配。
 * 只统计仍可收款的账单状态，作废和已缴清不计入。
 */
const totalOutstandingCents = computed(() =>
  bills.value
    .filter((bill) => bill.status !== "void" && bill.status !== "paid")
    .reduce((sum, bill) => sum + Math.round(Number(bill.outstanding_amount || 0) * 100), 0),
);
const totalOutstandingText = computed(() =>
  (totalOutstandingCents.value / 100).toFixed(2),
);
const outstandingBillCount = computed(
  () =>
    bills.value.filter(
      (bill) =>
        bill.status !== "void" &&
        bill.status !== "paid" &&
        Math.round(Number(bill.outstanding_amount || 0) * 100) > 0,
    ).length,
);

	function houseLabel(): string {
  const current = room.value;
  if (!current) return "当前房号";
  const building = current.building_name.trim();
  const roomNo = current.room_no.trim() || current.display_name.trim();
  if (building && roomNo) return `${building}${roomNo}`;
  return roomNo || building || "当前房号";
}

function paymentMethodLabel(value: PaymentMethod): string {
  return {
    cash: "现金",
    bank_transfer: "银行转账",
    wechat: "微信线下收款",
    other: "其他",
  }[value];
}

function proofSize(sizeBytes: number): string {
  if (sizeBytes <= 0) return "大小由上传时校验";
  if (sizeBytes < 1024 * 1024) return `${Math.ceil(sizeBytes / 1024)} KB`;
  return `${(sizeBytes / 1024 / 1024).toFixed(1)} MB`;
}

function replaceBill(nextBill: PropertyBillData) {
  const index = bills.value.findIndex((item) => item.bill_id === nextBill.bill_id);
  if (index >= 0) bills.value.splice(index, 1, nextBill);
  else bills.value.push(nextBill);
}

	function closeOperation() {
	  operationMode.value = null;
	  activeBillId.value = "";
	  activePayment.value = null;
	  createTarget.value = null;
	  operationError.value = "";
	  reason.value = "";
	  selectedProof.value = null;
	}

	function requestClose() {
	  if (submitting.value) return;
	  closeOperation();
	}

		function submitOperation() {
	  if (operationMode.value === "create") void submitCreate();
	  else if (operationMode.value === "payment") void submitPayment();
	  else if (operationMode.value === "void") void submitVoid();
	  else void submitReverse();
	}

/**
 * 一次性结清全部欠费（可跨年）。
 * 不填金额表示结清全部；填了金额则按账期从早到晚分配，超出总额会被服务端拒绝。
 */
async function settleAllArrears() {
  const current = room.value;
  if (!current || !canOperate.value) return;
  if (totalOutstandingCents.value <= 0) {
    uni.showToast({ title: "当前没有未结清的欠费", icon: "none" });
    return;
  }
  const amountText = settleAmount.value.trim();
  if (amountText) {
    if (!moneyIsValid(amountText)) {
      operationError.value = "结清金额格式不正确";
      return;
    }
    if (Math.round(Number(amountText) * 100) > totalOutstandingCents.value) {
      operationError.value = `结清金额不能超过全部欠费 ¥${totalOutstandingText.value}`;
      return;
    }
  }
  if (!moneyIsValid(settleDiscount.value, true)) {
    operationError.value = "减免金额格式不正确";
    return;
  }
  const confirmed = await new Promise<boolean>((resolve) => {
    uni.showModal({
      title: "确认一次性结清",
      content: `将为该户号 ${outstandingBillCount.value} 张欠费账单登记一笔收款，合计 ¥${
        amountText || totalOutstandingText.value
      }。按账期从早到晚依次冲抵。`,
      confirmText: "确认结清",
      success: (res) => resolve(Boolean(res.confirm)),
      fail: () => resolve(false),
    });
  });
  if (!confirmed) return;

  submitting.value = true;
  operationError.value = "";
  try {
    const data = await settleRoomArrears(current.room_id, {
      method: settleMethod.value,
      paid_at: new Date().toISOString(),
      ...(amountText ? { amount: amountText } : {}),
      note: settleNote.value.trim(),
    });
    // 用返回的逐账单明细就地更新本地账单，避免整页重载。
    for (const line of data.lines) {
      const index = bills.value.findIndex((bill) => bill.bill_id === line.bill_id);
      const target = bills.value[index];
      if (index < 0 || !target) continue;
      const payableCents = Math.round(Number(target.amount_payable) * 100);
      const remainingCents = Math.max(0, payableCents - line.paid_cents_after);
      bills.value.splice(index, 1, {
        ...target,
        amount_paid: (line.paid_cents_after / 100).toFixed(2),
        outstanding_amount: (remainingCents / 100).toFixed(2),
        status: remainingCents === 0 ? "paid" : "partially_paid",
        version: target.version + 1,
      });
    }
    settleOpen.value = false;
    settleAmount.value = "";
    settleNote.value = "";
    uni.showToast({
      title: `已结清 ${data.bill_count} 张账单，合计 ¥${data.allocated_amount}`,
      icon: "none",
      duration: 2500,
    });
  } catch (error) {
    operationError.value = errorText(error, "结清失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

function openCreate(year: number, month: number) {
  if (!canOperate.value) return;
  closeOperation();
  createTarget.value = { year, month };
  createWholeYear.value = false;
  // 每次打开生成弹层都回到默认 abort：上一次选的 skip/overwrite 不能带到下一次，
  // 否则换户号重新生成时会静默作废别人的账单。
  conflictPolicy.value = "abort";
  // 从户号详情「按面积生成账单」进来时预选面积计费，用掉后清空避免影响后续操作。
  createDraft.pricingMethod = pendingPricing.value === "area" ? "area" : "fixed";
  pendingPricing.value = "";
  createDraft.amount = "";
  createDraft.unitPrice = "2.50";
  // 预填档案里已登记的面积，用户可以直接改。
  createDraft.areaSqm = room.value?.area_sqm ?? "";
  createDraft.discountAmount = "0.00";
  operationMode.value = "create";
}

/** 一键生成整年：同一套计费表单，只是把账期换成该年 1 月到 12 月。 */
function openCreateWholeYear() {
  const months = period.value.cards.map((card) => card.month);
  const year = selectedYear.value;
  if (!months.length) return;
  openCreate(year, months[months.length - 1] ?? 1);
  createWholeYear.value = true;
}

function chooseYear(year: number) {
  periodTouched.value = true;
  selectedYear.value = year;
  if (selectedMonthEndYear.value !== year) selectedMonthEndYear.value = year;
  closeOperation();
}

function chooseMonth(month: number | "all") {
  periodTouched.value = true;
  selectedMonth.value = month === "all" ? 1 : month;
  closeOperation();
}

function chooseMonthEnd(month: number) {
  selectedMonthEnd.value = month;
}

function chooseMonthEndYear(year: number) {
  selectedMonthEndYear.value = year;
}

function openPayment(billId: string) {
  const bill = bills.value.find((item) => item.bill_id === billId);
  if (!bill || !canOperate.value) return;
  closeOperation();
  activeBillId.value = bill.bill_id;
  paymentDraft.amount = bill.outstanding_amount;
  paymentDraft.method = "cash";
  paymentDraft.paidAt = localDateTimeText();
  operationMode.value = "payment";
}

function openVoid(billId: string) {
  const bill = bills.value.find((item) => item.bill_id === billId);
  if (!bill || !canOperate.value) return;
  closeOperation();
  activeBillId.value = bill.bill_id;
  operationMode.value = "void";
}

function sourceBill(billId: string): PropertyBillData | undefined {
  return bills.value.find((item) => item.bill_id === billId);
}

function canReverse(billId: string, payment: PaymentData): boolean {
  const bill = sourceBill(billId);
  return Boolean(bill && canOperate.value && propertyFeeCanReversePayment(bill, payment));
}

function openReverse(billId: string, payment: PaymentData) {
  const bill = sourceBill(billId);
  if (!bill || !canReverse(billId, payment)) return;
  closeOperation();
  activeBillId.value = bill.bill_id;
  activePayment.value = payment;
  operationMode.value = "reverse";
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
    showOperationError(error instanceof Error ? error.message : "选择缴费凭证失败");
  }
}

async function loadBillPayments(billId: string) {
  // 连续点两张账单时只认最后一次：用序号丢弃迟到的旧响应。
  const token = paymentsRequestId.value + 1;
  paymentsRequestId.value = token;
  paymentsLoadingBillId.value = billId;
  operationError.value = "";
  try {
    const data = await listPayments(billId);
    if (token !== paymentsRequestId.value) return;
    payments.value = data.items;
    paymentsBillId.value = billId;
  } catch (error) {
    if (token !== paymentsRequestId.value) return;
    showOperationError(errorText(error, "缴费流水加载失败，请稍后重试"));
  } finally {
    if (token === paymentsRequestId.value) paymentsLoadingBillId.value = "";
  }
}
function togglePayments(billId: string) {
  if (paymentsBillId.value === billId && !paymentsLoadingBillId.value) {
    paymentsBillId.value = "";
    payments.value = [];
    paymentsLoadingBillId.value = "";
    return;
  }
  void loadBillPayments(billId);
}

async function submitPayment() {
  const bill = activeBill.value;
  if (!bill) return;
  if (!moneyIsValid(paymentDraft.amount)) {
    operationError.value = "缴费金额必须大于 0，最多保留 2 位小数";
    return;
  }
  const paidAt = propertyFeePaidAtIso(paymentDraft.paidAt);
  if (!paidAt) {
    operationError.value = "缴费时间格式不正确，例如 2026-09-30 14:30";
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    if (selectedProof.value && !selectedProof.value.proofFileId) {
      const proof = await uploadPaymentProof(selectedProof.value.filePath);
      selectedProof.value.proofFileId = proof.proof_file_id;
    }
    const input = {
      version: bill.version,
      amount: paymentDraft.amount,
      method: paymentDraft.method,
      paid_at: paidAt,
    };
    const proofFileId = selectedProof.value?.proofFileId;
    const data = await recordPayment(
      bill.bill_id,
      proofFileId ? { ...input, proof_file_id: proofFileId } : input,
    );
    replaceBill(data.bill);
    closeOperation();
    uni.showToast({ title: "缴费已登记", icon: "success" });
  } catch (error) {
    showOperationError(errorText(error, "缴费登记失败，请稍后重试"));
  } finally {
    submitting.value = false;
  }
}

async function submitVoid() {
  const bill = activeBill.value;
  if (!bill || reason.value.trim().length < 2) {
    operationError.value = "请填写至少 2 个字符的作废原因";
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    replaceBill(
      await voidBill(bill.bill_id, {
        version: bill.version,
        reason: reason.value.trim(),
      }),
    );
    if (paymentsBillId.value === bill.bill_id) {
      payments.value = [];
      paymentsBillId.value = "";
    }
    closeOperation();
    uni.showToast({ title: "账单已作废", icon: "success" });
  } catch (error) {
    showOperationError(errorText(error, "账单作废失败，请稍后重试"));
  } finally {
    submitting.value = false;
  }
}

async function submitReverse() {
  const bill = activeBill.value;
  const payment = activePayment.value;
  if (!bill || !payment || reason.value.trim().length < 2) {
    operationError.value = "请填写至少 2 个字符的撤销原因";
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    const data = await reversePayment(payment.payment_id, {
      bill_version: bill.version,
      reason: reason.value.trim(),
    });
    replaceBill(data.bill);
    await loadBillPayments(data.bill.bill_id);
    closeOperation();
    uni.showToast({ title: "缴费已撤销", icon: "success" });
  } catch (error) {
    showOperationError(errorText(error, "缴费撤销失败，请稍后重试"));
  } finally {
    submitting.value = false;
  }
}

function cardKey(card: { missing: boolean; billId: string; year: number; month: number }): string {
  return card.missing ? `missing-${card.year}-${card.month}` : card.billId;
}

async function submitCreate() {
  const target = createTarget.value;
  const current = room.value;
  if (!target || !current) return;
  const { start: periodStart, end: periodEnd } = propertyFeePeriod(
    target,
    createWholeYear.value,
  );
  let input: GeneratePropertyBillsInput;
  if (createDraft.pricingMethod === "area") {
    // 面积以表单为准：档案没登记时允许现场填写，填了不同的值会同步回档案。
    const areaText = createDraft.areaSqm.trim();
    if (!areaText) {
      operationError.value = "请填写建筑面积（㎡）";
      return;
    }
    if (!/^\d+(\.\d{1,2})?$/.test(areaText) || Number(areaText) <= 0) {
      operationError.value = "建筑面积应为大于 0 的数字，最多两位小数";
      return;
    }
    if (!moneyIsValid(createDraft.unitPrice) || !moneyIsValid(createDraft.discountAmount, true)) {
      operationError.value = "单价和减免金额格式不正确";
      return;
    }
    input = {
      billing_period_start: periodStart,
      billing_period_end: periodEnd,
      pricing_method: "area",
      conflict_policy: conflictPolicy.value,
      unit_price: createDraft.unitPrice,
      discount_amount: createDraft.discountAmount,
      room_id: current.room_id,
    };
  } else if (createDraft.pricingMethod === "custom") {
    if (!createDraft.amount.trim() || Number(createDraft.amount) <= 0) {
      operationError.value = "自定义应缴金额必须大于 0";
      return;
    }
    if (!moneyIsValid(createDraft.amount) || !moneyIsValid(createDraft.discountAmount, true)) {
      operationError.value = "应缴和减免金额格式不正确";
      return;
    }
    if (Number(createDraft.discountAmount) > Number(createDraft.amount)) {
      operationError.value = "减免不能超过应缴金额";
      return;
    }
    input = {
      billing_period_start: periodStart,
      billing_period_end: periodEnd,
      pricing_method: "custom",
      conflict_policy: conflictPolicy.value,
      custom_amounts: [
        {
          room_id: current.room_id,
          amount_due: createDraft.amount,
          discount_amount: createDraft.discountAmount,
        },
      ],
    };
  } else {
    if (!createDraft.amount.trim() || Number(createDraft.amount) <= 0) {
      operationError.value = createWholeYear.value
        ? "请填写每月固定金额，且必须大于 0"
        : "请填写固定金额，且必须大于 0";
      return;
    }
    if (!moneyIsValid(createDraft.amount) || !moneyIsValid(createDraft.discountAmount, true)) {
      operationError.value = "应缴和减免金额格式不正确";
      return;
    }
    if (Number(createDraft.discountAmount) > Number(createDraft.amount)) {
      operationError.value = "减免不能超过应缴金额";
      return;
    }
    input = {
      billing_period_start: periodStart,
      billing_period_end: periodEnd,
      pricing_method: "fixed",
      conflict_policy: conflictPolicy.value,
      fixed_amount: createDraft.amount,
      discount_amount: createDraft.discountAmount,
	      room_id: current.room_id,
	    };
	  }
  submitting.value = true;
  operationError.value = "";
  try {
    // 按面积计费时，若表单面积与档案不一致，先把面积写回户号档案再生成账单，
    // 保证账单里的面积快照和档案一致，也免去下次重填。
    if (createDraft.pricingMethod === "area") {
      const areaText = createDraft.areaSqm.trim();
      if (areaText !== (current.area_sqm ?? "")) {
        const updated = await updateRoom(current.room_id, {
          version: current.version,
          area_sqm: areaText,
        });
        room.value = updated;
      }
    }
    const data = await generatePropertyBills(input);
    data.items.forEach(replaceBill);
    closeOperation();
    // skip / overwrite 模式要如实告诉用户发生了什么，不能一律报「已生成」。
    const created = data.created_count ?? data.items.length;
    const skipped = data.skipped_count ?? 0;
    const voided = data.voided_count ?? 0;
    if (skipped > 0) {
      uni.showToast({
        title: `已生成 ${created} 张，跳过 ${skipped} 张已有账单`,
        icon: "none",
        duration: 2500,
      });
    } else if (voided > 0) {
      uni.showToast({
        title: `已作废 ${voided} 张旧账单并重建 ${created} 张`,
        icon: "none",
        duration: 2500,
      });
    } else {
      uni.showToast({ title: "账单已生成", icon: "success" });
    }
  } catch (error) {
    showOperationError(errorText(error, "生成账单失败，请稍后重试"));
  } finally {
    submitting.value = false;
  }
}

/** 冲突策略入口：已存在账单时由用户决定跳过还是覆盖。 */
async function submitWithPolicy(policy: "skip" | "overwrite") {
  conflictPolicy.value = policy;
  if (policy === "overwrite") {
    const confirmed = await new Promise<boolean>((resolve) => {
      uni.showModal({
        title: "确认覆盖已有账单",
        content: "已有月份的账单会被作废（保留历史记录），再按当前金额重新生成。已实缴的账单需先冲正。",
        confirmText: "确认覆盖",
        confirmColor: "#c0392b",
        success: (res) => resolve(Boolean(res.confirm)),
        fail: () => resolve(false),
      });
    });
    if (!confirmed) {
      conflictPolicy.value = "abort";
      return;
    }
  }
  await submitCreate();
}

async function load() {
  if (!roomId.value) {
    loading.value = false;
    errorMessage.value = "缺少户号编号，无法加载物业费";
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  closeOperation();
  try {
    const [nextRoom, feeYears, roomBills] = await Promise.all([
      getRoom(roomId.value),
      listRoomPropertyFeeYears(roomId.value),
      listRoomBills(roomId.value),
    ]);
    room.value = nextRoom;
    recordedAmounts.value = recordedAmountMap(feeYears.items);
    bills.value = roomBills.items;
    if (!periodTouched.value) {
      const businessYear = scopeStore.businessYear;
      const fallbackYear = businessYear && businessYear >= 2000 ? businessYear : new Date().getFullYear();
      selectedYear.value = fallbackYear;
      selectedMonth.value = 1;
      selectedMonthEnd.value = 12;
      selectedMonthEndYear.value = fallbackYear;
    }
  } catch (error) {
    room.value = null;
    errorMessage.value = errorText(error, "物业费加载失败，请稍后重试");
  } finally {
    loading.value = false;
  }
}

onLoad((options) => {
  roomId.value = typeof options?.room_id === "string" ? options.room_id : "";
  // 从户号详情「按面积生成账单」进来时预选面积计费，少点一次。
  pendingPricing.value = options?.pricing === "area" ? "area" : "";
  void load();
});

usePullDownRefresh(load);

function goBack() {
  uni.navigateBack();
}
</script>

<template>
  <RoomRegisterPageShell
    title="物业费"
    :identity="identity"
    :page-state="pageState"
    state-title="正在准备物业费"
    :state-description="errorMessage || '当前账号无权登记物业费。'"
    state-action-label="重新加载"
    :error-message="errorMessage"
    :show-save="false"
    @back="goBack"
    @state-action="load"
  >
    <PeriodPicker
      mode="year-month"
      range
      :year="selectedYear"
      :month="selectedMonth"
      :month-end="selectedMonthEnd"
      :month-end-year="selectedMonthEndYear"
      title="选择物业费账期"
      @update:year="chooseYear"
      @update:month="chooseMonth"
      @update:month-end="chooseMonthEnd"
      @update:month-end-year="chooseMonthEndYear"
    />
    <view class="fee-period" data-testid="room-fee-period">
      <view class="fee-period__header">
        <text class="fee-period__title">{{ period.title }}</text>
        <view class="fee-period__marks">
          <text v-if="showsStatusChip(period)" class="fee-chip fee-chip--on-dark" data-testid="room-fee-payment-status">{{ period.statusLabel }}</text>
          <text v-if="period.overdue" class="fee-chip fee-chip--on-dark fee-chip--overdue-dark" data-testid="room-fee-overdue">逾期</text>
        </view>
      </view>
      <view class="fee-period__hero">
        <view class="fee-period__lead">
          <text class="fee-period__label">本期费用</text>
          <text class="fee-period__value fee-period__value--lead" data-testid="room-fee-payable">{{ period.feeText }}</text>
        </view>
        <view class="fee-period__side">
          <view class="fee-period__amount">
            <text class="fee-period__label">已缴</text>
            <text class="fee-period__value" data-testid="room-fee-paid">{{ period.paidText }}</text>
          </view>
          <view class="fee-period__amount">
            <text class="fee-period__label">未缴</text>
            <text class="fee-period__value fee-period__value--due" data-testid="room-fee-outstanding">{{ period.outstandingText }}</text>
          </view>
        </view>
      </view>
      <text v-if="period.recordedText" class="fee-period__hint">
        本年度已登记 {{ period.recordedText }}，该账期尚未出账。
      </text>
    </view>
    <view
      v-if="canOperate && period.cards.length"
      class="fee-batch"
      role="button"
      data-testid="room-fee-create-year"
      @click="openCreateWholeYear"
    >
      <text class="fee-batch__label">一键生成全年账单</text>
      <text class="fee-batch__plus" aria-hidden="true">＋</text>
    </view>
    <!-- 跨年欠费合并缴纳：一次登记一笔收款，按账期从早到晚冲抵全部欠费 -->
    <view
      v-if="canOperate && outstandingBillCount > 0"
      class="fee-batch fee-batch--settle"
      role="button"
      data-testid="room-fee-settle-all"
      @click="settleOpen = true"
    >
      <view class="fee-batch__settle-copy">
        <text class="fee-batch__label">一次性结清全部欠费</text>
        <text class="fee-batch__hint">{{ outstandingBillCount }} 张账单 · 合计 ¥{{ totalOutstandingText }}</text>
      </view>
      <text class="fee-batch__plus" aria-hidden="true">＋</text>
    </view>
    <AppNotice
      v-if="room && room.status !== 'active'"
      tone="warning"
      title="当前户号账单只读"
      description="当前户号已停用，只能查看账单，不能生成、登记、作废或撤销。"
    />
    <text v-if="period.cards.length" class="fee-months__title">各月账单明细（{{ period.cards.length }}）</text>
    <view
      v-for="card in period.cards"
      :key="cardKey(card)"
      class="fee-row"
      :class="feeCardClass(card)"
      data-testid="room-fee-bill"
    >
      <view class="fee-row__line">
        <text class="fee-row__period">{{ card.periodLabel }}</text>
        <view class="fee-period__marks">
          <text v-if="showsStatusChip(card)" class="fee-chip" :class="feeChipClass(card.statusLabel)">{{ card.statusLabel }}</text>
          <text v-if="card.overdue" class="fee-chip fee-chip--overdue">逾期</text>
        </view>
        <text
          class="fee-row__amount"
          :class="{ 'fee-row__amount--due': owesMoney(cardAmountText(card)) }"
          data-testid="room-fee-bill-amount"
        >{{ cardAmountText(card) }}</text>
        <view class="fee-row__actions">
          <view
            v-if="canOperate && card.missing"
            class="fee-row__btn"
            role="button"
            data-testid="room-fee-create"
            @click="openCreate(card.year, card.month)"
          >
            <text>生成</text>
          </view>
          <view
            v-else-if="canOperate && card.canRegisterPayment"
            class="fee-row__btn"
            role="button"
            data-testid="room-fee-register"
            @click="openPayment(card.billId)"
          >
            <text>登记缴费</text>
          </view>
          <view
            v-if="!card.missing"
            class="fee-row__more"
            role="button"
            data-testid="room-fee-payments"
            aria-label="账单明细与缴费流水"
            @click="togglePayments(card.billId)"
          >
            <text>{{ paymentsLoadingBillId === card.billId ? "…" : paymentsBillId === card.billId ? "⌃" : "⋯" }}</text>
          </view>
        </view>
      </view>
      <view
        v-if="!card.missing && paymentsBillId === card.billId"
        class="fee-row__detail"
        data-testid="room-fee-detail"
      >
        <view class="fee-detail__head">
          <text class="fee-detail__title">账单详情</text>
          <text class="fee-detail__period">{{ card.periodLabel }}</text>
        </view>
        <view class="fee-detail__amounts">
          <view class="fee-detail__amount">
            <text class="fee-detail__k">未缴</text>
            <text
              class="fee-detail__v fee-detail__v--lead"
              :class="{ 'fee-detail__v--due': owesMoney(card.outstandingText) }"
              data-testid="room-fee-detail-outstanding"
            >{{ card.outstandingText }}</text>
          </view>
          <view class="fee-detail__amount">
            <text class="fee-detail__k">应付</text>
            <text class="fee-detail__v" data-testid="room-fee-detail-payable">{{ card.payableText }}</text>
          </view>
          <view class="fee-detail__amount">
            <text class="fee-detail__k">已缴</text>
            <text class="fee-detail__v" data-testid="room-fee-detail-paid">{{ card.paidText }}</text>
          </view>
        </view>
        <view class="fee-detail__sect">
          <view class="fee-detail__sect-head">
            <text class="fee-detail__sect-title">缴费流水</text>
            <text class="fee-detail__sect-count">{{ payments.length }} 笔</text>
          </view>
          <text v-if="payments.length === 0" class="fee-detail__empty">暂无缴费流水，登记缴费后按笔列出，可逐笔撤销</text>
          <view
            v-for="payment in payments"
            :key="payment.payment_id"
            class="fee-flow"
            :class="{ 'fee-flow--reversed': payment.status === 'reversed' }"
          >
            <text class="fee-flow__dot" aria-hidden="true" />
            <view class="fee-flow__copy">
              <text class="fee-flow__amount">¥{{ payment.amount }}</text>
              <text class="fee-flow__meta">
                {{ payment.source === "reversal" ? "冲正" : paymentMethodLabel(payment.method) }} ·
                {{ payment.paid_at.slice(0, 16).replace("T", " ") }} ·
                {{ payment.status === "reversed" ? "已撤销" : "有效" }}
              </text>
              <text v-if="payment.reason" class="fee-flow__reason">{{ payment.reason }}</text>
            </view>
            <text
              v-if="canReverse(card.billId, payment)"
              class="fee-flow__reverse"
              role="button"
              data-testid="room-fee-reverse"
              @click="openReverse(card.billId, payment)"
            >
              撤销
            </text>
          </view>
        </view>
        <view v-if="canOperate || card.canVoid" class="fee-detail__acts">
          <view
            v-if="canOperate && card.canRegisterPayment"
            class="fee-detail__btn fee-detail__btn--primary"
            role="button"
            data-testid="room-fee-detail-register"
            @click="openPayment(card.billId)"
          >登记缴费</view>
          <view
            v-if="card.canVoid"
            class="fee-detail__btn fee-detail__btn--danger"
            role="button"
            data-testid="room-fee-void"
            @click="openVoid(card.billId)"
          >作废账单</view>
        </view>
      </view>
    </view>
	    <view v-if="operationMode" class="fee-sheet" role="dialog" aria-modal="true" aria-label="物业费操作">
	      <view class="fee-sheet__mask" @click="requestClose" @touchmove.stop />
	      <view class="fee-sheet__panel" @touchmove.stop>
	        <view class="fee-sheet__handle" aria-hidden="true" />
	        <view class="fee-sheet__header">
	          <text class="fee-sheet__title">{{ operationTitle }}</text>
	        </view>
	        <scroll-view scroll-y class="fee-sheet__body" :style="sheetBodyStyle">
	          <view class="fee-operation" data-testid="room-fee-operation">
		            <template v-if="operationMode === 'create'">
		              <view class="fee-callout">
		                <text class="fee-callout__mark">i</text>
		                <view class="fee-callout__copy">
		                  <text class="fee-callout__title">{{ createWholeYear ? `${selectedYear} 年全年账单` : "只生成这一个月" }}</text>
		                  <text class="fee-callout__text">{{ createWholeYear ? "按同一计费方式生成 1 月到 12 月，确认后直接生效，不发起收款。" : "确认后这张账单直接生效，不发起收款。减免只在这一步填写。" }}</text>
		                </view>
		              </view>
	              <AppSelectField v-model="createDraft.pricingMethod" label="计费方式" :options="pricingOptions" :disabled="submitting" />
	              <AppFormField
	                v-if="createDraft.pricingMethod === 'area'"
	                v-model="createDraft.areaSqm"
	                test-id="room-fee-area-sqm"
	                label="建筑面积（㎡）"
	                input-type="digit"
	                :help="room?.area_sqm ? `档案已登记 ${room.area_sqm}㎡，改动会同步保存到户号档案` : '档案未登记面积，填写后会保存到户号档案'"
	                :disabled="submitting"
	              />
	              <AppFormField
	                v-if="createDraft.pricingMethod !== 'area'"
	                v-model="createDraft.amount"
	                test-id="room-fee-amount"
	                :label="createWholeYear
	                  ? createDraft.pricingMethod === 'custom' ? '每月自定义应缴（元）' : '每月固定金额（元）'
	                  : createDraft.pricingMethod === 'custom' ? '自定义应缴（元）' : '固定金额（元）'"
	                input-type="digit"
	                :disabled="submitting"
	              />
	              <AppFormField
	                v-else
	                v-model="createDraft.unitPrice"
	                test-id="room-fee-unit-price"
	                label="面积单价（元/㎡）"
	                input-type="digit"
	                :help="createDraft.areaSqm && areaMonthlyPreview ? `每月应缴 ¥${areaMonthlyPreview}` : '请先填写建筑面积和单价'"
	                :disabled="submitting"
	              />
	              <AppFormField v-model="createDraft.discountAmount" test-id="room-fee-discount" label="减免（元）" input-type="digit" :disabled="submitting" />
	              <view
	                v-if="createWholeYear"
	                class="fee-year-preview"
	                data-testid="room-fee-year-preview"
	              >
	                <text v-if="createMonthlyPreview" class="fee-year-preview__text">
	                  {{ createMonthlyPreview.text }}
	                </text>
	                <text v-else class="fee-year-preview__hint">填写每月金额后显示全年合计。</text>
	                <text v-if="createMonthlyPreview?.discountText" class="fee-year-preview__hint">
	                  {{ createMonthlyPreview.discountText }}
	                </text>
	              </view>
	            </template>
		            <template v-else-if="operationMode === 'payment'">
		              <view class="fee-callout">
		                <text class="fee-callout__mark">i</text>
		                <view class="fee-callout__copy">
		                  <text class="fee-callout__title">人工登记，不发起在线支付</text>
		                  <text class="fee-callout__text">当前未缴 ¥{{ activeBill?.outstanding_amount || "0.00" }}，登记后立即重算账单状态。</text>
		                </view>
		              </view>
	              <view class="fee-operation__grid">
	                <AppFormField v-model="paymentDraft.amount" label="本次缴费（元）" input-type="digit" :disabled="submitting" />
	                <AppSelectField v-model="paymentDraft.method" label="付款方式" :options="paymentMethodOptions" :disabled="submitting" />
	              </view>
	              <AppFormField
	                v-model="paymentDraft.paidAt"
	                label="缴费时间"
	                help="例如 2026-09-30 14:30，不用填写时区"
	                :disabled="submitting"
	              />
	              <view class="payment-proof">
	                <view class="payment-proof__copy">
	                  <text class="payment-proof__label">缴费凭证（可选）</text>
	                  <text v-if="selectedProof" class="payment-proof__value">
	                    {{ selectedProof.fileName }} · {{ proofSize(selectedProof.sizeBytes) }}
	                  </text>
	                  <text v-else class="payment-proof__hint">支持 JPG、PNG，最大 5MB</text>
	                </view>
	                <AppButton
	                  variant="secondary"
	                  :block="false"
	                  :disabled="submitting"
	                  data-testid="room-fee-proof"
	                  @click="choosePaymentProof"
	                >
	                  {{ selectedProof ? "重新选择" : "选择图片" }}
	                </AppButton>
	              </view>
	            </template>
	            <template v-else>
	              <AppNotice
	                tone="warning"
	                :title="operationMode === 'void' ? '作废后账单不再计入应收' : '撤销不会删除原缴费流水'"
	                :description="operationMode === 'void' ? '该操作需要原因并写入审计记录。' : '系统将保留原记录并创建负数冲正流水。'"
	              />
	              <AppFormField
	                v-model="reason"
	                :label="operationMode === 'void' ? '作废原因' : '撤销原因'"
	                help="至少 2 个字"
	                :maxlength="500"
	                :disabled="submitting"
	              />
	            </template>
	            <AppNotice v-if="operationError" tone="error" title="操作未完成" :description="operationError" />
	          </view>
	        </scroll-view>
	        <view class="fee-sheet__footer">
	          <AppButton variant="secondary" :block="false" :disabled="submitting" data-testid="room-fee-operation-cancel" @click="requestClose">
	            取消
	          </AppButton>
	          <!-- 已有账单冲突时给两个明确出口：跳过缺失月份，或作废旧账单重建 -->
	          <template v-if="operationMode === 'create' && operationError">
	            <AppButton
	              variant="secondary"
	              :block="false"
	              :loading="submitting"
	              :disabled="submitting"
	              data-testid="room-fee-submit-skip"
	              @click="submitWithPolicy('skip')"
	            >
	              跳过已有月份
	            </AppButton>
	            <AppButton
	              variant="danger"
	              :block="false"
	              :loading="submitting"
	              :disabled="submitting"
	              data-testid="room-fee-submit-overwrite"
	              @click="submitWithPolicy('overwrite')"
	            >
	              覆盖已有账单
	            </AppButton>
	          </template>
	          <AppButton
	            v-else
	            :variant="operationMode === 'void' || operationMode === 'reverse' ? 'danger' : 'primary'"
	            :block="false"
	            :loading="submitting"
	            :disabled="submitting"
	            data-testid="room-fee-submit"
	            @click="submitOperation"
	          >
	            {{ submitLabel }}
	          </AppButton>
	        </view>
	      </view>
	    </view>
	  </RoomRegisterPageShell>

  <!-- 一次性结清欠费弹层 -->
  <view v-if="settleOpen" class="settle-sheet" role="dialog" aria-modal="true" aria-label="一次性结清欠费">
    <view class="settle-sheet__backdrop" @click="settleOpen = false" />
    <view class="settle-sheet__panel">
      <view class="settle-sheet__header">
        <text class="settle-sheet__title">一次性结清欠费</text>
        <text class="settle-sheet__close" role="button" aria-label="关闭结清弹层" @click="settleOpen = false">×</text>
      </view>
      <scroll-view scroll-y class="settle-sheet__content" :show-scrollbar="false">
        <view class="settle-sheet__summary">
          <view class="settle-sheet__row">
            <text class="settle-sheet__label">待结清账单</text>
            <text class="settle-sheet__value">{{ outstandingBillCount }} 张</text>
          </view>
          <view class="settle-sheet__row settle-sheet__row--total">
            <text class="settle-sheet__label">全部欠费</text>
            <text class="settle-sheet__total">¥{{ totalOutstandingText }}</text>
          </view>
        </view>
        <AppFormField
          v-model="settleAmount"
          label="结清金额（元）"
          :placeholder="`留空表示结清全部 ¥${totalOutstandingText}`"
          input-type="digit"
          :disabled="submitting"
        />
        <view class="settle-sheet__methods">
          <text class="settle-sheet__label">收款方式</text>
          <view class="settle-sheet__method-row">
            <button
              v-for="option in paymentMethodOptions"
              :key="option.value"
              class="settle-sheet__method"
              :class="{ 'settle-sheet__method--active': settleMethod === option.value }"
              @tap.stop="settleMethod = option.value"
            >{{ option.label }}</button>
          </view>
        </view>
        <AppFormField
          v-model="settleNote"
          label="备注（选填）"
          placeholder="如：2026 年度上门收取"
          :maxlength="500"
          :disabled="submitting"
        />
        <AppNotice
          v-if="operationError"
          tone="error"
          title="操作未完成"
          :description="operationError"
        />
      </scroll-view>
      <view class="settle-sheet__footer">
        <AppButton variant="secondary" :block="false" :disabled="submitting" @click="settleOpen = false">
          取消
        </AppButton>
        <AppButton
          :block="false"
          :loading="submitting"
          :disabled="submitting"
          data-testid="room-fee-settle-confirm"
          @click="settleAllArrears"
        >确认结清</AppButton>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

		.fee-period {
		  display: flex;
		  padding: 28rpx 32rpx;
		  flex-direction: column;
		  gap: $spacing-1-5;
		  border-radius: 28rpx;
		}

		.fee-period {
		  color: #fffaf6;
		  background: linear-gradient(165deg, #2b241f 0%, #161311 100%);
		  box-shadow: 0 18rpx 48rpx rgba(28, 18, 14, 0.16);
		}

.fee-row {
  display: flex;
  margin-bottom: $spacing-1;
  padding: 0 24rpx;
  flex-direction: column;
  background: #fff;
  border: 2rpx solid #f3e8e0;
  border-radius: 20rpx;
  box-shadow: 0 6rpx 20rpx rgba(53, 27, 22, 0.05);
}

.fee-batch {
  display: flex;
  margin-top: $spacing-1-5;
  padding: 24rpx;
  align-items: center;
  justify-content: center;
  gap: 8rpx;
  background: #fff;
  border: 2rpx solid #f3e8e0;
  border-radius: 20rpx;
  box-shadow: 0 6rpx 20rpx rgba(53, 27, 22, 0.05);
}

.fee-batch__label { color: $color-text-primary; font-size: 27rpx; font-weight: 750; }

.fee-batch__plus { color: $color-primary; font-size: 30rpx; font-weight: 800; }

/* 结清入口：左对齐展示欠费摘要，右侧保留 ＋ 保持手势一致 */
.fee-batch--settle {
  justify-content: space-between;
  border-color: #f6d9c8;
  background: #fff8f3;
}

.fee-batch__settle-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4rpx;
  text-align: left;
}

.fee-batch__hint { color: $color-text-muted; font-size: 22rpx; }

/* 结清弹层 */
.settle-sheet {
  position: fixed;
  z-index: 1000;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
}

.settle-sheet__backdrop {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  background: rgba(20, 33, 61, 0.36);
}

.settle-sheet__panel {
  position: relative;
  z-index: 1;
  display: flex;
  width: 100%;
  max-height: 78vh;
  flex: 0 0 auto;
  flex-direction: column;
  overflow: hidden;
  background: #fff;
  border-radius: 32rpx 32rpx 0 0;
  box-shadow: 0 -16rpx 64rpx rgba(20, 33, 61, 0.2);
}

.settle-sheet__header {
  display: flex;
  padding: 28rpx 32rpx 20rpx;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
  border-bottom: 2rpx solid #f5ece6;
}

.settle-sheet__title { color: $color-text-primary; font-size: 32rpx; font-weight: 800; }

/* 关闭按钮命中区 88rpx，视觉字号保持 */
.settle-sheet__close {
  display: flex;
  min-width: 88rpx;
  min-height: 88rpx;
  margin: -20rpx -20rpx -20rpx 0;
  align-items: center;
  justify-content: center;
  color: $color-text-muted;
  font-size: 44rpx;
  line-height: 1;
}

.settle-sheet__content {
  min-height: 0;
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 24rpx 32rpx calc(24rpx + constant(safe-area-inset-bottom));
  padding: 24rpx 32rpx calc(24rpx + env(safe-area-inset-bottom));
}

.settle-sheet__summary {
  display: flex;
  margin-bottom: 20rpx;
  padding: 20rpx;
  flex-direction: column;
  gap: 12rpx;
  background: #fff8f3;
  border: 2rpx solid #f3e8e0;
  border-radius: 18rpx;
}

.settle-sheet__row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16rpx;
}

.settle-sheet__row--total {
  padding-top: 12rpx;
  border-top: 2rpx dashed #f0ddcf;
}

.settle-sheet__label { color: $color-text-secondary; font-size: 26rpx; }

.settle-sheet__value { color: $color-text-primary; font-size: 26rpx; font-weight: 600; }

.settle-sheet__total { color: $color-primary-text; font-size: 36rpx; font-weight: 800; }

.settle-sheet__methods {
  display: flex;
  margin: 20rpx 0;
  flex-direction: column;
  gap: 12rpx;
}

.settle-sheet__method-row { display: flex; flex-wrap: wrap; gap: 12rpx; }

.settle-sheet__method {
  display: flex;
  min-height: 72rpx;
  padding: 0 24rpx;
  align-items: center;
  justify-content: center;
  color: $color-text-secondary;
  font-size: 26rpx;
  background: #fff;
  border: 2rpx solid #f0e2d8;
  border-radius: 16rpx;
}

.settle-sheet__method--active {
  color: $color-primary-text;
  background: #fff3ea;
  border-color: #f0c9ad;
  font-weight: 700;
}

.settle-sheet__footer {
  display: flex;
  padding: 20rpx 32rpx calc(24rpx + constant(safe-area-inset-bottom));
  padding: 20rpx 32rpx calc(24rpx + env(safe-area-inset-bottom));
  gap: 16rpx;
  border-top: 2rpx solid #f5ece6;
}

/* 账单行：账期、状态、金额、操作排成一条紧凑行，占满卡片宽度；
   账期很长（跨月账单）时按需换行，换行后仍从左排，不会把元素推到两端留下空档。 */
.fee-row__line {
  display: flex;
  flex-wrap: wrap;
  min-height: 96rpx;
  align-items: center;
  gap: 8rpx 10rpx;
}

/* 行内胶囊比默认更紧凑：账期 + 两个状态 + 金额 + 操作 + ⋯ 要压进一行 */
.fee-row__line .fee-chip {
  padding: 4rpx 8rpx;
  font-size: 20rpx;
}

.fee-row__line > text,
.fee-row__line > view { flex: 0 0 auto; }

.fee-row__period {
  color: $color-text-primary;
  font-size: 26rpx;
  font-weight: 750;
}

.fee-row__amount {
  color: $color-text-primary;
  font-size: 26rpx;
  font-weight: 800;
  line-height: 38rpx;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.fee-row__amount--due { color: $color-error; }

.fee-row__btn {
  padding: 10rpx 16rpx;
  color: $color-primary;
  font-size: 24rpx;
  font-weight: 700;
  background: $color-primary-soft;
  border-radius: $radius-pill;
}

/* 动作组整体靠右：⋯ 在所有行落在同一列，不会再随金额/状态长短左右漂 */
.fee-row__actions {
  display: flex;
  margin-left: auto;
  align-items: center;
  gap: 10rpx;
}

.fee-row__more {
  width: 36rpx;
  color: $color-text-muted;
  font-size: 30rpx;
  line-height: 1;
  text-align: center;
}

.fee-row__detail { padding: 4rpx 0 22rpx; border-top: 2rpx solid $color-border-subtle; }

/* 方案 B：金额成表（右对齐数值）+ 缴费时间线 + 并排动作 */
.fee-detail__head { display: flex; margin-top: 16rpx; align-items: baseline; justify-content: space-between; }
.fee-detail__title { color: $color-text-secondary; font-size: 22rpx; font-weight: 700; letter-spacing: 0.02em; }
.fee-detail__period { color: $color-text-muted; font-size: 22rpx; font-variant-numeric: tabular-nums; }
.fee-detail__amounts { margin-top: 8rpx; }
.fee-detail__amount { display: flex; min-height: 72rpx; align-items: center; justify-content: space-between; gap: $spacing-1; border-bottom: 2rpx solid $color-border-subtle; }
.fee-detail__amount:last-child { border-bottom: 0; }
.fee-detail__k { color: $color-text-secondary; font-size: 24rpx; }
.fee-detail__v { color: $color-text-primary; font-size: 28rpx; font-weight: 800; line-height: 40rpx; font-variant-numeric: tabular-nums; }
.fee-detail__v--lead { font-size: 36rpx; line-height: 48rpx; }
.fee-detail__v--due { color: $color-error; }
.fee-detail__sect { margin-top: 16rpx; padding-top: 12rpx; border-top: 2rpx solid $color-border-subtle; }
.fee-detail__sect-head { display: flex; align-items: baseline; justify-content: space-between; }
.fee-detail__sect-title { color: $color-text-secondary; font-size: 22rpx; font-weight: 700; }
.fee-detail__sect-count { color: $color-text-muted; font-size: 22rpx; font-variant-numeric: tabular-nums; }
.fee-detail__empty { display: block; margin-top: 12rpx; color: $color-text-muted; font-size: 22rpx; line-height: 34rpx; }
.fee-flow { display: flex; margin-top: 16rpx; align-items: flex-start; gap: 12rpx; }
.fee-flow__dot { width: 14rpx; height: 14rpx; margin-top: 12rpx; flex: 0 0 auto; background: $color-success; border-radius: 50%; }
.fee-flow--reversed .fee-flow__dot { background: $color-slate; }
.fee-flow__copy { min-width: 0; flex: 1 1 auto; display: flex; flex-direction: column; gap: 2rpx; }
.fee-flow__amount { color: $color-text-primary; font-size: 28rpx; font-weight: 800; line-height: 40rpx; font-variant-numeric: tabular-nums; }
.fee-flow--reversed .fee-flow__amount { color: $color-text-secondary; }
.fee-flow__meta { color: $color-text-muted; font-size: 22rpx; line-height: 32rpx; }
.fee-flow__reason { color: $color-text-secondary; font-size: 22rpx; line-height: 32rpx; }
.fee-flow__reverse { padding: 8rpx 20rpx; flex: 0 0 auto; color: $color-error; font-size: 22rpx; font-weight: 700; line-height: 36rpx; background: $color-error-soft; border: 2rpx solid $color-error; border-radius: $radius-pill; }
.fee-detail__acts { display: flex; margin-top: 20rpx; gap: $spacing-1; }
.fee-detail__btn { display: flex; min-height: 80rpx; flex: 1 1 0; align-items: center; justify-content: center; font-size: 26rpx; font-weight: 750; border-radius: $radius-control; }
.fee-detail__btn--primary { color: #fff; background: $color-primary; }
.fee-detail__btn--danger { color: $color-error; background: #fff; border: 2rpx solid $color-error; }



	.fee-sheet {
	  position: fixed;
	  z-index: 40;
	  top: 0;
	  right: 0;
	  bottom: 0;
	  left: 0;
	  display: flex;
	  flex-direction: column;
	  justify-content: flex-end;
	}

	.fee-sheet__mask {
	  position: absolute;
	  top: 0;
	  right: 0;
	  bottom: 0;
	  left: 0;
	  background: rgba(20, 33, 61, 0.36);
	}

		.fee-sheet__panel {
		  position: relative;
		  z-index: 1;
		  display: flex;
		  width: 100%;
		  max-height: 82vh;
		  flex-direction: column;
		  background: #fff;
		  border-radius: 40rpx 40rpx 0 0;
		  box-shadow: 0 -16rpx 64rpx rgba(20, 33, 61, 0.2);
		}

	.fee-sheet__handle {
	  width: 72rpx;
	  height: 8rpx;
	  margin: 20rpx auto 8rpx;
	  background: #edd9ce;
	  border-radius: 999rpx;
	}

	.fee-sheet__header,
	.fee-sheet__footer {
	  display: flex;
	  align-items: center;
	  justify-content: space-between;
	  gap: $spacing-1;
	  padding: $spacing-1 $spacing-2;
	}

	.fee-sheet__footer {
	  padding-bottom: calc(#{$spacing-2} + constant(safe-area-inset-bottom));
	  padding-bottom: calc(#{$spacing-2} + env(safe-area-inset-bottom));
	  border-top: 2rpx solid $color-border-strong;
	}

		.fee-sheet__title {
		  min-width: 0;
		  flex: 1;
		  color: #241c18;
		  font-size: 40rpx;
		  font-weight: 800;
		  line-height: 52rpx;
		}

		.fee-callout {
		  display: flex;
		  align-items: flex-start;
		  gap: $spacing-1;
		  padding: 24rpx;
		  background: #f6f1ea;
		  border-radius: 24rpx;
		}

		.fee-callout__mark {
		  display: flex;
		  width: 36rpx;
		  height: 36rpx;
		  flex: 0 0 auto;
		  align-items: center;
		  justify-content: center;
		  color: #fff;
		  font-size: 22rpx;
		  font-weight: 800;
		  line-height: 36rpx;
		  background: #8d8680;
		  border-radius: 999rpx;
		}

		.fee-callout__copy {
		  display: flex;
		  min-width: 0;
		  flex: 1;
		  flex-direction: column;
		  gap: 6rpx;
		}

		.fee-callout__title {
		  color: #3a312c;
		  font-size: 28rpx;
		  font-weight: 800;
		  line-height: 40rpx;
		}

		.fee-callout__text {
		  color: #6e625d;
		  font-size: 24rpx;
		  line-height: 36rpx;
		}

	.fee-year-preview {
	  display: flex;
	  min-height: 88rpx;
	  padding: 20rpx 24rpx;
	  flex-direction: column;
	  justify-content: center;
	  gap: 6rpx;
	  background: $color-primary-soft;
	  border: 2rpx solid $color-primary-border;
	  border-radius: 24rpx;
	}

	.fee-year-preview__text {
	  color: $color-primary-text;
	  font-size: 28rpx;
	  font-weight: 800;
	  line-height: 40rpx;
	}

	.fee-year-preview__hint {
	  color: $color-text-secondary;
	  font-size: 22rpx;
	  line-height: 32rpx;
	}

	.fee-sheet__body {
	  width: 100%;
	}

	.fee-operation {
	  display: flex;
	  padding: 0 $spacing-2 $spacing-2;
	  flex-direction: column;
	  gap: $spacing-1;
	}

	.fee-period__header,

		.fee-period__title {
		  color: #fffaf6;
		  font-size: 44rpx;
		  font-weight: 800;
		  line-height: 56rpx;
		}

		.fee-row__period {
		  color: #241c18;
		  font-size: 34rpx;
		  font-weight: 800;
		  line-height: 44rpx;
		}

		.fee-period__hero {
		  display: flex;
		  /* 金额位数一多，本期费用和右侧已缴/未缴就挤不下；允许换行，别让数字溢出卡片。 */
		  flex-wrap: wrap;
		  align-items: flex-end;
		  justify-content: space-between;
		  gap: $spacing-1 $spacing-2;
		}

			.fee-period__lead {
			  display: flex;
			  flex: 1 1 auto;
			  flex-direction: column;
			  gap: 4rpx;
			  min-width: 0;
			}

		.fee-period__side {
		  display: flex;
		  /* 已缴 / 未缴两列也可能各自很长，同样允许换行 */
		  flex-wrap: wrap;
		  flex: 0 0 auto;
		  gap: $spacing-1 $spacing-2;
		}

		.fee-period__side .fee-period__amount {
		  flex: 0 0 auto;
		}

		.fee-period__side .fee-period__value {
		  white-space: nowrap;
		}

	.fee-period__marks {
	  display: flex;
	  flex: 0 0 auto;
	  flex-shrink: 0;
	  align-items: center;
	  gap: $spacing-2;
	}

	.fee-period__scripts,
	.fee-operation__grid {
	  display: flex;
	  flex: 0 0 auto;
	  align-items: center;
	  gap: $spacing-1;
	}

.fee-period__scripts,
.fee-operation__grid,

.fee-chip {
  padding: 6rpx 14rpx;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 700;
  background: $color-surface-muted;
  border-radius: $radius-pill;
}

.fee-chip--partial {
  color: $color-info;
  background: $color-info-soft;
}

.fee-chip--paid {
  color: $color-success;
  background: $color-success-soft;
}

.fee-chip--void {
  color: $color-text-secondary;
  background: $color-surface-muted;
}

.fee-chip--due {
  color: $color-warning;
  background: $color-warning-soft;
}

.fee-chip--empty {
  color: $color-text-secondary;
  background: $color-surface-muted;
}

	.fee-chip--overdue {
	  color: $color-error;
	  background: $color-error-soft;
	}

	.fee-chip--on-dark {
	  color: rgba(255, 250, 246, 0.92);
	  background: rgba(255, 255, 255, 0.12);
	}

	.fee-chip--overdue-dark {
	  color: #ffd6cc;
	  background: rgba(240, 140, 120, 0.22);
	}

.fee-months__title {
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 700;
  line-height: 32rpx;
}

	.fee-row--missing {
	  background: #fbfaf8;
	  border-color: #e4d4c8;
	  border-style: dashed;
	}


	.fee-row__outstanding {
	  color: $color-error;
	}




.fee-period__amount,


	.fee-period__label,
	.fee-period__hint {
	  color: rgba(255, 250, 246, 0.62);
	  font-size: $font-caption;
	  line-height: 32rpx;
	}

	.fee-row .fee-period__label {
	  color: $color-text-secondary;
	}


	.fee-period__value {
	  color: #fffaf6;
	  font-size: 32rpx;
	  font-weight: 800;
	  line-height: 44rpx;
	  font-variant-numeric: tabular-nums;
	}

		.fee-period__value--lead {
		  font-size: 48rpx;
		  line-height: 60rpx;
		  white-space: nowrap;
		}

	.fee-period__value--due {
	  color: #f0a08a;
	}

		.fee-row .fee-period__value {
		  color: $color-text-primary;
		  font-size: $font-body;
		  line-height: 40rpx;
		}

		.fee-row .fee-period__value.fee-row__outstanding {
		  color: $color-error;
		}













		.fee-period__scripts :deep(.app-button) {
		  flex: 1 1 0;
		  min-height: 72rpx;
		  color: #fffaf6;
		  background: #3d342f;
		  border-color: transparent;
		  border-radius: 16rpx;
		}

		.fee-period__scripts .fee-script--urgent :deep(.app-button) {
		  color: #fff7f2;
		  background: #c2613a;
		  border-color: transparent;
		}

		.fee-sheet__footer {
		  padding-top: $spacing-2;
		  border-top: none;
		}

		.fee-sheet__footer :deep(.app-button) {
		  min-height: 96rpx;
		  font-size: 32rpx;
		  border-radius: 28rpx;
		}

		.fee-sheet__footer :deep(.app-button.app-button--secondary) {
		  flex: 0.86 1 0;
		  color: #3a312c;
		  background: #fff;
		  border-color: #eadfd6;
		}

		.fee-sheet__footer :deep(.app-button.app-button--primary),
		.fee-sheet__footer :deep(.app-button.app-button--danger) {
		  flex: 1.15 1 0;
		}

		.fee-sheet__footer :deep(.app-button.app-button--primary) {
		  background: #c2410c;
		  border-color: #c2410c;
		}

		.fee-sheet :deep(.app-field__control),
		.fee-sheet :deep(.app-select__control) {
		  min-height: 88rpx;
		  border-color: #f0e4da;
		  border-radius: 24rpx;
		}

		.payment-proof :deep(.app-button) {
		  flex: 0 0 auto;
		  min-height: 64rpx;
		  padding: 0 24rpx;
		  font-size: 26rpx;
		  border-radius: 999rpx;
		}
</style>
