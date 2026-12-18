<script setup lang="ts">
import { computed, ref, watch } from "vue";

import AppIconButton from "@/components/base/AppIconButton.vue";

const props = withDefaults(defineProps<{ modelValue?: number; value?: number; min?: number; max?: number; step?: number; label?: string; visibleLabel?: string; disabled?: boolean }>(), { min: 0, max: 100, step: 1, disabled: false });
const emit = defineEmits<{ "update:modelValue": [value: number]; change: [value: number] }>();
const current = computed(() => props.modelValue ?? props.value ?? props.min);
const inputValue = ref(String(current.value));
watch(current, (value) => { inputValue.value = String(value); });
function commit(raw: number) { if (props.disabled || !Number.isFinite(raw)) return; const next = Math.min(props.max, Math.max(props.min, raw)); inputValue.value = String(next); emit("update:modelValue", next); emit("change", next); }
</script>
<template>
  <view class="app-number-stepper">
    <text v-if="props.visibleLabel" class="app-number-stepper__label">{{ props.visibleLabel }}</text>
    <AppIconButton :label="`${props.label ?? '数值'}减少`" name="minus" variant="neutral" size="md" :disabled="props.disabled || current <= props.min" @click="commit(current - props.step)" />
    <input class="stepper-input" type="number" :value="inputValue" :disabled="props.disabled" @input="inputValue = ($event as any).detail?.value ?? ($event.target as HTMLInputElement).value" @blur="commit(Number(inputValue))" @confirm="commit(Number(inputValue))" />
    <AppIconButton :label="`${props.label ?? '数值'}增加`" name="add" variant="neutral" size="md" :disabled="props.disabled || current >= props.max" @click="commit(current + props.step)" />
  </view>
</template>
<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.app-number-stepper { display: inline-flex; align-items: center; gap: 4rpx; min-height: $control-hit-min; }
.app-number-stepper__label { color: $color-text-secondary; font-size: $font-caption; font-weight: 650; }
.stepper-input { flex: 0 0 104rpx; width: 104rpx; height: $control-hit-min; padding: 0 8rpx; color: $color-text-primary; font-size: 25rpx; text-align: center; background: $color-surface-muted; border: 1rpx solid $color-border; border-radius: 8rpx; }
</style>
