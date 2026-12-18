<script setup lang="ts">
import { computed, ref, watch } from "vue";

import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSelectField from "@/components/base/AppSelectField.vue";
import { ApiClientError } from "@/api/response";
import { createUnitRoom } from "@/services/buildings";

export type RoomCreateUnit = {
  unit_id: string;
  unit_no: number;
  name: string;
};

const props = defineProps<{
  open: boolean;
  units: readonly RoomCreateUnit[];
  defaultUnitNo: number | null;
  buildingVersion: number;
}>();

const emit = defineEmits<{
  close: [];
  created: [];
}>();

const unitNo = ref("1");
const floorNo = ref("1");
const roomNo = ref("");
const submitting = ref(false);
const error = ref("");
const unitOptions = computed(() =>
  props.units.map((unit) => ({
    value: String(unit.unit_no),
    label: unit.name || `${unit.unit_no}单元`,
  })),
);

function resetDraft() {
  const fallback =
    props.defaultUnitNo ?? props.units[0]?.unit_no ?? 1;
  unitNo.value = String(fallback);
  floorNo.value = "1";
  roomNo.value = "";
  error.value = "";
  submitting.value = false;
}

watch(
  () => props.open,
  (open) => {
    if (open) resetDraft();
  },
);

function close() {
  if (submitting.value) return;
  emit("close");
}

function errorText(caught: unknown, fallback: string): string {
  return caught instanceof ApiClientError ? caught.message : fallback;
}

async function submit() {
  if (submitting.value) return;
  error.value = "";
  const unit = props.units.find((item) => String(item.unit_no) === unitNo.value);
  if (!unit) {
    error.value = "请选择单元";
    return;
  }
  // 楼层允许 J、Z、3A、夹层这类现场叫法：只去空白，纯数字才校验范围。
  const floor = floorNo.value.trim();
  if (!floor) {
    error.value = "请填写楼层";
    return;
  }
  if (floor.length > 16) {
    error.value = "楼层最多 16 个字";
    return;
  }
  if (/^-?\d+$/.test(floor)) {
    const numeric = Number(floor);
    if (numeric === 0 || numeric < -20 || numeric > 200) {
      error.value = "数字楼层需在 -20 到 200 之间，且不能为 0";
      return;
    }
  }
  const room = roomNo.value.trim();
  if (!room || room.length > 16) {
    error.value = "户号需为 1 到 16 个字";
    return;
  }
  submitting.value = true;
  try {
    await createUnitRoom(unit.unit_id, {
      floor_no: floor,
      room_no: room,
      version: props.buildingVersion,
    });
    uni.showToast({ title: "户号已新增", icon: "success" });
    emit("created");
  } catch (caught) {
    error.value = errorText(caught, "新增户号失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <view v-if="open" class="room-create" role="dialog" aria-modal="true">
    <view class="room-create__backdrop" @click="close" @touchmove.stop />
    <view class="room-create__panel">
      <view class="room-create__head">
        <text class="room-create__title">新增户号</text>
        <view class="room-create__close" role="button" aria-label="关闭新增户号" @click="close">
          <AppIcon name="x-circle" tone="muted" :size="40" decorative />
        </view>
      </view>
      <view class="room-create__form">
        <AppSelectField v-model="unitNo" label="单元" :options="unitOptions" :disabled="submitting" />
        <AppFormField
          v-model="floorNo"
          label="楼层"
          placeholder="如 6、B1、J、3A、夹层"
          :maxlength="16"
          :help="'数字楼层支持 -20 到 200；也可直接填 J、Z、3A 这类叫法'"
          :disabled="submitting"
          required
        />
        <AppFormField
          v-model="roomNo"
          label="户号"
          placeholder="例如 601"
          :help="`会按 ${floorNo || '楼层'}-${roomNo || '户号'} 生成显示名`"
          :disabled="submitting"
          required
        />
        <AppNotice v-if="error" tone="error" title="新增失败" :description="error" />
      </view>
      <view class="room-create__actions">
        <AppButton variant="secondary" :disabled="submitting" @click="close">取消</AppButton>
        <AppButton :loading="submitting" @click="submit">新增户号</AppButton>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.room-create {
  position: fixed;
  z-index: 60;
  inset: 0;
  display: flex;
  align-items: flex-end;
}

.room-create__backdrop {
  position: absolute;
  inset: 0;
  background: rgba(35, 24, 21, 0.42);
}

.room-create__panel {
  position: relative;
  z-index: 1;
  width: 100%;
  max-height: 86vh;
  padding: $spacing-2 $spacing-2 calc($spacing-2 + env(safe-area-inset-bottom));
  overflow-y: auto;
  background: $color-surface;
  border-radius: $radius-card $radius-card 0 0;
}

.room-create__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
}

.room-create__title {
  color: $color-text-primary;
  font-size: $font-title;
  font-weight: 800;
}

.room-create__close {
  display: flex;
  width: $touch-min;
  min-width: $touch-min;
  height: $touch-min;
  align-items: center;
  justify-content: center;
  border-radius: $radius-pill;
}

.room-create__form {
  display: flex;
  margin-top: $spacing-2;
  flex-direction: column;
  gap: $spacing-2;
}

.room-create__actions {
  display: flex;
  margin-top: $spacing-3;
  gap: $spacing-2;
}
</style>
