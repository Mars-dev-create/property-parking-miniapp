<script setup lang="ts">
import { computed } from "vue";

export type AppButtonVariant = "primary" | "secondary" | "ghost" | "danger";

const props = withDefaults(
  defineProps<{
    variant?: AppButtonVariant;
    loading?: boolean;
    disabled?: boolean;
    block?: boolean;
  }>(),
  {
    variant: "primary",
    loading: false,
    disabled: false,
    block: true,
  },
);

const emit = defineEmits<{
  click: [event: unknown];
}>();

const isDisabled = computed(() => props.disabled || props.loading);

function handleClick(event: unknown) {
  if (!isDisabled.value) {
    emit("click", event);
  }
}
</script>

<template>
  <button
    class="app-button"
    :class="[
      `app-button--${variant}`,
      {
        'app-button--block': block,
        'app-button--disabled': isDisabled,
        'app-button--pressable': !isDisabled,
      },
    ]"
    :disabled="isDisabled"
    :loading="loading"
    @click="handleClick"
  >
    <slot />
  </button>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.app-button {
  display: flex;
  min-width: $touch-min;
  min-height: 44px;
  margin: 0;
  padding: 0 $spacing-2;
  align-items: center;
  justify-content: center;
  font-size: $font-body-large;
  font-weight: 700;
  line-height: 44rpx;
  border: 2rpx solid transparent;
  border-radius: $radius-control;
  cursor: pointer;
  transition:
    color $transition-fast,
    background-color $transition-fast,
    border-color $transition-fast,
    opacity $transition-fast;
}

.app-button--block {
  width: 100%;
}

.app-button--primary {
  color: $color-text-inverse;
  background: $color-primary;
}

.app-button--primary.app-button--pressable:hover {
  background: $color-primary-hover;
}

.app-button--secondary {
  color: $color-primary-text;
  background: $color-surface;
  border-color: $color-primary;
}

.app-button--ghost {
  color: $color-primary-text;
  background: transparent;
}

.app-button--danger {
  color: $color-text-inverse;
  background: $color-error;
}

.app-button--disabled {
  color: $color-text-muted;
  cursor: default;
  background: $color-surface-subtle;
  border-color: $color-border;
}

.app-button--pressable:active {
  transform: translateY(1rpx);
  opacity: 0.86;
}

.app-button:focus-visible {
  outline: none;
  box-shadow: $shadow-focus;
}

@media (max-width: 600px) {
  .app-button {
    min-height: $touch-min;
  }
}

@media (prefers-reduced-motion: reduce) {
  .app-button {
    transition: none;
  }
}
</style>
