<script setup lang="ts">
import AppIcon from "@/components/base/AppIcon.vue";
import type { ManagedMember } from "@/services/members";

import { memberScopeLabel } from "./model";

const props = defineProps<{
  open: boolean;
  groups: readonly ManagedMember[];
  editableIds: readonly string[];
}>();

const emit = defineEmits<{
  close: [];
  select: [group: ManagedMember];
}>();

function canEdit(group: ManagedMember): boolean {
  return props.editableIds.includes(group.membership_id);
}

function selectGroup(group: ManagedMember): void {
  if (canEdit(group)) emit("select", group);
}
</script>

<template>
  <view
    v-if="open"
    class="member-groups-sheet"
    role="dialog"
    aria-modal="true"
    aria-label="所属群组"
    data-testid="member-groups-sheet"
  >
    <view class="member-groups-sheet__backdrop" @click="emit('close')" @touchmove.stop />
    <view class="member-groups-sheet__panel">
      <view class="member-groups-sheet__header">
        <text class="member-groups-sheet__title">所属群组</text>
        <view
          class="member-groups-sheet__close"
          role="button"
          aria-label="关闭"
          @click="emit('close')"
        >×</view>
      </view>
      <scroll-view class="member-groups-sheet__content" scroll-y :show-scrollbar="false">
        <view
          v-for="group in groups"
          :key="group.membership_id"
          class="member-groups-sheet__row"
          :class="{ 'member-groups-sheet__row--readonly': !canEdit(group) }"
          :role="canEdit(group) ? 'button' : 'group'"
          :aria-label="`${group.group_name}，${canEdit(group) ? '可编辑' : '只读'}`"
          :hover-class="canEdit(group) ? 'member-groups-sheet__row--pressed' : 'none'"
          @click="selectGroup(group)"
        >
          <view class="member-groups-sheet__copy">
            <text class="member-groups-sheet__name">{{ group.group_name }}</text>
            <view class="member-groups-sheet__meta">
              <text class="member-groups-sheet__role">{{ group.role_name }}</text>
              <text class="member-groups-sheet__scope">{{ memberScopeLabel(group.data_scope_type) }}</text>
            </view>
          </view>
          <AppIcon
            v-if="canEdit(group)"
            class="member-groups-sheet__arrow"
            name="arrow-right"
            tone="muted"
            :size="18"
            decorative
          />
        </view>
        <view v-if="!groups.length" class="member-groups-sheet__empty">暂未加入群组</view>
      </scroll-view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.member-groups-sheet { position: fixed; z-index: 980; inset: 0; }
.member-groups-sheet__backdrop { position: absolute; inset: 0; background: rgba(35, 25, 22, 0.48); }
.member-groups-sheet__panel { position: absolute; right: 24rpx; bottom: calc(24rpx + constant(safe-area-inset-bottom)); bottom: calc(24rpx + env(safe-area-inset-bottom)); left: 24rpx; display: flex; max-height: 70vh; padding: 28rpx 26rpx 24rpx; flex-direction: column; overflow: hidden; background: $color-surface; border-radius: 30rpx; box-shadow: 0 16rpx 60rpx rgba(35, 25, 22, 0.22); }
.member-groups-sheet__header { display: flex; min-height: 72rpx; flex: 0 0 auto; align-items: center; justify-content: space-between; gap: 12rpx; padding-bottom: 12rpx; border-bottom: 1px solid $color-border-subtle; }
.member-groups-sheet__title { color: $color-text-primary; font-size: 34rpx; font-weight: 800; }
.member-groups-sheet__close { display: flex; width: $touch-min; height: $touch-min; flex: 0 0 auto; align-items: center; justify-content: center; color: $color-text-muted; font-size: 36rpx; line-height: 1; background: $color-surface-subtle; border-radius: 50%; }
.member-groups-sheet__content { height: calc(70vh - 160rpx); min-height: 0; }
.member-groups-sheet__row { display: flex; min-height: 88rpx; padding: 18rpx 8rpx; align-items: center; justify-content: space-between; gap: 16rpx; border-bottom: 1px solid $color-border-subtle; }
.member-groups-sheet__row--pressed { background: $color-surface-subtle; }
.member-groups-sheet__copy { display: flex; min-width: 0; flex-direction: column; gap: 6rpx; }
.member-groups-sheet__name { overflow: hidden; color: $color-text-primary; font-size: $font-body; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.member-groups-sheet__meta { display: flex; flex-wrap: wrap; align-items: center; gap: 10rpx; }
.member-groups-sheet__role { padding: 2rpx 10rpx; color: $color-primary-text; font-size: $font-caption; font-weight: 700; background: $color-primary-soft; border-radius: $radius-sm; }
.member-groups-sheet__scope { color: $color-text-muted; font-size: $font-caption; }
.member-groups-sheet__arrow { flex: 0 0 auto; }
.member-groups-sheet__empty { padding: 48rpx 0; color: $color-text-muted; font-size: $font-small; text-align: center; }
</style>
