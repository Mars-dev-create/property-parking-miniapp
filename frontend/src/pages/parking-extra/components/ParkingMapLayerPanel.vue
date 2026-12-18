<script setup lang="ts">
import type {
  ParkingMapLayerState,
  ParkingMapSemanticLayer,
} from "@/domain/parking-map/types";

const props = defineProps<{
  layers: ParkingMapLayerState[];
}>();

const emit = defineEmits<{
  update: [layers: ParkingMapLayerState[]];
}>();

function booleanValue(event: unknown): boolean {
  return Boolean((event as { detail?: { value?: unknown } }).detail?.value);
}

function updateLayer(
  layerId: ParkingMapSemanticLayer,
  key: "visible" | "locked",
  event: unknown,
): void {
  const value = booleanValue(event);
  emit("update", props.layers.map((layer) =>
    layer.id === layerId ? { ...layer, [key]: value } : { ...layer },
  ));
}
</script>

<template>
  <view class="layer-panel">
    <view class="panel-heading">
      <view>
        <text class="panel-title">语义图层</text>
        <text class="panel-subtitle">隐藏图层不会参与命中，锁定图层不可编辑</text>
      </view>
    </view>
    <view class="layer-list">
      <view
        v-for="layer in [...layers].sort((left, right) => left.order - right.order)"
        :key="layer.id"
        class="layer-row"
      >
        <view class="layer-name">
          <view :class="['layer-swatch', `layer-swatch--${layer.id}`]" />
          <view>
            <text>{{ layer.name }}</text>
            <text class="layer-code">{{ layer.id }}</text>
          </view>
        </view>
        <view class="layer-controls">
          <label>
            <text>显示</text>
            <switch
              color="#2f6bff"
              :checked="layer.visible"
              @change="updateLayer(layer.id, 'visible', $event)"
            />
          </label>
          <label>
            <text>锁定</text>
            <switch
              color="#2f6bff"
              :checked="layer.locked"
              @change="updateLayer(layer.id, 'locked', $event)"
            />
          </label>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.layer-panel {
  margin-top: 14rpx;
  padding: 18rpx;
  background: $color-surface;
  border: 1rpx solid $color-border;
  border-radius: $radius-card;
}

.panel-title,
.panel-subtitle,
.layer-code {
  display: block;
}

.panel-title {
  font-size: 25rpx;
  font-weight: 750;
}

.panel-subtitle,
.layer-code {
  margin-top: 4rpx;
  color: $color-text-tertiary;
  font-size: 18rpx;
}

.layer-list {
  margin-top: 14rpx;
}

.layer-row {
  display: flex;
  min-height: 92rpx;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
  border-top: 1rpx solid $color-border;
}

.layer-name,
.layer-controls,
.layer-controls label {
  display: flex;
  align-items: center;
}

.layer-name {
  gap: 12rpx;
  color: $color-text-primary;
  font-size: 21rpx;
  font-weight: 700;
}

.layer-swatch {
  width: 18rpx;
  height: 46rpx;
  border-radius: 4rpx;
  background: #64748b;
}

.layer-swatch--traffic { background: #2f6bff; }
.layer-swatch--parking { background: #21a67a; }
.layer-swatch--facility { background: #d58a23; }
.layer-swatch--annotation { background: #c35d77; }

.layer-controls {
  gap: 12rpx;
}

.layer-controls label {
  min-height: $control-hit-min;
  gap: 3rpx;
  color: $color-text-tertiary;
  font-size: 18rpx;
}

.layer-controls switch {
  transform: scale(.72);
}
</style>
