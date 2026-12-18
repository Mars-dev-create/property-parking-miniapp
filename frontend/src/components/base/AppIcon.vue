<script setup lang="ts">
import { computed } from "vue";

import {
  resolveIconSource,
  type AppIconName,
  type AppIconTone,
} from "@/components/base/icon";

const props = withDefaults(
  defineProps<{
    name: AppIconName;
    tone?: AppIconTone;
    size?: number | "xs" | "sm" | "md" | "lg" | "xl" | "2xl";
    label?: string;
    decorative?: boolean;
  }>(),
  {
    tone: "navy",
    size: 40,
    label: "",
    decorative: false,
  },
);

const source = computed(() => resolveIconSource(props.name, props.tone));
const sizeMap = {
  xs: 24,
  sm: 30,
  md: 36,
  lg: 40,
  xl: 48,
  "2xl": 60,
} as const;
const iconStyle = computed(() => ({
  width: `${typeof props.size === "number" ? props.size : sizeMap[props.size]}rpx`,
  height: `${typeof props.size === "number" ? props.size : sizeMap[props.size]}rpx`,
}));
</script>

<template>
  <image
    class="app-icon"
    :src="source"
    :style="iconStyle"
    :aria-label="label || name"
    :aria-hidden="label ? 'false' : 'true'"
    mode="aspectFit"
  />
</template>

<style scoped lang="scss">
.app-icon {
  display: block;
  flex: 0 0 auto;
}
</style>
