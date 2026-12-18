<script setup lang="ts">
import { computed } from "vue";

import type { ParkingMapEditorDocument } from "@/domain/parking-map/types";

const props = defineProps<{
  document: ParkingMapEditorDocument;
}>();

const emit = defineEmits<{
  update: [document: ParkingMapEditorDocument];
}>();

const mapWidth = computed(() => props.document.bounds.maxX - props.document.bounds.minX);
const mapHeight = computed(() => props.document.bounds.maxY - props.document.bounds.minY);

function eventValue(event: unknown): unknown {
  const value = event as {
    detail?: { value?: unknown };
    target?: { value?: unknown };
  };
  return value.detail?.value ?? value.target?.value;
}

function booleanValue(event: unknown): boolean {
  return Boolean((event as { detail?: { value?: unknown } }).detail?.value);
}

function numberValue(event: unknown, fallback: number): number {
  const value = Number(eventValue(event));
  return Number.isFinite(value) && value > 0 ? value : fallback;
}

function updateName(event: unknown): void {
  const name = String(eventValue(event) ?? "").trim();
  if (!name || name === props.document.editor.name) return;
  emit("update", {
    ...props.document,
    editor: { ...props.document.editor, name },
    updatedAt: new Date().toISOString(),
  });
}

function updateDimension(axis: "width" | "height", event: unknown): void {
  const fallback = axis === "width" ? mapWidth.value : mapHeight.value;
  const value = numberValue(event, fallback);
  emit("update", {
    ...props.document,
    bounds: axis === "width"
      ? { ...props.document.bounds, maxX: props.document.bounds.minX + value }
      : { ...props.document.bounds, maxY: props.document.bounds.minY + value },
    updatedAt: new Date().toISOString(),
  });
}

function updateGridSpacing(event: unknown): void {
  emit("update", {
    ...props.document,
    grid: {
      ...props.document.grid,
      spacing: numberValue(event, props.document.grid.spacing),
    },
    updatedAt: new Date().toISOString(),
  });
}

function updateGridFlag(key: "visible" | "snapping", event: unknown): void {
  emit("update", {
    ...props.document,
    grid: { ...props.document.grid, [key]: booleanValue(event) },
    updatedAt: new Date().toISOString(),
  });
}

function setSceneType(sceneType: "underground" | "ground"): void {
  if (sceneType === props.document.editor.sceneType) return;
  emit("update", {
    ...props.document,
    editor: { ...props.document.editor, sceneType },
    updatedAt: new Date().toISOString(),
  });
}
</script>

<template>
  <view class="settings-panel">
    <view class="panel-heading">
      <view>
        <text class="panel-title">画布设置</text>
        <text class="panel-subtitle">米制范围与吸附网格</text>
      </view>
      <view class="scene-segment" aria-label="地图场景">
        <button
          :class="['segment-button', { 'segment-button--active': document.editor.sceneType === 'underground' }]"
          @click="setSceneType('underground')"
        >地下</button>
        <button
          :class="['segment-button', { 'segment-button--active': document.editor.sceneType === 'ground' }]"
          @click="setSceneType('ground')"
        >地面</button>
      </view>
    </view>

    <view class="settings-grid">
      <label class="field field--wide">
        <text>地图名称</text>
        <input :value="document.editor.name" @blur="updateName" />
      </label>
      <label class="field">
        <text>宽度 (m)</text>
        <input :value="mapWidth" type="digit" @blur="updateDimension('width', $event)" />
      </label>
      <label class="field">
        <text>长度 (m)</text>
        <input :value="mapHeight" type="digit" @blur="updateDimension('height', $event)" />
      </label>
      <label class="field">
        <text>网格 (m)</text>
        <input :value="document.grid.spacing" type="digit" @blur="updateGridSpacing" />
      </label>
      <view class="toggle-field">
        <text>显示网格</text>
        <switch
          color="#2f6bff"
          :checked="document.grid.visible"
          @change="updateGridFlag('visible', $event)"
        />
      </view>
      <view class="toggle-field">
        <text>吸附网格</text>
        <switch
          color="#2f6bff"
          :checked="document.grid.snapping"
          @change="updateGridFlag('snapping', $event)"
        />
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.settings-panel {
  margin-top: 14rpx;
  padding: 18rpx;
  background: $color-surface;
  border: 1rpx solid $color-border;
  border-radius: $radius-card;
}

.panel-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
}

.panel-title,
.panel-subtitle {
  display: block;
}

.panel-title {
  color: $color-text-primary;
  font-size: 25rpx;
  font-weight: 750;
}

.panel-subtitle {
  margin-top: 4rpx;
  color: $color-text-tertiary;
  font-size: 19rpx;
}

.scene-segment {
  display: flex;
  padding: 4rpx;
  background: $color-surface-muted;
  border-radius: $radius-control;
}

.segment-button {
  min-width: 88rpx;
  min-height: $control-hit-min;
  margin: 0;
  padding: 0 12rpx;
  color: $color-text-secondary;
  font-size: 20rpx;
  line-height: $control-hit-min;
  background: transparent;
  border-radius: $radius-control;
}

.segment-button--active {
  color: #ffffff;
  background: $color-primary;
}

.settings-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12rpx;
  margin-top: 16rpx;
}

.field,
.toggle-field {
  display: flex;
  min-height: 82rpx;
  padding: 8rpx 12rpx;
  align-items: center;
  justify-content: space-between;
  gap: 8rpx;
  color: $color-text-secondary;
  font-size: 20rpx;
  background: $color-surface-muted;
  border-radius: $radius-control;
}

.field--wide {
  grid-column: 1 / -1;
}

.field input {
  width: 150rpx;
  min-height: 56rpx;
  padding: 0 10rpx;
  color: $color-text-primary;
  text-align: right;
  background: $color-surface;
  border: 1rpx solid $color-border;
  border-radius: 8rpx;
}

.field--wide input {
  width: 320rpx;
}

.toggle-field switch {
  transform: scale(.82);
  transform-origin: right center;
}
</style>
