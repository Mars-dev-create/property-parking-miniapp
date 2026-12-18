<script setup lang="ts">
withDefaults(defineProps<{ label: string }>(), { label: "返回" });

const emit = defineEmits<{ click: [] }>();
</script>

<template>
  <view
    class="page-back"
    role="button"
    :aria-label="label"
    data-testid="page-nav-header-back"
    @click="emit('click')"
  >
    <text class="page-back__glyph">‹</text>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

/* 全站统一返回键：一个细箭头，44px 触控区，颜色比正文浅一档。
   定位交给使用方，标题栏、flex 行内都能直接放。 */
.page-back {
  display: flex;
  width: $touch-min;
  min-width: $touch-min;
  height: $touch-min;
  min-height: $touch-min;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: #7a6b65;
}

.page-back__glyph {
  font-size: 52rpx;
  line-height: 1;
}
</style>
