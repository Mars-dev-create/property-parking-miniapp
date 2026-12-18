<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import { defaultUtilityUnitPrice } from "@/config/utility-pricing";
import {
  createRoomUtilityMeter,
  createRoomUtilityRecord,
  listRoomUtilityMeters,
  listRoomUtilityRecords,
  type UtilityMeterData,
  type UtilityRecordData,
  type UtilityType,
} from "@/services/utilities";
import { useScopeStore } from "@/stores/scope";

const props = defineProps<{ roomId: string; editable: boolean }>();
const scopeStore = useScopeStore();

const selectedType = ref<UtilityType>("water");
const meters = ref<UtilityMeterData[]>([]);
const records = ref<UtilityRecordData[]>([]);
const loading = ref(true);
const saving = ref(false);
const errorMessage = ref("");
const historyVisible = ref(false);

const meterDraft = reactive({
  meterNumber: "",
  initialReading: "",
});
const recordDraft = reactive({
  period: "",
  currentReading: "",
  unitPrice: defaultUtilityUnitPrice("water"),
});

const currentMeter = computed(
  () =>
    meters.value.find(
      (meter) => meter.utility_type === selectedType.value && meter.status === "active",
    ) ?? null,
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
const latestRecord = computed(() => selectedRecords.value[0] ?? null);
const previousReading = computed(
  () => latestRecord.value?.current_reading ?? currentMeter.value?.initial_reading ?? "0.000",
);
const typeLabel = computed(() => (selectedType.value === "water" ? "水" : "电"));
const unitLabel = computed(() => (selectedType.value === "water" ? "吨" : "度"));
const defaultUnitPrice = computed(() => defaultUtilityUnitPrice(selectedType.value));
const serviceCenterLabel = computed(() => `${scopeStore.displayCommunityName}物业服务中心`);

const usage = computed(() => {
  const current = Number(recordDraft.currentReading);
  const previous = Number(previousReading.value);
  if (!Number.isFinite(current) || !Number.isFinite(previous) || current < previous) return "0.000";
  return (current - previous).toFixed(3);
});
const total = computed(() => {
  const amount = Number(usage.value) * Number(recordDraft.unitPrice);
  return Number.isFinite(amount) ? amount.toFixed(2) : "0.00";
});
const outstanding = computed(() => latestRecord.value?.outstanding_amount ?? "0.00");
const showScripts = computed(() => Number(outstanding.value) > 0);
const PAYMENT_STATUS_LABELS = {
  unpaid: "待缴",
  partially_paid: "部分缴费",
  paid: "已缴",
  overdue: "逾期",
} as const;
const historyItems = computed(() =>
  selectedRecords.value.map((record) => ({
    recordId: record.record_id,
    periodLabel: `${record.billing_year}-${String(record.billing_month).padStart(2, "0")}`,
    outstandingAmount: record.outstanding_amount,
    paymentStatusLabel: PAYMENT_STATUS_LABELS[record.payment_status],
  })),
);

function currentMonth(): string {
  const businessDate = scopeStore.businessDate;
  if (businessDate && /^\d{4}-\d{2}/.test(businessDate)) return businessDate.slice(0, 7);
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function monthEndDate(period: string): string {
  const [year = 0, month = 0] = period.split("-").map(Number);
  const date = new Date(Date.UTC(year, month, 0));
  return `${year}-${String(month).padStart(2, "0")}-${String(date.getUTCDate()).padStart(2, "0")}`;
}

function resetDraft() {
  meterDraft.meterNumber = currentMeter.value?.meter_number ?? "";
  meterDraft.initialReading = currentMeter.value?.initial_reading ?? "";
  recordDraft.period = currentMonth();
  recordDraft.currentReading = "";
  recordDraft.unitPrice = defaultUnitPrice.value;
  errorMessage.value = "";
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

async function load() {
  loading.value = true;
  errorMessage.value = "";
  try {
    const [meterResult, recordResult] = await Promise.all([
      listRoomUtilityMeters(props.roomId),
      listRoomUtilityRecords(props.roomId),
    ]);
    meters.value = meterResult.items;
    records.value = recordResult.items;
    resetDraft();
  } catch (error) {
    meters.value = [];
    records.value = [];
    errorMessage.value = errorText(error, "水电数据加载失败，请稍后重试");
  } finally {
    loading.value = false;
  }
}

function selectType(type: UtilityType) {
  selectedType.value = type;
  resetDraft();
}

function validReading(value: string): boolean {
  return /^\d{1,11}(\.\d{1,3})?$/.test(value.trim());
}

function validPrice(value: string): boolean {
  return /^\d{1,8}(\.\d{1,4})?$/.test(value.trim()) && Number(value) > 0;
}

function validPeriod(value: string): boolean {
  return /^\d{4}-(0[1-9]|1[0-2])$/.test(value);
}

function buildScript(kind: "normal" | "urgent"): string {
  const community = scopeStore.displayCommunityName;
  const amount = outstanding.value;
  const period = latestRecord.value
    ? `${latestRecord.value.billing_year}-${String(latestRecord.value.billing_month).padStart(2, "0")}`
    : recordDraft.period;
  if (kind === "normal") {
    return `尊敬的业主您好！
感谢您一直以来对${community}物业工作的支持。
您名下户号尚有${typeLabel.value}费未缴纳，账期${period}，欠费金额合计人民币${amount}元。
请您方便时尽快完成缴费。
如有疑问，欢迎随时联系我们。
【${serviceCenterLabel.value}】`;
  }
  return `尊敬的业主您好！
紧急通知：您名下户号的${typeLabel.value}费已逾期，账期${period}，欠费金额合计人民币${amount}元。
请您务必于收到本通知后尽快缴清欠费。
如有疑问，欢迎随时联系我们协商处理。
【${serviceCenterLabel.value}】`;
}

function copyScript(kind: "normal" | "urgent") {
  uni.setClipboardData({
    data: buildScript(kind),
    success: () => uni.showToast({ title: "话术已复制", icon: "success" }),
    fail: () => uni.showToast({ title: "复制失败，请重试", icon: "none" }),
  });
}

async function ensureMeter(): Promise<UtilityMeterData | null> {
  if (currentMeter.value) return currentMeter.value;
  if (!meterDraft.meterNumber.trim()) {
    errorMessage.value = `请填写${typeLabel.value}表号后再保存`;
    return null;
  }
  const initialReading = meterDraft.initialReading.trim() || "0.000";
  if (!validReading(initialReading)) {
    errorMessage.value = "初始读数最多保留 3 位小数";
    return null;
  }
  const meter = await createRoomUtilityMeter(props.roomId, {
    utility_type: selectedType.value,
    meter_kind: "manual",
    meter_number: meterDraft.meterNumber.trim(),
    initial_reading: initialReading,
  });
  meters.value.unshift(meter);
  return meter;
}

async function save(): Promise<boolean> {
  if (!props.editable || saving.value || loading.value) return true;
  errorMessage.value = "";
  const wantsMeter = !currentMeter.value && Boolean(meterDraft.meterNumber.trim());
  const wantsRecord = Boolean(recordDraft.currentReading.trim());
  if (!wantsMeter && !wantsRecord) return true;
  if (wantsRecord && !validPeriod(recordDraft.period)) {
    errorMessage.value = "账期应为有效年月";
    return false;
  }
  if (wantsRecord && !validReading(recordDraft.currentReading)) {
    errorMessage.value = "本期读数最多保留 3 位小数";
    return false;
  }
  if (wantsRecord && !validPrice(recordDraft.unitPrice)) {
    errorMessage.value = "单价必须大于 0，最多保留 4 位小数";
    return false;
  }
  saving.value = true;
  try {
    const meter = await ensureMeter();
    if (!meter) return false;
    if (wantsRecord) {
      const [yearText = "", monthText = ""] = recordDraft.period.split("-");
      const year = Number(yearText);
      const month = Number(monthText);
      const record = await createRoomUtilityRecord(props.roomId, {
        utility_type: selectedType.value,
        billing_year: year,
        billing_month: month,
        current_reading: recordDraft.currentReading.trim(),
        unit_price: recordDraft.unitPrice.trim(),
        due_date: monthEndDate(recordDraft.period),
      });
      records.value.unshift(record);
      recordDraft.currentReading = "";
    }
    return true;
  } catch (error) {
    errorMessage.value = errorText(error, "水电费保存失败，请稍后重试");
    return false;
  } finally {
    saving.value = false;
  }
}

watch(() => props.roomId, load, { immediate: true });

defineExpose({ save, saving, errorMessage });
</script>

<template>
  <view class="fee-editor">
    <view class="fee-editor__heading">
      <text class="fee-editor__title">水电缴费</text>
      <text class="fee-editor__history" role="button" @click="historyVisible = !historyVisible">{{ historyVisible ? "收起记录" : "账单记录" }}</text>
    </view>
    <AppStatePanel v-if="loading" kind="loading" title="正在读取水电" description="" />
    <template v-else>
      <view class="fee-editor__modes">
        <button class="fee-editor__mode" :class="{ 'fee-editor__mode--selected': selectedType === 'water' }" :disabled="!editable || saving" @click="selectType('water')">水费</button>
        <button class="fee-editor__mode" :class="{ 'fee-editor__mode--selected': selectedType === 'electricity' }" :disabled="!editable || saving" @click="selectType('electricity')">电费</button>
      </view>
      <view v-if="!currentMeter" class="fee-editor__row">
        <text>{{ typeLabel }}表号</text>
        <input
          v-model="meterDraft.meterNumber"
          data-testid="utility-meter-number"
          :disabled="!editable || saving"
        />
        <text>初始</text>
        <input
          v-model="meterDraft.initialReading"
          data-testid="utility-meter-initial"
          :disabled="!editable || saving"
          type="digit"
          inputmode="decimal"
        />
        <text>{{ unitLabel }}</text>
      </view>
      <view v-else class="fee-editor__row">
        <text>{{ typeLabel }}表 {{ currentMeter.meter_number || "已登记" }}</text>
        <text>上期 {{ previousReading }} {{ unitLabel }}</text>
      </view>
      <view class="fee-editor__row">
        <text>本期读数</text>
        <input v-model="recordDraft.currentReading" :disabled="!editable || saving" type="digit" inputmode="decimal" />
        <text>{{ unitLabel }}</text>
        <text>用量 {{ usage }}</text>
      </view>
      <view class="fee-editor__row">
        <text>单价</text>
        <input v-model="recordDraft.unitPrice" :disabled="!editable || saving" type="digit" inputmode="decimal" />
        <text>元 / {{ unitLabel }}</text>
      </view>
      <view class="fee-editor__period">
        <picker mode="date" fields="month" :disabled="!editable || saving" :value="recordDraft.period" @change="recordDraft.period = $event.detail.value">
          <view>{{ recordDraft.period || "账期年月" }}</view>
        </picker>
      </view>
      <text class="fee-editor__total">{{ typeLabel }}费合计 ¥{{ total }}</text>
      <view v-if="showScripts" class="fee-editor__scripts">
        <text>催缴话术</text>
        <view>
          <button :disabled="saving" @click="copyScript('normal')">复制话术1</button>
          <button class="fee-editor__urgent" :disabled="saving" @click="copyScript('urgent')">复制话术2</button>
        </view>
      </view>
      <AppNotice v-if="errorMessage" tone="error" title="保存未完成" :description="errorMessage" />
      <view v-if="historyVisible" class="fee-editor__history-list">
        <text v-if="historyItems.length === 0" class="fee-editor__empty">暂无{{ typeLabel }}费记录</text>
        <view v-for="record in historyItems" v-else :key="record.recordId" class="fee-editor__bill">
          <text>{{ record.periodLabel }} · ¥{{ record.outstandingAmount }}</text>
          <text>{{ record.paymentStatusLabel }}</text>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
.fee-editor { margin-top: 16rpx; padding: 16rpx 0 8rpx; background: #fff; border-top: 2rpx solid #eeeeee; }
.fee-editor__heading, .fee-editor__modes, .fee-editor__row, .fee-editor__period, .fee-editor__bill, .fee-editor__scripts > view { display: flex; align-items: center; }
.fee-editor__heading { justify-content: space-between; margin-bottom: 16rpx; }
.fee-editor__title { color: #555; font-size: 30rpx; font-weight: 700; }
.fee-editor__history { color: #a56b4f; font-size: 24rpx; }
.fee-editor__modes { gap: 14rpx; }
.fee-editor__mode { flex: 1; margin: 0; min-height: 76rpx; color: #6f6f6f; font-size: 28rpx; line-height: 76rpx; background: #f8f8f8; border: 2rpx solid #e5e5e5; border-radius: 14rpx; }
.fee-editor__mode::after, .fee-editor__scripts button::after { border: 0; }
.fee-editor__mode--selected { color: #b94834; background: #fff7f2; border-color: #d99a7f; }
.fee-editor__row { flex-wrap: wrap; gap: 10rpx; margin-top: 16rpx; color: #666; font-size: 24rpx; }
.fee-editor__row input { width: 110rpx; min-height: 58rpx; padding: 0 12rpx; color: #3e3e3e; font-size: 26rpx; text-align: center; background: #f8f8f8; border: 2rpx solid #e8e8e8; border-radius: 10rpx; }
.fee-editor__period { gap: 12rpx; margin-top: 16rpx; color: #777; font-size: 24rpx; }
.fee-editor__period picker { flex: 1; }
.fee-editor__period picker view { min-height: 62rpx; padding: 0 14rpx; line-height: 62rpx; text-align: center; background: #fffaf7; border: 2rpx solid #efd8ca; border-radius: 10rpx; }
.fee-editor__total { display: block; margin: 14rpx 0 18rpx; color: #9a7a6a; font-size: 23rpx; }
.fee-editor__scripts { margin: 0 0 18rpx; padding: 14rpx; color: #806e65; font-size: 23rpx; background: #fff8f3; border: 2rpx solid #f0ddd3; border-radius: 12rpx; }
.fee-editor__scripts > view { gap: 12rpx; margin-top: 10rpx; }
.fee-editor__scripts button { flex: 1; min-height: 62rpx; margin: 0; color: #a9472f; font-size: 23rpx; line-height: 62rpx; background: #fff; border: 2rpx solid #d99780; border-radius: 10rpx; }
.fee-editor__scripts .fee-editor__urgent { color: #fff; background: #b94834; border-color: #b94834; }
.fee-editor__history-list { margin-top: 18rpx; padding-top: 12rpx; border-top: 2rpx solid #eee; }
.fee-editor__empty { color: #999; font-size: 24rpx; }
.fee-editor__bill { justify-content: space-between; min-height: 60rpx; color: #555; font-size: 24rpx; border-bottom: 2rpx solid #f2f2f2; }
</style>
