<script setup lang="ts">
export interface SummaryItem {
  label: string;
  value: number;
  total: number;
  display?: "ratio" | "count";
  rateLabel?: string;
  percent?: number;
  unit?: string;
  tone?: "default" | "blue" | "green" | "orange" | "red";
}

defineProps<{ items: readonly SummaryItem[] }>();

function clampPercent(value: number): number {
  return Math.min(Math.max(Number(value) || 0, 0), 100);
}
</script>

<template>
  <view class="summary-strip" :style="{ gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))` }">
    <view
      v-for="item in items"
      :key="item.label"
      class="summary-item"
      :class="{ 'summary-item--count': item.display === 'count' }"
    >
      <view class="summary-head">
        <text class="summary-label">{{ item.label }}</text>
        <text
          v-if="item.display !== 'count'"
          class="summary-percent"
          :class="{ 'summary-percent--zero': Number(item.percent ?? 0) === 0 }"
        >
          {{ Number(item.percent ?? 0).toFixed(1) }}%
        </text>
      </view>
      <view class="summary-meta">
        <text v-if="item.display === 'count'" class="summary-count">
          {{ item.value }}{{ item.unit ?? "个" }}
        </text>
        <template v-else>
          <text class="summary-count">{{ item.value }}/{{ item.total }}{{ item.unit ?? "个" }}</text>
          <text class="summary-rate">{{ item.rateLabel }}</text>
        </template>
      </view>
      <view v-if="item.display !== 'count'" class="summary-track" aria-hidden="true">
        <view
          class="summary-track__fill"
          :class="`summary-track__fill--${item.tone ?? 'default'}`"
          :style="{ width: `${clampPercent(item.percent ?? 0)}%` }"
        />
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

// v2.1.0 KpiCard：白底圆角卡片，标签/百分比在上，数量/比率在下，底部进度条。
.summary-strip {
  display: grid;
  overflow: hidden;
  margin-bottom: 16rpx;
  background: $color-surface;
  border-radius: $radius-card-v2;
  box-shadow: $shadow-card-soft;
}

.summary-item {
  display: flex;
  min-width: 0;
  padding: 24rpx 14rpx 22rpx;
  flex-direction: column;
  gap: 6rpx;
}

.summary-item--count {
  justify-content: center;
}

.summary-item + .summary-item { border-left: 2rpx solid $color-border-subtle; }

.summary-head,
.summary-meta {
  display: flex;
  min-width: 0;
  align-items: baseline;
  justify-content: space-between;
  gap: 4rpx;
}

.summary-label {
  overflow: hidden;
  color: $color-text-secondary;
  font-size: 22rpx;
  font-weight: 600;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.summary-percent {
  flex: 0 0 auto;
  color: $color-text-muted;
  font-size: 20rpx;
  font-variant-numeric: tabular-nums;
  line-height: 1.3;
  white-space: nowrap;
}

.summary-count {
  color: $color-text-primary;
  font-size: 28rpx;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
  white-space: nowrap;
}

.summary-rate {
  overflow: hidden;
  flex: 0 1 auto;
  color: $color-text-muted;
  font-size: 19rpx;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.summary-track {
  width: 100%;
  height: 8rpx;
  margin-top: 6rpx;
  overflow: hidden;
  background: $color-border-subtle;
  border-radius: 999rpx;
}

.summary-track__fill {
  height: 100%;
  background: $color-primary;
  border-radius: inherit;
  transition: width 0.2s ease;
}

.summary-track__fill--blue { background: $color-info; }
.summary-track__fill--green { background: $color-success; }
.summary-track__fill--orange { background: $color-warning; }
.summary-track__fill--red { background: $color-danger; }

@media screen and (max-width: 359px) {
  .summary-item { padding: 20rpx 10rpx; }
  .summary-meta { flex-direction: column; align-items: flex-start; gap: 0; }
  .summary-rate { font-size: 18rpx; }
}
</style>
