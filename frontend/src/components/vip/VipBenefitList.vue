<script setup lang="ts">
import AppIcon from "@/components/base/AppIcon.vue";
import type { VipBenefitItem } from "@/domain/subscription/benefits";

defineProps<{ items: readonly VipBenefitItem[] }>();
</script>

<template>
  <view class="benefit-list">
    <view v-for="item in items" :key="item.title" class="benefit-row">
      <view class="benefit-check"><AppIcon name="confirm" size="sm" tone="inverse" /></view>
      <view class="benefit-copy">
        <view class="benefit-title-line">
          <text class="benefit-title">{{ item.title }}</text>
          <text v-if="item.planned" class="planned-tag">规划中</text>
        </view>
        <text class="benefit-description">{{ item.description }}</text>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.benefit-list { padding: 0 24rpx; background: $color-surface; border: 1rpx solid $color-border; border-radius: $radius-card; }
.benefit-row { display: flex; align-items: flex-start; gap: 16rpx; min-height: 116rpx; padding: 22rpx 0; border-bottom: 1rpx solid $color-border; }
.benefit-row:last-child { border-bottom: 0; }
.benefit-check { display: flex; flex: 0 0 48rpx; align-items: center; justify-content: center; width: 48rpx; height: 48rpx; margin-top: 2rpx; background: $color-vip; border-radius: 10rpx; }
.benefit-copy { flex: 1; min-width: 0; }
.benefit-title-line { display: flex; flex-wrap: wrap; align-items: center; gap: 10rpx; }
.benefit-title { font-size: 25rpx; font-weight: 720; }
.planned-tag { padding: 4rpx 8rpx; color: $color-text-tertiary; font-size: 18rpx; background: $color-surface-muted; border: 1rpx solid $color-border; border-radius: 7rpx; }
.benefit-description { display: block; margin-top: 7rpx; color: $color-text-tertiary; font-size: 21rpx; line-height: 1.5; }
</style>
