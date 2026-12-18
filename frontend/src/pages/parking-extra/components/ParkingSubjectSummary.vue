<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { roomMarkColor, roomMarkLabel, type RoomMarkCode } from "@/domain/people/room-marks";
import { useScopeStore } from "@/stores/scope";
import {
  type ParkingSubjectBindingData,
  type ParkingSubjectRelationType,
} from "@/services/parking";
import { loadParkingSubjectMarks } from "./subject-marks";

const props = defineProps<{
  items: readonly ParkingSubjectBindingData[];
  editable: boolean;
}>();

const emit = defineEmits<{
  add: [relationType: "owner" | "tenant"];
  open: [];
}>();
const scopeStore = useScopeStore();
const markCodesByBinding = ref<Record<string, RoomMarkCode[]>>({});

const primaryRelations = [
  { relationType: "owner" as const, label: "业主" },
  { relationType: "tenant" as const, label: "租户" },
];

const extraBindings = computed(() =>
  props.items.filter(
    (binding) => binding.relation_type !== "owner" && binding.relation_type !== "tenant",
  ),
);

function relationLabel(value: ParkingSubjectRelationType): string {
  return {
    owner: "业主",
    tenant: "租户",
    user: "使用人",
    contact: "联系人",
  }[value];
}

function bindingsFor(relationType: "owner" | "tenant") {
  return props.items.filter((binding) => binding.relation_type === relationType);
}

function marksFor(binding: ParkingSubjectBindingData): RoomMarkCode[] {
  return markCodesByBinding.value[binding.binding_id] ?? [];
}

function markStyle(code: RoomMarkCode) {
  const color = roomMarkColor(code);
  return { color, borderColor: color };
}

watch(
  [() => props.items, () => scopeStore.hasPermission("room_feature.read")],
  async ([items, readable]) => {
    markCodesByBinding.value = await loadParkingSubjectMarks(items, readable);
  },
  { immediate: true },
);
</script>

<template>
  <section class="parking-subject-summary" aria-labelledby="parking-subject-summary-title">
    <view class="parking-subject-summary__list" role="list">
      <view
        v-for="relation in primaryRelations"
        :key="relation.relationType"
        class="subject-slot"
        role="listitem"
      >
        <view class="subject-slot__main">
          <text class="subject-slot__label">{{ relation.label }}信息</text>
          <view v-if="bindingsFor(relation.relationType).length" class="subject-slot__bindings">
            <view
              v-for="binding in bindingsFor(relation.relationType)"
              :key="binding.binding_id"
              class="subject-row subject-row--interactive"
              role="button"
              @click="emit('open')"
            >
              <view class="subject-row__identity">
                <text class="subject-row__name">{{ binding.subject.display_name }}</text>
                <text
                  class="subject-row__tag"
                  :class="{
                    'subject-row__tag--owner': binding.relation_type === 'owner',
                    'subject-row__tag--tenant': binding.relation_type === 'tenant',
                  }"
                >{{ relationLabel(binding.relation_type) }}</text>
                <text v-if="binding.is_primary" class="subject-row__tag subject-row__tag--primary">主要</text>
                <text
                  v-for="code in marksFor(binding)"
                  :key="code"
                  class="subject-row__mark"
                  :style="markStyle(code)"
                >{{ roomMarkLabel(code) }}</text>
              </view>
            </view>
          </view>
          <text v-else class="subject-slot__empty">尚未绑定{{ relation.label }}</text>
          <text v-if="!bindingsFor(relation.relationType).length" class="subject-slot__hint">
            可绑定{{ relation.label }}信息，便于管理车位归属
          </text>
        </view>
        <view
          v-if="editable"
          class="subject-slot__add"
          role="button"
          :data-testid="`add-parking-${relation.relationType}`"
          @click="emit('add', relation.relationType)"
>{{ bindingsFor(relation.relationType).length ? "变更" : "绑定" }}</view>
      </view>

      <view
        v-for="binding in extraBindings"
        :key="binding.binding_id"
        class="subject-slot subject-slot--extra subject-row--interactive"
        role="listitem"
        @click="emit('open')"
      >
        <view class="subject-row__identity">
          <text class="subject-row__name">{{ binding.subject.display_name }}</text>
          <text
            class="subject-row__tag"
            :class="{
              'subject-row__tag--owner': binding.relation_type === 'owner',
              'subject-row__tag--tenant': binding.relation_type === 'tenant',
            }"
          >{{ relationLabel(binding.relation_type) }}</text>
          <text v-if="binding.is_primary" class="subject-row__tag subject-row__tag--primary">主要</text>
          <text
            v-for="code in marksFor(binding)"
            :key="code"
            class="subject-row__mark"
            :style="markStyle(code)"
          >{{ roomMarkLabel(code) }}</text>
        </view>
      </view>
    </view>
  </section>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

/* 设计稿：业主信息、租户信息各自成卡 */
.parking-subject-summary { display: flex; flex-direction: column; gap: 18rpx; }
.subject-slot, .subject-row__identity { display: flex; align-items: center; }
.subject-slot { justify-content: space-between; gap: $spacing-2; }
.subject-slot__label, .subject-row__name { color: $color-text-primary; font-size: $font-title-small; font-weight: 750; }
.subject-slot__empty { color: $color-text-primary; font-size: $font-body; font-weight: 700; }
.subject-slot__hint { color: $color-text-muted; font-size: $font-caption; line-height: 32rpx; }
.parking-subject-summary__list { display: flex; flex-direction: column; gap: 18rpx; }
.subject-slot { min-height: 96rpx; padding: 20rpx 24rpx; align-items: flex-start; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-card; }
.subject-slot__main, .subject-slot__bindings { display: flex; min-width: 0; flex-direction: column; gap: $spacing-half; }
.subject-slot__bindings { gap: $spacing-1; }
.subject-row__identity { flex-wrap: wrap; gap: $spacing-1; }
.subject-row__tag, .subject-row__mark { padding: 4rpx 10rpx; font-size: $font-caption; border: 1rpx solid transparent; border-radius: $radius-sm; }
.subject-row__tag { color: $color-text-secondary; background: $color-tag-neutral; }
.subject-row__tag--owner { color: $color-primary-text; background: $color-primary-soft; border-color: $color-primary-border; }
.subject-row__tag--tenant { color: $color-success; background: $color-success-soft; border-color: rgba(25, 135, 84, 0.22); }
.subject-row__tag--primary { color: $color-primary-text; background: $color-primary-soft; }
.subject-row__mark { background: $color-surface; }
.subject-slot__add { flex: 0 0 auto; padding: 10rpx 22rpx; color: $color-primary; font-size: 22rpx; font-weight: 700; background: $color-primary-soft; border: 1rpx solid $color-primary-border; border-radius: $radius-pill; }
.subject-slot--extra { justify-content: flex-start; }
.subject-row--interactive { cursor: pointer; }
</style>
