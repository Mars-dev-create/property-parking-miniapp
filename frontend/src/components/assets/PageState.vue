<script setup lang="ts">
import AppIcon from "@/components/base/AppIcon.vue";
import type { AppIconName } from "@/components/base/app-icon";

defineProps<{
  icon: AppIconName;
  title: string;
  description: string;
  actionLabel?: string | undefined;
  tone?: "blue" | "red" | "gray";
}>();
const emit = defineEmits<{ action: [] }>();
</script>

<template>
  <view class="page-state">
    <view :class="['state-icon', `state-icon--${tone ?? 'blue'}`]">
      <AppIcon :name="icon" size="xl" :tone="tone === 'red' ? 'danger' : 'primary'" />
    </view>
    <text class="state-title">{{ title }}</text>
    <text class="state-description">{{ description }}</text>
    <button v-if="actionLabel" class="state-action" @click="emit('action')">
      {{ actionLabel }}
    </button>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.page-state { display: flex; flex-direction: column; align-items: center; padding: 72rpx 36rpx; text-align: center; background: $color-surface; border-radius: $radius-card; }
.state-icon { display: flex; align-items: center; justify-content: center; width: 88rpx; height: 88rpx; margin-bottom: 22rpx; background: $color-primary-soft; border-radius: 50%; }
.state-icon--red { background: $color-danger-soft; }
.state-icon--gray { background: #eef0f3; }
.state-title { margin-bottom: 12rpx; font-size: 30rpx; font-weight: 700; }
.state-description { color: $color-text-tertiary; font-size: 24rpx; line-height: 1.65; }
.state-action { min-width: 240rpx; min-height: $control-hit-min; margin-top: 30rpx; color: #ffffff; font-size: 26rpx; font-weight: 700; line-height: $control-hit-min; background: $color-primary; border-radius: $radius-control; }
</style>
