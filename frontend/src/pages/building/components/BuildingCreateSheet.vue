<script setup lang="ts">
import { computed } from "vue";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import BuildingCreatePreview from "@/pages/building/components/BuildingCreatePreview.vue";
import { estimateBuildingDraft } from "@/pages/building/model";
import { useBuildingWizard } from "@/pages/building/useBuildingWizard";

const emit = defineEmits<{
  close: [];
}>();

const {
  draft,
  initializationError,
  submitting,
  submitError,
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
  cancel,
  initialize,
  setOnDismiss,
} = useBuildingWizard({ embedded: true });

setOnDismiss(() => {
  emit("close");
});

const estimate = computed(() => estimateBuildingDraft(draft.value));
const formError = computed(() => {
  if (!submitError.value || submitError.value.includes(":")) return "";
  return submitError.value;
});
</script>

<template>
  <view class="building-create-sheet" role="dialog" aria-modal="true" aria-label="新建楼栋" data-testid="building-create-sheet">
    <view class="building-create-sheet__backdrop" @click="cancel" @touchmove.stop />
    <view class="building-create-sheet__panel">
      <view class="building-create-sheet__header" @touchmove.stop>
        <text class="building-create-sheet__title">新建楼栋</text>
        <view class="building-create-sheet__close" role="button" aria-label="关闭新建楼栋" @click="cancel">×</view>
      </view>

      <scroll-view class="building-create-sheet__content" :class="{ 'building-create-sheet__content--notice': formError }" scroll-y :show-scrollbar="false">
        <AppStatePanel
          v-if="pageState === 'loading'"
          kind="loading"
          title="正在加载楼栋配置"
          description=""
        />
        <AppStatePanel
          v-else-if="pageState === 'error'"
          kind="error"
          title="楼栋配置加载失败"
          :description="initializationError"
          action-label="重新加载"
          @action="initialize"
        />
        <AppStatePanel
          v-else-if="pageState === 'no-permission'"
          kind="no-permission"
          title="无权操作楼栋"
          description="当前小区或操作权限已变化，请关闭后确认。"
        />
        <view v-else class="building-create-sheet__form" :aria-busy="submitting">
          <view v-if="estimate" class="create-live">
            <text class="create-live__count">{{ estimate.roomCount }}</text>
            <text class="create-live__unit">户</text>
            <view class="create-live__text">
              <text>{{ estimate.unitCount }} 单元 × {{ estimate.floorCount }} 层 × 每层 {{ estimate.roomsPerFloor }} 户{{ estimate.adjusted ? "，已扣除避难层、剔除层或剔除房号" : "" }}</text>
              <text>将自动编号：{{ estimate.firstRoom }}…{{ estimate.lastRoom }}</text>
            </view>
          </view>
          <view class="create-group">
            <AppFormField v-model="nameModel" label="楼栋名称" required placeholder="如 1 栋" :maxlength="50" :error="fieldError('name')" :disabled="submitting" />
            <AppFormField v-model="draft.unitCount" label="单元数" required input-type="number" placeholder="如 1" :error="fieldError('unitCount')" :disabled="submitting" />
          </view>
          <view class="create-group">
            <view class="create-inline">
              <AppFormField v-model="draft.startFloor" label="起始楼层" required placeholder="如 1" :error="fieldError('startFloor')" :disabled="submitting" />
              <AppFormField v-model="draft.highestFloor" label="最高楼层" required placeholder="如 18" :error="fieldError('highestFloor')" :disabled="submitting" />
            </view>
            <AppFormField v-model="draft.defaultRoomsPerFloor" label="每层户数" required input-type="number" placeholder="如 4" :error="fieldError('defaultRoomsPerFloor')" :disabled="submitting" />
          </view>
          <view class="more-rules__fields">
            <AppFormField v-model="refugeFloorsModel" label="避难层（可选）" placeholder="如 6、12，可留空" :error="fieldError('refugeFloors')" :disabled="submitting" />
            <AppFormField v-model="skippedFloorsModel" label="剔除层（可选）" placeholder="如 B1、3，可留空" :error="fieldError('skippedFloors')" :disabled="submitting" />
            <AppFormField v-model="excludedRoomsModel" label="剔除房号（可选）" placeholder="如 1-01、101，可留空" :error="fieldError('excludedRoomNumbers')" :disabled="submitting" />
          </view>
          <text v-if="submitting" class="building-create-sheet__status" role="status">正在保存，请勿重复操作…</text>
        </view>
      </scroll-view>

      <AppNotice v-if="formError" class="building-create-sheet__notice" tone="error" title="操作未完成" :description="formError" />
      <view v-if="pageState === null" class="building-create-sheet__footer" @touchmove.stop>
        <AppButton variant="secondary" :block="false" :disabled="submitting" @click="cancel">取消</AppButton>
        <AppButton :block="false" :loading="submitting" :disabled="submitting" @click="submit">预览并保存</AppButton>
      </view>
    </view>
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

.building-create-sheet {
  position: fixed;
  z-index: 990;
  inset: 0;
}

.building-create-sheet__backdrop {
  position: absolute;
  inset: 0;
  background: rgba(35, 25, 22, 0.48);
}

.building-create-sheet__panel {
  position: absolute;
  right: 24rpx;
  bottom: calc(24rpx + constant(safe-area-inset-bottom));
  bottom: calc(24rpx + env(safe-area-inset-bottom));
  left: 24rpx;
  display: flex;
  height: 82vh;
  height: 82dvh;
  max-height: 82vh;
  max-height: 82dvh;
  padding: 28rpx 26rpx 30rpx;
  flex-direction: column;
  overflow: hidden;
  background: #fff;
  border-radius: 30rpx;
  box-shadow: 0 16rpx 60rpx rgba(35, 25, 22, 0.22);
}

.building-create-sheet__header {
  display: flex;
  min-height: 88rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.building-create-sheet__title {
  overflow: hidden;
  color: #2d2c2b;
  font-size: 42rpx;
  font-weight: 800;
  line-height: 1;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.building-create-sheet__close {
  display: flex;
  width: 88rpx;
  height: 88rpx;
  align-items: center;
  justify-content: center;
  color: #a3a3a3;
  font-size: 42rpx;
  border-radius: 50%;
  background: #f6f6f6;
}

.building-create-sheet__notice {
  flex: 0 0 auto;
  margin-top: 12rpx;
}

.building-create-sheet__content {
  height: calc(82vh - 240rpx);
  min-height: 0;
  margin-top: 18rpx;
  flex: 1 1 auto;
}

.building-create-sheet__content--notice {
  height: calc(82vh - 400rpx);
}

.building-create-sheet__form {
  display: flex;
  padding-bottom: 12rpx;
  flex-direction: column;
  gap: $spacing-3;
}

.building-create-sheet__status {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 1.6;
}

.create-live {
  display: flex;
  align-items: center;
}

.create-live {
  gap: 12rpx;
  padding: 20rpx 22rpx;
  background: $color-warm-primary-soft;
  border: 2rpx solid $color-warm-primary-border;
  border-radius: 20rpx;
}

.create-live__count {
  color: $color-warm-primary-text;
  font-size: 48rpx;
  font-weight: 800;
  line-height: 1;
}

.create-live__unit {
  color: $color-warm-primary-text;
  font-size: 22rpx;
  font-weight: 700;
}

.create-live__text {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  color: $color-text-primary;
  font-size: 24rpx;
  line-height: 34rpx;
}

.create-group {
  display: flex;
  flex-direction: column;
  gap: 18rpx;
}

.create-inline {
  display: flex;
  gap: 20rpx;
}

.create-inline :deep(.app-field) {
  min-width: 0;
  flex: 1;
}

.more-rules__fields {
  display: flex;
  flex-direction: column;
  gap: $spacing-3;
}

.building-create-sheet__footer {
  display: flex;
  flex: 0 0 auto;
  padding-top: 16rpx;
  justify-content: flex-end;
  align-items: center;
  gap: $spacing-1-5;
}

.building-create-sheet__footer :deep(.app-button) {
  flex: 0 0 auto;
  min-width: 176rpx;
}

.building-create-sheet__footer :deep(.app-button--primary) {
  color: #fff;
  background: $color-warm-accent;
  border-color: $color-warm-accent;
}

.building-create-sheet__footer :deep(.app-button--primary:not([disabled]):hover) {
  background: $color-warm-accent-hover;
}

@media (max-width: 380px) {
  .building-create-sheet__panel {
    right: 14rpx;
    left: 14rpx;
    padding-right: 20rpx;
    padding-left: 20rpx;
  }
}
</style>
