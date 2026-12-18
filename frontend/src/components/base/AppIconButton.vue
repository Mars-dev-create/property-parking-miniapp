<script setup lang="ts">
import { computed } from "vue";

import AppIcon from "@/components/base/AppIcon.vue";
import type { AppIconName, AppIconSize, AppIconTone } from "@/components/base/app-icon";

type Variant = "soft" | "ghost" | "neutral" | "danger" | "dark";

const props = withDefaults(defineProps<{
  label: string;
  name: AppIconName;
  size?: AppIconSize;
  tone?: AppIconTone;
  variant?: Variant;
  active?: boolean;
  disabled?: boolean;
  loading?: boolean;
}>(), { size: "lg", variant: "soft", active: false, disabled: false, loading: false });
const emit = defineEmits<{ click: [] }>();
const iconTone = computed<AppIconTone>(() => {
  if (props.active) return "inverse";
  if (props.tone) return props.tone;
  if (props.variant === "danger") return "danger";
  if (props.variant === "dark") return "inverse";
  if (props.variant === "ghost" || props.variant === "neutral") return "secondary";
  return "primary";
});
</script>

<template>
  <button
    class="app-icon-button"
    :class="[
      `app-icon-button--${props.variant}`,
      {
        'app-icon-button--active': props.active,
        'app-icon-button--disabled': props.disabled ?? false,
      },
    ]"
    :aria-label="props.label"
    :disabled="props.disabled"
    :loading="props.loading"
    @click="emit('click')"
  >
    <AppIcon :name="props.name" :size="props.size" :tone="iconTone" />
  </button>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.app-icon-button { display: inline-flex; flex: 0 0 $control-hit-min; align-items: center; justify-content: center; width: $control-hit-min; min-width: $control-hit-min; height: $control-hit-min; min-height: $control-hit-min; margin: 0; padding: 0; border: 1rpx solid transparent; border-radius: $radius-control; }
.app-icon-button--soft { background: $color-primary-soft; border-color: $color-primary-border; }
.app-icon-button--ghost { background: transparent; }
.app-icon-button--neutral { background: $color-surface-muted; }
.app-icon-button--danger { background: $color-danger-soft; }
.app-icon-button--dark { background: #263942; border-color: #3a5158; }
.app-icon-button--active { background: $color-primary; border-color: $color-primary; }
.app-icon-button--disabled { opacity: .45; }
</style>
