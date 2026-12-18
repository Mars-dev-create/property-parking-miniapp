<script setup lang="ts">
import { computed } from "vue";
import AppButton from "@/components/base/AppButton.vue";
import { compareFloorNo } from "@/pages/building/model";
import type { BuildingPreviewData } from "@/services/buildings";

const props = defineProps<{
  preview: BuildingPreviewData;
  buildingName: string;
  roomsPerFloor: number;
  submitting: boolean;
}>();

const emit = defineEmits<{
  back: [];
  confirm: [];
}>();

const floorRange = computed(() => {
  const floors = [...(props.preview.units[0]?.floors ?? [])].sort((left, right) =>
    compareFloorNo(left.floor_no, right.floor_no),
  );
  const first = floors[0];
  const last = floors[floors.length - 1];
  if (!first || !last) return "—";
  return `${first.floor_label}–${last.floor_label}`;
});

const unitNames = computed(() => props.preview.units.map((unit) => unit.name).join("、") || "—");
const roomsPerFloorText = computed(() =>
  props.preview.warnings.length
    ? `基准 ${props.roomsPerFloor} 户 / 层，合计 ${props.preview.room_count} 户`
    : `${props.roomsPerFloor} 户 / 层`,
);
</script>

<template>
  <view class="create-preview" role="dialog" aria-modal="true" aria-label="确认创建" data-testid="building-create-preview" @touchmove.stop>
    <view class="create-preview__backdrop" @click="emit('back')" />
    <view class="create-preview__panel">
      <view class="create-preview__header">
        <text class="create-preview__title">确认创建</text>
        <text class="create-preview__subtitle">{{ buildingName || "未命名楼栋" }}</text>
      </view>
      <view class="create-preview__body">
        <view class="create-preview__stats">
          <view class="create-preview__stat">
            <text class="create-preview__stat-label">单元</text>
            <text class="create-preview__stat-value">{{ preview.unit_count }}<text class="create-preview__stat-unit"> 个</text></text>
          </view>
          <view class="create-preview__stat">
            <text class="create-preview__stat-label">户号</text>
            <text class="create-preview__stat-value">{{ preview.room_count }}<text class="create-preview__stat-unit"> 户</text></text>
          </view>
          <view class="create-preview__stat">
            <text class="create-preview__stat-label">楼层</text>
            <text class="create-preview__stat-value">{{ floorRange }}<text class="create-preview__stat-unit"> 层</text></text>
          </view>
        </view>
        <view class="create-preview__rows">
          <view class="create-preview__row">
            <text class="create-preview__key">楼栋名称</text>
            <text class="create-preview__value">{{ buildingName || "—" }}</text>
          </view>
          <view class="create-preview__row">
            <text class="create-preview__key">单元</text>
            <text class="create-preview__value">{{ unitNames }}</text>
          </view>
          <view class="create-preview__row">
            <text class="create-preview__key">每层户数</text>
            <text class="create-preview__value">{{ roomsPerFloorText }}</text>
          </view>
        </view>
        <text v-for="warning in preview.warnings" :key="warning" class="create-preview__hint">{{ warning }}</text>
        <view class="create-preview__note">
          <text class="create-preview__note-title">保存后不能再增加单元</text>
          <text class="create-preview__note-text">创建时一次性确定全部单元，之后只可改楼栋名称。</text>
        </view>
      </view>
      <view class="create-preview__footer">
        <AppButton variant="secondary" :block="false" :disabled="submitting" @click="emit('back')">返回修改</AppButton>
        <AppButton :block="false" :loading="submitting" :disabled="submitting" @click="emit('confirm')">确认创建</AppButton>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.create-preview {
  position: fixed;
  z-index: 1100;
  inset: 0;
}

.create-preview__backdrop {
  position: absolute;
  inset: 0;
  background: rgba(35, 25, 22, 0.48);
}

.create-preview__panel {
  position: absolute;
  bottom: calc(24rpx + constant(safe-area-inset-bottom));
  bottom: calc(24rpx + env(safe-area-inset-bottom));
  left: 24rpx;
  display: flex;
  width: calc(100% - 48rpx);
  max-height: 78vh;
  max-height: 78dvh;
  box-sizing: border-box;
  flex-direction: column;
  overflow: hidden;
  background: #fff;
  border-radius: 30rpx;
  box-shadow: 0 16rpx 60rpx rgba(35, 25, 22, 0.22);
}

.create-preview__header,
.create-preview__footer {
  display: flex;
  min-width: 0;
  flex: 0 0 auto;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
  box-sizing: border-box;
}

.create-preview__header {
  min-height: 88rpx;
  padding: 28rpx 26rpx 0;
}

.create-preview__title {
  flex: 0 0 auto;
  color: #2d2c2b;
  font-size: 36rpx;
  font-weight: 800;
}

.create-preview__subtitle {
  min-width: 0;
  flex: 1;
  overflow: hidden;
  color: $color-text-muted;
  font-size: 22rpx;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.create-preview__body {
  min-width: 0;
  padding: 24rpx 26rpx 12rpx;
  box-sizing: border-box;
}

.create-preview__stats {
  display: flex;
  min-width: 0;
  gap: 12rpx;
}

.create-preview__stat {
  display: flex;
  min-width: 0;
  padding: 20rpx 16rpx;
  flex: 1 1 0;
  flex-direction: column;
  gap: 6rpx;
  background: $color-warm-background;
  border: 2rpx solid $color-border-subtle;
  border-radius: 20rpx;
  box-sizing: border-box;
}

.create-preview__stat-label,
.create-preview__key,
.create-preview__hint {
  color: $color-text-muted;
  font-size: 22rpx;
}

.create-preview__stat-value {
  color: $color-text-primary;
  font-size: 36rpx;
  font-weight: 800;
  line-height: 1.15;
  word-break: break-all;
}

.create-preview__stat-unit {
  color: $color-text-secondary;
  font-size: 22rpx;
  font-weight: 600;
}

.create-preview__rows {
  min-width: 0;
  margin-top: 8rpx;
}

.create-preview__row {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  justify-content: space-between;
  gap: 24rpx;
  padding: 18rpx 0;
  border-top: 2rpx solid $color-border-subtle;
  box-sizing: border-box;
}

.create-preview__row:first-child {
  border-top: 0;
}

.create-preview__key {
  flex: 0 0 auto;
}

.create-preview__value,
.create-preview__note-title {
  color: $color-text-primary;
  font-size: 25rpx;
  font-weight: 700;
}

.create-preview__value {
  min-width: 0;
  flex: 1;
  line-height: 1.4;
  text-align: right;
  word-break: break-all;
}

.create-preview__hint {
  display: block;
  margin-top: 16rpx;
  line-height: 1.5;
  word-break: break-all;
}

.create-preview__note {
  display: flex;
  min-width: 0;
  margin-top: 16rpx;
  padding: 20rpx 24rpx;
  box-sizing: border-box;
  flex-direction: column;
  gap: 8rpx;
  background: $color-warning-soft;
  border: 2rpx solid $color-border;
  border-left: 6rpx solid $color-warning;
  border-radius: 16rpx;
}

.create-preview__note-text {
  color: $color-text-secondary;
  font-size: 23rpx;
  line-height: 34rpx;
  word-break: break-all;
}

.create-preview__footer {
  justify-content: flex-end;
  padding: 16rpx 26rpx 30rpx;
}

.create-preview__footer :deep(.app-button) {
  flex: 0 1 auto;
  min-width: 0;
  max-width: 100%;
}

.create-preview__footer :deep(.app-button--primary) {
  color: #fff;
  background: $color-warm-accent;
  border-color: $color-warm-accent;
}
</style>
