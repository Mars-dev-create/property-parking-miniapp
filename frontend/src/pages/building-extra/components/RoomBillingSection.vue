<script setup lang="ts">
import { computed, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import { chooseSingleImage, type SelectedImage } from "@/api/files";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSelectField from "@/components/base/AppSelectField.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import {
  generatePropertyBills,
  listPayments,
  listRoomBills,
  recordPayment,
  reversePayment,
  uploadPaymentProof,
  voidBill,
  type GeneratePropertyBillsInput,
  type PaymentData,
  type PaymentMethod,
  type PricingMethod,
  type PropertyBillData,
} from "@/services/billing";
import { useScopeStore } from "@/stores/scope";

type SectionStatus = "loading" | "ready" | "empty" | "error" | "no-permission";
type OperationMode = "create" | "payment" | "void" | "reverse" | null;

const props = defineProps<{
  roomId: string;
  areaSqm: string | null;
  editable: boolean;
}>();
const scopeStore = useScopeStore();

const status = ref<SectionStatus>("loading");
const items = ref<PropertyBillData[]>([]);
const errorMessage = ref("");
const operationMode = ref<OperationMode>(null);
const activeBill = ref<PropertyBillData | null>(null);
const activePayment = ref<PaymentData | null>(null);
const payments = ref<PaymentData[]>([]);
const paymentsBillId = ref("");
const paymentsLoading = ref(false);
const operationError = ref("");
const submitting = ref(false);
const selectedProof = ref<(SelectedImage & { proofFileId: string | null }) | null>(null);

const createDraft = reactive({
  periodStart: "",
  periodEnd: "",
  pricingMethod: "fixed" as PricingMethod,
  amount: "1200.00",
  unitPrice: "2.50",
  discountAmount: "0.00",
});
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
  const overdue = active.filter((item) => billIsOverdue(item)).length;
  return overdue ? `${active.length} 张有效账单，${overdue} 张逾期` : `${active.length} 张有效账单`;
});
const billPeriodMode = ref<"year" | "month">("year");
const billYear = ref(0);
const billMonth = ref(new Date().getMonth() + 1);
const monthOptions = Array.from({ length: 12 }, (_, index) => `${index + 1}月`);
const billYears = computed(() => [...new Set(items.value.map((item) => item.billing_year))].sort((left, right) => right - left));
const activeYear = computed(() => billYear.value || billYears.value[0] || 0);
const visibleBills = computed(() => items.value.filter((item) => {
  if (item.billing_year !== activeYear.value) return false;
  if (billPeriodMode.value === "year") return true;
  const start = Number(item.billing_period_start.slice(5, 7));
  const end = Number(item.billing_period_end.slice(5, 7));
  return start <= billMonth.value && billMonth.value <= end;
}));
const amountSummary = computed(() => {
  const totals = { payable: 0, paid: 0, outstanding: 0 };
  for (const item of visibleBills.value) {
    if (item.status === "void") continue;
    totals.payable += Number(item.amount_payable || 0);
    totals.paid += Number(item.amount_paid || 0);
    totals.outstanding += Number(item.outstanding_amount || 0);
  }
  return totals;
});
function moneyText(value: number): string {
  return value.toFixed(2);
}
function changeBillYear(event: { detail: { value: number | string } }): void {
  const year = billYears.value[Number(event.detail.value)];
  if (year !== undefined) billYear.value = year;
}
function changeBillMonth(event: { detail: { value: number | string } }): void {
  const month = Number(event.detail.value) + 1;
  if (month >= 1 && month <= 12) billMonth.value = month;
}
const operationTitle = computed(() => {
  if (operationMode.value === "create") return "生成物业费账单";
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

function monthStart(value: string): string | null {
  return /^\d{4}-(0[1-9]|1[0-2])$/.test(value) ? `${value}-01` : null;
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

function sortBills(nextItems: PropertyBillData[]) {
  return [...nextItems].sort(
    (left, right) => right.billing_year - left.billing_year || right.version - left.version,
  );
}

async function loadBills() {
  status.value = "loading";
  errorMessage.value = "";
  try {
    const data = await listRoomBills(props.roomId);
    items.value = sortBills(data.items);
    status.value = items.value.length ? "ready" : "empty";
  } catch (error) {
    const denied = error instanceof ApiClientError && error.statusCode === 403;
    status.value = denied ? "no-permission" : "error";
    errorMessage.value = errorText(error, "物业费账单加载失败，请稍后重试");
  }
}

function replaceBill(nextBill: PropertyBillData) {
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
  createDraft.periodStart = `${businessYear}-01`;
  createDraft.periodEnd = `${businessYear}-12`;
  operationMode.value = "create";
}

function openPayment(bill: PropertyBillData) {
  closeOperation();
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

function openVoid(bill: PropertyBillData) {
  closeOperation();
  activeBill.value = bill;
  operationMode.value = "void";
}

function openReverse(bill: PropertyBillData, payment: PaymentData) {
  closeOperation();
  activeBill.value = bill;
  activePayment.value = payment;
  operationMode.value = "reverse";
}

async function submitCreate() {
  const periodStart = monthStart(createDraft.periodStart);
  const periodEnd = monthStart(createDraft.periodEnd);
  if (!periodStart || !periodEnd || periodEnd < periodStart) {
    operationError.value = "请选择有效的开始年月和结束年月";
    return;
  }
  const input: GeneratePropertyBillsInput = {
    billing_period_start: periodStart,
    billing_period_end: periodEnd,
    pricing_method: createDraft.pricingMethod,
  };
  if (createDraft.pricingMethod === "fixed") {
    if (!moneyIsValid(createDraft.amount) || !moneyIsValid(createDraft.discountAmount, true)) {
      operationError.value = "应缴和减免金额格式不正确";
      return;
    }
    input.fixed_amount = createDraft.amount;
    input.discount_amount = createDraft.discountAmount;
    input.room_id = props.roomId;
  } else if (createDraft.pricingMethod === "area") {
    if (!props.areaSqm) {
      operationError.value = "当前户号未登记建筑面积，不能按面积计费";
      return;
    }
    if (!moneyIsValid(createDraft.unitPrice) || !moneyIsValid(createDraft.discountAmount, true)) {
      operationError.value = "单价和减免金额格式不正确";
      return;
    }
    input.unit_price = createDraft.unitPrice;
    input.discount_amount = createDraft.discountAmount;
    input.room_id = props.roomId;
  } else {
    if (!moneyIsValid(createDraft.amount) || !moneyIsValid(createDraft.discountAmount, true)) {
      operationError.value = "自定义应缴和减免金额格式不正确";
      return;
    }
    input.custom_amounts = [
      {
        room_id: props.roomId,
        amount_due: createDraft.amount,
        discount_amount: createDraft.discountAmount,
      },
    ];
  }

  submitting.value = true;
  operationError.value = "";
  try {
    const data = await generatePropertyBills(input);
    data.items.forEach(replaceBill);
    closeOperation();
    uni.showToast({ title: "账单已生成", icon: "success" });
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
    const data = await recordPayment(
      activeBill.value.bill_id,
      proofFileId ? { ...input, proof_file_id: proofFileId } : input,
    );
    replaceBill(data.bill);
    closeOperation();
    uni.showToast({ title: "缴费已登记", icon: "success" });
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
      await voidBill(activeBill.value.bill_id, {
        version: activeBill.value.version,
        reason: reason.value.trim(),
      }),
    );
    closeOperation();
    uni.showToast({ title: "账单已作废", icon: "success" });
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
    const data = await reversePayment(activePayment.value.payment_id, {
      bill_version: activeBill.value.version,
      reason: reason.value.trim(),
    });
    replaceBill(data.bill);
    await loadBillPayments(data.bill);
    closeOperation();
    uni.showToast({ title: "缴费已撤销", icon: "success" });
  } catch (error) {
    operationError.value = errorText(error, "缴费撤销失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

async function loadBillPayments(bill: PropertyBillData) {
  if (paymentsLoading.value) return;
  paymentsLoading.value = true;
  operationError.value = "";
  try {
    const data = await listPayments(bill.bill_id);
    payments.value = data.items;
    paymentsBillId.value = bill.bill_id;
  } catch (error) {
    operationError.value = errorText(error, "缴费流水加载失败，请稍后重试");
  } finally {
    paymentsLoading.value = false;
  }
}

type SettlementKind = "issued" | "partially_paid" | "paid" | "void";

function moneyCents(value: string): number {
  const negative = value.trim().startsWith("-");
  const [integer = "0", decimal = ""] = value.replace("-", "").split(".");
  const cents = Number(integer) * 100 + Number(decimal.padEnd(2, "0").slice(0, 2));
  return negative ? -cents : cents;
}

function settlementKind(bill: PropertyBillData): SettlementKind {
  if (bill.status === "void") return "void";
  const paid = moneyCents(bill.amount_paid);
  const payable = moneyCents(bill.amount_payable);
  if (bill.status === "paid" || paid >= payable) return "paid";
  if (bill.status === "partially_paid" || paid > 0) return "partially_paid";
  return "issued";
}

function settlementLabel(kind: SettlementKind): string {
  return {
    issued: "待缴",
    partially_paid: "部分缴费",
    paid: "已缴清",
    void: "已作废",
  }[kind];
}

function billIsOverdue(bill: PropertyBillData): boolean {
  if (typeof bill.is_overdue === "boolean") return bill.is_overdue;
  const kind = settlementKind(bill);
  return bill.status === "overdue" && kind !== "paid" && kind !== "void";
}

function paymentMethodLabel(value: PaymentMethod): string {
  return {
    cash: "现金",
    bank_transfer: "银行转账",
    wechat: "微信线下收款",
    other: "其他",
  }[value];
}

void loadBills();
</script>

<template>
  <section
    class="billing-section"
    aria-labelledby="room-billing-title"
    data-testid="billing-section"
  >
    <view class="billing-section__heading">
      <view>
        <text id="room-billing-title" class="billing-section__title">物业费账单</text>
        <text v-if="summary" class="billing-section__summary">{{ summary }}</text>
      </view>
      <text
        v-if="editable && operationMode === null"
        class="billing-section__pill"
        role="button"
        @click="openCreate"
      >生成账单</text>
    </view>

    <AppNotice
      v-if="!editable"
      tone="warning"
      title="当前户号账单只读"
      description="当前户号不可用，仅可查看历史账单。"
    />

    <AppStatePanel
      v-if="status === 'loading' || status === 'error' || status === 'no-permission'"
      :kind="status"
      :title="
        status === 'error'
          ? '物业费账单加载失败'
          : status === 'no-permission'
            ? '无权查看物业费账单'
            : '正在加载物业费账单'
      "
      :description="errorMessage"
      :action-label="status === 'error' ? '重新加载' : ''"
      @action="loadBills"
    />
    <AppStatePanel
      v-else-if="status === 'empty'"
      kind="empty"
      compact
      icon-name="chart-bar"
      title="尚未生成物业费账单"
    />

    <view v-else class="bill-list">
      <view class="bill-period" data-testid="billing-period-control">
        <view class="bill-period__switch">
          <button
            v-for="option in [{ key: 'year', label: '整年' }, { key: 'month', label: '按月' }]"
            :key="option.key"
            class="bill-period__option"
            :class="{ 'bill-period__option--active': billPeriodMode === option.key }"
            @click="billPeriodMode = option.key as 'year' | 'month'"
          >{{ option.label }}</button>
        </view>
        <view class="bill-period__pickers">
          <picker mode="selector" :range="billYears" :value="Math.max(0, billYears.indexOf(activeYear))" @change="changeBillYear">
            <view class="bill-period__picker">{{ activeYear }}年 ⌄</view>
          </picker>
          <picker v-if="billPeriodMode === 'month'" mode="selector" :range="monthOptions" :value="billMonth - 1" @change="changeBillMonth">
            <view class="bill-period__picker">{{ billMonth }}月 ⌄</view>
          </picker>
        </view>
      </view>
      <view class="bill-summary" data-testid="billing-amount-summary">
        <view class="bill-summary__cell"><text class="bill-summary__label">应缴</text><text class="bill-summary__value">¥{{ moneyText(amountSummary.payable) }}</text></view>
        <view class="bill-summary__cell"><text class="bill-summary__label">已缴</text><text class="bill-summary__value">¥{{ moneyText(amountSummary.paid) }}</text></view>
        <view class="bill-summary__cell"><text class="bill-summary__label">未缴</text><text class="bill-summary__value">¥{{ moneyText(amountSummary.outstanding) }}</text></view>
      </view>
      <view v-for="bill in visibleBills" :key="bill.bill_id" class="bill-row">
        <view class="bill-row__topline">
          <view class="bill-row__identity">
            <text class="bill-row__year">{{ bill.billing_year }} 年物业费 · {{ bill.billing_period_start.slice(5, 7) }}–{{ bill.billing_period_end.slice(5, 7) }}月</text>
            <text class="bill-row__due">到期 {{ bill.due_date }}</text>
          </view>
          <view class="bill-row__marks">
            <text class="bill-chip" :class="`bill-chip--${settlementKind(bill)}`">
              {{ settlementLabel(settlementKind(bill)) }}
            </text>
            <text v-if="billIsOverdue(bill)" class="bill-chip bill-chip--overdue">逾期</text>
          </view>
        </view>
        <view class="bill-row__amounts">
          <view><text>应付</text><strong>¥{{ bill.amount_payable }}</strong></view>
          <view><text>已缴</text><strong>¥{{ bill.amount_paid }}</strong></view>
          <view><text>未缴</text><strong>¥{{ bill.outstanding_amount }}</strong></view>
        </view>
        <view class="bill-row__meta">
          <text>应缴 ¥{{ bill.amount_due }}</text>
          <text>减免 ¥{{ bill.discount_amount }}</text>
          <text>版本 {{ bill.version }}</text>
        </view>
        <view class="bill-row__actions">
          <AppButton
            v-if="editable && !['paid', 'void'].includes(settlementKind(bill))"
            :block="false"
            :data-testid="`record-payment-${bill.bill_id}`"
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
            v-if="editable && settlementKind(bill) === 'issued'"
            variant="danger"
            :block="false"
            @click="openVoid(bill)"
          >
            作废
          </AppButton>
        </view>

        <view v-if="paymentsBillId === bill.bill_id" class="payment-list">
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
      <text v-if="!visibleBills.length" class="bill-list__empty">该账期暂无账单</text>
    </view>

    <view v-if="operationMode" class="billing-operation">
      <view class="billing-operation__heading">
        <text class="billing-operation__title">{{ operationTitle }}</text>
        <view
          class="billing-operation__close"
          role="button"
          aria-label="取消"
          data-testid="room-billing-operation-cancel"
          @click="closeOperation"
        >
          取消
        </view>
      </view>

      <template v-if="operationMode === 'create'">
        <view class="billing-operation__grid">
          <AppFormField v-model="createDraft.periodStart" label="开始年月" placeholder="YYYY-MM" :disabled="submitting" />
          <AppFormField v-model="createDraft.periodEnd" label="结束年月" placeholder="YYYY-MM" :disabled="submitting" />
        </view>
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
          :help="areaSqm ? `当前面积 ${areaSqm}㎡` : '当前户号尚未登记面积'"
          :disabled="submitting"
        />
        <AppFormField
          v-model="createDraft.discountAmount"
          label="减免金额（元）"
          input-type="digit"
          :disabled="submitting"
        />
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
            data-testid="choose-payment-proof"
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
        data-testid="submit-billing-operation"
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

.billing-section__heading,
.billing-operation__heading,
.bill-row__topline,
.bill-row__actions,
.payment-row,
.payment-row__right {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
}

.billing-section__heading > view,
.bill-row__identity,
.payment-row > view:first-child {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: $spacing-half;
}

.billing-section__pill {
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

.billing-section__title,
.billing-operation__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 700;
}

.billing-section__summary,
.bill-row__due,
.bill-row__meta,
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

.bill-period {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  margin-bottom: $spacing-1;
}

.bill-period__switch {
  display: flex;
  padding: 4rpx;
  background: $color-surface-subtle;
  border-radius: $radius-pill;
}

.bill-period__option {
  min-height: 56rpx;
  margin: 0;
  padding: 0 $spacing-1-5;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 700;
  background: transparent;
  border: 0;
  border-radius: $radius-pill;
}

.bill-period__option::after { border: 0; }

.bill-period__option--active {
  color: $color-text-primary;
  background: $color-surface;
  box-shadow: 0 2rpx 8rpx rgb(0 0 0 / 8%);
}

.bill-period__pickers {
  display: flex;
  align-items: center;
  gap: $spacing-half;
}

.bill-period__picker {
  display: flex;
  min-height: 56rpx;
  padding: 0 $spacing-1;
  align-items: center;
  gap: 6rpx;
  color: $color-text-primary;
  font-size: $font-caption;
  font-weight: 700;
  background: $color-surface-subtle;
  border-radius: $radius-pill;
}

.bill-summary {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: $spacing-1;
  margin-bottom: $spacing-1;
  padding: $spacing-1;
  background: $color-primary-soft;
  border-radius: $radius-card;
}

.bill-summary__cell {
  display: flex;
  padding: $spacing-half 0;
  align-items: center;
  flex-direction: column;
  gap: 4rpx;
}

.bill-summary__label {
  color: $color-text-secondary;
  font-size: $font-caption;
}

.bill-summary__value {
  color: $color-primary-text;
  font-size: 28rpx;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.bill-list__empty {
  display: block;
  padding: $spacing-2 0;
  color: $color-text-muted;
  font-size: $font-caption;
  text-align: center;
}

.bill-row {
  display: flex;
  padding: $spacing-2 0;
  flex-direction: column;
  gap: $spacing-1-5;
  border-bottom: 2rpx solid $color-border;
}

.bill-row__year { color: $color-text-primary; font-size: $font-body-large; font-weight: 700; }

.bill-row__marks {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: $spacing-half;
}

.bill-chip {
  padding: 4rpx 12rpx;
  border-radius: $radius-pill;
  font-size: $font-caption;
  font-weight: 700;
  line-height: 32rpx;
}

.bill-chip--issued,
.bill-chip--void {
  color: $color-text-secondary;
  background: $color-surface-muted;
}

.bill-chip--partially_paid {
  color: $color-info;
  background: $color-info-soft;
}

.bill-chip--paid {
  color: $color-success;
  background: $color-success-soft;
}

.bill-chip--overdue {
  color: $color-error;
  background: $color-error-soft;
}

.bill-row__amounts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border-top: 2rpx solid $color-border;
  border-bottom: 2rpx solid $color-border;
}

.bill-row__amounts > view {
  display: flex;
  min-height: 104rpx;
  padding: $spacing-1;
  justify-content: center;
  flex-direction: column;
  gap: $spacing-half;
  border-right: 2rpx solid $color-border;
}

.bill-row__amounts > view:last-child { border-right: 0; }
.bill-row__amounts text { color: $color-text-secondary; font-size: $font-caption; }
.bill-row__amounts strong { color: $color-text-primary; font-size: $font-body-large; }

.bill-row__meta { display: flex; flex-wrap: wrap; gap: $spacing-1 $spacing-2; }
.bill-row__actions { justify-content: flex-start; flex-wrap: wrap; }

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
  .bill-row__amounts { grid-template-columns: 1fr; }
  .bill-row__amounts > view { min-height: 84rpx; border-right: 0; border-bottom: 2rpx solid $color-border; }
  .bill-row__amounts > view:last-child { border-bottom: 0; }
  .payment-proof { align-items: stretch; flex-direction: column; }
}
</style>
