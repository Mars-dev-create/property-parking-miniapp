<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import { defaultUtilityUnitPrice } from "@/config/utility-pricing";
import { useScopeStore } from "@/stores/scope";
import type { BuildingStatus, BuildingUnit } from "@/services/buildings";
import {
  createUnitUtilityRecords,
  previewUnitUtilityRecords,
  type CreateUnitUtilityRecordsData,
  type PreviewUnitUtilityRecordsInput,
  type UnitUtilityRecordBatchPreviewData,
  type UnitUtilityRecordPreviewItemData,
  type UtilityBatchEligibility,
  type UtilityType,
} from "@/services/utilities";

type WorkbenchState = "closed" | "editing" | "loading" | "ready" | "error" | "completed";
type OpenWorkbenchOptions = { unitId?: string; utilityType?: UtilityType };

const props = defineProps<{
  buildingName: string;
  buildingStatus: BuildingStatus;
  units: BuildingUnit[];
  editable: boolean;
}>();

const emit = defineEmits<{
  completed: [];
}>();

const scopeStore = useScopeStore();
const state = ref<WorkbenchState>("closed");
const preview = ref<UnitUtilityRecordBatchPreviewData | null>(null);
const result = ref<CreateUnitUtilityRecordsData | null>(null);
const errorMessage = ref("");
const submitting = ref(false);
const readings = reactive<Record<string, string>>({});
const rowErrors = reactive<Record<string, string>>({});

const draft = reactive({
  unitId: "",
  utilityType: "water" as UtilityType,
  billingYear: "",
  billingMonth: "",
  unitPrice: defaultUtilityUnitPrice("water"),
  dueDate: "",
});

const canOpen = computed(
  () =>
    props.editable &&
    props.buildingStatus === "active" &&
    props.units.length > 0 &&
    Boolean(scopeStore.businessDate),
);
const selectedUnit = computed(
  () => props.units.find((unit) => unit.unit_id === draft.unitId) ?? props.units[0] ?? null,
);
const enteredItems = computed(() =>
  (preview.value?.items ?? []).filter(
    (item) => item.eligibility === "ready" && Boolean(readings[item.room_id]?.trim()),
  ),
);
const invalidCount = computed(() => Object.values(rowErrors).filter(Boolean).length);
const excludedCount = computed(() => {
  const snapshot = preview.value;
  if (!snapshot) return 0;
  return snapshot.target_room_count - snapshot.ready_count;
});

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function monthEndDate(year: number, month: number): string {
  const lastDay = new Date(Date.UTC(year, month, 0)).getUTCDate();
  return `${year}-${String(month).padStart(2, "0")}-${String(lastDay).padStart(2, "0")}`;
}

function clearRows() {
  for (const key of Object.keys(readings)) delete readings[key];
  for (const key of Object.keys(rowErrors)) delete rowErrors[key];
}

function openWorkbench(options: OpenWorkbenchOptions = {}) {
  if (!canOpen.value) return;
  const businessDate = scopeStore.businessDate;
  const businessYear = scopeStore.businessYear;
  if (!businessDate || !businessYear) return;
  const month = Number(businessDate.slice(5, 7));
  draft.unitId = props.units.some((unit) => unit.unit_id === options.unitId)
    ? options.unitId ?? ""
    : props.units[0]?.unit_id ?? "";
  draft.utilityType = options.utilityType ?? "water";
  draft.billingYear = String(businessYear);
  draft.billingMonth = String(month);
  draft.unitPrice = defaultUtilityUnitPrice(draft.utilityType);
  draft.dueDate = monthEndDate(businessYear, month);
  preview.value = null;
  result.value = null;
  errorMessage.value = "";
  clearRows();
  state.value = "editing";
}

function closeWorkbench() {
  if (submitting.value) return;
  preview.value = null;
  result.value = null;
  errorMessage.value = "";
  clearRows();
  state.value = "closed";
}

function selectUnit(unitId: string) {
  if (submitting.value) return;
  draft.unitId = unitId;
}

function selectUtilityType(type: UtilityType) {
  if (submitting.value || draft.utilityType === type) return;
  draft.utilityType = type;
  draft.unitPrice = defaultUtilityUnitPrice(type);
}

function validUnitPrice(value: string): boolean {
  return /^\d{1,8}(?:\.\d{1,4})?$/.test(value.trim()) && Number(value) > 0;
}

function buildInput(): PreviewUnitUtilityRecordsInput | null {
  const year = Number(draft.billingYear);
  const month = Number(draft.billingMonth);
  if (!draft.unitId) {
    errorMessage.value = "请选择一个单元";
    return null;
  }
  if (!Number.isInteger(year) || year < 2000 || year > 2100) {
    errorMessage.value = "抄表年度应为 2000–2100";
    return null;
  }
  if (!Number.isInteger(month) || month < 1 || month > 12) {
    errorMessage.value = "抄表月份应为 1–12";
    return null;
  }
  if (!validUnitPrice(draft.unitPrice)) {
    errorMessage.value = "统一单价应大于 0，最多保留 4 位小数";
    return null;
  }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(draft.dueDate)) {
    errorMessage.value = "到期日格式应为 YYYY-MM-DD";
    return null;
  }
  return {
    utility_type: draft.utilityType,
    billing_year: year,
    billing_month: month,
    unit_price: draft.unitPrice.trim(),
    due_date: draft.dueDate,
  };
}

async function runPreview() {
  if (submitting.value) return;
  errorMessage.value = "";
  const input = buildInput();
  if (!input) {
    state.value = "error";
    return;
  }
  state.value = "loading";
  clearRows();
  try {
    preview.value = await previewUnitUtilityRecords(draft.unitId, input);
    state.value = "ready";
  } catch (error) {
    preview.value = null;
    errorMessage.value = readableError(error, "批量抄表范围加载失败，请稍后重试");
    state.value = "error";
  }
}

type InputEvent = { detail: { value: string } };

function updateReading(roomId: string, event: unknown) {
  readings[roomId] = (event as InputEvent).detail.value;
  if (rowErrors[roomId]) validateRow(roomId);
}

function compareDecimal(current: string, previous: string): number {
  const [currentInteger = "0", currentFraction = ""] = current.split(".");
  const [previousInteger = "0", previousFraction = ""] = previous.split(".");
  const leftInteger = currentInteger.replace(/^0+(?=\d)/, "");
  const rightInteger = previousInteger.replace(/^0+(?=\d)/, "");
  if (leftInteger.length !== rightInteger.length) {
    return leftInteger.length > rightInteger.length ? 1 : -1;
  }
  if (leftInteger !== rightInteger) return leftInteger > rightInteger ? 1 : -1;
  const leftFraction = currentFraction.padEnd(3, "0");
  const rightFraction = previousFraction.padEnd(3, "0");
  if (leftFraction === rightFraction) return 0;
  return leftFraction > rightFraction ? 1 : -1;
}

function validateRow(roomId: string): boolean {
  const item = preview.value?.items.find((row) => row.room_id === roomId);
  const value = readings[roomId]?.trim() ?? "";
  if (!item || item.eligibility !== "ready" || !value) {
    rowErrors[roomId] = "";
    return true;
  }
  if (!/^\d{1,11}(?:\.\d{1,3})?$/.test(value)) {
    rowErrors[roomId] = "读数最多 11 位整数、3 位小数";
    return false;
  }
  if (item.previous_reading !== null && compareDecimal(value, item.previous_reading) < 0) {
    rowErrors[roomId] = `不能小于上期 ${item.previous_reading}`;
    return false;
  }
  rowErrors[roomId] = "";
  return true;
}

function eligibilityLabel(eligibility: UtilityBatchEligibility): string {
  const labels: Record<UtilityBatchEligibility, string> = {
    ready: "可录入",
    missing_meter: "缺少有效表计",
    existing_record: "该月已有记录",
    period_not_newer: "账期早于最新记录",
    inactive_room: "户号未启用",
  };
  return labels[eligibility];
}

function rowDetail(item: UnitUtilityRecordPreviewItemData): string {
  if (item.eligibility === "existing_record") {
    return `已有${item.existing_reading_status ?? "有效"}记录`;
  }
  if (item.eligibility === "period_not_newer") {
    return `最新账期 ${item.latest_billing_year}-${String(item.latest_billing_month ?? "").padStart(2, "0")}`;
  }
  if (item.eligibility === "missing_meter") return "进入户号详情登记表计";
  if (item.eligibility === "inactive_room") return "启用户号后再录入";
  return item.meter_number ? `表号 ${item.meter_number}` : "有效表计";
}

function openRoom(roomId: string) {
  uni.navigateTo({
    url: `/pages/building-extra/room/index?room_id=${encodeURIComponent(roomId)}`,
  });
}

async function confirmCreate() {
  const snapshot = preview.value;
  if (!snapshot || submitting.value) return;
  const input = buildInput();
  if (!input) {
    state.value = "error";
    return;
  }
  const items = enteredItems.value;
  if (!items.length) {
    errorMessage.value = "请至少填写一个户号的本期读数";
    return;
  }
  const valid = items.every((item) => validateRow(item.room_id));
  if (!valid || invalidCount.value > 0) {
    errorMessage.value = "部分读数未通过校验，请按行修正后再提交";
    return;
  }
  const skipped = snapshot.ready_count - items.length;
  const confirmation = await uni.showModal({
    title: `录入 ${snapshot.billing_month} 月${snapshot.utility_type === "water" ? "水" : "电"}表`,
    content: `${props.buildingName} · ${snapshot.unit_name}；将在一个事务中创建 ${items.length} 条读数草稿${skipped > 0 ? `，其余 ${skipped} 个可录入户号暂不处理` : ""}。确认继续？`,
    confirmText: "确认录入",
  });
  if (!confirmation.confirm) return;

  submitting.value = true;
  errorMessage.value = "";
  try {
    result.value = await createUnitUtilityRecords(draft.unitId, {
      ...input,
      preview_token: snapshot.preview_token,
      entries: items.map((item) => ({
        room_id: item.room_id,
        current_reading: readings[item.room_id]?.trim() ?? "",
      })),
    });
    state.value = "completed";
    emit("completed");
    uni.showToast({ title: "批量抄表草稿已创建", icon: "success" });
  } catch (error) {
    preview.value = null;
    clearRows();
    errorMessage.value = readableError(error, "批量录入失败，请重新预检后再试");
    state.value = "error";
  } finally {
    submitting.value = false;
  }
}

function backToEditing() {
  if (submitting.value) return;
  preview.value = null;
  result.value = null;
  errorMessage.value = "";
  clearRows();
  state.value = "editing";
}

function resetPreview() {
  if (state.value === "closed") return;
  if (state.value === "ready" || state.value === "error" || state.value === "completed") {
    preview.value = null;
    result.value = null;
    errorMessage.value = "";
    clearRows();
    state.value = "editing";
  }
}

watch(
  () => [
    draft.unitId,
    draft.utilityType,
    draft.billingYear,
    draft.billingMonth,
    draft.unitPrice,
    draft.dueDate,
  ],
  resetPreview,
);

defineExpose({ openWorkbench });
</script>

<template>
  <view class="utility-workbench" data-testid="building-utility-workbench">
    <view class="utility-workbench__heading">
      <view>
        <text class="utility-workbench__title">月度水电抄表</text>
      </view>
      <AppButton
        v-if="state === 'closed'"
        :block="false"
        :disabled="!canOpen"
        @click="() => openWorkbench()"
      >
        批量抄表
      </AppButton>
      <AppButton
        v-else
        :block="false"
        variant="ghost"
        :disabled="submitting"
        @click="closeWorkbench"
      >
        收起
      </AppButton>
    </view>

    <AppNotice
      v-if="state === 'closed' && !editable"
      tone="info"
      title="当前角色只读"
      description="批量抄表需要水电费登记权限，可继续在户号详情查看已有记录。"
    />
    <AppNotice
      v-else-if="state === 'closed' && buildingStatus !== 'active'"
      tone="warning"
      title="楼栋尚未启用"
      description="仅有效户号可以录入月度水电读数，请先启用楼栋。"
    />
    <AppNotice
      v-else-if="state === 'closed' && !scopeStore.businessDate"
      tone="warning"
      title="业务日期尚未同步"
      description="刷新当前小区后再开始批量抄表，账期不会使用设备本地时间。"
    />

    <template v-if="state !== 'closed'">
      <view class="utility-workbench__form">
        <view class="unit-selector" aria-label="抄表单元">
          <text class="unit-selector__label">选择单元</text>
          <scroll-view class="unit-selector__scroll" scroll-x :show-scrollbar="false">
            <view class="unit-selector__items">
              <button
                v-for="unit in units"
                :key="unit.unit_id"
                class="unit-option"
                :class="{ 'unit-option--active': draft.unitId === unit.unit_id }"
                :disabled="submitting"
                @click="selectUnit(unit.unit_id)"
              >
                <text>{{ unit.name }}</text>
                <text>{{ unit.room_count }} 户</text>
              </button>
            </view>
          </scroll-view>
        </view>

        <view class="utility-switch" aria-label="表计类型">
          <button
            class="utility-switch__item"
            :class="{ 'utility-switch__item--active': draft.utilityType === 'water' }"
            :disabled="submitting"
            @click="selectUtilityType('water')"
          >
            水表
          </button>
          <button
            class="utility-switch__item"
            :class="{ 'utility-switch__item--active': draft.utilityType === 'electricity' }"
            :disabled="submitting"
            @click="selectUtilityType('electricity')"
          >
            电表
          </button>
        </view>

        <view class="utility-workbench__field-grid">
          <AppFormField
            v-model="draft.billingYear"
            label="年度"
            input-type="number"
            :disabled="submitting"
          />
          <AppFormField
            v-model="draft.billingMonth"
            label="月份"
            input-type="number"
            :disabled="submitting"
          />
          <AppFormField
            v-model="draft.unitPrice"
            :label="draft.utilityType === 'water' ? '水费单价（元/吨）' : '电费单价（元/度）'"
            input-type="digit"
            :disabled="submitting"
          />
          <AppFormField
            v-model="draft.dueDate"
            label="统一到期日"
            placeholder="YYYY-MM-DD"
            :disabled="submitting"
          />
        </view>

      <view v-if="state !== 'completed'" class="utility-workbench__form-actions">
          <AppButton
            :loading="state === 'loading'"
            :disabled="submitting || state === 'loading'"
            @click="runPreview"
          >
            {{ state === "loading" ? "正在读取表计与上期读数…" : state === "error" ? "重新预检" : "加载批量抄表表格" }}
          </AppButton>
        </view>
      </view>

      <AppStatePanel
        v-if="state === 'loading'"
        kind="loading"
        title="正在准备单元抄表表格"
        description="服务端正在核对户号范围、有效表计、上期读数和本月已有记录。"
      />

      <AppNotice
        v-if="state === 'error' || (state === 'ready' && errorMessage)"
        tone="error"
        title="批量抄表未完成"
        :description="errorMessage"
      />

      <view v-if="state === 'ready' && preview" class="reading-sheet" aria-live="polite">
        <view class="reading-sheet__summary">
          <view>
            <text class="reading-sheet__title">
              {{ preview.unit_name }} · {{ preview.billing_year }} 年 {{ preview.billing_month }} 月
              {{ preview.utility_type === "water" ? "水表" : "电表" }}
            </text>
            <text class="reading-sheet__caption">
              填写可读取的户号即可提交，空白行本次不处理
            </text>
          </view>
          <text class="reading-sheet__progress">
            已填 {{ enteredItems.length }} / 可录 {{ preview.ready_count }}
          </text>
        </view>

        <view class="reading-metrics">
          <view><text>{{ preview.ready_count }}</text><text>可录入</text></view>
          <view><text>{{ preview.existing_record_count }}</text><text>已有记录</text></view>
          <view><text>{{ preview.missing_meter_count }}</text><text>缺少表计</text></view>
          <view><text>{{ preview.period_not_newer_count + preview.inactive_room_count }}</text><text>其他阻塞</text></view>
        </view>

        <AppNotice
          v-if="excludedCount > 0"
          tone="warning"
          title="部分户号本次不可录入"
          :description="`${excludedCount} 户已在下方标明原因并自动排除，不影响其余可读取户号直接生效。`"
        />

        <view class="reading-list">
          <view
            v-for="item in preview.items"
            :key="item.room_id"
            class="reading-row"
            :class="{
              'reading-row--blocked': item.eligibility !== 'ready',
              'reading-row--error': Boolean(rowErrors[item.room_id]),
            }"
          >
            <view class="reading-row__identity">
              <text class="reading-row__room">{{ item.display_name }}</text>
              <text class="reading-row__meter">{{ rowDetail(item) }}</text>
            </view>

            <view v-if="item.eligibility === 'ready'" class="reading-row__previous">
              <text>上期读数</text>
              <text>{{ item.previous_reading }}</text>
            </view>
            <view v-else class="reading-row__blocked-status">
              <text>{{ eligibilityLabel(item.eligibility) }}</text>
              <button @click="openRoom(item.room_id)">查看户号</button>
            </view>

            <view v-if="item.eligibility === 'ready'" class="reading-row__input-wrap">
              <input
                class="reading-row__input"
                :class="{ 'reading-row__input--error': Boolean(rowErrors[item.room_id]) }"
                :value="readings[item.room_id] || ''"
                type="digit"
                maxlength="15"
                placeholder="本期读数"
                :aria-label="`${item.display_name}本期读数`"
                :disabled="submitting"
                @input="updateReading(item.room_id, $event)"
                @blur="validateRow(item.room_id)"
              />
              <text v-if="rowErrors[item.room_id]" class="reading-row__error">
                {{ rowErrors[item.room_id] }}
              </text>
            </view>
          </view>
        </view>

        <view class="reading-sheet__submit">
          <view>
            <text>本次创建 {{ enteredItems.length }} 条记录</text>
            <text>任何一条失败都会整批回滚，不会产生半批数据</text>
          </view>
          <AppButton
            :block="false"
            :loading="submitting"
            :disabled="submitting || enteredItems.length === 0 || invalidCount > 0"
            @click="confirmCreate"
          >
            {{ submitting ? "正在创建…" : `创建 ${enteredItems.length} 条草稿` }}
          </AppButton>
        </view>
      </view>

      <view v-if="state === 'completed' && result" class="completed-result" aria-live="polite">
        <text class="completed-result__title">批量抄表草稿已创建</text>
        <text class="completed-result__description">
          {{ selectedUnit?.name }} · {{ result.billing_year }} 年 {{ result.billing_month }} 月，已创建
          {{ result.created_count }} 条{{ result.utility_type === "water" ? "水表" : "电表" }}读数。
        </text>
        <view class="completed-result__actions">
          <AppButton :block="false" variant="secondary" @click="backToEditing">继续录入本单元</AppButton>
          <AppButton :block="false" variant="ghost" @click="closeWorkbench">完成并收起</AppButton>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.utility-workbench {
  display: flex;
  padding: $spacing-3 0;
  flex-direction: column;
  gap: $spacing-2;
  border-bottom: 2rpx solid $color-border;
}

.utility-workbench__heading,
.reading-sheet__summary,
.reading-sheet__submit,
.completed-result__actions,
.utility-workbench__form-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
}

.utility-workbench__heading > view:first-child,
.reading-sheet__summary > view:first-child,
.reading-sheet__submit > view:first-child {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: $spacing-half;
}

.utility-workbench__title,
.reading-sheet__title,
.completed-result__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 750;
  line-height: 44rpx;
}

.reading-sheet__caption,
.reading-sheet__submit text:last-child,
.completed-result__description {
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 36rpx;
}

.utility-workbench__form,
.reading-sheet,
.completed-result {
  display: flex;
  flex-direction: column;
  gap: $spacing-2;
}

.utility-workbench__form {
  padding-left: $spacing-2;
  border-left: 6rpx solid $color-primary;
}

.utility-workbench__form-actions {
  justify-content: flex-start;
  flex-wrap: wrap;
}

.unit-selector {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: $spacing-1;
}

.unit-selector__label {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 650;
}

.unit-selector__scroll {
  width: 100%;
  white-space: nowrap;
}

.unit-selector__items {
  display: inline-flex;
  min-width: 100%;
  gap: $spacing-1;
}

.unit-option {
  display: inline-flex;
  min-width: 152rpx;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1 $spacing-2;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  gap: 4rpx;
  color: $color-text-secondary;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-control;
  font-size: $font-body;
  line-height: 34rpx;
}

.unit-option::after,
.utility-switch__item::after,
.reading-row__blocked-status button::after {
  border: 0;
}

.unit-option > text:first-child { color: $color-text-primary; font-weight: 700; }
.unit-option > text:last-child { font-size: $font-caption; }
.unit-option--active {
  color: $color-primary-text;
  background: $color-primary-soft;
  border-color: $color-primary;
}
.unit-option--active > text:first-child { color: $color-primary-text; }

.utility-switch {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  border: 2rpx solid $color-border;
  border-radius: $radius-control;
  overflow: hidden;
}

.utility-switch__item {
  min-height: $touch-min;
  margin: 0;
  color: $color-text-secondary;
  background: $color-surface;
  border: 0;
  border-right: 2rpx solid $color-border;
  border-radius: 0;
  font-size: $font-body;
  font-weight: 700;
}

.utility-switch__item:last-child { border-right: 0; }
.utility-switch__item--active { color: $color-primary-text; background: $color-primary-soft; }

.utility-workbench__field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-2;
}

.reading-sheet {
  padding-top: $spacing-1;
}

.reading-sheet__progress {
  flex: 0 0 auto;
  color: $color-primary-text;
  font-size: $font-small;
  font-weight: 750;
}

.reading-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  border-top: 2rpx solid $color-border;
  border-bottom: 2rpx solid $color-border;
}

.reading-metrics > view {
  display: flex;
  min-width: 0;
  min-height: 92rpx;
  padding: $spacing-1;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4rpx;
  border-right: 2rpx solid $color-border;
}

.reading-metrics > view:last-child { border-right: 0; }
.reading-metrics text:first-child { color: $color-text-primary; font-size: $font-title-small; font-weight: 750; }
.reading-metrics text:last-child { color: $color-text-secondary; font-size: $font-caption; }

.reading-list {
  display: flex;
  flex-direction: column;
  border-top: 2rpx solid $color-border;
}

.reading-row {
  display: grid;
  min-width: 0;
  min-height: 112rpx;
  padding: $spacing-1 $spacing-half;
  grid-template-columns: minmax(0, 1fr) 176rpx 224rpx;
  align-items: center;
  gap: $spacing-1-5;
  border-bottom: 2rpx solid $color-border-subtle;
}

.reading-row--blocked { background: $color-surface-subtle; }
.reading-row--error { background: $color-error-soft; }

.reading-row__identity,
.reading-row__previous,
.reading-row__input-wrap,
.reading-row__blocked-status {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4rpx;
}

.reading-row__room {
  overflow: hidden;
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 750;
  line-height: 38rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.reading-row__meter,
.reading-row__previous text:first-child {
  overflow: hidden;
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 32rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.reading-row__previous text:last-child {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 700;
}

.reading-row__input {
  width: 100%;
  min-height: $touch-min;
  padding: 0 $spacing-1;
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 650;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-input;
  box-sizing: border-box;
}

.reading-row__input:focus { border-color: $color-primary; box-shadow: $shadow-focus; }
.reading-row__input--error { border-color: $color-error; }
.reading-row__error { color: $color-error; font-size: $font-caption; line-height: 32rpx; }

.reading-row__blocked-status {
  grid-column: 2 / 4;
  align-items: flex-end;
}

.reading-row__blocked-status > text {
  color: $color-warning;
  font-size: $font-small;
  font-weight: 700;
}

.reading-row__blocked-status button {
  min-width: $touch-min;
  min-height: $touch-min;
  margin: 0;
  padding: 0 $spacing-1;
  color: $color-primary-text;
  background: transparent;
  border: 0;
  font-size: $font-caption;
  line-height: $touch-min;
}

.reading-sheet__submit {
  padding: $spacing-2 0;
  background: $color-surface;
  border-top: 2rpx solid $color-border;
}

.reading-sheet__submit text:first-child {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 700;
}

.completed-result {
  padding: $spacing-2;
  background: $color-success-soft;
  border: 2rpx solid $color-success;
  border-radius: $radius-card;
}

@media (max-width: 600px) {
  .utility-workbench__heading,
  .reading-sheet__summary,
  .reading-sheet__submit {
    align-items: flex-start;
  }

  .utility-workbench__heading { flex-wrap: wrap; }
  .utility-workbench__field-grid { grid-template-columns: minmax(0, 1fr); }
  .reading-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .reading-metrics > view:nth-child(2) { border-right: 0; }
  .reading-metrics > view:nth-child(-n + 2) { border-bottom: 2rpx solid $color-border; }

  .reading-row {
    min-height: 136rpx;
    grid-template-columns: minmax(0, 1fr) 208rpx;
    gap: $spacing-1;
  }

  .reading-row__previous {
    grid-column: 1;
    flex-direction: row;
    align-items: center;
    gap: $spacing-half;
  }

  .reading-row__input-wrap {
    grid-column: 2;
    grid-row: 1 / span 2;
  }

  .reading-row__blocked-status {
    grid-column: 2;
    grid-row: 1 / span 2;
  }

  .reading-sheet__submit {
    flex-direction: column;
  }

  .reading-sheet__submit :deep(.app-button) { width: 100%; }
  .completed-result__actions,
  .utility-workbench__form-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .completed-result__actions :deep(.app-button),
  .utility-workbench__form-actions :deep(.app-button) { width: 100%; }
}

@media (prefers-reduced-motion: reduce) {
  .reading-row__input { transition: none; }
}
</style>
