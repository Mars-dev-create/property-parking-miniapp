<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import type { BuildingStatus, BuildingUnit } from "@/services/buildings";
import {
  createUnitUtilityMeters,
  previewUnitUtilityMeters,
  type CreateUnitUtilityMetersData,
  type PreviewUnitUtilityMetersInput,
  type UnitUtilityMeterBatchPreviewData,
  type UnitUtilityMeterPreviewItemData,
  type UtilityMeterBatchEligibility,
  type UtilityType,
} from "@/services/utilities";
import { useScopeStore } from "@/stores/scope";

type WorkbenchState = "closed" | "editing" | "loading" | "ready" | "error" | "completed";
type MeterDraft = { meterNumber: string; initialReading: string };

const props = defineProps<{
  buildingName: string;
  buildingStatus: BuildingStatus;
  units: BuildingUnit[];
  editable: boolean;
}>();

const emit = defineEmits<{
  completed: [];
  "continue-reading": [payload: { unitId: string; utilityType: UtilityType }];
}>();

const scopeStore = useScopeStore();
const state = ref<WorkbenchState>("closed");
const preview = ref<UnitUtilityMeterBatchPreviewData | null>(null);
const result = ref<CreateUnitUtilityMetersData | null>(null);
const errorMessage = ref("");
const submitting = ref(false);
const meterDrafts = reactive<Record<string, MeterDraft>>({});
const rowErrors = reactive<Record<string, string>>({});

const draft = reactive({
  unitId: "",
  utilityType: "water" as UtilityType,
  installedOn: "",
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
const readyItems = computed(() =>
  (preview.value?.items ?? []).filter((item) => item.eligibility === "ready"),
);
const startedItems = computed(() =>
  readyItems.value.filter((item) => {
    const row = meterDrafts[item.room_id];
    return Boolean(row?.meterNumber.trim() || row?.initialReading.trim());
  }),
);
const completedItems = computed(() =>
  startedItems.value.filter((item) => {
    const row = meterDrafts[item.room_id];
    return Boolean(row?.meterNumber.trim() && row?.initialReading.trim());
  }),
);
const invalidCount = computed(() => Object.values(rowErrors).filter(Boolean).length);

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function clearRows() {
  for (const key of Object.keys(meterDrafts)) delete meterDrafts[key];
  for (const key of Object.keys(rowErrors)) delete rowErrors[key];
}

function ensureRow(roomId: string): MeterDraft {
  meterDrafts[roomId] ??= { meterNumber: "", initialReading: "" };
  return meterDrafts[roomId];
}

function openWorkbench() {
  if (!canOpen.value) return;
  draft.unitId = props.units[0]?.unit_id ?? "";
  draft.utilityType = "water";
  draft.installedOn = scopeStore.businessDate ?? "";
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
  if (!submitting.value) draft.unitId = unitId;
}

function selectUtilityType(utilityType: UtilityType) {
  if (!submitting.value) draft.utilityType = utilityType;
}

function buildInput(): PreviewUnitUtilityMetersInput | null {
  if (!draft.unitId) {
    errorMessage.value = "请选择一个单元";
    return null;
  }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(draft.installedOn)) {
    errorMessage.value = "安装日期格式应为 YYYY-MM-DD";
    return null;
  }
  return {
    utility_type: draft.utilityType,
    installed_on: draft.installedOn,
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
    preview.value = await previewUnitUtilityMeters(draft.unitId, input);
    for (const item of preview.value.items) {
      if (item.eligibility === "ready") ensureRow(item.room_id);
    }
    state.value = "ready";
  } catch (error) {
    preview.value = null;
    errorMessage.value = readableError(error, "表计初始化范围加载失败，请稍后重试");
    state.value = "error";
  }
}

type InputEvent = { detail: { value: string } };

function updateMeterNumber(roomId: string, event: unknown) {
  ensureRow(roomId).meterNumber = (event as InputEvent).detail.value;
  if (rowErrors[roomId]) validateRow(roomId);
}

function updateInitialReading(roomId: string, event: unknown) {
  ensureRow(roomId).initialReading = (event as InputEvent).detail.value;
  if (rowErrors[roomId]) validateRow(roomId);
}

function normalizeMeterNumber(value: string): string {
  return value.trim().replace(/\s+/g, " ");
}

function validateRow(roomId: string): boolean {
  const item = preview.value?.items.find((row) => row.room_id === roomId);
  const row = meterDrafts[roomId];
  if (!item || item.eligibility !== "ready" || !row) {
    rowErrors[roomId] = "";
    return true;
  }
  const meterNumber = normalizeMeterNumber(row.meterNumber);
  const initialReading = row.initialReading.trim();
  if (!meterNumber && !initialReading) {
    rowErrors[roomId] = "";
    return true;
  }
  if (!meterNumber) {
    rowErrors[roomId] = "请填写表号，或清空本行";
    return false;
  }
  if (meterNumber.length > 64) {
    rowErrors[roomId] = "表号最多 64 个字符";
    return false;
  }
  if (!initialReading) {
    rowErrors[roomId] = "请填写初始读数";
    return false;
  }
  if (!/^\d{1,11}(?:\.\d{1,3})?$/.test(initialReading)) {
    rowErrors[roomId] = "初始读数应为非负数，最多 11 位整数、3 位小数";
    return false;
  }
  rowErrors[roomId] = "";
  return true;
}

function validateEntries(): boolean {
  let valid = true;
  for (const item of startedItems.value) {
    if (!validateRow(item.room_id)) valid = false;
  }

  const roomsByMeter = new Map<string, string[]>();
  for (const item of completedItems.value) {
    const meterNumber = normalizeMeterNumber(meterDrafts[item.room_id]?.meterNumber ?? "");
    const rooms = roomsByMeter.get(meterNumber) ?? [];
    rooms.push(item.room_id);
    roomsByMeter.set(meterNumber, rooms);
  }
  for (const roomIds of roomsByMeter.values()) {
    if (roomIds.length < 2) continue;
    valid = false;
    for (const roomId of roomIds) rowErrors[roomId] = "表号与本批次其他户号重复";
  }
  return valid;
}

function eligibilityLabel(eligibility: UtilityMeterBatchEligibility): string {
  const labels: Record<UtilityMeterBatchEligibility, string> = {
    ready: "待登记",
    existing_meter: "已有表计",
    inactive_room: "户号未启用",
  };
  return labels[eligibility];
}

function blockedDetail(item: UnitUtilityMeterPreviewItemData): string {
  if (item.eligibility === "existing_meter") {
    return item.existing_meter_number ? `当前表号 ${item.existing_meter_number}` : "已有有效表计";
  }
  return "启用户号后才能登记表计";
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
  if (!startedItems.value.length) {
    errorMessage.value = "请至少填写一个户号的表号和初始读数";
    return;
  }
  if (!validateEntries() || invalidCount.value > 0) {
    errorMessage.value = "部分户号未填写完整或表号重复，请按行修正后再保存";
    return;
  }

  const skipped = snapshot.ready_count - completedItems.value.length;
  const confirmation = await uni.showModal({
    title: `初始化${snapshot.utility_type === "water" ? "水表" : "电表"}`,
    content: `${props.buildingName} · ${snapshot.unit_name}；将在一个事务中登记 ${completedItems.value.length} 块表${skipped > 0 ? `，其余 ${skipped} 个待登记户号本次跳过` : ""}。已有表计不会被覆盖。`,
    confirmText: "确认登记",
  });
  if (!confirmation.confirm) return;

  submitting.value = true;
  errorMessage.value = "";
  try {
    result.value = await createUnitUtilityMeters(draft.unitId, {
      ...input,
      preview_token: snapshot.preview_token,
      entries: completedItems.value.map((item) => ({
        room_id: item.room_id,
        meter_number: normalizeMeterNumber(meterDrafts[item.room_id]?.meterNumber ?? ""),
        initial_reading: meterDrafts[item.room_id]?.initialReading.trim() ?? "",
      })),
    });
    state.value = "completed";
    emit("completed");
    uni.showToast({ title: "表计批量登记成功", icon: "success" });
  } catch (error) {
    preview.value = null;
    clearRows();
    errorMessage.value = readableError(error, "批量登记失败，请重新预检后再试");
    state.value = "error";
  } finally {
    submitting.value = false;
  }
}

function resetPreview() {
  if (state.value === "ready" || state.value === "error" || state.value === "completed") {
    preview.value = null;
    result.value = null;
    errorMessage.value = "";
    clearRows();
    state.value = "editing";
  }
}

function continueReading() {
  emit("continue-reading", { unitId: draft.unitId, utilityType: draft.utilityType });
}

watch(
  () => [draft.unitId, draft.utilityType, draft.installedOn],
  resetPreview,
);
</script>

<template>
  <view class="meter-workbench" data-testid="building-utility-meter-workbench">
    <view class="meter-workbench__heading">
      <view>
        <text class="meter-workbench__title">单元表计初始化</text>
      </view>
      <AppButton
        v-if="state === 'closed'"
        :block="false"
        :disabled="!canOpen"
        @click="openWorkbench"
      >
        批量登记表计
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
      description="批量登记表计需要水电费登记权限，可继续查看已有表计。"
    />
    <AppNotice
      v-else-if="state === 'closed' && buildingStatus !== 'active'"
      tone="warning"
      title="楼栋尚未启用"
      description="仅有效户号可以登记表计，请先启用楼栋。"
    />
    <AppNotice
      v-else-if="state === 'closed' && !scopeStore.businessDate"
      tone="warning"
      title="业务日期尚未同步"
      description="刷新当前小区后再登记，安装日期不会使用设备本地时间。"
    />

    <template v-if="state !== 'closed'">
      <view class="meter-workbench__form">
        <view class="unit-selector" aria-label="表计所属单元">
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

        <view class="meter-switch" aria-label="表计类型">
          <button
            class="meter-switch__item"
            :class="{ 'meter-switch__item--active': draft.utilityType === 'water' }"
            :disabled="submitting"
            @click="selectUtilityType('water')"
          >
            水表
          </button>
          <button
            class="meter-switch__item"
            :class="{ 'meter-switch__item--active': draft.utilityType === 'electricity' }"
            :disabled="submitting"
            @click="selectUtilityType('electricity')"
          >
            电表
          </button>
        </view>

        <view class="meter-workbench__scope-row">
          <AppFormField
            v-model="draft.installedOn"
            label="统一安装日期"
            placeholder="YYYY-MM-DD"
            help="以当前小区业务日期为默认值"
            :disabled="submitting"
          />
          <view class="meter-workbench__scope-fact">
            <text>本次范围</text>
            <text>{{ buildingName }} · {{ selectedUnit?.name || "未选择单元" }}</text>
            <text>最多核对 200 户，服务端最终确认范围与并发状态</text>
          </view>
        </view>

        <AppButton
          v-if="state !== 'completed'"
          :loading="state === 'loading'"
          :disabled="submitting || state === 'loading'"
          @click="runPreview"
        >
          {{ state === "loading" ? "正在核对户号与现有表计…" : state === "error" ? "重新预检" : "预检户号范围" }}
        </AppButton>
      </view>

      <AppStatePanel
        v-if="state === 'loading'"
        kind="loading"
        title="正在准备表计登记清单"
        description="服务端正在核对户号状态和现有有效表计，不会写入数据。"
      />

      <AppNotice
        v-if="state === 'error' || (state === 'ready' && errorMessage)"
        tone="error"
        title="表计初始化未完成"
        :description="errorMessage"
      />

      <AppStatePanel
        v-if="state === 'ready' && preview && preview.target_room_count === 0"
        kind="empty"
        title="当前单元没有可核对户号"
        description="请确认楼栋结构和单元状态后重试。"
      />

      <view
        v-if="state === 'ready' && preview && preview.target_room_count > 0"
        class="meter-sheet"
        aria-live="polite"
      >
        <view class="meter-sheet__summary">
          <view>
            <text class="meter-sheet__title">
              {{ preview.unit_name }} · {{ preview.utility_type === "water" ? "水表" : "电表" }}
            </text>
            <text class="meter-sheet__caption">填写表号和初始读数；整行留空则本次跳过</text>
          </view>
          <text class="meter-sheet__entered">已填 {{ completedItems.length }} / 待登记 {{ preview.ready_count }}</text>
        </view>

        <view class="meter-metrics" aria-label="预检统计">
          <view><text>{{ preview.target_room_count }}</text><text>核对户号</text></view>
          <view><text>{{ preview.ready_count }}</text><text>待登记</text></view>
          <view><text>{{ preview.existing_meter_count }}</text><text>已有表计</text></view>
          <view><text>{{ preview.inactive_room_count }}</text><text>未启用</text></view>
        </view>

        <view class="meter-list" aria-label="逐户表计登记清单">
          <view class="meter-list__head" aria-hidden="true">
            <text>户号</text>
            <text>表号</text>
            <text>初始读数</text>
            <text>状态</text>
          </view>
          <view
            v-for="item in preview.items"
            :key="item.room_id"
            class="meter-row"
            :class="{
              'meter-row--blocked': item.eligibility !== 'ready',
              'meter-row--error': Boolean(rowErrors[item.room_id]),
            }"
          >
            <view class="meter-row__identity">
              <text class="meter-row__floor">{{ item.floor_no }}F</text>
              <view>
                <text class="meter-row__room">{{ item.display_name }}</text>
                <text class="meter-row__room-no">房号 {{ item.room_no }}</text>
              </view>
            </view>

            <template v-if="item.eligibility === 'ready'">
              <label class="meter-row__field">
                <text class="meter-row__field-label">表号</text>
                <input
                  class="meter-row__input"
                  :value="meterDrafts[item.room_id]?.meterNumber ?? ''"
                  type="text"
                  :maxlength="64"
                  :disabled="submitting"
                  :aria-label="`${item.display_name}表号`"
                  placeholder="如 W-0101"
                  @input="updateMeterNumber(item.room_id, $event)"
                  @blur="validateRow(item.room_id)"
                />
              </label>
              <label class="meter-row__field">
                <text class="meter-row__field-label">初始读数</text>
                <input
                  class="meter-row__input meter-row__input--number"
                  :value="meterDrafts[item.room_id]?.initialReading ?? ''"
                  type="digit"
                  :maxlength="15"
                  :disabled="submitting"
                  :aria-label="`${item.display_name}初始读数`"
                  placeholder="0.000"
                  @input="updateInitialReading(item.room_id, $event)"
                  @blur="validateRow(item.room_id)"
                />
              </label>
              <view class="meter-row__status">
                <text class="meter-row__status-label meter-row__status-label--ready">待登记</text>
                <text class="meter-row__hint">留空跳过</text>
              </view>
            </template>

            <template v-else>
              <view class="meter-row__blocked-detail">
                <text>{{ blockedDetail(item) }}</text>
                <text>{{ item.eligibility === "existing_meter" ? "换表需进入户号详情" : "本次不处理" }}</text>
              </view>
              <view class="meter-row__status">
                <text class="meter-row__status-label" :class="`meter-row__status-label--${item.eligibility}`">
                  {{ eligibilityLabel(item.eligibility) }}
                </text>
                <button class="meter-row__link" @click="openRoom(item.room_id)">
                  {{ item.eligibility === "existing_meter" ? "进入换表" : "查看户号" }}
                </button>
              </view>
            </template>

            <text v-if="rowErrors[item.room_id]" class="meter-row__error" role="alert">
              {{ rowErrors[item.room_id] }}
            </text>
          </view>
        </view>

        <AppNotice
          v-if="!preview.can_create"
          tone="info"
          title="当前没有待登记户号"
          description="已有表计不会被覆盖；如需换表，请从对应户号进入换表流程。"
        />
        <AppNotice
          v-else-if="errorMessage"
          tone="error"
          title="请检查录入内容"
          :description="errorMessage"
        />

        <view class="meter-sheet__actions">
          <view class="meter-sheet__action-copy">
            <text>原子保存</text>
            <text>任一户号状态变化或内容无效，整批不会产生部分数据</text>
          </view>
          <AppButton
            :block="false"
            :loading="submitting"
            :disabled="!preview.can_create || submitting || completedItems.length === 0"
            @click="confirmCreate"
          >
            保存 {{ completedItems.length }} 块表
          </AppButton>
        </view>
      </view>

      <view v-if="state === 'completed' && result" class="meter-success" aria-live="polite">
        <AppNotice
          tone="success"
          title="表计登记完成"
          :description="`${selectedUnit?.name || '当前单元'}已新增 ${result.created_count} 块${result.utility_type === 'water' ? '水表' : '电表'}，现在可以继续录入月度读数。`"
        />
        <view class="meter-success__metrics">
          <view><text>{{ result.created_count }}</text><text>新增表计</text></view>
          <view><text>{{ result.installed_on }}</text><text>安装日期</text></view>
        </view>
        <view class="meter-success__actions">
          <AppButton :block="false" @click="continueReading">继续批量抄表</AppButton>
          <AppButton :block="false" variant="secondary" @click="runPreview">继续登记其他户号</AppButton>
          <AppButton :block="false" variant="ghost" @click="closeWorkbench">完成</AppButton>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.meter-workbench {
  display: flex;
  padding: $spacing-3 0;
  flex-direction: column;
  gap: $spacing-2;
  border-bottom: 2rpx solid $color-border;
}

.meter-workbench__heading,
.meter-sheet__summary,
.meter-sheet__actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
}

.meter-workbench__heading > view,
.meter-sheet__summary > view,
.meter-sheet__action-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: $spacing-half;
}

.meter-workbench__title,
.meter-sheet__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 700;
}

.meter-sheet__caption,
.meter-sheet__action-copy > text:last-child {
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 36rpx;
}

.meter-workbench__form,
.meter-sheet,
.meter-success {
  display: flex;
  flex-direction: column;
  gap: $spacing-2;
}

.unit-selector {
  display: flex;
  flex-direction: column;
  gap: $spacing-1;
}

.unit-selector__label,
.meter-row__field-label {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 650;
}

.unit-selector__scroll {
  width: 100%;
  border-top: 2rpx solid $color-border;
  border-bottom: 2rpx solid $color-border;
  white-space: nowrap;
}

.unit-selector__items { display: inline-flex; min-width: 100%; }

.unit-option {
  display: inline-flex;
  min-width: 184rpx;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1 $spacing-2;
  align-items: flex-start;
  justify-content: center;
  flex-direction: column;
  gap: $spacing-half;
  color: $color-text-secondary;
  font-size: $font-small;
  background: transparent;
  border: 0;
  border-right: 2rpx solid $color-border;
  border-bottom: 4rpx solid transparent;
  border-radius: 0;
}

.unit-option > text:last-child { color: $color-text-muted; font-size: $font-caption; }
.unit-option--active { color: $color-primary-text; border-bottom-color: $color-primary; }
.unit-option::after,
.meter-switch__item::after,
.meter-row__link::after { border: 0; }

.meter-switch {
  display: grid;
  padding: 6rpx;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6rpx;
  background: $color-tag-neutral;
  border-radius: $radius-control;
}

.meter-switch__item {
  min-height: $touch-min;
  margin: 0;
  color: $color-text-secondary;
  font-size: $font-body;
  font-weight: 650;
  background: transparent;
  border: 0;
  border-radius: $radius-sm;
}

.meter-switch__item--active {
  color: $color-primary-text;
  background: $color-surface;
  box-shadow: $shadow-segment;
}

.meter-workbench__scope-row {
  display: grid;
  align-items: end;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: $spacing-2;
}

.meter-workbench__scope-fact {
  display: flex;
  min-height: $control-height;
  padding: $spacing-1 $spacing-1-5;
  justify-content: center;
  flex-direction: column;
  gap: 4rpx;
  background: $color-surface-subtle;
  border-left: 4rpx solid $color-primary;
}

.meter-workbench__scope-fact > text:first-child,
.meter-sheet__action-copy > text:first-child {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 700;
}

.meter-workbench__scope-fact > text:nth-child(2) { color: $color-text-primary; font-size: $font-small; }
.meter-workbench__scope-fact > text:last-child { color: $color-text-secondary; font-size: $font-caption; }

.meter-sheet {
  border-top: 2rpx solid $color-border;
}

.meter-sheet__summary { padding-top: $spacing-2; }
.meter-sheet__entered { color: $color-primary-text; font-size: $font-small; font-weight: 700; }

.meter-metrics,
.meter-success__metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  border-top: 2rpx solid $color-border;
  border-bottom: 2rpx solid $color-border;
}

.meter-metrics > view,
.meter-success__metrics > view {
  display: flex;
  min-width: 0;
  min-height: 96rpx;
  padding: $spacing-1;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 4rpx;
  border-right: 2rpx solid $color-border;
}

.meter-metrics > view:last-child,
.meter-success__metrics > view:last-child { border-right: 0; }
.meter-metrics > view > text:first-child,
.meter-success__metrics > view > text:first-child { color: $color-text-primary; font-size: $font-title-small; font-weight: 750; }
.meter-metrics > view > text:last-child,
.meter-success__metrics > view > text:last-child { color: $color-text-secondary; font-size: $font-caption; }

.meter-list {
  border: 2rpx solid $color-border;
  border-radius: $radius-sm;
  overflow: hidden;
}

.meter-list__head,
.meter-row {
  display: grid;
  grid-template-columns: minmax(180rpx, 0.85fr) minmax(220rpx, 1.2fr) minmax(190rpx, 0.9fr) minmax(180rpx, 0.75fr);
}

.meter-list__head {
  min-height: 64rpx;
  align-items: center;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 650;
  background: $color-surface-subtle;
  border-bottom: 2rpx solid $color-border;
}

.meter-list__head > text { padding: 0 $spacing-1; }

.meter-row {
  position: relative;
  min-width: 0;
  padding: $spacing-1;
  align-items: start;
  gap: $spacing-1;
  border-bottom: 2rpx solid $color-border-subtle;
}

.meter-row:last-child { border-bottom: 0; }
.meter-row--blocked { background: $color-surface-subtle; }
.meter-row--error { padding-bottom: 64rpx; background: $color-error-soft; }

.meter-row__identity {
  display: flex;
  min-height: $touch-min;
  align-items: center;
  gap: $spacing-1;
}

.meter-row__identity > view { display: flex; min-width: 0; flex-direction: column; gap: 4rpx; }
.meter-row__floor { flex: 0 0 auto; color: $color-primary-text; font-size: $font-caption; font-weight: 750; }
.meter-row__room { color: $color-text-primary; font-size: $font-small; font-weight: 700; }
.meter-row__room-no { color: $color-text-muted; font-size: $font-caption; }

.meter-row__field { display: flex; min-width: 0; flex-direction: column; gap: 6rpx; }
.meter-row__field-label { display: none; }

.meter-row__input {
  width: 100%;
  height: $control-height;
  min-height: $touch-min;
  padding: 0 $spacing-1;
  color: $color-text-primary;
  font-size: $font-body;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-sm;
}

.meter-row__input:focus { border-color: $color-primary; box-shadow: $shadow-focus; }
.meter-row__input--number { font-variant-numeric: tabular-nums; }

.meter-row__status,
.meter-row__blocked-detail {
  display: flex;
  min-width: 0;
  min-height: $touch-min;
  justify-content: center;
  flex-direction: column;
  gap: 4rpx;
}

.meter-row__blocked-detail { grid-column: span 2; }
.meter-row__blocked-detail > text:first-child { color: $color-text-primary; font-size: $font-small; font-weight: 650; }
.meter-row__blocked-detail > text:last-child,
.meter-row__hint { color: $color-text-muted; font-size: $font-caption; }

.meter-row__status-label {
  width: fit-content;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 700;
}

.meter-row__status-label--ready { color: $color-primary-text; }
.meter-row__status-label--existing_meter { color: $color-success; }
.meter-row__status-label--inactive_room { color: $color-warning; }

.meter-row__link {
  width: fit-content;
  min-height: $touch-min;
  margin: 0;
  padding: 0;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 650;
  line-height: $touch-min;
  text-align: left;
  background: transparent;
  border: 0;
}

.meter-row__error {
  position: absolute;
  right: $spacing-1;
  bottom: $spacing-1;
  left: $spacing-1;
  color: $color-error;
  font-size: $font-caption;
  line-height: 36rpx;
}

.meter-sheet__actions { align-items: flex-start; }
.meter-sheet__action-copy { flex: 1; }

.meter-success { padding-top: $spacing-1; }
.meter-success__metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.meter-success__actions { display: flex; flex-wrap: wrap; gap: $spacing-1; }

@media (max-width: 700px) {
  .meter-workbench__heading,
  .meter-sheet__summary,
  .meter-sheet__actions { align-items: stretch; flex-direction: column; }
  .meter-workbench__heading :deep(.app-button),
  .meter-sheet__actions :deep(.app-button) { width: 100%; }
  .meter-workbench__scope-row { grid-template-columns: minmax(0, 1fr); }
  .meter-list__head { display: none; }
  .meter-row {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    padding: $spacing-1-5 $spacing-1;
  }
  .meter-row__identity { grid-column: 1 / -1; }
  .meter-row__field-label { display: block; }
  .meter-row__status { grid-column: 1 / -1; min-height: 56rpx; flex-direction: row; align-items: center; justify-content: space-between; }
  .meter-row__blocked-detail { grid-column: 1 / -1; }
  .meter-row--blocked .meter-row__status { min-height: $touch-min; }
}

@media (max-width: 360px) {
  .meter-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .meter-metrics > view:nth-child(2) { border-right: 0; }
  .meter-metrics > view:nth-child(-n + 2) { border-bottom: 2rpx solid $color-border; }
  .meter-row { grid-template-columns: minmax(0, 1fr); }
  .meter-row__identity,
  .meter-row__status,
  .meter-row__blocked-detail { grid-column: 1; }
}

@media (prefers-reduced-motion: reduce) {
  .meter-row__input { transition: none; }
}
</style>
