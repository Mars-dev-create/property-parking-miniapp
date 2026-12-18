<script setup lang="ts">
/**
 * 「我的」子页统一的段容器：段标题 + 右侧一句说明 + 一张分组卡。
 * 之前每个子页各写一套 section/group 样式，行高与圆角都不一致，进二级页像换了个产品。
 */
withDefaults(
  defineProps<{
    title?: string;
    hint?: string;
    testId?: string;
  }>(),
  {
    title: "",
    hint: "",
    testId: "",
  },
);
</script>

<template>
  <view class="group-section" :data-testid="testId">
    <view v-if="title" class="group-section__head">
      <text class="group-section__title">{{ title }}</text>
      <text v-if="hint" class="group-section__hint">{{ hint }}</text>
    </view>
    <view class="group-section__card">
      <slot />
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.group-section { margin-top: $spacing-2; }
.group-section__head { display: flex; padding: 0 4rpx 12rpx; align-items: baseline; justify-content: space-between; gap: $spacing-1; }
.group-section__title { color: $color-text-primary; font-size: $font-small; font-weight: 800; }
.group-section__hint { color: $color-text-muted; font-size: $font-caption; }
.group-section__card { overflow: hidden; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-card; }
</style>
