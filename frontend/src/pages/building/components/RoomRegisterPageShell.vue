<script setup lang="ts">
import AppButton from "@/components/base/AppButton.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import PageBackButton from "@/components/base/PageBackButton.vue";
import { getNativeNavigationStyle } from "@/services/navigation-layout";

const props = withDefaults(
  defineProps<{
    title: string;
    identity?: string;
    identityNote?: string;
    identityTag?: string;
    pageState?: "loading" | "error" | "no-permission" | null;
    stateTitle?: string;
    stateDescription?: string;
    stateActionLabel?: string;
    errorMessage?: string;
    submitting?: boolean;
    showSave?: boolean;
    saveLabel?: string;
    headerActionLabel?: string;
    headerActionDisabled?: boolean;
  }>(),
  {
    identity: "",
    identityNote: "",
    identityTag: "",
    pageState: null,
    stateTitle: "",
    stateDescription: "",
    stateActionLabel: "",
    errorMessage: "",
    submitting: false,
    showSave: true,
    saveLabel: "保存",
    headerActionLabel: "",
    headerActionDisabled: false,
  },
);

const emit = defineEmits<{
  back: [];
  save: [];
  headerAction: [];
  stateAction: [];
}>();

const nativeNavigationStyle = getNativeNavigationStyle();
</script>

<template>
  <view class="register-page" :style="nativeNavigationStyle">
    <view class="page-nav-header">
      <PageBackButton class="page-nav-header__back" @click="emit('back')" />
      <text class="page-nav-header__title">{{ props.title }}</text>
      <AppButton
        v-if="props.headerActionLabel"
        class="page-nav-header__action"
        :block="false"
        variant="secondary"
        :disabled="props.submitting || props.headerActionDisabled"
        data-testid="register-page-header-action"
        @click="emit('headerAction')"
      >
        {{ props.headerActionLabel }}
      </AppButton>
    </view>
    <AppPage
      :show-scope-switcher="false"
      :show-scope-context="false"
      :state="props.pageState"
      :state-title="props.stateTitle"
      :state-description="props.stateDescription"
      :state-action-label="props.stateActionLabel"
      @state-action="emit('stateAction')"
    >
      <view class="register-page__body" :aria-busy="props.submitting">
        <view v-if="props.identity" class="register-page__identity-block">
          <view class="register-page__identity-topline">
            <text class="register-page__identity">{{ props.identity }}</text>
            <text v-if="props.identityTag" class="register-page__identity-tag">{{ props.identityTag }}</text>
          </view>
          <text v-if="props.identityNote" class="register-page__identity-note">{{ props.identityNote }}</text>
        </view>
        <slot />
        <AppNotice
          v-if="props.errorMessage"
          tone="error"
          title="操作未完成"
          :description="props.errorMessage"
        />
        <view v-if="props.showSave" class="sticky-actions">
          <AppButton
            variant="secondary"
            :block="false"
            :disabled="props.submitting"
            @click="emit('back')"
          >
            取消
          </AppButton>
          <AppButton
            :block="false"
            :loading="props.submitting"
            :disabled="props.submitting"
            @click="emit('save')"
          >
            {{ props.saveLabel }}
          </AppButton>
        </view>
      </view>
    </AppPage>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.register-page {
  padding-top: var(--native-navigation-top, #{$spacing-half});
}

.register-page :deep(.app-page) {
  padding-top: $spacing-half;
  background: $color-background;
}

.page-nav-header {
  position: relative;
  display: flex;
  min-height: var(--native-navigation-height, 88rpx);
  align-items: center;
  justify-content: center;
}

.page-nav-header__back {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
}

.page-nav-header__title {
  overflow: hidden;
  max-width: 58%;
  color: #1f2329;
  font-size: 36rpx;
  font-weight: 780;
  line-height: 48rpx;
  text-align: center;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.page-nav-header__action {
  position: absolute;
  right: 0;
  min-width: 112rpx;
  min-height: 64rpx;
  padding: 0 20rpx;
  color: $color-primary-text;
  font-size: $font-small;
  font-weight: 700;
  background: $color-primary-soft;
  border-color: $color-primary-border;
  border-radius: $radius-pill;
}

.register-page__body {
  display: flex;
  padding-bottom: calc(176rpx + constant(safe-area-inset-bottom));
  padding-bottom: calc(176rpx + env(safe-area-inset-bottom));
  flex-direction: column;
  gap: $spacing-3;
}

.register-page__identity-block {
  display: flex;
  margin-bottom: $spacing-1;
  flex-direction: column;
  gap: 2rpx;
}

.register-page__identity-topline {
  display: flex;
  align-items: center;
  gap: $spacing-1;
}

.register-page__identity {
  color: $color-text-primary;
  font-size: $font-title;
  font-weight: 780;
  line-height: 44rpx;
}

.register-page__identity-tag {
  padding: 2rpx 16rpx;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
  background: $color-primary-soft;
  border-radius: $radius-pill;
}

.register-page__identity-note {
  color: $color-text-secondary;
  font-size: $font-small;
  font-weight: 550;
  line-height: 34rpx;
}

.sticky-actions {
  position: fixed;
  z-index: 8;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  justify-content: flex-end;
  align-items: center;
  padding: $spacing-2 max($spacing-2, constant(safe-area-inset-right)) calc($spacing-2 + constant(safe-area-inset-bottom)) max($spacing-2, constant(safe-area-inset-left));
  padding: $spacing-2 max($spacing-2, env(safe-area-inset-right)) calc($spacing-2 + env(safe-area-inset-bottom)) max($spacing-2, env(safe-area-inset-left));
  gap: $spacing-1-5;
  background: #ffffff;
  border-top: 2rpx solid $color-border-strong;
}

.sticky-actions :deep(.app-button) {
  flex: 0 0 auto;
  min-width: 176rpx;
}

.sticky-actions :deep(.app-button--secondary) {
  color: $color-primary-text;
  background: #ffffff;
  border-color: $color-primary-border;
}

.sticky-actions :deep(.app-button--primary) {
  color: #ffffff;
  background: $color-warm-accent;
  border-color: $color-warm-accent;
}
</style>
