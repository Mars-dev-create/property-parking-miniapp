<script setup lang="ts">
import AppIcon from "@/components/base/AppIcon.vue";

export interface ParkingMapPublishPreviewSummary {
  elementCount: number;
  parkingCount: number;
  boundCount: number;
  sceneLabel: string;
  calibrated: boolean;
  currentVersion: number;
  nextVersion: number;
  errors: string[];
  warnings: string[];
}

const props = defineProps<{
  summary: ParkingMapPublishPreviewSummary;
  publishing: boolean;
}>();

const emit = defineEmits<{
  cancel: [];
  confirm: [];
}>();
</script>

<template>
  <view class="publish-panel">
    <view class="publish-heading">
      <view>
        <text class="publish-title">发布预览</text>
        <text class="publish-subtitle">v{{ props.summary.currentVersion || '-' }} → v{{ props.summary.nextVersion }}</text>
      </view>
      <button class="close-button" @click="emit('cancel')">取消</button>
    </view>

    <view class="publish-summary">
      <view><text>地图场景</text><text>{{ props.summary.sceneLabel }}</text></view>
      <view><text>米制校准</text><text>{{ props.summary.calibrated ? '已校准' : '示意图' }}</text></view>
      <view><text>全部图元</text><text>{{ props.summary.elementCount }}</text></view>
      <view><text>车位图元</text><text>{{ props.summary.parkingCount }}</text></view>
      <view><text>已绑定车位</text><text>{{ props.summary.boundCount }}</text></view>
      <view><text>目标版本</text><text>v{{ props.summary.nextVersion }}</text></view>
    </view>

    <view v-if="props.summary.errors.length" class="issue-group issue-group--error">
      <view class="issue-heading"><AppIcon name="status" size="sm" tone="danger" /><text>必须处理</text></view>
      <text v-for="issue in props.summary.errors" :key="issue" class="issue-item">{{ issue }}</text>
    </view>
    <view v-if="props.summary.warnings.length" class="issue-group issue-group--warning">
      <view class="issue-heading"><AppIcon name="info" size="sm" tone="primary" /><text>发布警告</text></view>
      <text v-for="issue in props.summary.warnings" :key="issue" class="issue-item">{{ issue }}</text>
    </view>
    <view v-if="!props.summary.errors.length && !props.summary.warnings.length" class="ready-state">
      <AppIcon name="confirm" size="md" tone="primary" />
      <text>服务端校验通过，可以发布当前草稿。</text>
    </view>

    <button
      class="publish-action"
      :disabled="props.publishing || props.summary.errors.length > 0"
      @click="emit('confirm')"
    >
      {{ props.publishing ? '正在发布' : `确认发布 v${props.summary.nextVersion}` }}
    </button>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.publish-panel { margin-top: 14rpx; padding: 20rpx; background: $color-surface; border: 1rpx solid $color-border; border-radius: $radius-card; }
.publish-heading, .issue-heading, .ready-state { display: flex; align-items: center; }
.publish-heading { justify-content: space-between; gap: 16rpx; }
.publish-title, .publish-subtitle, .issue-item { display: block; }
.publish-title { font-size: 27rpx; font-weight: 760; }
.publish-subtitle { margin-top: 4rpx; color: $color-text-tertiary; font-size: 19rpx; }
.close-button { min-width: $control-hit-min; min-height: $control-hit-min; margin: 0; padding: 0 12rpx; color: $color-text-secondary; font-size: 20rpx; line-height: $control-hit-min; background: transparent; }
.publish-summary { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10rpx; margin-top: 16rpx; }
.publish-summary view { display: flex; min-height: 70rpx; padding: 8rpx 12rpx; align-items: center; justify-content: space-between; gap: 8rpx; background: $color-surface-muted; border-radius: $radius-control; }
.publish-summary text:first-child { color: $color-text-tertiary; font-size: 19rpx; }
.publish-summary text:last-child { color: $color-text-primary; font-size: 21rpx; font-weight: 700; }
.issue-group { margin-top: 14rpx; padding: 14rpx; border-radius: $radius-control; }
.issue-group--error { background: #fff0f1; border: 1rpx solid #f3bec2; }
.issue-group--warning { background: #fff8e8; border: 1rpx solid #ecd69e; }
.issue-heading { gap: 8rpx; font-size: 21rpx; font-weight: 750; }
.issue-item { margin-top: 8rpx; color: $color-text-secondary; font-size: 19rpx; line-height: 1.55; }
.ready-state { min-height: 72rpx; margin-top: 14rpx; padding: 0 14rpx; gap: 10rpx; color: $color-text-secondary; font-size: 20rpx; background: $color-primary-soft; border-radius: $radius-control; }
.publish-action { width: 100%; min-height: $control-hit-min; margin: 16rpx 0 0; color: #ffffff; font-size: 22rpx; font-weight: 750; line-height: $control-hit-min; background: $color-primary; border-radius: $radius-control; }
.publish-action[disabled] { opacity: .45; }
</style>
