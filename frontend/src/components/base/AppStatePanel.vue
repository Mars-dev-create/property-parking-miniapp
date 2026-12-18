<script setup lang="ts">
import { computed } from "vue";

import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import type { AppIconName, AppIconTone } from "@/components/base/icon";

export type AppStateKind =
  | "loading"
  | "empty"
  | "error"
  | "no-permission"
  | "success";

const props = withDefaults(
  defineProps<{
    kind: AppStateKind;
    title?: string;
    description?: string;
    actionLabel?: string;
    /** 空态偶尔需要第二条出路（例如「新建」之外的「批量新增」）。不传则渲染不变。 */
    secondaryActionLabel?: string;
    hideDescription?: boolean;
    compact?: boolean;
    actionTestId?: string;
    /** 有些空态（例如「暂无商铺」）配图标反而像文件缺失，可以整块去掉。 */
    hideIcon?: boolean;
    iconName?: AppIconName | undefined;
    iconTone?: AppIconTone | undefined;
  }>(),
  {
    title: "",
    description: "",
    actionLabel: "",
    secondaryActionLabel: "",
    hideDescription: false,
    hideIcon: false,
    compact: false,
    actionTestId: "",
  },
);

const emit = defineEmits<{
  action: [];
  secondaryAction: [];
}>();

const defaults: Record<
  AppStateKind,
  { title: string; description: string }
> = {
  loading: {
    title: "正在加载",
    description: "请稍候，正在获取最新数据。",
  },
  empty: {
    title: "暂无数据",
    description: "当前没有可展示的内容。",
  },
  error: {
    title: "加载失败",
    description: "请求没有完成，请稍后重试。",
  },
  "no-permission": {
    title: "无权访问内容",
    description: "当前角色没有访问该内容的权限。",
  },
  success: {
    title: "操作完成",
    description: "数据已更新。",
  },
};

const icon = computed<{ name: AppIconName; tone: AppIconTone }>(() => {
  switch (props.kind) {
    case "loading":
      return { name: "hourglass", tone: "primary" };
    case "empty":
      return { name: "file-xls", tone: "muted" };
    case "error":
      return { name: "x-circle", tone: "danger" };
    case "no-permission":
      return { name: "shield-check", tone: "muted" };
    case "success":
      return { name: "check-circle", tone: "success" };
  }
});

const resolvedIcon = computed(() => ({
  name: props.iconName ?? icon.value.name,
  tone: props.iconTone ?? icon.value.tone,
}));
</script>

<template>
  <view
    class="app-state"
    :class="[`app-state--${kind}`, { 'app-state--compact': compact }]"
    :data-testid="`app-state-${kind}`"
  >
    <AppIcon
      v-if="!hideIcon"
      class="app-state__icon"
      :name="resolvedIcon.name"
      :tone="compact ? 'primary' : resolvedIcon.tone"
      :size="compact ? 32 : 32"
      decorative
    />
    <text class="app-state__title">{{ title || defaults[kind].title }}</text>
    <text v-if="!hideDescription && !compact" class="app-state__description">
      {{ description || defaults[kind].description }}
    </text>
    <AppButton
      v-if="actionLabel && !compact"
      class="app-state__action"
      variant="secondary"
      @click="emit('action')"
    >
      {{ actionLabel }}
    </AppButton>
    <text
      v-if="secondaryActionLabel && !compact"
      class="app-state__secondary-action"
      role="button"
      :data-testid="`${actionTestId}-secondary`"
      @click="emit('secondaryAction')"
    >
      {{ secondaryActionLabel }}
    </text>
    <text
      v-else-if="actionLabel && compact"
      class="app-state__compact-action"
      role="button"
      :data-testid="actionTestId"
      @click="emit('action')"
    >
      {{ actionLabel }} ›
    </text>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.app-state {
  display: flex;
  width: 100%;
  min-height: 280rpx;
  padding: $spacing-4 $spacing-3;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  text-align: center;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-card;
}

.app-state__title {
  margin-top: $spacing-1-5;
  font-size: $font-title-small;
  font-weight: 700;
  line-height: 48rpx;
}

.app-state__icon {
  flex: 0 0 auto;
}

.app-state__description {
  margin-top: $spacing-1;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 40rpx;
}

.app-state__action {
  margin-top: $spacing-2;
}

.app-state--error { border-color: $color-error-border; }
.app-state--no-permission { border-color: $color-warning; }
.app-state--success { border-color: $color-success; }

.app-state--compact {
  min-height: 112rpx;
  padding: 0 28rpx;
  flex-direction: row;
  text-align: left;
  background: transparent;
  border-width: 0;
  border-radius: 0;
}

.app-state--compact .app-state__icon {
  flex: 0 0 56rpx;
  width: 56rpx;
  height: 56rpx;
  margin: 0;
  border-radius: 18rpx;
  background: #f7f2ee;
}

.app-state--compact .app-state__title {
  flex: 1;
  min-width: 0;
  margin: 0 0 0 20rpx;
  overflow: hidden;
  color: #8b6d64;
  font-size: 25rpx;
  font-weight: 400;
  line-height: 36rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.app-state__secondary-action {
  margin-top: 16rpx;
  color: $color-primary;
  font-size: $font-small;
  font-weight: 700;
}

.app-state__compact-action {
  flex: 0 0 auto;
  margin-left: 12rpx;
  color: #c2410c;
  font-size: 25rpx;
  font-weight: 800;
  line-height: 44rpx;
  white-space: nowrap;
}
</style>
