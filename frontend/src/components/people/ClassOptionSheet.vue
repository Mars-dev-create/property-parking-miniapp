<script lang="ts">
export type ClassOption = {
  value: string | number;
  label: string;
  description?: string;
  color?: string;
};
</script>

<script setup lang="ts">
const props = defineProps<{
  title: string;
  /** dot 用于客户性质分档，badge 用于客户类型的 A–D 字母块。 */
  mark: "dot" | "badge";
  options: ReadonlyArray<ClassOption>;
  selected: string | number | null;
}>();

const emit = defineEmits<{
  (event: "select", value: string | number): void;
  (event: "close"): void;
}>();

function isSelected(option: ClassOption): boolean {
  return props.selected !== null && String(props.selected) === String(option.value);
}
</script>

<template>
  <view class="class-option-sheet">
    <view class="class-option-sheet__backdrop" @click="emit('close')" />
    <view class="class-option-sheet__panel">
      <view class="class-option-sheet__header">
        <text class="class-option-sheet__title">{{ title }}</text>
        <text
          class="class-option-sheet__close"
          role="button"
          aria-label="关闭选择"
          @click="emit('close')"
        >×</text>
      </view>
      <view
        v-for="option in options"
        :key="String(option.value)"
        class="class-option-sheet__option"
        data-testid="class-option"
        :class="{ 'class-option-sheet__option--selected': isSelected(option) }"
        role="button"
        :aria-label="option.label"
        @click="emit('select', option.value)"
      >
        <view
          class="class-option-sheet__mark"
          :class="mark === 'badge' ? 'class-option-sheet__mark--badge' : 'class-option-sheet__mark--dot'"
          :style="{ background: option.color }"
        >{{ mark === "badge" ? option.value : "" }}</view>
        <view class="class-option-sheet__copy">
          <text class="class-option-sheet__option-title">{{ option.label }}</text>
          <text class="class-option-sheet__option-desc">{{ option.description }}</text>
        </view>
        <text
          v-if="isSelected(option)"
          class="class-option-sheet__check"
          aria-hidden="true"
        >✓</text>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.class-option-sheet { position: fixed; z-index: 1100; top: 0; right: 0; bottom: 0; left: 0; }
.class-option-sheet__backdrop { position: absolute; top: 0; right: 0; bottom: 0; left: 0; background: rgba(45, 24, 18, 0.42); }
.class-option-sheet__panel {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  max-height: 70vh;
  padding: 24rpx 24rpx calc(34rpx + env(safe-area-inset-bottom));
  overflow-y: auto;
  background: #fffaf7;
  border-radius: 24rpx 24rpx 0 0;
}
.class-option-sheet__header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 18rpx; color: #351b16; font-size: 30rpx; font-weight: 800; }
.class-option-sheet__close { display: flex; min-width: 88rpx; min-height: 88rpx; padding: 4rpx 12rpx; align-items: center; justify-content: center; color: #9c7d73; font-size: 40rpx; line-height: 1; }
.class-option-sheet__option { display: flex; align-items: flex-start; gap: 16rpx; margin-bottom: 12rpx; padding: 20rpx 16rpx; background: #fff; border: 2rpx solid #f2e3de; border-radius: 18rpx; }
.class-option-sheet__option--selected { background: #eef6fb; border-color: #8ebfd6; }
.class-option-sheet__mark--dot { width: 16rpx; height: 16rpx; margin-top: 12rpx; border-radius: 50%; }
.class-option-sheet__mark--badge { display: flex; width: 40rpx; height: 40rpx; margin-top: 4rpx; align-items: center; justify-content: center; border-radius: 10rpx; color: #fff; font-size: 22rpx; font-weight: 800; }
.class-option-sheet__copy { display: flex; min-width: 0; flex: 1 1 auto; flex-direction: column; gap: 6rpx; }
.class-option-sheet__option-title { color: #111827; font-size: 28rpx; font-weight: 700; line-height: 1.3; }
.class-option-sheet__option-desc { color: #6b7280; font-size: 22rpx; line-height: 1.45; }
.class-option-sheet__check { flex: 0 0 auto; width: 36rpx; height: 36rpx; margin-top: 4rpx; color: #fff; font-size: 22rpx; font-weight: 800; line-height: 36rpx; text-align: center; background: #2f71bf; border-radius: 50%; }
</style>
