<script setup lang="ts">
withDefaults(
  defineProps<{
    summary: string;
    label?: string;
    clearLabel?: string;
  }>(),
  {
    label: "筛选已生效",
    clearLabel: "清除",
  },
);

const emit = defineEmits<{ clear: [] }>();
</script>

<template>
  <view v-if="summary" class="filter-status" role="status">
    <text class="filter-status__label">{{ label }}</text>
    <text class="filter-status__text">{{ summary }}</text>
    <button
      class="filter-status__clear"
      :aria-label="`${clearLabel}筛选`"
      @click="emit('clear')"
    >{{ clearLabel }}</button>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.filter-status {
  display: flex;
  min-height: $touch-min;
  padding: 0 $spacing-1-5;
  align-items: center;
  gap: $spacing-1;
  background: $color-primary-soft;
  border: 1rpx solid $color-primary-border;
  border-radius: $radius-control;
}

.filter-status__label {
  flex: 0 0 auto;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
}

.filter-status__text {
  min-width: 0;
  flex: 1 1 auto;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: $color-text-secondary;
  font-size: $font-caption;
}

.filter-status__clear {
  min-height: $touch-min;
  padding: 0 $spacing-1;
  flex: 0 0 auto;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
  background: transparent;
}
</style>
