<script setup lang="ts">
import { computed } from "vue";

import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import BuildingCreatePreview from "@/pages/building/components/BuildingCreatePreview.vue";
import { estimateBuildingDraft } from "@/pages/building/model";
import { getNativeNavigationStyle } from "@/services/navigation-layout";
import { useBuildingWizard } from "@/pages/building/useBuildingWizard";

const nativeNavigationStyle = getNativeNavigationStyle();
const {
  draft,
  initializing,
  initializationError,
  submitting,
  submitError,
  saved,
  editing,
  pageState,
  nameModel,
  refugeFloorsModel,
  skippedFloorsModel,
  excludedRoomsModel,
  fieldError,
  preview,
  previewOpen,
  submit,
  dismissPreview,
  returnToList,
  cancel,
  initialize,
} = useBuildingWizard();
const pageTitle = computed(() => (editing.value ? "编辑楼栋" : "新建楼栋"));
const estimate = computed(() => (editing.value ? null : estimateBuildingDraft(draft.value)));
const formError = computed(() => (submitError.value.includes(":") ? "" : submitError.value));
</script>

<template>
  <view class="create-page" :style="nativeNavigationStyle">
    <view class="page-nav-header">
      <view class="page-nav-header__back" role="button" aria-label="返回" @click="cancel">
        <AppIcon name="arrow-right" size="sm" tone="secondary" decorative />
      </view>
      <text class="page-nav-header__title">{{ pageTitle }}</text>
    </view>
    <AppPage
      :show-scope-switcher="false"
      :show-scope-context="false"
      :state="pageState"
      :state-title="initializing ? '正在加载楼栋配置' : initializationError ? '楼栋配置加载失败' : '无权操作楼栋'"
      :state-description="initializationError || '当前小区或操作权限已变化，请返回楼栋列表确认。'"
      :state-action-label="initializationError ? '重新加载' : '返回楼栋列表'"
      @state-action="initializationError ? initialize() : returnToList()"
    >
      <view v-if="saved" class="building-form" data-testid="building-saved">
        <AppNotice tone="success" title="保存成功" :description="editing ? '楼栋名称已更新，原有结构保持不变。' : '楼栋和户号已创建，可返回列表查看。'" />
        <AppButton @click="returnToList">{{ editing ? "返回楼栋详情" : "返回楼栋列表" }}</AppButton>
      </view>
      <view v-else class="building-form" :aria-busy="submitting">
        <template v-if="editing">
          <AppFormField v-model="nameModel" label="楼栋名称" required test-id="building-name" :maxlength="50" :error="fieldError('name')" :disabled="submitting" />
        </template>
        <template v-else>
          <view v-if="estimate" class="create-live">
            <text class="create-live__count">{{ estimate.roomCount }}</text>
            <text class="create-live__unit">户</text>
            <view class="create-live__text">
              <text>{{ estimate.unitCount }} 单元 × {{ estimate.floorCount }} 层 × 每层 {{ estimate.roomsPerFloor }} 户{{ estimate.adjusted ? "，已扣除避难层、剔除层或剔除房号" : "" }}</text>
              <text>将自动编号：{{ estimate.firstRoom }}…{{ estimate.lastRoom }}</text>
            </view>
          </view>
          <view class="create-group">
            <AppFormField v-model="nameModel" label="楼栋名称" required test-id="building-name" placeholder="如 1 栋" :maxlength="50" :error="fieldError('name')" :disabled="submitting" />
            <AppFormField v-model="draft.unitCount" label="单元数" required test-id="building-unit-count" input-type="number" placeholder="如 1" :error="fieldError('unitCount')" :disabled="submitting" />
          </view>
          <view class="create-group">
            <view class="create-inline">
              <AppFormField v-model="draft.startFloor" label="起始楼层" required test-id="building-start-floor" placeholder="如 1" :error="fieldError('startFloor')" :disabled="submitting" />
              <AppFormField v-model="draft.highestFloor" label="最高楼层" required test-id="building-highest-floor" placeholder="如 18" :error="fieldError('highestFloor')" :disabled="submitting" />
            </view>
            <AppFormField v-model="draft.defaultRoomsPerFloor" label="每层户数" required test-id="building-rooms-per-floor" input-type="number" placeholder="如 4" :error="fieldError('defaultRoomsPerFloor')" :disabled="submitting" />
          </view>
          <view class="more-rules__fields">
            <AppFormField v-model="refugeFloorsModel" label="避难层（可选）" test-id="building-refuge-floors" placeholder="如 6、12，可留空" :error="fieldError('refugeFloors')" :disabled="submitting" />
            <AppFormField v-model="skippedFloorsModel" label="剔除层（可选）" test-id="building-skipped-floors" placeholder="如 B1、3，可留空" :error="fieldError('skippedFloors')" :disabled="submitting" />
            <AppFormField v-model="excludedRoomsModel" label="剔除房号（可选）" test-id="building-excluded-rooms" placeholder="如 1-01、101，可留空" :error="fieldError('excludedRoomNumbers')" :disabled="submitting" />
          </view>
        </template>
        <AppNotice v-if="formError" tone="error" title="操作未完成" :description="formError" />
        <text v-if="submitting" class="helper-text" role="status">正在保存，请勿重复操作…</text>
        <view class="sticky-actions">
          <AppButton variant="secondary" :block="false" :disabled="submitting" @click="cancel">取消</AppButton>
          <AppButton :block="false" :loading="submitting" :disabled="submitting" @click="submit">{{ editing ? "保存" : "预览并保存" }}</AppButton>
        </view>
      </view>
    </AppPage>
    <BuildingCreatePreview
      v-if="previewOpen && preview"
      :preview="preview"
      :building-name="nameModel"
      :rooms-per-floor="Number(draft.defaultRoomsPerFloor)"
      :submitting="submitting"
      @back="dismissPreview"
      @confirm="submit"
    />
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.create-page { padding-top: var(--native-navigation-top, #{$spacing-half}); }
.create-page :deep(.app-page) { padding-top: $spacing-half; }
.page-nav-header { position: relative; display: flex; min-height: var(--native-navigation-height, 88rpx); align-items: center; justify-content: center; }
.page-nav-header__back {
  position: absolute;
  left: 0;
  display: flex;
  width: $touch-min;
  min-width: $touch-min;
  height: $touch-min;
  min-height: $touch-min;
  margin: 0;
  padding: 0;
  align-items: center;
  justify-content: center;
  transform: rotate(180deg);
}
.page-nav-header__title { overflow: hidden; max-width: 58%; color: $color-text-primary; font-size: 36rpx; font-weight: 780; line-height: 48rpx; text-align: center; text-overflow: ellipsis; white-space: nowrap; }
.building-form { display: flex; padding-bottom: calc(176rpx + constant(safe-area-inset-bottom)); padding-bottom: calc(176rpx + env(safe-area-inset-bottom)); flex-direction: column; gap: $spacing-3; }
.helper-text { color: $color-text-secondary; font-size: $font-small; line-height: 1.6; }
.create-live { display: flex; align-items: center; }
.create-live { gap: 12rpx; padding: 20rpx 22rpx; background: $color-warm-primary-soft; border: 2rpx solid $color-warm-primary-border; border-radius: 20rpx; }
.create-live__count { color: $color-warm-primary-text; font-size: 48rpx; font-weight: 800; line-height: 1; }
.create-live__unit { color: $color-warm-primary-text; font-size: 22rpx; font-weight: 700; }
.create-live__text { display: flex; min-width: 0; flex: 1; flex-direction: column; color: $color-text-primary; font-size: 24rpx; line-height: 34rpx; }
.create-group { display: flex; flex-direction: column; gap: 18rpx; }
.create-inline { display: flex; gap: 20rpx; }
.create-inline :deep(.app-field) { min-width: 0; flex: 1; }
.more-rules__fields { display: flex; flex-direction: column; gap: $spacing-3; }
.sticky-actions { position: fixed; z-index: 8; right: 0; bottom: 0; left: 0; display: flex; justify-content: flex-end; align-items: center; padding: $spacing-2 max($spacing-2, constant(safe-area-inset-right)) calc($spacing-2 + constant(safe-area-inset-bottom)) max($spacing-2, constant(safe-area-inset-left)); padding: $spacing-2 max($spacing-2, env(safe-area-inset-right)) calc($spacing-2 + env(safe-area-inset-bottom)) max($spacing-2, env(safe-area-inset-left)); gap: $spacing-1-5; background: $color-surface; border-top: 2rpx solid $color-border; }
.sticky-actions :deep(.app-button) { flex: 0 0 auto; min-width: 176rpx; }
.sticky-actions :deep(.app-button--primary) { color: #fff; background: $color-warm-accent; border-color: $color-warm-accent; }
.sticky-actions :deep(.app-button--primary:not([disabled]):hover) { background: $color-warm-accent-hover; }
</style>
