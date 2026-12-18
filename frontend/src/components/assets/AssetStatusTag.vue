<script setup lang="ts">
import { computed } from "vue";

type Tone = "blue" | "green" | "orange" | "red" | "gray";

const props = defineProps<{
  label: string;
  tone?: Tone;
}>();

const className = computed(() => `status-tag status-tag--${props.tone ?? "gray"}`);
</script>

<template>
  <text :class="className">{{ label }}</text>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

// v2.1.0 StatusChip：高 21px(42rpx)、圆角 999、左右内边距 10px(20rpx)、文字 11px/600。
.status-tag {
  display: inline-flex;
  align-items: center;
  min-height: 42rpx;
  padding: 2rpx 20rpx;
  font-size: 22rpx;
  font-weight: 600;
  line-height: 1.4;
  border-radius: 999rpx;
}

.status-tag--blue { color: $color-info; background: $color-info-soft; }
.status-tag--green { color: $color-success; background: $color-success-soft; }
.status-tag--orange { color: $color-warning; background: $color-warning-soft; }
.status-tag--red { color: $color-danger; background: $color-danger-soft; }
.status-tag--gray { color: $color-text-secondary; background: $color-surface-warm; }
</style>
