<script setup lang="ts">
import AppIcon from "@/components/base/AppIcon.vue";

export interface DetailRow {
  label: string;
  value: string;
  actionable?: boolean;
}

defineProps<{ title: string; rows: readonly DetailRow[] }>();
const emit = defineEmits<{ action: [row: DetailRow] }>();
</script>

<template>
  <view class="detail-section">
    <text class="detail-title">{{ title }}</text>
    <template v-for="row in rows" :key="row.label">
      <button
        v-if="row.actionable"
        class="detail-row detail-row--actionable"
        @click="emit('action', row)"
      >
        <text class="detail-label">{{ row.label }}</text>
        <view class="detail-value-wrap">
          <text class="detail-value">{{ row.value }}</text>
          <AppIcon name="chevron-right" size="sm" tone="tertiary" />
        </view>
      </button>
      <view v-else class="detail-row detail-row--readonly">
        <text class="detail-label">{{ row.label }}</text>
        <view class="detail-value-wrap">
          <text class="detail-value">{{ row.value }}</text>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.detail-section { margin-top: 18rpx; padding: 0 24rpx; background: $color-surface; border-radius: $radius-card; }
.detail-title { display: block; padding: 24rpx 0 10rpx; color: $color-text-secondary; font-size: 23rpx; font-weight: 700; }
.detail-row { display: flex; align-items: center; justify-content: space-between; gap: 28rpx; min-height: 88rpx; margin: 0; padding: 0; text-align: left; line-height: 1.45; background: transparent; border-bottom: 1rpx solid $color-border; border-radius: 0; }
.detail-row:last-child { border-bottom: 0; }
.detail-row--actionable:active { opacity: 0.72; }
.detail-label { flex: 0 0 auto; color: $color-text-tertiary; font-size: 24rpx; }
.detail-value-wrap { display: flex; align-items: center; justify-content: flex-end; gap: 4rpx; min-width: 0; }
.detail-value { color: $color-text-primary; font-size: 24rpx; font-weight: 600; text-align: right; }
</style>
