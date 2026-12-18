<script setup lang="ts">
import { computed } from "vue";
import type { TrendChartModel } from "@/services/statistics";

const props = withDefaults(
  defineProps<{
    trends: TrendChartModel;
    sourceLabels?: readonly string[];
    showSourceNote?: boolean;
  }>(),
  { showSourceNote: true },
);
const months = computed(() => Array.from({ length: 12 }, (_, index) => index + 1));
const points = computed(() => {
  const lookup = new Map(props.trends.items.map((item) => [item.month, item]));
  return months.value.map((month) => lookup.get(month) ?? { month, values: {} });
});
const maxAmount = computed(() => Math.max(1, ...points.value.flatMap((point) => props.trends.series.map((series) => Number(point.values[series.key] ?? 0)))));
function percent(value: string | undefined): number { return Math.max(0, Math.min(100, (Number(value ?? 0) / maxAmount.value) * 100)); }
function formatAmount(value: number): string { return value >= 10000 ? `${(value / 10000).toFixed(1)}万` : value.toFixed(0); }
</script>

<template>
  <view class="trend-card">
    <view class="trend-card__header"><view><text class="trend-card__title">{{ trends.title }}</text></view><text class="trend-card__unit">单位：{{ trends.title.includes('费') ? '元' : '户/间/个' }}</text></view>
    <view v-if="!trends.has_data" class="trend-card__empty">当前筛选范围暂无历史趋势数据</view>
    <view v-else class="trend-chart">
      <view class="trend-chart__gridline trend-chart__gridline--top"><text>{{ formatAmount(maxAmount) }}</text></view>
      <view class="trend-chart__gridline trend-chart__gridline--middle"><text>{{ formatAmount(maxAmount / 2) }}</text></view>
      <view class="trend-chart__gridline trend-chart__gridline--bottom"><text>0</text></view>
      <view class="trend-chart__plot"><view v-for="point in points" :key="point.month" class="trend-chart__month"><view class="trend-bar-group"><view v-for="series in trends.series" :key="series.key" class="trend-bar" :style="{ height: `${percent(point.values[series.key])}%`, background: series.color, opacity: percent(point.values[series.key]) > 0 ? 1 : 0 }" /></view></view></view>
      <view class="trend-chart__labels"><text v-for="month in months" :key="month" :class="{ 'trend-chart__label--hidden': month % 2 === 0 }">{{ month }}月</text></view>
    </view>
    <view class="trend-legend"><view v-for="series in trends.series" :key="series.key" class="trend-legend__item"><view class="trend-legend__dot" :style="{ background: series.color }" /><text>{{ series.label }}</text></view><text v-if="props.showSourceNote && trends.scope_note" class="trend-legend__source">{{ trends.scope_note }}</text><text v-if="props.showSourceNote && sourceLabels?.length" class="trend-legend__source">{{ sourceLabels.join(' · ') }}</text></view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.trend-card { padding: 28rpx; background: $color-surface; border: 1rpx solid $color-border; border-radius: $radius-card; }
.trend-card__header, .trend-legend, .trend-legend__item { display: flex; align-items: center; }
.trend-card__header { justify-content: space-between; }
.trend-card__title { display: block; color: $color-text-primary; font-size: 30rpx; font-weight: 650; }
.trend-card__unit, .trend-legend__source { color: $color-text-muted; font-size: 22rpx; }
.trend-card__empty { padding: 72rpx 20rpx; color: $color-text-muted; font-size: 25rpx; text-align: center; }
.trend-chart { position: relative; height: 308rpx; margin-top: 28rpx; padding: 12rpx 0 40rpx 50rpx; }
.trend-chart__gridline { position: absolute; right: 0; left: 50rpx; border-top: 1rpx dashed $color-border; }
.trend-chart__gridline text { position: absolute; top: -13rpx; left: -46rpx; color: $color-text-muted; font-size: 18rpx; }
.trend-chart__gridline--top { top: 12rpx; }.trend-chart__gridline--middle { top: 132rpx; }.trend-chart__gridline--bottom { bottom: 40rpx; border-top-style: solid; }
.trend-chart__plot { position: relative; z-index: 1; display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); height: 100%; }
.trend-chart__month, .trend-bar-group { display: flex; height: 100%; align-items: flex-end; }.trend-chart__month { justify-content: center; }.trend-bar-group { gap: 3rpx; justify-content: center; width: 100%; }.trend-bar { width: 11rpx; border-radius: 4rpx 4rpx 0 0; }
.trend-chart__labels { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); margin-top: 12rpx; color: $color-text-muted; font-size: 18rpx; text-align: center; }.trend-chart__label--hidden { visibility: hidden; }
.trend-legend { flex-wrap: wrap; gap: 16rpx 26rpx; margin-top: 4rpx; }.trend-legend__item { gap: 8rpx; color: $color-text-secondary; font-size: 22rpx; }.trend-legend__dot { width: 14rpx; height: 14rpx; border-radius: 50%; }.trend-legend__source { flex-basis: 100%; }
</style>
