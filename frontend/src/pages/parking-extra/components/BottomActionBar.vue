<script setup lang="ts">
export interface BottomAction {
  label: string;
  type: "primary" | "secondary" | "danger";
  disabled?: boolean;
  loading?: boolean;
}

defineProps<{ actions: readonly BottomAction[] }>();
const emit = defineEmits<{ action: [index: number] }>();
</script>

<template>
  <view class="bottom-bar">
    <button
      v-for="(action, index) in actions"
      :key="action.label"
      :class="['bottom-button', `bottom-button--${action.type}`]"
      :disabled="action.disabled === true"
      :loading="action.loading === true"
      @click="emit('action', index)"
    >
      {{ action.label }}
    </button>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.bottom-bar { position: fixed; z-index: 10; right: 0; bottom: 0; left: 0; display: flex; gap: 16rpx; padding: 18rpx 28rpx; padding-bottom: calc(18rpx + constant(safe-area-inset-bottom)); padding-bottom: calc(18rpx + env(safe-area-inset-bottom)); background: $color-surface; border-top: 1rpx solid $color-border; }
.bottom-button { flex: 1; min-height: 88rpx; margin: 0; font-size: 27rpx; font-weight: 700; line-height: 88rpx; border-radius: $radius-control; }
.bottom-button--primary { color: #ffffff; background: $color-primary; }
.bottom-button--secondary { color: $color-primary; background: $color-surface; border: 1rpx solid $color-primary-border; }
.bottom-button--danger { color: #ffffff; background: $color-danger; }
.bottom-button[disabled] { opacity: 0.45; }
@media (min-width: 750px) { .bottom-bar { left: 50%; width: 100%; max-width: 750px; transform: translateX(-50%); } }
</style>
