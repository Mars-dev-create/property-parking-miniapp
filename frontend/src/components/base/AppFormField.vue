<script setup lang="ts">
withDefaults(
  defineProps<{
    modelValue: string;
    label: string;
    placeholder?: string;
    help?: string;
    error?: string;
    disabled?: boolean;
    required?: boolean;
    maxlength?: number;
    inputType?: "text" | "number" | "idcard" | "digit";
    uppercase?: boolean;
    testId?: string;
  }>(),
  {
    placeholder: "",
    help: "",
    error: "",
    disabled: false,
    required: false,
    maxlength: 140,
    inputType: "text",
    uppercase: false,
    testId: "",
  },
);

const emit = defineEmits<{
  "update:modelValue": [value: string];
  focus: [];
  blur: [];
}>();

type InputEvent = {
  detail?: { value?: unknown };
};

function handleInput(event: unknown) {
  const value = (event as InputEvent).detail?.value;
  emit(
    "update:modelValue",
    typeof value === "string" ? value : value == null ? "" : String(value),
  );
}
</script>

<template>
  <label class="app-field" :class="{ 'app-field--error': error }">
    <view class="app-field__label-row">
      <text class="app-field__label">{{ label }}</text>
      <text v-if="required" class="app-field__required" aria-hidden="true">*</text>
    </view>
    <input
      class="app-field__control"
      :data-testid="testId || undefined"
      :class="{
        'app-field__control--uppercase': uppercase ?? false,
        'app-field__control--disabled': disabled ?? false,
      }"
      :value="modelValue"
      :type="inputType || 'text'"
      :maxlength="maxlength ?? 140"
      :placeholder="placeholder || ''"
      :disabled="disabled ?? false"
      @input="handleInput"
      @focus="emit('focus')"
      @blur="emit('blur')"
    />
    <text v-if="error" class="app-field__message app-field__message--error">
      {{ error }}
    </text>
    <text v-else-if="help" class="app-field__message">{{ help }}</text>
  </label>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.app-field {
  display: flex;
  width: 100%;
  flex-direction: column;
  gap: $spacing-1;
}

.app-field__label-row {
  display: flex;
  align-items: center;
  gap: 6rpx;
}

.app-field__label {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 600;
  line-height: 40rpx;
}

.app-field__required {
  color: $color-error;
  font-size: $font-body;
  font-weight: 600;
  line-height: 40rpx;
}

.app-field__control {
  width: 100%;
  height: $control-height;
  min-height: 44px;
  padding: 0 $spacing-1-5;
  color: $color-text-primary;
  font-size: $font-body-large;
  line-height: $control-height;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-input;
  transition:
    border-color $transition-fast,
    box-shadow $transition-fast;
}

.app-field__control:focus {
  border-color: $color-primary;
  box-shadow: $shadow-focus;
}

.app-field__control--disabled {
  color: $color-text-muted;
  background: $color-surface-subtle;
}

.app-field__control--uppercase {
  font-size: 34rpx;
  font-weight: 700;
  letter-spacing: 12rpx;
  text-transform: uppercase;
}

.app-field--error .app-field__control {
  border-color: $color-error;
}

.app-field__message {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 36rpx;
}

.app-field__message--error {
  color: $color-error;
}

@media (max-width: 600px) {
  .app-field__control,
  .app-field__control :deep(.uni-input-input) {
    height: 88rpx;
    min-height: 88rpx;
    line-height: 88rpx;
  }
}
</style>
