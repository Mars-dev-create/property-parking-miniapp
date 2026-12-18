<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import { chooseSingleImage, type SelectedImage } from "@/api/files";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSelectField from "@/components/base/AppSelectField.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import {
  generateShopBill,
  listShopPayments,
  listShopBills,
  recordShopPayment,
  reverseShopPayment,
  uploadPaymentProof,
  voidShopBill,
  type GenerateShopBillInput,
  type PaymentData,
  type PaymentMethod,
  type PricingMethod,
  type ShopBillData,
} from "@/services/billing";
import {
  shopBillPeriodLabel,
  shopBillStatusLabel,
  shopBillSubline,
  formatYuanGrouped,
} from "@/pages/shop/model";
import { useScopeStore } from "@/stores/scope";

type SectionStatus = "loading" | "ready" | "empty" | "error" | "no-permission";
type OperationMode = "create" | "payment" | "void" | "reverse" | null;

const props = withDefaults(
  defineProps<{
    shopId: string;
    areaSqm: string | null;
    editable: boolean;
    generatable: boolean;
    hideHeading?: boolean;
    year?: number;
  }>(),
  {
    hideHeading: false,
  },
);
const scopeStore = useScopeStore();

const emit = defineEmits<{
  success: [message: string];
  "summary-change": [value: { summary: string; hasData: boolean }];
}>();

const status = ref<SectionStatus>("loading");
const items = ref<ShopBillData[]>([]);
const errorMessage = ref("");
const operationMode = ref<OperationMode>(null);
const activeBill = ref<ShopBillData | null>(null);
const activePayment = ref<PaymentData | null>(null);
const payments = ref<PaymentData[]>([]);
const paymentsBillId = ref("");
const paymentsLoading = ref(false);
const operationError = ref("");
const submitting = ref(false);
const selectedProof = ref<(SelectedImage & { proofFileId: string | null }) | null>(null);
// 设计稿账单行不直接露出操作按钮：点击行展开登记缴费/缴费流水/作废。
const expandedBillId = ref("");

const createDraft = reactive({
  billingYear: "",
  startMonth: "1",
  endMonth: "12",
  pricingMethod: "fixed" as PricingMethod,
  amount: "1200.00",
  unitPrice: "2.50",
  discountAmount: "0.00",
  dueDate: "",
});

// 缴费周期区间选择：起/止各一个「年+月」两列 picker，支持跨年。
const PERIOD_YEARS_COUNT = 11;
const PERIOD_MONTHS = Array.from({ length: 12 }, (_, index) => `${index + 1} 月`);
const periodStartIndex = ref<[number, number]>([0, 0]);
const periodEndIndex = ref<[number, number]>([0, 11]);
const periodYears = ref<string[]>([]);
const periodDueTouched = ref(false);

const periodStartYear = computed(() => periodYears.value[periodStartIndex.value[0]] ?? "");
const periodEndYear = computed(() => periodYears.value[periodEndIndex.value[0]] ?? "");
const periodStartLabel = computed(
  () => `${periodStartYear.value} 年 ${periodStartIndex.value[1] + 1} 月`,
);
const periodEndLabel = computed(
  () => `${periodEndYear.value} 年 ${periodEndIndex.value[1] + 1} 月`,
);
const periodMonthCount = computed(() => {
  if (!periodStartYear.value || !periodEndYear.value) return 0;
  const startAbs = Number(periodStartYear.value) * 12 + periodStartIndex.value[1];
  const endAbs = Number(periodEndYear.value) * 12 + periodEndIndex.value[1];
  return endAbs - startAbs + 1;
});
const periodSummary = computed(() => {
  if (periodMonthCount.value <= 0) return "";
  const startText = `${periodStartYear.value}-${String(periodStartIndex.value[1] + 1).padStart(2, "0")}`;
  const endText = `${periodEndYear.value}-${String(periodEndIndex.value[1] + 1).padStart(2, "0")}`;
  return startText === endText
    ? `共 1 个月 · ${startText}`
    : `共 ${periodMonthCount.value} 个月 · ${startText} 至 ${endText}`;
});

function periodRange(year: string, monthIndex: number): string {
  const lastDay = new Date(Number(year), monthIndex + 1, 0).getDate();
  return `${year}-${String(monthIndex + 1).padStart(2, "0")}-${String(lastDay).padStart(2, "0")}`;
}

function applyPeriodToDraft() {
  if (!periodStartYear.value || !periodEndYear.value) return;
  const startAbs = Number(periodStartYear.value) * 12 + periodStartIndex.value[1];
  const endAbs = Number(periodEndYear.value) * 12 + periodEndIndex.value[1];
  if (endAbs < startAbs) {
    // 起止颠倒时自动纠正：终点跟随起点（同月）。
    periodEndIndex.value = [periodStartIndex.value[0], periodStartIndex.value[1]];
  }
  createDraft.billingYear = periodStartYear.value;
  createDraft.startMonth = String(periodStartIndex.value[1] + 1);
  createDraft.endMonth = String(periodEndIndex.value[1] + 1);
  if (!periodDueTouched.value) {
    createDraft.dueDate = periodRange(periodEndYear.value, periodEndIndex.value[1]);
  }
}

function onPeriodStartChange(event: { detail: { value: ArrayLike<number> } }) {
  const values = Array.from(event.detail.value);
  periodStartIndex.value = [values[0] ?? 0, values[1] ?? 0];
  applyPeriodToDraft();
}

function onPeriodEndChange(event: { detail: { value: ArrayLike<number> } }) {
  const values = Array.from(event.detail.value);
  periodEndIndex.value = [values[0] ?? 0, values[1] ?? 11];
  applyPeriodToDraft();
}

function onDueDateChange(event: { detail: { value: string } }) {
  periodDueTouched.value = true;
  createDraft.dueDate = event.detail.value;
}
const paymentDraft = reactive({
  amount: "",
  method: "cash" as PaymentMethod,
  paidAt: "",
});
const reason = ref("");

const pricingOptions = [
  { value: "fixed", label: "固定金额" },
  { value: "area", label: "按建筑面积" },
  { value: "custom", label: "自定义金额" },
] as const;
const paymentMethodOptions = [
  { value: "cash", label: "现金" },
  { value: "bank_transfer", label: "银行转账" },
  { value: "wechat", label: "微信线下收款" },
  { value: "other", label: "其他" },
] as const;

const summary = computed(() => {
  if (status.value !== "ready") return "";
  const active = items.value.filter((item) => item.status !== "void");
  const overdue = active.filter((item) => item.status === "overdue").length;
  return overdue ? `${active.length} 张有效账单，${overdue} 张欠费` : `${active.length} 张有效账单`;
});
const hasData = computed(() => items.value.some((item) => item.status !== "void"));

watch(
  summary,
  (value) => {
    emit("summary-change", { summary: value, hasData: hasData.value });
  },
  { immediate: true },
);
const operationTitle = computed(() => {
  if (operationMode.value === "create") return "生成商铺费账单";
  if (operationMode.value === "payment") return "人工登记缴费";
  if (operationMode.value === "void") return "作废账单";
  if (operationMode.value === "reverse") return "撤销人工缴费";
  return "";
});

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function moneyIsValid(value: string, allowZero = false): boolean {
  if (!/^\d{1,10}(?:\.\d{1,2})?$/.test(value.trim())) return false;
  return allowZero ? Number(value) >= 0 : Number(value) > 0;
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

function sortBills(nextItems: ShopBillData[]) {
  return [...nextItems].sort(
    (left, right) => right.billing_year - left.billing_year || right.version - left.version,
  );
}

async function loadBills() {
  if (!props.shopId) return;
  status.value = "loading";
  errorMessage.value = "";
  try {
    const data = await listShopBills(props.shopId, props.year);
    items.value = sortBills(data.items);
    status.value = items.value.length ? "ready" : "empty";
  } catch (error) {
    const denied = error instanceof ApiClientError && error.statusCode === 403;
    status.value = denied ? "no-permission" : "error";
    errorMessage.value = errorText(error, "商铺费账单加载失败，请稍后重试");
  }
}

function replaceBill(nextBill: ShopBillData) {
  const index = items.value.findIndex((item) => item.bill_id === nextBill.bill_id);
  if (index >= 0) items.value.splice(index, 1, nextBill);
  else items.value.push(nextBill);
  items.value = sortBills(items.value);
  status.value = "ready";
  activeBill.value = nextBill;
}

function closeOperation() {
  operationMode.value = null;
  activeBill.value = null;
  activePayment.value = null;
  operationError.value = "";
  reason.value = "";
  selectedProof.value = null;
}

function openCreate() {
  closeOperation();
  const businessYear = scopeStore.businessYear;
  if (!businessYear) {
    uni.showToast({ title: "小区业务日期尚未同步，请稍后重试", icon: "none" });
    return;
  }
  createDraft.billingYear = String(businessYear);
  createDraft.startMonth = "1";
  createDraft.endMonth = "12";
  createDraft.dueDate = `${businessYear}-12-31`;
  const baseYear = Number(businessYear);
  periodYears.value = Array.from(
    { length: PERIOD_YEARS_COUNT },
    (_, index) => String(baseYear - 2 + index),
  );
  const defaultIndex = periodYears.value.indexOf(String(businessYear));
  periodStartIndex.value = [Math.max(defaultIndex, 0), 0];
  periodEndIndex.value = [Math.max(defaultIndex, 0), 11];
  periodDueTouched.value = false;
  operationMode.value = "create";
}

function toggleBillExpand(billId: string) {
  expandedBillId.value = expandedBillId.value === billId ? "" : billId;
}

function openPayment(bill: ShopBillData) {
  closeOperation();
  expandedBillId.value = bill.bill_id;
  activeBill.value = bill;
  paymentDraft.amount = bill.outstanding_amount;
  paymentDraft.method = "cash";
  paymentDraft.paidAt = localIsoNow();
  selectedProof.value = null;
  operationMode.value = "payment";
}

function proofSize(sizeBytes: number): string {
  if (sizeBytes <= 0) return "大小由上传时校验";
  if (sizeBytes < 1024 * 1024) return `${Math.ceil(sizeBytes / 1024)} KB`;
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

function openVoid(bill: ShopBillData) {
  closeOperation();
  activeBill.value = bill;
  operationMode.value = "void";
}

function openReverse(bill: ShopBillData, payment: PaymentData) {
  closeOperation();
  activeBill.value = bill;
  activePayment.value = payment;
  operationMode.value = "reverse";
}

async function submitCreate() {
  const billingYear = Number(createDraft.billingYear);
  const startMonth = Number(createDraft.startMonth);
  const endMonth = Number(createDraft.endMonth);
  const endYear = Number(periodEndYear.value) || billingYear;
  if (!Number.isInteger(billingYear) || billingYear < 2000 || billingYear > 2100) {
    operationError.value = "账单年度应为 2000–2100";
    return;
  }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(createDraft.dueDate)) {
    operationError.value = "到期日格式应为 YYYY-MM-DD";
    return;
  }
  if (
    !Number.isInteger(startMonth) ||
    !Number.isInteger(endMonth) ||
    startMonth < 1 ||
    startMonth > 12 ||
    endMonth < 1 ||
    endMonth > 12
  ) {
    operationError.value = "计费起止月份应为 1–12";
    return;
  }
  const startAbs = billingYear * 12 + startMonth;
  const endAbs = endYear * 12 + endMonth;
  if (endAbs < startAbs) {
    operationError.value = "计费结束年月不能早于开始年月";
    return;
  }
  const input: GenerateShopBillInput = {
    shop_id: props.shopId,
    billing_year: billingYear,
    start_month: startMonth,
    end_year: endYear,
    end_month: endMonth,
    pricing_method: createDraft.pricingMethod,
    due_date: createDraft.dueDate,
  };
  if (createDraft.pricingMethod === "fixed") {
    if (!moneyIsValid(createDraft.amount) || !moneyIsValid(createDraft.discountAmount, true)) {
      operationError.value = "应缴和减免金额格式不正确";
      return;
    }
    input.fixed_amount = createDraft.amount;
    input.discount_amount = createDraft.discountAmount;
  } else if (createDraft.pricingMethod === "area") {
    if (!props.areaSqm) {
      operationError.value = "当前商铺未登记建筑面积，不能按面积计费";
      return;
    }
    if (!moneyIsValid(createDraft.unitPrice) || !moneyIsValid(createDraft.discountAmount, true)) {
      operationError.value = "单价和减免金额格式不正确";
      return;
    }
    input.unit_price = createDraft.unitPrice;
    input.discount_amount = createDraft.discountAmount;
  } else {
    if (!moneyIsValid(createDraft.amount) || !moneyIsValid(createDraft.discountAmount, true)) {
      operationError.value = "自定义应缴和减免金额格式不正确";
      return;
    }
    input.custom_amount = createDraft.amount;
    input.discount_amount = createDraft.discountAmount;
  }

  submitting.value = true;
  operationError.value = "";
  try {
    const data = await generateShopBill(input);
    data.items.forEach(replaceBill);
    closeOperation();
    emit("success", "商铺费账单已生成");
  } catch (error) {
    operationError.value = errorText(error, "生成账单失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

async function submitPayment() {
  if (!activeBill.value) return;
  if (!moneyIsValid(paymentDraft.amount)) {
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
      const proof = await uploadPaymentProof(selectedProof.value.filePath);
      selectedProof.value.proofFileId = proof.proof_file_id;
    }
    const input = {
      version: activeBill.value.version,
      amount: paymentDraft.amount,
      method: paymentDraft.method,
      paid_at: paymentDraft.paidAt,
    };
    const proofFileId = selectedProof.value?.proofFileId;
    const data = await recordShopPayment(
      activeBill.value.bill_id,
      proofFileId ? { ...input, proof_file_id: proofFileId } : input,
    );
    replaceBill(data.bill);
    closeOperation();
    emit("success", "商铺费缴费已登记");
  } catch (error) {
    operationError.value = errorText(error, "缴费登记失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

async function submitVoid() {
  if (!activeBill.value || reason.value.trim().length < 2) {
    operationError.value = "请填写至少 2 个字符的作废原因";
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    replaceBill(
      await voidShopBill(activeBill.value.bill_id, {
        version: activeBill.value.version,
        reason: reason.value.trim(),
      }),
    );
    closeOperation();
    emit("success", "商铺费账单已作废");
  } catch (error) {
    operationError.value = errorText(error, "账单作废失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

async function submitReverse() {
  if (!activeBill.value || !activePayment.value || reason.value.trim().length < 2) {
    operationError.value = "请填写至少 2 个字符的撤销原因";
    return;
  }
  submitting.value = true;
  operationError.value = "";
  try {
    const data = await reverseShopPayment(activePayment.value.payment_id, {
      bill_version: activeBill.value.version,
      reason: reason.value.trim(),
    });
    replaceBill(data.bill);
    await loadBillPayments(data.bill);
    closeOperation();
    emit("success", "商铺费缴费已撤销");
  } catch (error) {
    operationError.value = errorText(error, "缴费撤销失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

async function loadBillPayments(bill: ShopBillData) {
  if (paymentsLoading.value) return;
  paymentsLoading.value = true;
  operationError.value = "";
  expandedBillId.value = bill.bill_id;
  try {
    const data = await listShopPayments(bill.bill_id);
    payments.value = data.items;
    paymentsBillId.value = bill.bill_id;
  } catch (error) {
    operationError.value = errorText(error, "缴费流水加载失败，请稍后重试");
  } finally {
    paymentsLoading.value = false;
  }
}

function paymentMethodLabel(value: PaymentMethod): string {
  return {
    cash: "现金",
    bank_transfer: "银行转账",
    wechat: "微信线下收款",
    other: "其他",
  }[value];
}

watch(
  () => [props.shopId, props.year] as const,
  () => {
    void loadBills();
  },
  { immediate: true },
);
</script>

<template>
  <section
    class="billing-section"
    :class="{ 'billing-section--embedded': hideHeading }"
    aria-labelledby="shop-billing-title"
    data-testid="shop-billing-section"
  >
    <view v-if="!hideHeading" class="billing-section__heading">
      <text id="shop-billing-title" class="billing-section__title">商铺费账单</text>
      <text class="billing-section__meta">按缴费周期生成</text>
    </view>

    <AppNotice
      v-if="!editable"
      tone="warning"
      title="当前商铺账单只读"
      description="当前商铺不可用，仅可查看历史账单。"
    />

    <AppNotice
      v-if="operationError && !operationMode"
      tone="error"
      title="操作未完成"
      :description="operationError"
    />

    <AppStatePanel
      v-if="status !== 'ready' && status !== 'empty'"
      :kind="status"
      :title="
        status === 'error'
          ? '商铺费账单加载失败'
          : status === 'no-permission'
            ? '无权查看商铺费账单'
            : '正在加载商铺费账单'
      "
      :description="errorMessage"
      :action-label="status === 'error' ? '重新加载' : ''"
      @action="loadBills"
    />

    <view v-else class="bill-list" :class="{ 'bill-list--card': items.length > 0 }">
      <view v-for="bill in items" :key="bill.bill_id" class="bill-row">
        <view
          class="bill-row__main"
          role="button"
          aria-label="展开账单操作"
          @click="toggleBillExpand(bill.bill_id)"
        >
          <text class="bill-row__period">{{ shopBillPeriodLabel(bill.billing_period_start, bill.billing_period_end) }}</text>
          <view class="bill-row__copy">
            <text class="bill-row__payable">应缴 {{ formatYuanGrouped(bill.amount_payable) }}</text>
            <text class="bill-row__sub">{{ shopBillSubline(bill) }}</text>
          </view>
          <text class="bill-row__status" :class="`bill-row__status--${bill.status}`">
            {{ shopBillStatusLabel(bill.status) }}
          </text>
        </view>
        <view v-if="expandedBillId === bill.bill_id" class="bill-row__actions">
          <AppButton
            v-if="editable && ['issued', 'partially_paid', 'overdue'].includes(bill.status)"
            :block="false"
            :data-testid="`record-shop-payment-${bill.bill_id}`"
            @click="openPayment(bill)"
          >
            登记缴费
          </AppButton>
          <AppButton
            v-if="bill.status !== 'void'"
            variant="ghost"
            :block="false"
            @click="loadBillPayments(bill)"
          >
            {{ paymentsLoading && paymentsBillId === bill.bill_id ? "加载中…" : "缴费流水" }}
          </AppButton>
          <AppButton
            v-if="editable && bill.status === 'issued' && bill.amount_paid === '0.00'"
            variant="danger"
            :block="false"
            @click="openVoid(bill)"
          >
            作废
          </AppButton>
        </view>

        <view v-if="expandedBillId === bill.bill_id && paymentsBillId === bill.bill_id" class="payment-list">
          <text v-if="payments.length === 0" class="payment-list__empty">暂无缴费流水</text>
          <view v-for="payment in payments" :key="payment.payment_id" class="payment-row">
            <view>
              <text class="payment-row__amount">¥{{ payment.amount }}</text>
              <text class="payment-row__meta">
                {{ payment.source === "reversal" ? "冲正" : paymentMethodLabel(payment.method) }} ·
                {{ payment.paid_at.slice(0, 16).replace("T", " ") }}
              </text>
              <text v-if="payment.reason" class="payment-row__reason">{{ payment.reason }}</text>
            </view>
            <view class="payment-row__right">
              <text>{{ payment.status === "reversed" ? "已撤销" : "有效" }}</text>
              <AppButton
                v-if="
                  editable &&
                  payment.source === 'manual' &&
                  payment.status === 'succeeded' &&
                  bill.status !== 'void'
                "
                variant="danger"
                :block="false"
                @click="openReverse(bill, payment)"
              >
                撤销
              </AppButton>
            </view>
          </view>
        </view>
      </view>
      <view v-if="!items.length" class="bill-list__empty" data-testid="shop-bill-empty">
        <text class="bill-list__empty-title">暂无账单</text>
        <text class="bill-list__empty-hint">
          {{ editable ? "点下方「生成账单」生成新账单" : "商户登记后可在这里查看账单。" }}
        </text>
      </view>
    </view>

    <view
      v-if="editable && generatable && operationMode === null && !hideHeading"
      class="billing-section__footer"
    >
      <AppButton @click="openCreate">生成账单</AppButton>
    </view>

    <view v-if="operationMode" class="billing-operation">
      <view class="billing-operation__heading">
        <text class="billing-operation__title">{{ operationTitle }}</text>
        <view
          class="billing-operation__close"
          role="button"
          aria-label="取消"
          data-testid="shop-billing-operation-cancel"
          @click="closeOperation"
        >
          取消
        </view>
      </view>

      <template v-if="operationMode === 'create'">
        <view class="period-field">
          <text class="period-field__label">缴费周期</text>
          <view class="period-field__range">
            <picker
              mode="multiSelector"
              :range="[periodYears, PERIOD_MONTHS]"
              :value="periodStartIndex"
              :disabled="submitting"
              data-testid="shop-period-start"
              @change="onPeriodStartChange"
            >
              <view class="period-field__value" role="button" aria-label="缴费周期起点">
                <text>{{ periodStartLabel }}</text>
                <AppIcon name="caret-down" tone="muted" :size="14" decorative />
              </view>
            </picker>
            <text class="period-field__join">至</text>
            <picker
              mode="multiSelector"
              :range="[periodYears, PERIOD_MONTHS]"
              :value="periodEndIndex"
              :disabled="submitting"
              data-testid="shop-period-end"
              @change="onPeriodEndChange"
            >
              <view class="period-field__value" role="button" aria-label="缴费周期终点">
                <text>{{ periodEndLabel }}</text>
                <AppIcon name="caret-down" tone="muted" :size="14" decorative />
              </view>
            </picker>
          </view>
          <text v-if="periodSummary" class="period-field__summary">{{ periodSummary }}</text>
        </view>
        <view class="billing-operation__grid">
          <picker
            mode="date"
            :value="createDraft.dueDate"
            :disabled="submitting"
            data-testid="shop-due-date"
            @change="onDueDateChange"
          >
            <view class="period-field__value" role="button" aria-label="最迟缴费日">
              <text :class="{ 'period-field__placeholder': !createDraft.dueDate }">
                {{ createDraft.dueDate || "选择最迟缴费日" }}
              </text>
              <AppIcon name="caret-down" tone="muted" :size="14" decorative />
            </view>
          </picker>
          <view class="period-field__due-note">
            <text class="period-field__due-title">最迟缴费日</text>
            <text class="period-field__due-help">默认跟随周期终点，可点上方修改</text>
          </view>
        </view>
        <view class="billing-operation__grid">
          <AppSelectField
            v-model="createDraft.pricingMethod"
            label="计费方式"
            :options="pricingOptions"
            :disabled="submitting"
          />
          <AppFormField
            v-if="createDraft.pricingMethod !== 'area'"
            v-model="createDraft.amount"
            :label="createDraft.pricingMethod === 'custom' ? '自定义应缴金额（元）' : '固定金额（元）'"
            input-type="digit"
            :disabled="submitting"
          />
          <AppFormField
            v-else
            v-model="createDraft.unitPrice"
            label="每平方米单价（元）"
            input-type="digit"
            :help="areaSqm ? `当前面积 ${areaSqm}㎡` : '当前商铺尚未登记面积'"
            :disabled="submitting"
          />
        </view>
        <view class="billing-operation__grid">
          <AppFormField
            v-model="createDraft.discountAmount"
            label="减免金额（元）"
            input-type="digit"
            :disabled="submitting"
          />
        </view>
      </template>

      <template v-if="operationMode === 'payment'">
        <AppNotice
          tone="info"
          title="人工登记，不发起在线支付"
          :description="`当前未缴 ¥${activeBill?.outstanding_amount || '0.00'}，登记后立即重算账单状态。`"
        />
        <view class="billing-operation__grid">
          <AppFormField
            v-model="paymentDraft.amount"
            label="本次缴费（元）"
            input-type="digit"
            :disabled="submitting"
          />
          <AppSelectField
            v-model="paymentDraft.method"
            label="付款方式"
            :options="paymentMethodOptions"
            :disabled="submitting"
          />
        </view>
        <AppFormField
          v-model="paymentDraft.paidAt"
          label="缴费时间"
          help="ISO 8601，必须包含时区"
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
            data-testid="choose-shop-payment-proof"
            @click="choosePaymentProof"
          >
            {{ selectedProof ? "重新选择" : "选择图片" }}
          </AppButton>
        </view>
      </template>

      <template v-if="operationMode === 'void' || operationMode === 'reverse'">
        <AppNotice
          tone="warning"
          :title="operationMode === 'void' ? '作废后账单不再计入应收' : '撤销不会删除原缴费流水'"
          :description="
            operationMode === 'void'
              ? '该操作需要原因并写入审计记录。'
              : '系统将保留原记录并创建负数冲正流水。'
          "
        />
        <AppFormField
          v-model="reason"
          :label="operationMode === 'void' ? '作废原因' : '撤销原因'"
          :maxlength="500"
          :disabled="submitting"
        />
      </template>

      <AppNotice
        v-if="operationError"
        tone="error"
        title="操作未完成"
        :description="operationError"
      />

      <AppButton
        :variant="operationMode === 'void' || operationMode === 'reverse' ? 'danger' : 'primary'"
        :loading="submitting"
        :disabled="submitting"
        data-testid="submit-shop-billing-operation"
        @click="
          operationMode === 'create'
            ? submitCreate()
            : operationMode === 'payment'
                ? submitPayment()
                : operationMode === 'void'
                  ? submitVoid()
                  : submitReverse()
        "
      >
        {{ submitting ? "正在提交…" : "确认提交" }}
      </AppButton>
    </view>
  </section>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.billing-section {
  display: flex;
  padding-top: $spacing-3;
  flex-direction: column;
  gap: $spacing-2;
  border-top: 2rpx solid $color-border;
}
.billing-section--embedded { padding-top: 0; border-top: 0; }

.billing-section__heading,
.billing-operation__heading,
.bill-row__actions,
.payment-row,
.payment-row__right {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
}

.billing-section__heading > view,
.payment-row > view:first-child {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: $spacing-half;
}

.billing-section__title,
.billing-operation__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 700;
}

.billing-section__meta,
.payment-row__meta,
.payment-row__reason,
.payment-list__empty {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
}

.bill-list,
.payment-list,
.billing-operation {
  display: flex;
  flex-direction: column;
}

// 设计稿：全部账单行收在一张圆角卡里，行间用分隔线。
.bill-list--card {
  padding: 0 $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.bill-row {
  display: flex;
  padding: $spacing-2 0;
  flex-direction: column;
  gap: $spacing-1-5;
  border-bottom: 2rpx solid $color-border;
}

.bill-list--card .bill-row:last-child { border-bottom: 0; }

.bill-row__main {
  display: flex;
  align-items: center;
  gap: $spacing-2;
}

.bill-row__period {
  flex: 0 0 124rpx;
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 750;
}

.bill-row__copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 4rpx;
}

.bill-row__payable {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 650;
}

.bill-row__sub {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 34rpx;
}

.bill-row__status {
  flex: 0 0 auto;
  padding: 4rpx 16rpx;
  font-size: $font-caption;
  font-weight: 700;
  border-radius: $radius-pill;
}

.bill-row__status--issued {
  color: $color-text-secondary;
  background: $color-surface-warm;
}

.bill-row__status--partially_paid {
  color: $color-warning;
  background: $color-warning-soft;
}

.bill-row__status--overdue {
  color: $color-error;
  background: $color-error-soft;
}

.bill-row__status--paid {
  color: $color-success;
  background: $color-success-soft;
}

.bill-row__status--void {
  color: $color-text-muted;
  background: $color-surface-subtle;
}

.bill-row__actions {
  display: flex;
  justify-content: flex-start;
  flex-wrap: wrap;
  gap: $spacing-1;
}

.billing-section__meta {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
}

.billing-section__footer {
  position: fixed;
  z-index: 8;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  padding: $spacing-2 max($spacing-2, constant(safe-area-inset-right)) calc($spacing-2 + constant(safe-area-inset-bottom)) max($spacing-2, constant(safe-area-inset-left));
  padding: $spacing-2 max($spacing-2, env(safe-area-inset-right)) calc($spacing-2 + env(safe-area-inset-bottom)) max($spacing-2, env(safe-area-inset-left));
  background: $color-surface;
  border-top: 2rpx solid $color-border;
}

.billing-section__footer :deep(.app-button) {
  flex: 1;
}

.payment-list { border-top: 2rpx solid $color-border; }
.payment-row { min-height: 104rpx; padding: $spacing-1 0; border-bottom: 2rpx solid $color-border; }
.payment-row__amount { color: $color-text-primary; font-size: $font-body; font-weight: 700; }
.payment-row__reason { color: $color-warning; }
.payment-row__right { flex-shrink: 0; color: $color-text-secondary; font-size: $font-small; }
.payment-list__empty { padding: $spacing-2 0; }

.billing-operation {
  padding: $spacing-2 0 $spacing-3;
  gap: $spacing-2;
  border-top: 4rpx solid $color-primary;
  border-bottom: 2rpx solid $color-border;
}

.billing-operation__close {
  display: flex;
  flex: 0 0 auto;
  min-width: $touch-min;
  min-height: $touch-min;
  margin: 0;
  padding: 0 $spacing-1;
  align-items: center;
  justify-content: center;
  color: $color-primary-text;
  font-size: $font-body-large;
  font-weight: 700;
  line-height: 44rpx;
}
.billing-operation__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-2; }
.bill-list__empty { display: flex; padding: $spacing-3 $spacing-2; flex-direction: column; align-items: center; gap: 6rpx; background: $color-surface-subtle; border: 2rpx dashed $color-border; border-radius: $radius-card; }
.bill-list__empty-title { color: $color-text-primary; font-size: $font-body; font-weight: 750; }
.bill-list__empty-hint { color: $color-text-secondary; font-size: $font-small; text-align: center; line-height: 34rpx; }
.period-field { display: flex; flex-direction: column; gap: 10rpx; }
.period-field__label { color: $color-text-secondary; font-size: 22rpx; font-weight: 700; }
.period-field__range { display: flex; align-items: center; gap: 12rpx; }
.period-field__range picker { flex: 1 1 0; min-width: 0; }
.period-field__value { display: flex; min-height: 72rpx; padding: 0 20rpx; align-items: center; justify-content: space-between; gap: 8rpx; color: $color-text-primary; font-size: 24rpx; font-weight: 650; background: $color-surface; border: 1rpx solid $color-border; border-radius: $radius-control; }
.period-field__placeholder { color: $color-text-muted; font-weight: 500; }
.period-field__join { flex: 0 0 auto; color: $color-text-muted; font-size: 22rpx; }
.period-field__summary { color: $color-primary-text; font-size: 22rpx; font-weight: 650; }
.period-field__due-note { display: flex; flex-direction: column; justify-content: center; gap: 4rpx; }
.period-field__due-title { color: $color-text-secondary; font-size: 22rpx; font-weight: 700; }
.period-field__due-help { color: $color-text-muted; font-size: 20rpx; line-height: 30rpx; }

.payment-proof {
  display: flex;
  min-height: $touch-min;
  padding: $spacing-1 0;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
  border-top: 2rpx solid $color-border;
  border-bottom: 2rpx solid $color-border;
}

.payment-proof__copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: $spacing-half;
}

.payment-proof__label { color: $color-text-primary; font-size: $font-body; font-weight: 600; }
.payment-proof__value,
.payment-proof__hint { color: $color-text-secondary; font-size: $font-small; line-height: 36rpx; }
.payment-proof__value { overflow-wrap: anywhere; }

@media (max-width: 360px) {
  .billing-section__heading { align-items: flex-start; }
  .billing-operation__grid { grid-template-columns: 1fr; }
  .bill-row__main { flex-wrap: wrap; }
  .bill-row__period { flex: 0 0 auto; }
  .payment-proof { align-items: stretch; flex-direction: column; }
}
</style>
