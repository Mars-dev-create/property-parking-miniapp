<script setup lang="ts">
/**
 * 页面底部常驻动作条：主操作放在拇指区，随页面滚动始终可见。
 * 默认插槽放按钮；`form` 插槽放展开后的表单（在按钮上方，像一张贴底的面板）。
 */
// 组件有两个根节点，属性不会自动落到动作条上；而且 uni-app 小程序编译不支持
// v-bind="$attrs"，所以测试标识用显式 prop 传进来。
defineOptions({ inheritAttrs: false });

withDefaults(defineProps<{ testId?: string }>(), { testId: "" });
</script>

<template>
  <!-- 占位：避免固定条盖住页面最后一段内容 -->
  <view class="page-action-spacer" />
  <view class="page-action" :data-testid="testId">
    <view v-if="$slots.form" class="page-action__form">
      <slot name="form" />
    </view>
    <view class="page-action__inner">
      <slot />
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.page-action-spacer {
  height: calc(74px + constant(safe-area-inset-bottom));
  height: calc(74px + env(safe-area-inset-bottom));
}

.page-action {
  position: fixed;
  z-index: 20;
  right: 0;
  bottom: 0;
  left: 0;
  padding: $spacing-1-5 $spacing-2 calc($spacing-1-5 + constant(safe-area-inset-bottom));
  padding: $spacing-1-5 $spacing-2 calc($spacing-1-5 + env(safe-area-inset-bottom));
  background: $color-background;
  border-top: 2rpx solid $color-border;
  box-shadow: 0 -12rpx 32rpx rgba(20, 33, 61, 0.06);
}

.page-action__form {
  display: flex;
  width: 100%;
  max-width: $page-max-width;
  margin: 0 auto $spacing-1-5;
  flex-direction: column;
  gap: $spacing-1-5;
}

.page-action__inner {
  display: flex;
  width: 100%;
  max-width: $page-max-width;
  margin: 0 auto;
  align-items: center;
  gap: $spacing-1-5;
}

/* 动作条里的按钮等分宽度。
   只用类选择器：微信自定义组件 WXSS 里标签选择器（如 button）会被整条丢弃，
   之前写成 :deep(button) 时小程序里按钮根本不撑满。 */
.page-action__inner :deep(.app-button) {
  flex: 1 1 0;
  min-width: 0;
}

/* 动作条按钮里的图标与文案要留出间距，AppButton 自身不设 gap */
.page-action__inner :deep(.app-button) {
  gap: $spacing-half;
}
</style>
