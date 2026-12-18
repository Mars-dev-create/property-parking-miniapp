<script setup lang="ts" generic="T extends string">
export interface FilterOption<TValue extends string> {
  label: string;
  value: TValue | null;
  count?: number;
}

defineProps<{
  modelValue: T | null;
  options: readonly FilterOption<T>[];
}>();

const emit = defineEmits<{
  "update:modelValue": [value: T | null];
}>();

// 6px 太敏感：真机点按常有 6~10px 抖动，会被误判成拖动后把这次点击吞掉（表现为「点了没反应」）
const DRAG_THRESHOLD_PX = 12;
let touchStartX: number | undefined;
let dragged = false;
let suppressClickUntil = 0;

interface TouchLike {
  clientX?: number;
}

function firstTouchClientX(event: Event): number | undefined {
  const touches = (event as TouchEvent).touches as unknown as {
    item?: (index: number) => TouchLike | null;
    0?: TouchLike;
  };
  const touch = touches.item?.(0) ?? touches[0];
  return Number.isFinite(touch?.clientX) ? touch?.clientX : undefined;
}

function onTouchStart(event: Event): void {
  touchStartX = firstTouchClientX(event);
  dragged = false;
}

function onTouchMove(event: Event): void {
  const currentX = firstTouchClientX(event);
  if (touchStartX === undefined || currentX === undefined) return;
  if (Math.abs(currentX - touchStartX) >= DRAG_THRESHOLD_PX) dragged = true;
}

function onTouchEnd(): void {
  if (dragged) suppressClickUntil = Date.now() + 150;
  touchStartX = undefined;
  dragged = false;
}

function selectOption(value: T | null): void {
  if (Date.now() < suppressClickUntil) return;
  emit("update:modelValue", value);
}
</script>

<template>
  <scroll-view class="chip-scroll" scroll-x :show-scrollbar="false">
    <view class="chip-row">
      <button
        v-for="option in options"
        :key="option.label"
        :class="['chip', { 'chip--active': modelValue === option.value }]"
        @touchstart="onTouchStart"
        @touchmove="onTouchMove"
        @touchend="onTouchEnd"
        @touchcancel="onTouchEnd"
        @click="selectOption(option.value)"
      >
        {{ option.label }}<text v-if="option.count !== undefined" class="chip-count">{{ option.count }}</text>
      </button>
    </view>
  </scroll-view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

// v2.1.0 筛选胶囊：高 32px(64rpx)；active 橙底白字 12px/700；
// inactive 白底描边 #8b6d64、文字 12px/700；数量 12px/400 弱化。
.chip-scroll { width: 100%; margin: 0 0 12rpx; white-space: nowrap; }
.chip-row { display: inline-flex; gap: 14rpx; min-width: 100%; padding-bottom: 4rpx; }
.chip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  min-height: $touch-min;
  margin: 0;
  padding: 0 26rpx;
  color: $color-text-muted;
  font-size: 24rpx;
  font-weight: 700;
  line-height: 1;
  background: $color-surface;
  border: 2rpx solid $color-text-muted;
  border-radius: $radius-pill;
}
.chip-count { margin-left: 6rpx; color: $color-text-secondary; font-size: 24rpx; font-weight: 400; }
.chip--active { color: #ffffff; background: $color-primary; border-color: $color-primary; }
.chip--active .chip-count { color: rgba(255, 255, 255, 0.85); }
</style>