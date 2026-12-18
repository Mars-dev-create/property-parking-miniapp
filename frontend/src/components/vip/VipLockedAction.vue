<script setup lang="ts">
import AppIcon from "@/components/base/AppIcon.vue";

defineProps<{
  label: string;
  description?: string;
  disabled?: boolean;
}>();
const emit = defineEmits<{ click: [] }>();
</script>

<template>
  <button class="locked-action" :disabled="disabled === true" @click="emit('click')">
    <view class="locked-icon"><AppIcon name="lock" size="sm" tone="inverse" /></view>
    <view class="locked-copy">
      <text class="locked-label">{{ label }}</text>
      <text v-if="description" class="locked-description">{{ description }}</text>
    </view>
    <AppIcon name="chevron-right" size="sm" tone="tertiary" />
  </button>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.locked-action { display: flex; align-items: center; gap: 14rpx; width: 100%; min-height: $control-hit-min; margin: 0; padding: 14rpx 18rpx; text-align: left; line-height: 1.4; background: $color-vip-soft; border: 1rpx solid #ead19a; border-radius: $radius-control; }
.locked-icon { display: flex; flex: 0 0 44rpx; align-items: center; justify-content: center; width: 44rpx; height: 44rpx; background: $color-vip; border-radius: 9rpx; }
.locked-copy { flex: 1; min-width: 0; }
.locked-label { display: block; color: $color-vip-strong; font-size: 23rpx; font-weight: 720; }
.locked-description { display: block; margin-top: 4rpx; color: $color-text-tertiary; font-size: 19rpx; }
</style>
