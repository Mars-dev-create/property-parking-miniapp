<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";

import AppIcon from "@/components/base/AppIcon.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import VipLockedAction from "@/components/vip/VipLockedAction.vue";
import { useAssetRepository } from "@/composables/useAssetRepository";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { useVipAccess } from "@/composables/useVipAccess";
import { getAssetErrorMessage } from "@/domain/assets/errors";
import { formatCents, parseYuanToCents } from "@/domain/assets/money";
import type {
  ParkingBill,
  ParkingPayment,
  ParkingPaymentMethod,
  ParkingReservation,
  ParkingSpace,
} from "@/domain/assets/types";
import type { ParkingBillWithType } from "@/services/billing";
import { createIdempotencyKey } from "@/api/request";
import { useAssetContextStore } from "@/stores/asset-context";

useProtectedPage();
const { repository } = useAssetRepository();
const vip = useVipAccess();
const contextStore = useAssetContextStore();
const spaceId = ref("");
const loadError = ref("");
/** 车位号可能跨车库重号：这一页自己带上车库名。 */
const ledgerName = ref("");
const space = ref<ParkingSpace>();
const reservations = ref<ParkingReservation[]>([]);
const bills = ref<ParkingBill[]>([]);
const paymentsByBill = ref<Record<string, ParkingPayment[]>>({});
const loading = ref(false);
const busy = ref(false);
const showReservationForm = ref(false);
const showBillForm = ref(false);

function localDateTime(value: Date): string {
  const pad = (item: number) => String(item).padStart(2, "0");
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())} ${pad(value.getHours())}:${pad(value.getMinutes())}:00`;
}

function localDate(value: Date): string {
  return localDateTime(value).slice(0, 10);
}

function addDays(value: Date, days: number): Date {
  const next = new Date(value);
  next.setDate(next.getDate() + days);
  return next;
}

function asAwareIso(value: string): string {
  const timestamp = new Date(value.replace(" ", "T"));
  if (!Number.isFinite(timestamp.getTime())) throw new Error("日期时间格式不正确");
  return timestamp.toISOString();
}

const today = new Date();
const firstDay = new Date(today.getFullYear(), today.getMonth(), 1);
const lastDay = new Date(today.getFullYear(), today.getMonth() + 1, 0);
const reservationForm = reactive({
  reservedFor: "",
  contact: "",
  startsAt: localDateTime(today),
  endsAt: localDateTime(addDays(today, 7)),
  reason: "",
});
const billForm = reactive({
  periodStart: localDate(firstDay),
  periodEnd: localDate(lastDay),
  amountYuan: "300.00",
  discountYuan: "0.00",
  dueDate: localDate(addDays(lastDay, 10)),
});

const activeReservation = computed(() =>
  reservations.value.find((item) => item.status === "active"),
);
const totalOutstanding = computed(() =>
  bills.value
    .filter((bill) => bill.status !== "void")
    .reduce((sum, bill) => sum + bill.outstandingCents, 0),
);

const BILL_STATUS_LABELS: Record<ParkingBill["status"], string> = {
  issued: "待缴费",
  partially_paid: "部分缴费",
  paid: "已缴清",
  overdue: "已欠费",
  void: "已作废",
};

const PAYMENT_METHOD_LABELS: Record<ParkingPaymentMethod, string> = {
  cash: "现金",
  bank_transfer: "银行转账",
  wechat: "微信",
  other: "其他",
};

function canWrite(): boolean {
  if (!contextStore.can("parking.write")) {
    uni.showToast({ title: "当前角色没有车位维护权限", icon: "none" });
    return false;
  }
  if (!vip.can("parking.write")) {
    vip.openBenefits(
      "parking",
      `/pages/parking-extra/operations/index?id=${encodeURIComponent(spaceId.value)}`,
    );
    return false;
  }
  return true;
}

async function load() {
  loadError.value = "";
  if (!spaceId.value) {
    loadError.value = "缺少车位编号，无法加载收费与预留数据";
    loading.value = false;
    return;
  }
  loading.value = true;
  try {
    const [nextSpace, nextReservations, nextBills] = await Promise.all([
      repository.value.getParkingSpace(spaceId.value),
      repository.value.listParkingReservations(spaceId.value),
      repository.value.listParkingBills(spaceId.value),
    ]);
    space.value = nextSpace;
    reservations.value = nextReservations;
    bills.value = nextBills;
    const entries = await Promise.all(
      nextBills.map(async (bill) => [
        bill.id,
        await repository.value.listParkingPayments(bill.id),
      ] as const),
    );
    paymentsByBill.value = Object.fromEntries(entries);
  } catch (error) {
    loadError.value = getAssetErrorMessage(error);
  } finally {
    loading.value = false;
  }
}

/** 原生 date / time 两个 picker 拼回 "YYYY-MM-DD HH:mm:ss"，asAwareIso 接受这个格式。 */
function setReservationDate(field: "startsAt" | "endsAt", event: { detail: { value: string } }) {
  const time = reservationForm[field].slice(11, 19) || "00:00:00";
  reservationForm[field] = `${event.detail.value} ${time}`;
}

function setReservationTime(field: "startsAt" | "endsAt", event: { detail: { value: string } }) {
  reservationForm[field] = `${reservationForm[field].slice(0, 10)} ${event.detail.value}:00`;
}

async function createReservation() {
  if (!space.value || busy.value || !canWrite()) return;
  if (!reservationForm.reservedFor.trim()) {
    uni.showToast({ title: "请填写预留对象", icon: "none" });
    return;
  }
  busy.value = true;
  try {
    await repository.value.createParkingReservation(space.value.id, {
      reservedFor: reservationForm.reservedFor.trim(),
      contact: reservationForm.contact.trim() || null,
      startsAt: asAwareIso(reservationForm.startsAt),
      endsAt: asAwareIso(reservationForm.endsAt),
      reason: reservationForm.reason.trim() || null,
      spaceVersion: space.value.version,
    });
    showReservationForm.value = false;
    uni.showToast({ title: "车位已预留", icon: "success" });
    await load();
  } catch (error) {
    uni.showToast({ title: getAssetErrorMessage(error), icon: "none" });
  } finally {
    busy.value = false;
  }
}

async function cancelReservation(reservation: ParkingReservation) {
  if (!space.value || busy.value || !canWrite()) return;
  const confirmed = await new Promise<boolean>((resolve) => {
    uni.showModal({
      title: "取消车位预留？",
      content: "取消后会保留历史记录，车位恢复为空位。",
      success: (result) => resolve(result.confirm),
      fail: () => resolve(false),
    });
  });
  if (!confirmed) return;
  busy.value = true;
  try {
    await repository.value.cancelParkingReservation(reservation.id, {
      version: reservation.version,
      spaceVersion: space.value.version,
      reason: "管理员取消预留",
    });
    uni.showToast({ title: "预留已取消", icon: "success" });
    await load();
  } catch (error) {
    uni.showToast({ title: getAssetErrorMessage(error), icon: "none" });
  } finally {
    busy.value = false;
  }
}

async function createBill() {
  if (!space.value || busy.value || !canWrite()) return;
  const amountDueCents = parseYuanToCents(billForm.amountYuan);
  const discountCents = parseYuanToCents(billForm.discountYuan);
  if (
    amountDueCents === null ||
    discountCents === null ||
    amountDueCents <= 0 ||
    discountCents > amountDueCents
  ) {
    uni.showToast({ title: "账单金额格式不正确", icon: "none" });
    return;
  }
  busy.value = true;
  try {
    await repository.value.createParkingBill(space.value.id, {
      billingPeriodStart: billForm.periodStart,
      billingPeriodEnd: billForm.periodEnd,
      amountDueCents,
      discountCents,
      dueDate: billForm.dueDate,
      pricingSnapshot: { source: "manual-miniapp" },
    });
    showBillForm.value = false;
    uni.showToast({ title: "车位费账单已创建", icon: "success" });
    await load();
  } catch (error) {
    uni.showToast({ title: getAssetErrorMessage(error), icon: "none" });
  } finally {
    busy.value = false;
  }
}

async function voidBill(bill: ParkingBill) {
  if (busy.value || !canWrite()) return;
  busy.value = true;
  try {
    await repository.value.transitionParkingBill(
      bill.id,
      "void",
      bill.version,
      "管理员作废账单",
    );
    await load();
  } catch (error) {
    uni.showToast({ title: getAssetErrorMessage(error), icon: "none" });
  } finally {
    busy.value = false;
  }
}

async function recordPayment(bill: ParkingBill) {
  if (busy.value || !canWrite()) return;
  const amount = await new Promise<string | null>((resolve) => {
    uni.showModal({
      title: "登记缴费金额",
      content: "",
      editable: true,
      placeholderText: `最多 ${formatCents(bill.outstandingCents)}`,
      success: (result) => resolve(result.confirm ? result.content ?? "" : null),
      fail: () => resolve(null),
    });
  });
  if (amount === null) return;
  const amountCents = parseYuanToCents(amount);
  if (!amountCents || amountCents > bill.outstandingCents) {
    uni.showToast({ title: "缴费金额必须大于 0 且不能超过未缴金额", icon: "none" });
    return;
  }
  busy.value = true;
  try {
    await repository.value.recordParkingPayment(bill.id, {
      version: bill.version,
      amountCents,
      method: "cash",
      paidAt: new Date().toISOString(),
      reason: "小程序人工登记",
      idempotencyKey: createIdempotencyKey(),
    });
    uni.showToast({ title: "缴费已登记", icon: "success" });
    await load();
  } catch (error) {
    uni.showToast({ title: getAssetErrorMessage(error), icon: "none" });
  } finally {
    busy.value = false;
  }
}

async function reversePayment(payment: ParkingPayment, bill: ParkingBill) {
  if (busy.value || !canWrite()) return;
  const confirmed = await new Promise<boolean>((resolve) => {
    uni.showModal({
      title: "冲正这笔缴费？",
      content: "原流水不会删除，将新增一笔等额负向冲正记录。",
      confirmColor: "#e5484d",
      success: (result) => resolve(result.confirm),
      fail: () => resolve(false),
    });
  });
  if (!confirmed) return;
  busy.value = true;
  try {
    await repository.value.reverseParkingPayment(
      payment.id,
      "管理员冲正",
      createIdempotencyKey(),
      bill.version,
    );
    uni.showToast({ title: "缴费已冲正", icon: "success" });
    await load();
  } catch (error) {
    uni.showToast({ title: getAssetErrorMessage(error), icon: "none" });
  } finally {
    busy.value = false;
  }
}

onLoad((query) => {
  if (typeof query?.id === "string") spaceId.value = query.id;
});
onShow(() => void Promise.all([vip.refresh(), load()]));
</script>

<template>
  <view class="operations-page">
    <view v-if="space" class="page-heading">
      <view>
        <text class="page-title">{{ space.spaceNo }}</text>
        <text v-if="ledgerName" class="page-place">{{ ledgerName }}</text>
        <text class="page-subtitle">收费、欠费与预留记录</text>
      </view>
      <view class="outstanding">
        <text>当前未缴</text>
        <strong>{{ formatCents(totalOutstanding) }}</strong>
      </view>
    </view>

    <VipLockedAction
      v-if="!vip.can('parking.write')"
      label="当前为只读模式"
      description="开通 VIP 后可预留车位、创建账单和登记缴费"
      @click="vip.openBenefits('parking', `/pages/parking-extra/operations/index?id=${encodeURIComponent(spaceId)}`)"
    />

    <view v-if="loading" class="state-block">正在加载车位操作数据…</view>
    <AppStatePanel
      v-else-if="loadError"
      kind="error"
      title="车位收费与预留加载失败"
      :description="loadError"
      action-label="重新加载"
      @action="load"
    />
    <template v-else-if="space">
      <view class="section-heading">
        <view class="section-title"><AppIcon name="status" /><text>车位预留</text></view>
        <button
          v-if="!activeReservation"
          class="icon-command"
          aria-label="新建预留"
          @click="showReservationForm = !showReservationForm"
        ><AppIcon name="add" /></button>
      </view>

      <view v-if="activeReservation" class="record-card reservation-card">
        <view class="record-head"><text class="record-name">{{ activeReservation.reservedFor }}</text><text class="status-tag">生效中</text></view>
        <text class="record-meta">{{ activeReservation.startsAt.slice(0, 16).replace('T', ' ') }} 至 {{ activeReservation.endsAt.slice(0, 16).replace('T', ' ') }}</text>
        <text v-if="activeReservation.contact" class="record-meta">联系方式：{{ activeReservation.contact }}</text>
        <button class="secondary-command danger-text" :loading="busy" @click="cancelReservation(activeReservation)">取消预留</button>
      </view>
      <view v-else class="empty-block"><text>当前没有生效中的车位预留</text></view>

      <view v-if="showReservationForm" class="form-block">
        <text class="form-title">新建预留</text>
        <input v-model="reservationForm.reservedFor" class="asset-input" placeholder="预留对象姓名或单位" />
        <input v-model="reservationForm.contact" class="asset-input" placeholder="联系方式（选填）" />
        <view class="field-row"><text>开始时间</text>
          <view class="datetime-row">
            <picker mode="date" :value="reservationForm.startsAt.slice(0, 10)" @change="setReservationDate('startsAt', $event)">
              <view class="asset-picker">{{ reservationForm.startsAt.slice(0, 10) }}</view>
            </picker>
            <picker mode="time" :value="reservationForm.startsAt.slice(11, 16)" @change="setReservationTime('startsAt', $event)">
              <view class="asset-picker">{{ reservationForm.startsAt.slice(11, 16) }}</view>
            </picker>
          </view>
        </view>
        <view class="field-row"><text>结束时间</text>
          <view class="datetime-row">
            <picker mode="date" :value="reservationForm.endsAt.slice(0, 10)" @change="setReservationDate('endsAt', $event)">
              <view class="asset-picker">{{ reservationForm.endsAt.slice(0, 10) }}</view>
            </picker>
            <picker mode="time" :value="reservationForm.endsAt.slice(11, 16)" @change="setReservationTime('endsAt', $event)">
              <view class="asset-picker">{{ reservationForm.endsAt.slice(11, 16) }}</view>
            </picker>
          </view>
        </view>
        <textarea v-model="reservationForm.reason" class="asset-textarea" placeholder="预留原因（选填）" />
        <button class="primary-command" :loading="busy" @click="createReservation">确认预留</button>
      </view>

      <view class="section-heading billing-heading">
        <view class="section-title"><AppIcon name="billing" /><text>车位费账单</text></view>
        <button class="icon-command" aria-label="新建账单" @click="showBillForm = !showBillForm"><AppIcon name="add" /></button>
      </view>

      <view v-if="showBillForm" class="form-block">
        <text class="form-title">新建车位费账单</text>
        <view class="date-grid">
          <view class="field-row"><text>账期开始</text>
            <picker mode="date" :value="billForm.periodStart" @change="billForm.periodStart = $event.detail.value">
              <view class="asset-picker">{{ billForm.periodStart }}</view>
            </picker>
          </view>
          <view class="field-row"><text>账期结束</text>
            <picker mode="date" :value="billForm.periodEnd" @change="billForm.periodEnd = $event.detail.value">
              <view class="asset-picker">{{ billForm.periodEnd }}</view>
            </picker>
          </view>
        </view>
        <input v-model="billForm.amountYuan" class="asset-input" type="digit" placeholder="应收金额（元）" />
        <input v-model="billForm.discountYuan" class="asset-input" type="digit" placeholder="减免金额（元）" />
        <view class="field-row"><text>缴费期限</text>
          <picker mode="date" :value="billForm.dueDate" @change="billForm.dueDate = $event.detail.value">
            <view class="asset-picker">{{ billForm.dueDate }}</view>
          </picker>
        </view>
        <button class="primary-command" :loading="busy" @click="createBill">创建账单</button>
      </view>

      <view v-if="bills.length" class="bill-list">
        <view v-for="bill in bills" :key="bill.id" class="record-card">
          <view class="record-head">
            <view><text class="record-name">{{ bill.billingPeriodStart }} 至 {{ bill.billingPeriodEnd }}</text><text class="record-meta">应缴 {{ formatCents(bill.amountPayableCents) }} · 已缴 {{ formatCents(bill.amountPaidCents) }}</text></view>
            <text :class="['status-tag', `status-tag--${bill.status}`]">{{ BILL_STATUS_LABELS[bill.status] }}</text>
          </view>
          <view class="record-meta">费用类型：{{ (bill as ParkingBillWithType).billType === "rent" ? "租金" : "车位管理费" }}</view>
          <view class="bill-balance"><text>剩余未缴</text><strong>{{ formatCents(bill.outstandingCents) }}</strong></view>
          <view v-if="bill.status !== 'void' && bill.status !== 'paid'" class="record-actions">
            <button class="primary-command compact" @click="recordPayment(bill)">登记缴费</button>
            <button class="secondary-command danger-text" @click="voidBill(bill)">作废</button>
          </view>
          <view v-if="paymentsByBill[bill.id]?.length" class="payment-list">
            <view v-for="payment in paymentsByBill[bill.id]" :key="payment.id" class="payment-row">
              <view><text>{{ payment.source === 'reversal' ? '冲正' : PAYMENT_METHOD_LABELS[payment.method] }}</text><text>{{ payment.paidAt.slice(0, 16).replace('T', ' ') }}</text></view>
              <view class="payment-side"><strong>{{ formatCents(payment.amountCents) }}</strong><button v-if="payment.source !== 'reversal' && payment.status === 'succeeded'" class="text-command" @click="reversePayment(payment, bill)">冲正</button></view>
            </view>
          </view>
        </view>
      </view>
      <view v-else class="empty-block"><text>还没有车位费账单</text></view>
    </template>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.page-place { display: block; margin-top: 2rpx; color: $color-text-muted; font-size: 22rpx; }
.operations-page { min-height: 100vh; min-height: 100dvh; padding: 24rpx 28rpx calc(48rpx + constant(safe-area-inset-bottom)); padding: 24rpx 28rpx calc(48rpx + env(safe-area-inset-bottom)); background: $color-background; }
.page-heading, .section-heading, .record-head, .bill-balance, .record-actions, .switch-row, .payment-row, .payment-side { display: flex; align-items: center; }
.page-heading { justify-content: space-between; gap: 24rpx; margin-bottom: 20rpx; padding: 30rpx 2rpx; }
.page-title { display: block; font-size: 40rpx; font-weight: 800; }
.page-subtitle { display: block; margin-top: 6rpx; color: $color-text-tertiary; font-size: 22rpx; }
.outstanding { display: flex; flex-direction: column; align-items: flex-end; color: $color-text-secondary; font-size: 20rpx; }
.outstanding strong { margin-top: 4rpx; color: $color-danger; font-size: 30rpx; }
.section-heading { justify-content: space-between; min-height: $control-hit-min; margin-top: 24rpx; }
.billing-heading { margin-top: 36rpx; }
.section-title { display: flex; align-items: center; gap: 10rpx; font-size: 27rpx; font-weight: 750; }
.icon-command { display: flex; width: $control-hit-min; height: $control-hit-min; margin: 0; padding: 0; align-items: center; justify-content: center; background: $color-primary-soft; border-radius: 50%; }
.record-card, .form-block, .empty-block, .state-block { padding: 24rpx; background: $color-surface; border: 1rpx solid $color-border; border-radius: $radius-card; }
.record-card + .record-card { margin-top: 14rpx; }
.record-head { align-items: flex-start; justify-content: space-between; gap: 16rpx; }
.record-head > view { min-width: 0; flex: 1; }
.record-name { display: block; font-size: 25rpx; font-weight: 720; }
.record-meta { display: block; margin-top: 8rpx; color: $color-text-tertiary; font-size: 20rpx; line-height: 1.5; }
.status-tag { flex: 0 0 auto; padding: 7rpx 12rpx; color: #117a65; font-size: 19rpx; background: #e8f7f2; border-radius: 8rpx; }
.status-tag--overdue { color: $color-danger; background: #fff0f0; }
.status-tag--void { color: $color-text-tertiary; background: $color-surface-muted; }
.form-block { display: flex; flex-direction: column; gap: 18rpx; margin-top: 14rpx; }
.form-title { font-size: 25rpx; font-weight: 740; }
.field-row { display: flex; min-height: $control-hit-min; flex-direction: column; gap: 10rpx; color: $color-text-secondary; font-size: 21rpx; }
.date-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14rpx; }
.datetime-row { display: grid; grid-template-columns: 1.6fr 1fr; gap: 14rpx; }
.switch-row { min-height: $control-hit-min; justify-content: space-between; font-size: 22rpx; }
.primary-command, .secondary-command { min-height: $control-hit-min; margin: 0; padding: 0 22rpx; font-size: 23rpx; font-weight: 700; line-height: $control-hit-min; border-radius: $radius-control; }
.primary-command { color: #fff; background: $color-primary; }
.secondary-command { color: $color-primary; background: $color-primary-soft; }
.secondary-command.danger-text, .danger-text { color: $color-danger; background: #fff0f0; }
.reservation-card .secondary-command { margin-top: 18rpx; }
.bill-balance { justify-content: space-between; margin-top: 18rpx; padding: 16rpx; color: $color-text-secondary; font-size: 21rpx; background: $color-surface-muted; border-radius: 8rpx; }
.bill-balance strong { color: $color-text-primary; font-size: 25rpx; }
.record-actions { flex-wrap: wrap; gap: 10rpx; margin-top: 16rpx; }
.record-actions button { flex: 1 1 150rpx; }
.payment-list { margin-top: 18rpx; padding-top: 8rpx; border-top: 1rpx solid $color-border; }
.payment-row { justify-content: space-between; gap: 16rpx; min-height: $control-hit-min; }
.payment-row > view:first-child { display: flex; min-width: 0; flex-direction: column; gap: 4rpx; font-size: 21rpx; }
.payment-row > view:first-child text:last-child { color: $color-text-tertiary; font-size: 18rpx; }
.payment-side { gap: 8rpx; }
.payment-side strong { font-size: 22rpx; }
.text-command { min-width: $control-hit-min; min-height: $control-hit-min; margin: 0; padding: 0 8rpx; color: $color-danger; font-size: 20rpx; line-height: $control-hit-min; background: transparent; }
.empty-block, .state-block { color: $color-text-tertiary; font-size: 22rpx; text-align: center; }
@media (min-width: 750px) { .operations-page { width: 100%; max-width: 750px; margin: 0 auto; box-shadow: 0 0 48rpx rgba(16, 24, 40, 0.08); } }
</style>
