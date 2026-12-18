<script setup lang="ts">
import { computed } from "vue";
import { getParkingDisplayStatus } from "@/domain/assets/rules";
import {
  PARKING_SPACE_TYPE_LABELS,
  parkingSpaceGradeLabel,
} from "@/domain/assets/presentation";
import type {
  ParkingDisplayStatus,
  ParkingSpace,
  ParkingSpaceType,
} from "@/domain/assets/types";

const props = defineProps<{
  spaces: readonly ParkingSpace[];
  selectedId?: string | undefined;
}>();
const emit = defineEmits<{ select: [space: ParkingSpace] }>();

// v2.1.0 设计稿车位类型文案：契约枚举 normal/tandem/accessible/mechanical
// 在本页展示层映射为 固定/子母/无障碍/机械（设计稿「固定/月租/临时」不存在于契约）。
const SPACE_TYPE_DESIGN_LABELS: Record<ParkingSpaceType, string> = {
  normal: "固定",
  tandem: "子母",
  accessible: "无障碍",
  mechanical: "机械",
};

function parkingSpaceTypeLabel(space: ParkingSpace): string {
  const grade = parkingSpaceGradeLabel(space);
  const spaceType = space.spaceType ?? "normal";
  const base = PARKING_SPACE_TYPE_LABELS[spaceType];
  const suffix = grade.startsWith(base) ? grade.slice(base.length) : "";
  return `${SPACE_TYPE_DESIGN_LABELS[spaceType]}${suffix}`;
}

const STATUS_DESIGN_LABELS: Record<ParkingDisplayStatus, string> = {
  vacant: "空位",
  reserved: "已预留",
  registered: "已登记",
  overdue: "欠费",
  inactive: "已停用",
};

interface ParkingSection {
  key: string;
  floorNo: string;
  zoneCode: string;
  spaces: ParkingSpace[];
}

const sections = computed<ParkingSection[]>(() => {
  const groups: ParkingSection[] = [];
  const index = new Map<string, ParkingSection>();
  for (const space of props.spaces) {
    const key = `${space.floorNo}::${space.zoneCode}`;
    const group = index.get(key);
    if (group) {
      group.spaces.push(space);
    } else {
      const next: ParkingSection = {
        key,
        floorNo: space.floorNo,
        zoneCode: space.zoneCode,
        spaces: [space],
      };
      groups.push(next);
      index.set(key, next);
    }
  }
  return groups;
});
</script>

<template>
  <view class="parking-sections">
    <view v-for="section in sections" :key="section.key" class="parking-section">
      <view class="parking-section__head">
        <text class="parking-section__title">{{ section.zoneCode }} 排 · {{ section.floorNo }} 层</text>
        <text class="parking-section__count">{{ section.spaces.length }} 个车位</text>
      </view>
      <view class="parking-grid">
        <button
          v-for="space in section.spaces"
          :key="space.id"
          :class="[
            'parking-slot',
            `parking-slot--${getParkingDisplayStatus(space)}`,
            { 'parking-slot--selected': selectedId === space.id },
          ]"
          @click="emit('select', space)"
        >
          <text class="parking-no">{{ space.spaceNo }}</text>
          <text class="parking-type">{{ parkingSpaceTypeLabel(space) }}</text>
          <text class="parking-status">{{ STATUS_DESIGN_LABELS[getParkingDisplayStatus(space)] }}</text>
        </button>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

// v2.1.0 分区标题：`A 排 · B1 层` 12px/700 #8b6d64 + `N 个车位` 11px/400。
.parking-section + .parking-section { margin-top: $spacing-2; }
.parking-section__head { display: flex; align-items: baseline; justify-content: space-between; gap: 12rpx; margin-bottom: 14rpx; }
.parking-section__title { color: $color-text-muted; font-size: 24rpx; font-weight: 700; }
.parking-section__count { color: $color-text-muted; font-size: 22rpx; font-weight: 400; }

// ParkingCell：约 28×40px(56×80rpx)、圆角 6px(12rpx)；
// 编号 10px/700、类型 9px/400 #8b6d64、状态 9px/600（取色见 §3.1 语义映射）。
.parking-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10rpx; }
.parking-slot {
  display: flex;
  min-width: 0;
  min-height: 80rpx;
  margin: 0;
  padding: 6rpx 4rpx;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2rpx;
  color: $color-text-secondary;
  line-height: 1.2;
  background: $color-surface-warm;
  border: 1rpx solid transparent;
  border-radius: $radius-sm;
}
.parking-no {
  width: 100%;
  overflow: hidden;
  color: $color-text-primary;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: $font-micro;
  font-weight: 700;
  text-align: center;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.parking-type {
  width: 100%;
  overflow: hidden;
  color: $color-text-muted;
  font-size: $font-nano;
  font-weight: 400;
  text-align: center;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.parking-status { font-size: $font-nano; font-weight: 600; white-space: nowrap; }
.parking-slot--registered { color: $color-success; background: $color-success-soft; border-color: transparent; }
.parking-slot--reserved { color: $color-primary; background: $color-primary-soft; border-color: transparent; }
.parking-slot--overdue { color: $color-danger; background: $color-danger-soft; border-color: transparent; }
.parking-slot--inactive { color: $color-text-muted; background: $color-surface-warm; }
.parking-slot--vacant { color: $color-text-secondary; background: $color-surface-warm; }
.parking-slot--selected { outline: 4rpx solid $color-primary; }
</style>