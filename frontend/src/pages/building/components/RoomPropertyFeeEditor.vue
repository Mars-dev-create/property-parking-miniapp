<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import AppButton from "@/components/base/AppButton.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import { propertyFeeCollectionScript } from "@/pages/building/model";
import { listRoomBills, type PropertyBillData } from "@/services/billing";
import { updateRoom, type RoomDetailData } from "@/services/buildings";
import { useScopeStore } from "@/stores/scope";

const props = withDefaults(
  defineProps<{ room: RoomDetailData; editable: boolean; showSaveButton?: boolean }>(),
  { showSaveButton: true },
);
const emit = defineEmits<{ saved: [room: RoomDetailData] }>();
const scopeStore = useScopeStore();

type FeeMode = "prepay" | "arrears";

const draft = reactive({
  mode: "prepay" as FeeMode,
  months: "0",
  monthlyFee: "0",
  periodStart: "",
  periodEnd: "",
});
const saving = ref(false);
const errorMessage = ref("");
const historyVisible = ref(false);
const historyLoading = ref(false);
const history = ref<PropertyBillData[]>([]);

function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function applyRoom(room: RoomDetailData) {
  draft.mode = room.property_fee_mode;
  draft.months = String(room.property_fee_months);
  draft.monthlyFee = room.property_fee_monthly_fee === "0.00" ? "" : room.property_fee_monthly_fee;
  draft.periodStart = room.property_fee_period_start?.slice(0, 7) ?? currentMonth();
  draft.periodEnd = room.property_fee_period_end?.slice(0, 7) ?? draft.periodStart;
}

watch(() => props.room, applyRoom, { immediate: true, deep: true });

function monthStart(value: string): string | null {
  return /^\d{4}-(0[1-9]|1[0-2])$/.test(value) ? `${value}-01` : null;
}

function monthsBetween(start: string, end: string): number {
  const [startYear = 0, startMonth = 0] = start.split("-").map(Number);
  const [endYear = 0, endMonth = 0] = end.split("-").map(Number);
  if (![startYear, startMonth, endYear, endMonth].every(Number.isFinite)) return 0;
  return (endYear - startYear) * 12 + endMonth - startMonth + 1;
}

const historyItems = computed(() =>
  history.value.map((bill) => ({
    billId: bill.bill_id,
    periodLabel: bill.billing_period_start.slice(0, 7),
    outstandingAmount: bill.outstanding_amount,
    statusLabel: bill.status === "paid" ? "已缴" : "待处理",
  })),
);
const months = computed(() => {
  const parsed = Number.parseInt(draft.months, 10);
  if (Number.isFinite(parsed) && parsed >= 0) return parsed;
  const fromPeriod = monthsBetween(draft.periodStart, draft.periodEnd);
  return fromPeriod > 0 ? fromPeriod : 0;
});
const prepayChipLabel = computed(() =>
  draft.mode === "prepay" && months.value > 0 ? `预存${months.value}个月` : "预存个月",
);
const arrearsChipLabel = computed(() =>
  draft.mode === "arrears" && months.value > 0 ? `欠费${months.value}个月` : "欠费个月",
);
const monthsHint = computed(() =>
  draft.mode === "prepay" ? `预存 ${months.value} 个月` : `欠费 ${months.value} 个月`,
);
const houseLabel = computed(() => {
  const building = props.room.building_name.trim();
  const roomNo = props.room.room_no.trim() || props.room.display_name.trim();
  if (building && roomNo) return `${building}${roomNo}`;
  return roomNo || building || "当前房号";
});

function setMode(mode: FeeMode) {
  draft.mode = mode;
}

function shiftMonth(start: string, count: number): string {
  const [yearText = "0", monthText = "0"] = start.split("-");
  const year = Number(yearText);
  const month = Number(monthText);
  if (!Number.isFinite(year) || !Number.isFinite(month) || month < 1) return start;
  const total = year * 12 + (month - 1) + Math.max(count - 1, 0);
  const nextYear = Math.floor(total / 12);
  const nextMonth = (total % 12) + 1;
  return `${nextYear}-${String(nextMonth).padStart(2, "0")}`;
}

function validate(): { start: string; end: string; monthlyFee: string } | null {
  const monthlyText = draft.monthlyFee.trim() || "0";
  if (!/^\d{1,10}(?:\.\d{1,2})?$/.test(monthlyText) || Number(monthlyText) < 0) {
    errorMessage.value = "每月物业费最多保留两位小数";
    return null;
  }
  if (months.value < 0 || months.value > 120) {
    errorMessage.value = "月份应为 0 到 120";
    return null;
  }
  const start = monthStart(draft.periodStart) ?? monthStart(currentMonth());
  if (!start) {
    errorMessage.value = "账期年月无效";
    return null;
  }
  const endMonth = months.value > 0 ? shiftMonth(start.slice(0, 7), months.value) : start.slice(0, 7);
  const end = monthStart(endMonth);
  if (!end) {
    errorMessage.value = "账期年月无效";
    return null;
  }
  draft.periodStart = start.slice(0, 7);
  draft.periodEnd = end.slice(0, 7);
  return { start, end, monthlyFee: Number(monthlyText).toFixed(2) };
}

async function buildScript(kind: "normal" | "urgent"): Promise<string> {
  const bills = (await listRoomBills(props.room.room_id)).items;
  return propertyFeeCollectionScript({
    kind,
    community: scopeStore.displayCommunityName,
    houseLabel: houseLabel.value,
    lines: bills.map((bill) => ({
      periodStart: bill.billing_period_start,
      outstanding: bill.outstanding_amount,
      status: bill.status,
    })),
  });
}

async function copyScript(kind: "normal" | "urgent") {
  let data = "";
  try {
    data = await buildScript(kind);
  } catch (error) {
    uni.showToast({ title: error instanceof Error ? error.message : "话术生成失败，请重试", icon: "none" });
    return;
  }
  uni.setClipboardData({
    data,
    success: () => uni.showToast({ title: "话术已复制", icon: "success" }),
    fail: () => uni.showToast({ title: "复制失败，请重试", icon: "none" }),
  });
}

function snapshot(): {
  property_fee_mode: FeeMode;
  property_fee_months: number;
  property_fee_monthly_fee: string;
  property_fee_period_start: string | null;
  property_fee_period_end: string | null;
} | null {
  const value = validate();
  if (!value) return null;
  return {
    property_fee_mode: draft.mode,
    property_fee_months: months.value,
    property_fee_monthly_fee: value.monthlyFee,
    property_fee_period_start: value.start,
    property_fee_period_end: value.end,
  };
}

async function save(): Promise<RoomDetailData | null> {
  if (!props.editable || saving.value) return null;
  const value = snapshot();
  if (!value) return null;
  saving.value = true;
  errorMessage.value = "";
  try {
    const updated = await updateRoom(props.room.room_id, {
      version: props.room.version,
      property_fee_mode: value.property_fee_mode,
      property_fee_months: value.property_fee_months,
      property_fee_monthly_fee: value.property_fee_monthly_fee,
      property_fee_period_start: value.property_fee_period_start,
      property_fee_period_end: value.property_fee_period_end,
    });
    emit("saved", updated);
    if (props.showSaveButton) {
      uni.showToast({ title: draft.mode === "arrears" ? "欠费月数已保存" : "预存信息已保存", icon: "success" });
    }
    return updated;
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "物业费保存失败，请稍后重试";
    return null;
  } finally {
    saving.value = false;
  }
}

defineExpose({ save, snapshot, saving, errorMessage });

async function toggleHistory() {
  historyVisible.value = !historyVisible.value;
  if (!historyVisible.value || historyLoading.value) return;
  historyLoading.value = true;
  try {
    history.value = (await listRoomBills(props.room.room_id)).items;
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "账单记录读取失败";
  } finally {
    historyLoading.value = false;
  }
}
</script>

<template>
  <view class="fee-editor">
    <view class="fee-editor__heading">
      <text class="fee-editor__title">物业缴费</text>
      <text class="fee-editor__history" role="button" @click="toggleHistory">{{ historyVisible ? "收起记录" : "账单记录" }}</text>
    </view>
    <view class="fee-editor__modes">
      <button class="fee-editor__mode" :class="{ 'fee-editor__mode--selected': draft.mode === 'prepay' }" :disabled="!editable || saving" @click="setMode('prepay')">{{ prepayChipLabel }}</button>
      <button class="fee-editor__mode" :class="{ 'fee-editor__mode--selected': draft.mode === 'arrears' }" :disabled="!editable || saving" @click="setMode('arrears')">{{ arrearsChipLabel }}</button>
    </view>
    <view class="fee-editor__row">
      <text>每月物业费</text>
      <input v-model="draft.monthlyFee" :disabled="!editable || saving" type="digit" inputmode="decimal" placeholder="" />
      <text>元</text>
    </view>
    <view class="fee-editor__row">
      <text>{{ monthsHint }}</text>
      <input v-model="draft.months" :disabled="!editable || saving" type="number" inputmode="numeric" />
      <text>个月</text>
    </view>
    <view class="fee-editor__scripts">
      <button :disabled="saving" @click="copyScript('normal')">话术1</button>
      <button class="fee-editor__urgent" :disabled="saving" @click="copyScript('urgent')">话术2</button>
    </view>
    <AppNotice v-if="errorMessage" tone="error" title="保存未完成" :description="errorMessage" />
    <AppButton v-if="showSaveButton" :disabled="!editable || saving" :loading="saving" @click="save">{{ saving ? "正在保存…" : "保存" }}</AppButton>
    <view v-if="historyVisible" class="fee-editor__history-list">
      <AppStatePanel v-if="historyLoading" kind="loading" title="正在读取账单记录" description="" />
      <text v-else-if="historyItems.length === 0" class="fee-editor__empty">暂无账单记录</text>
      <view v-for="bill in historyItems" v-else :key="bill.billId" class="fee-editor__bill">
        <text>{{ bill.periodLabel }} · ¥{{ bill.outstandingAmount }}</text><text>{{ bill.statusLabel }}</text>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.fee-editor { margin-top: 8rpx; padding: 8rpx 0 8rpx; background: #fff; }
.fee-editor__heading, .fee-editor__modes, .fee-editor__row, .fee-editor__bill, .fee-editor__scripts { display: flex; align-items: center; }
.fee-editor__heading { justify-content: space-between; margin-bottom: 16rpx; }.fee-editor__title { color: #1f2329; font-size: 28rpx; font-weight: 750; }.fee-editor__history { color: $color-text-secondary; font-size: 24rpx; }
.fee-editor__modes { gap: 14rpx; }.fee-editor__mode { flex: 1; margin: 0; min-height: 76rpx; color: $color-text-secondary; font-size: 28rpx; line-height: 76rpx; background: $color-surface-subtle; border: 2rpx solid $color-border; border-radius: 14rpx; }.fee-editor__mode::after, .fee-editor__scripts button::after { border: 0; }.fee-editor__mode--selected { color: $color-primary-text; background: $color-primary-soft; border-color: $color-primary-border; }
.fee-editor__row { flex-wrap: wrap; gap: 10rpx; margin-top: 16rpx; color: #5b6168; font-size: 24rpx; }.fee-editor__row input { width: 160rpx; min-height: 58rpx; padding: 0 12rpx; color: $color-text-primary; font-size: 26rpx; text-align: center; background: $color-surface-subtle; border: 2rpx solid $color-border; border-radius: 10rpx; }
.fee-editor__scripts { gap: 14rpx; margin: 16rpx 0 8rpx; }
.fee-editor__scripts button { flex: 1; min-height: 76rpx; margin: 0; color: $color-primary-text; font-size: 28rpx; line-height: 76rpx; background: $color-primary-soft; border: 2rpx solid $color-primary-border; border-radius: 14rpx; }
.fee-editor__scripts .fee-editor__urgent { color: #c47a28; background: #fff4e5; border-color: #f0d4a8; }
.fee-editor__history-list { margin-top: 18rpx; padding-top: 12rpx; border-top: 2rpx solid #eee; }.fee-editor__empty { color: #999; font-size: 24rpx; }.fee-editor__bill { justify-content: space-between; min-height: 60rpx; color: #555; font-size: 24rpx; border-bottom: 2rpx solid #f2f2f2; }
</style>
