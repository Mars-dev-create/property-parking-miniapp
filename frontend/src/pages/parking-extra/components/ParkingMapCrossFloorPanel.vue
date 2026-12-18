<script setup lang="ts">
import { computed, ref, watch } from "vue";

import type { ParkingFloorConfig } from "@/domain/assets/types";

export interface CrossFloorPreviewSummary {
  elementCount: number;
  parkingCount: number;
  boundCount: number;
  issueCount: number;
  targetFloorNo: string;
  targetZoneCode?: string;
  warnings: string[];
}

const props = defineProps<{
  floors: ParkingFloorConfig[];
  currentFloorNo: string;
  preview: CrossFloorPreviewSummary | undefined;
  busy: boolean;
}>();

const emit = defineEmits<{
  preview: [targetFloorNo: string, targetZoneCode?: string];
  confirm: [];
  cancel: [];
}>();

const targetFloorIndex = ref(0);
const targetZoneIndex = ref(0);
const targetFloors = computed(() =>
  props.floors.filter((floor) => floor.floorNo !== props.currentFloorNo),
);
const targetFloor = computed(() => targetFloors.value[targetFloorIndex.value]);
const targetZones = computed(() => targetFloor.value?.zones ?? []);

watch(targetFloors, () => {
  targetFloorIndex.value = 0;
  targetZoneIndex.value = 0;
}, { immediate: true });

function pickerIndex(event: unknown): number {
  const value = Number((event as { detail?: { value?: unknown } }).detail?.value);
  return Number.isFinite(value) ? value : 0;
}

function updateFloor(event: unknown): void {
  targetFloorIndex.value = pickerIndex(event);
  targetZoneIndex.value = 0;
  emit("cancel");
}

function updateZone(event: unknown): void {
  targetZoneIndex.value = pickerIndex(event);
  emit("cancel");
}

function requestPreview(): void {
  const floor = targetFloor.value;
  if (!floor) return;
  emit("preview", floor.floorNo, targetZones.value[targetZoneIndex.value]?.zoneCode);
}
</script>

<template>
  <view class="copy-panel">
    <view class="panel-heading">
      <view>
        <text class="panel-title">复制到其他楼层</text>
        <text class="panel-subtitle">先预览目标车位匹配，确认后写入目标草稿</text>
      </view>
      <text class="orchestration-tag">服务端事务</text>
    </view>
    <view v-if="targetFloors.length" class="target-grid">
      <picker
        mode="selector"
        :range="targetFloors"
        range-key="floorNo"
        :value="targetFloorIndex"
        @change="updateFloor"
      >
        <view class="picker-field"><text>目标楼层</text><text>{{ targetFloor?.floorNo || '请选择' }}</text></view>
      </picker>
      <picker
        mode="selector"
        :range="targetZones"
        range-key="zoneCode"
        :value="targetZoneIndex"
        @change="updateZone"
      >
        <view class="picker-field"><text>目标分区</text><text>{{ targetZones[targetZoneIndex]?.zoneCode || '全部' }}</text></view>
      </picker>
    </view>
    <text v-else class="empty-copy">当前车库没有其他可复制楼层。</text>

    <view v-if="preview" class="copy-preview">
      <view class="preview-stat"><text>目标</text><text>{{ preview.targetFloorNo }} · {{ preview.targetZoneCode || '全部分区' }}</text></view>
      <view class="preview-stat"><text>复制图元</text><text>{{ preview.elementCount }}</text></view>
      <view class="preview-stat"><text>车位绑定</text><text>{{ preview.boundCount }}/{{ preview.parkingCount }}</text></view>
      <text v-for="warning in preview.warnings" :key="warning" class="preview-warning">{{ warning }}</text>
      <text class="transaction-warning">确认后由服务端一次完成目标地图、草稿和车位重新绑定；版本变化时不会写入。</text>
    </view>

    <view class="copy-actions">
      <button class="secondary-action" :disabled="busy || !targetFloors.length" @click="requestPreview">
        {{ busy ? '处理中' : '生成预览' }}
      </button>
      <button class="primary-action" :disabled="busy || !preview || preview.issueCount > 0" @click="emit('confirm')">
        确认写入目标草稿
      </button>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.copy-panel {
  margin-top: 14rpx;
  padding: 18rpx;
  background: $color-surface;
  border: 1rpx solid $color-border;
  border-radius: $radius-card;
}

.panel-heading,
.copy-actions,
.preview-stat {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.panel-title,
.panel-subtitle,
.empty-copy,
.preview-warning,
.transaction-warning {
  display: block;
}

.panel-title { font-size: 25rpx; font-weight: 750; }
.panel-subtitle { margin-top: 4rpx; color: $color-text-tertiary; font-size: 18rpx; }

.orchestration-tag {
  padding: 7rpx 10rpx;
  color: $color-primary;
  font-size: 18rpx;
  background: $color-primary-soft;
  border-radius: 6rpx;
}

.target-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12rpx;
  margin-top: 16rpx;
}

.picker-field {
  display: flex;
  min-height: 78rpx;
  padding: 0 12rpx;
  align-items: center;
  justify-content: space-between;
  gap: 8rpx;
  color: $color-text-secondary;
  font-size: 20rpx;
  background: $color-surface-muted;
  border-radius: $radius-control;
}

.picker-field text:last-child { color: $color-primary; font-weight: 700; }
.empty-copy { margin-top: 16rpx; color: $color-text-tertiary; font-size: 20rpx; }

.copy-preview {
  margin-top: 14rpx;
  padding: 12rpx;
  background: $color-surface-muted;
  border-radius: $radius-control;
}

.preview-stat { min-height: 48rpx; color: $color-text-secondary; font-size: 20rpx; }
.preview-stat text:last-child { color: $color-text-primary; font-weight: 700; }
.preview-warning, .transaction-warning { margin-top: 8rpx; color: $color-danger; font-size: 19rpx; line-height: 1.55; }
.transaction-warning { color: $color-text-tertiary; }
.copy-actions { margin-top: 14rpx; }

.primary-action,
.secondary-action {
  flex: 1;
  min-height: $control-hit-min;
  margin: 0;
  padding: 0 14rpx;
  font-size: 20rpx;
  font-weight: 700;
  line-height: $control-hit-min;
  border-radius: $radius-control;
}

.primary-action { color: #ffffff; background: $color-primary; }
.secondary-action { color: $color-primary-text; background: $color-primary-soft; border: 1rpx solid $color-primary-border; }
.primary-action[disabled], .secondary-action[disabled] { opacity: .45; }
</style>
