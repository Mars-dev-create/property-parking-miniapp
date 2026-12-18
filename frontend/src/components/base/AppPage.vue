<script setup lang="ts">
import { computed } from "vue";

import AppStatePanel, {
  type AppStateKind,
} from "@/components/base/AppStatePanel.vue";
import AppScopeSwitcher from "@/components/base/AppScopeSwitcher.vue";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";

const props = withDefaults(
  defineProps<{
    title?: string;
    description?: string;
    scopeLabel?: string;
    showScopeSwitcher?: boolean;
    showScopeContext?: boolean;
    hideScopeContextText?: boolean;
    state?: AppStateKind | null;
    stateTitle?: string;
    stateDescription?: string;
    stateActionLabel?: string;
    stateSecondaryActionLabel?: string;
    /** 空态不配图标（商铺「暂无商铺」这类文案配 XLS 图标反而像文件缺失）。 */
    stateHideIcon?: boolean;
    hideStateDescription?: boolean;
    warm?: boolean;
  }>(),
  {
    title: "",
    description: "",
    scopeLabel: "",
    showScopeSwitcher: true,
    showScopeContext: true,
    hideScopeContextText: false,
    state: null,
    stateTitle: "",
    stateDescription: "",
    stateActionLabel: "",
    stateSecondaryActionLabel: "",
    stateHideIcon: false,
    hideStateDescription: false,
    warm: false,
  },
);

const emit = defineEmits<{
  stateAction: [];
  stateSecondaryAction: [];
}>();

const scopeStore = useScopeStore();
const sessionStore = useSessionStore();
const scopeContextLabel = computed(() =>
  sessionStore.developmentPreview ? "演示状态" : "当前小区",
);
const resolvedScopeLabel = computed(() => {
  if (props.scopeLabel) {
    return props.scopeLabel;
  }
  return scopeStore.displayCommunityName;
});
</script>

<template>
  <view
    class="app-page"
    :class="{ 'app-page--warm': props.warm }"
  >
    <view class="app-page__content">
      <slot name="header">
        <view v-if="title" class="app-page__header">
          <text class="app-page__title">{{ title }}</text>
          <text v-if="description" class="app-page__description">
            {{ description }}
          </text>
        </view>

        <AppScopeSwitcher
          v-if="props.showScopeSwitcher && props.showScopeContext && scopeStore.hasActiveScope && !sessionStore.developmentPreview"
          :hide-context-text="props.hideScopeContextText"
        />
        <view v-else-if="props.showScopeContext && !props.showScopeSwitcher && scopeStore.hasActiveScope" class="app-page__context app-page__context--static">
          <view class="app-page__context-label">
            <text>{{ scopeContextLabel }}</text>
          </view>
          <text class="app-page__context-value">{{ resolvedScopeLabel }}</text>
        </view>
      </slot>

      <AppStatePanel
        v-if="state"
        class="app-page__state"
        :kind="state"
        :title="stateTitle || ''"
        :description="stateDescription || ''"
        :hide-description="hideStateDescription === true"
        :hide-icon="stateHideIcon === true"
        :action-label="stateActionLabel || ''"
        :secondary-action-label="stateSecondaryActionLabel || ''"
        @action="emit('stateAction')"
        @secondary-action="emit('stateSecondaryAction')"
      />

      <slot v-else />

      <slot name="footer" />
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.app-page {
  min-height: 100vh;
  min-height: 100dvh;
  padding: $spacing-1-5 $spacing-2 calc($spacing-6 + constant(safe-area-inset-bottom));
  padding: $spacing-1-5 $spacing-2 calc($spacing-6 + env(safe-area-inset-bottom));
  background: $color-background;
}

.app-page__content {
  width: 100%;
  max-width: $page-max-width;
  margin: 0 auto;
}

.app-page__header {
  display: flex;
  padding: $spacing-1 0 $spacing-2;
  flex-direction: column;
}

.app-page__title {
  color: $color-text-primary;
  font-size: $font-title;
  font-weight: 800;
  line-height: 52rpx;
  letter-spacing: -1rpx;
}

.app-page__description {
  max-width: 760rpx;
  margin-top: $spacing-1;
  color: $color-text-secondary;
  font-size: $font-body;
  line-height: 44rpx;
}

.app-page__context {
  display: flex;
  min-height: $touch-min;
  margin-bottom: $spacing-2;
  padding: $spacing-1 $spacing-1-5;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
  background: $color-warm-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-control;
}

.app-page__context--static {
  margin-bottom: $spacing-2;
}

.app-page__context-label {
  display: flex;
  align-items: center;
  color: $color-text-secondary;
  font-size: $font-small;
}

.app-page__context-value {
  min-width: 0;
  overflow: hidden;
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.app-page__state {
  margin-top: $spacing-3;
}

.app-page--warm {
  background: $color-warm-background;
}

@media (max-width: 360px) {
  .app-page {
    padding-right: $spacing-2;
    padding-left: $spacing-2;
  }

}
</style>
