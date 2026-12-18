<script setup lang="ts">
import AppIcon from "@/components/base/AppIcon.vue";
import type { AppIconName } from "@/components/base/icon";

/**
 * 分组卡里的一行：固定列宽（图标列 / 主文案+副文案 / 右侧值 / 箭头）。
 * 右侧还能塞自定义内容（开关、状态胶囊）——用 trailing 插槽。
 */
withDefaults(
  defineProps<{
    title: string;
    icon?: AppIconName;
    sub?: string;
    value?: string;
    chevron?: boolean;
    /** 可点行才挂 role=button 与点击态；纯展示行不挂，避免"看着能点其实不能点"。 */
    interactive?: boolean;
    testId?: string;
  }>(),
  {
    sub: "",
    value: "",
    chevron: false,
    interactive: false,
    testId: "",
  },
);

const emit = defineEmits<{ click: [] }>();
</script>

<template>
  <view
    class="group-row"
    :class="{ 'group-row--interactive': interactive }"
    :role="interactive ? 'button' : 'none'"
    :data-testid="testId"
    @click="interactive ? emit('click') : undefined"
  >
    <view v-if="icon" class="group-row__icon">
      <AppIcon :name="icon" tone="primary" :size="22" decorative />
    </view>
    <view class="group-row__copy">
      <text class="group-row__title">{{ title }}</text>
      <text v-if="sub" class="group-row__sub">{{ sub }}</text>
    </view>
    <text v-if="value" class="group-row__value">{{ value }}</text>
    <slot name="trailing" />
    <AppIcon v-if="chevron" class="group-row__chev" name="arrow-right" tone="muted" :size="17" decorative />
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.group-row { display: flex; min-height: 108rpx; padding: 22rpx 28rpx; align-items: center; gap: $spacing-1-5; }
.group-row + .group-row { border-top: 2rpx solid $color-border-subtle; }
.group-row--interactive:active { background: $color-surface-subtle; }
.group-row__icon { display: flex; width: 60rpx; height: 60rpx; flex: 0 0 auto; align-items: center; justify-content: center; background: $color-primary-soft; border-radius: $radius-md; }
.group-row__copy { display: flex; min-width: 0; flex: 1 1 auto; flex-direction: column; gap: 4rpx; }
.group-row__title { color: $color-text-primary; font-size: $font-body; font-weight: 700; line-height: 40rpx; }
.group-row__sub { color: $color-text-muted; font-size: $font-caption; line-height: 32rpx; }
.group-row__value { flex: 0 0 auto; color: $color-text-muted; font-size: $font-small; }
.group-row__chev { flex: 0 0 auto; }
</style>
