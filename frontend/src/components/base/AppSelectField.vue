<script setup lang="ts">
import { computed } from "vue";

import AppIcon from "@/components/base/AppIcon.vue";

export type AppSelectOption = {
  value: string;
  label: string;
};

const props = withDefaults(
  defineProps<{
    modelValue: string;
    label: string;
    options: readonly AppSelectOption[];
    help?: string;
    error?: string;
    disabled?: boolean;
    required?: boolean;
  }>(),
  {
    help: "",
    error: "",
    disabled: false,
    required: false,
  },
);

const emit = defineEmits<{
  "update:modelValue": [value: string];
  change: [value: string];
}>();

const selectedIndex = computed(() => {
  const index = props.options.findIndex((option) => option.value === props.modelValue);
  return index >= 0 ? index : 0;
});
const selectedLabel = computed(
  () => props.options[selectedIndex.value]?.label ?? "请选择",
);

type PickerChangeEvent = {
  detail: { value: string | number };
};

function handleChange(event: unknown) {
  const index = Number((event as PickerChangeEvent).detail.value);
  const option = props.options[index];
  if (option) {
    emit("update:modelValue", option.value);
    emit("change", option.value);
  }
}
</script>

<template>
  <view class="app-select" :class="{ 'app-select--error': error }">
    <view class="app-select__label-row">
      <text class="app-select__label">{{ label }}</text>
      <text v-if="required" class="app-select__required" aria-hidden="true">*</text>
    </view>
    <picker
      :value="selectedIndex"
      :range="options"
      range-key="label"
      :disabled="disabled"
      @change="handleChange"
    >
      <view
        class="app-select__control"
        :class="{ 'app-select__control--disabled': disabled }"
        role="button"
      >
        <text>{{ selectedLabel }}</text>
        <AppIcon
          class="app-select__arrow"
          name="caret-down"
          tone="primary"
          :size="18"
          decorative
        />
      </view>
    </picker>
    <text v-if="error" class="app-select__message app-select__message--error">
      {{ error }}
    </text>
    <text v-else-if="help" class="app-select__message">{{ help }}</text>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.app-select {
  display: flex;
  width: 100%;
  flex-direction: column;
  gap: $spacing-1;
}

.app-select__label-row {
  display: flex;
  align-items: center;
  gap: 6rpx;
}

.app-select__label {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 600;
  line-height: 40rpx;
}

.app-select__required {
  color: $color-error;
  font-size: $font-body;
  font-weight: 600;
  line-height: 40rpx;
}

.app-select__control {
  display: flex;
  width: 100%;
  min-height: 44px;
  padding: 0 $spacing-1-5;
  align-items: center;
  justify-content: space-between;
  color: $color-text-primary;
  font-size: $font-body-large;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-input;
  transition:
    border-color $transition-fast,
    box-shadow $transition-fast;
}

.app-select__control:active {
  border-color: $color-primary;
  box-shadow: $shadow-focus;
}

.app-select__control--disabled {
  color: $color-text-muted;
  background: $color-surface-subtle;
}

.app-select__arrow {
  flex: 0 0 auto;
}

.app-select__message {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 36rpx;
}

.app-select__message--error {
  color: $color-error;
}

.app-select--error .app-select__control {
  border-color: $color-error;
}

@media (max-width: 600px) {
  .app-select__control {
    min-height: 104rpx;
  }
}
</style>
