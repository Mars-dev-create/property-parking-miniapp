<script setup lang="ts">
export type AppNoticeTone = "info" | "success" | "warning" | "error";

withDefaults(
  defineProps<{
    tone?: AppNoticeTone;
    title: string;
    description?: string;
  }>(),
  {
    tone: "info",
    description: "",
  },
);
</script>

<template>
  <view class="app-notice" :class="`app-notice--${tone}`" role="alert">
    <text class="app-notice__title">{{ title }}</text>
    <text v-if="description" class="app-notice__description">
      {{ description }}
    </text>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.app-notice {
  display: flex;
  width: 100%;
  padding: $spacing-1-5 $spacing-2;
  flex-direction: column;
  gap: $spacing-half;
  border: 2rpx solid currentColor;
  border-radius: $radius-control;
}

.app-notice__title {
  font-size: $font-small;
  font-weight: 700;
  line-height: 38rpx;
}

.app-notice__description {
  font-size: $font-small;
  line-height: 38rpx;
}

.app-notice--info {
  color: $color-info;
  background: $color-info-soft;
}

.app-notice--success {
  color: $color-success;
  background: $color-success-soft;
}

.app-notice--warning {
  color: $color-warning;
  background: $color-warning-soft;
}

.app-notice--error {
  color: $color-error;
  background: $color-error-soft;
}
</style>
