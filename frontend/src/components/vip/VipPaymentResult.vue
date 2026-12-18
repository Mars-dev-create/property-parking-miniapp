<script setup lang="ts">
import { computed } from "vue";

import AppIcon from "@/components/base/AppIcon.vue";
import { PAYMENT_RESULT_COPY } from "@/domain/subscription/presentation";
import type { PaymentSimulationResult } from "@/domain/subscription/types";

const props = defineProps<{ result: PaymentSimulationResult }>();
const copy = computed(() => PAYMENT_RESULT_COPY[props.result]);
</script>

<template>
  <view :class="['payment-result', `payment-result--${result}`]">
    <view class="result-icon">
      <AppIcon :name="result === 'success' ? 'confirm' : 'info'" size="md" tone="inverse" />
    </view>
    <view><text class="result-title">{{ copy.title }}</text><text class="result-description">{{ copy.description }}</text></view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.payment-result { display: flex; align-items: flex-start; gap: 14rpx; padding: 18rpx; background: $color-surface; border: 1rpx solid $color-border; border-radius: $radius-control; }
.payment-result--success { background: $color-success-soft; border-color: #bde8df; }
.payment-result--failed { background: $color-danger-soft; border-color: #f1c1c3; }
.result-icon { display: flex; flex: 0 0 44rpx; align-items: center; justify-content: center; width: 44rpx; height: 44rpx; background: $color-text-tertiary; border-radius: 9rpx; }
.payment-result--success .result-icon { background: $color-success; }
.payment-result--failed .result-icon { background: $color-danger; }
.result-title { display: block; font-size: 23rpx; font-weight: 720; }
.result-description { display: block; margin-top: 4rpx; color: $color-text-secondary; font-size: 20rpx; line-height: 1.5; }
</style>
