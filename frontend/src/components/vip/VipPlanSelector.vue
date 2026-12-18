<script setup lang="ts">
import { formatPriceCents } from "@/domain/subscription/presentation";
import type {
  SubscriptionPlan,
  SubscriptionPlanCode,
} from "@/domain/subscription/types";

defineProps<{
  plans: readonly SubscriptionPlan[];
  modelValue: SubscriptionPlanCode;
}>();
const emit = defineEmits<{
  "update:modelValue": [value: SubscriptionPlanCode];
}>();
</script>

<template>
  <view class="plan-grid">
    <button
      v-for="plan in plans"
      :key="plan.code"
      :class="['plan-option', { 'plan-option--active': modelValue === plan.code }]"
      @click="emit('update:modelValue', plan.code)"
    >
      <text v-if="plan.badge" class="plan-badge">{{ plan.badge }}</text>
      <text class="plan-name">{{ plan.name }}</text>
      <view class="plan-price"><text class="plan-currency">¥</text><text>{{ formatPriceCents(plan.priceCents) }}</text></view>
      <text class="plan-original">¥{{ formatPriceCents(plan.originalPriceCents) }}</text>
      <text class="plan-duration">{{ plan.durationMonths }} 个自然月</text>
    </button>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.plan-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12rpx; }
.plan-option { position: relative; min-width: 0; min-height: 226rpx; margin: 0; padding: 24rpx 10rpx 18rpx; color: $color-text-primary; line-height: 1.25; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-card; }
.plan-option--active { background: $color-vip-soft; border-color: $color-vip; box-shadow: 0 8rpx 22rpx rgba(183, 121, 22, 0.12); }
.plan-badge { position: absolute; top: -2rpx; right: 8rpx; max-width: calc(100% - 16rpx); padding: 5rpx 9rpx; overflow: hidden; color: #ffffff; font-size: 17rpx; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; background: $color-vip; border-radius: 0 0 8rpx 8rpx; }
.plan-name { display: block; color: $color-text-secondary; font-size: 22rpx; font-weight: 700; }
.plan-price { display: flex; align-items: baseline; justify-content: center; margin-top: 18rpx; color: $color-vip-strong; font-size: 37rpx; font-weight: 820; }
.plan-currency { margin-right: 2rpx; font-size: 21rpx; }
.plan-original { display: block; margin-top: 4rpx; color: $color-text-tertiary; font-size: 19rpx; text-decoration: line-through; }
.plan-duration { display: block; margin-top: 13rpx; color: $color-text-secondary; font-size: 19rpx; }
</style>
