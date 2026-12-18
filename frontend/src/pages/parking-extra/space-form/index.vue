<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { onLoad } from "@dcloudio/uni-app";

import BottomActionBar from "@/pages/parking-extra/components/BottomActionBar.vue";
import AppNumberStepper from "@/components/base/AppNumberStepper.vue";
import { useAssetRepository } from "@/composables/useAssetRepository";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { useVipAccess } from "@/composables/useVipAccess";
import { getAssetErrorMessage } from "@/domain/assets/errors";
import {
  PARKING_MECHANICAL_LEVEL_LABELS,
  PARKING_SPACE_TYPE_LABELS,
} from "@/domain/assets/presentation";
import type {
  FeeSummaryStatus,
  ParkingMechanicalLevel,
  ParkingOccupancyStatus,
  ParkingSpaceType,
} from "@/domain/assets/types";
import { useAssetContextStore } from "@/stores/asset-context";

useProtectedPage();
const { repository } = useAssetRepository();
const contextStore = useAssetContextStore();
const vip = useVipAccess();
const spaceId = ref("");
const saving = ref(false);
const errorMessage = ref("");
const SPACE_TYPE_ORDER: ParkingSpaceType[] = ["normal", "tandem", "accessible", "mechanical"];
const MECHANICAL_ORDER: ParkingMechanicalLevel[] = ["upper", "middle", "lower"];
const spaceTypeLabels = SPACE_TYPE_ORDER.map((type) => PARKING_SPACE_TYPE_LABELS[type]);
const mechanicalLabels = MECHANICAL_ORDER.map((level) => PARKING_MECHANICAL_LEVEL_LABELS[level]);
const spaceTypeIndex = computed(() => SPACE_TYPE_ORDER.indexOf(form.spaceType));
const mechanicalIndex = computed(() =>
  form.mechanicalLevel ? MECHANICAL_ORDER.indexOf(form.mechanicalLevel) : 0,
);

function onSpaceTypeChange(event: { detail?: { value?: string | number } }) {
  const index = Number(event?.detail?.value ?? 0);
  const next = SPACE_TYPE_ORDER[index] ?? "normal";
  form.spaceType = next;
  // 机械车位必须有层；换成别的类型就把层清掉，避免留下无意义的字段
  form.mechanicalLevel = next === "mechanical" ? (form.mechanicalLevel ?? "upper") : null;
}

function onMechanicalChange(event: { detail?: { value?: string | number } }) {
  const index = Number(event?.detail?.value ?? 0);
  form.mechanicalLevel = MECHANICAL_ORDER[index] ?? "upper";
}

const form = reactive({
  spaceNo: "",
  floorNo: "",
  zoneCode: "",
  positionOrder: 1,
  spaceType: "normal" as ParkingSpaceType,
  mechanicalLevel: null as ParkingMechanicalLevel | null,
  occupancyStatus: "vacant" as ParkingOccupancyStatus,
  assetStatus: "active" as "active",
  parkingFeeStatus: "none" as FeeSummaryStatus,
  ownerSummary: "",
  vehicleSummary: "",
  note: "",
  version: 1,
});

async function load(id: string) {
  const space = await repository.value.getParkingSpace(id);
  form.spaceNo = space.spaceNo;
  form.floorNo = space.floorNo;
  form.zoneCode = space.zoneCode;
  form.positionOrder = space.positionOrder;
  form.spaceType = space.spaceType;
  form.mechanicalLevel = space.mechanicalLevel;
  form.occupancyStatus = space.occupancyStatus;
  form.assetStatus = "active";
  form.parkingFeeStatus = space.parkingFeeStatus;
  form.ownerSummary = space.ownerSummary;
  form.vehicleSummary = space.vehicleSummary;
  form.note = space.note;
  form.version = space.version;
}

onLoad(async (query) => {
  if (typeof query?.id === "string") {
    const redirect = `/pages/parking-extra/space-form/index?id=${encodeURIComponent(query.id)}`;
    if (!(await vip.guardScene("parking", redirect))) return;
    spaceId.value = query.id;
    await load(query.id);
  }
});

async function save() {
  if (!contextStore.can("parking.write") || saving.value) return;
  errorMessage.value = "";
  if (!form.spaceNo.trim() || !form.floorNo.trim() || !form.zoneCode.trim()) {
    errorMessage.value = "车位编号、楼层和分区不能为空";
    return;
  }
  saving.value = true;
  try {
    await repository.value.saveParkingSpace(spaceId.value, {
      spaceNo: form.spaceNo,
      floorNo: form.floorNo,
      zoneCode: form.zoneCode,
      positionOrder: form.positionOrder,
      spaceType: form.spaceType,
      mechanicalLevel: form.spaceType === "mechanical" ? (form.mechanicalLevel ?? "upper") : null,
      version: form.version,
    });
    uni.showToast({ title: "车位资料已保存", icon: "success" });
    setTimeout(() => uni.navigateBack(), 350);
  } catch (error) {
    errorMessage.value = getAssetErrorMessage(error);
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <view class="asset-page asset-page--with-actions">
    <view class="asset-form-card">
      <view class="asset-form-row"><text class="asset-label">车位编号 <text class="asset-required">*</text></text><input v-model="form.spaceNo" class="asset-input" :maxlength="40" placeholder="请输入车位编号" /></view>
      <view class="location-row">
        <view class="asset-form-row"><text class="asset-label">楼层</text><input v-model="form.floorNo" class="asset-input" :maxlength="12" placeholder="如 B1" /></view>
        <view class="asset-form-row"><text class="asset-label">分区</text><input v-model="form.zoneCode" class="asset-input" :maxlength="8" placeholder="如 A" /></view>
      </view>
      <view class="asset-form-row"><text class="asset-label">显示顺序</text><AppNumberStepper v-model="form.positionOrder" :min="1" :max="9999" label="显示顺序" /></view>
      <view class="asset-form-row asset-form-row--stack">
        <text class="asset-label">车位类型</text>
        <picker mode="selector" :range="spaceTypeLabels" :value="spaceTypeIndex" data-testid="space-form-type" @change="onSpaceTypeChange">
          <view class="asset-input asset-input--picker"><text>{{ PARKING_SPACE_TYPE_LABELS[form.spaceType] }}</text><text class="asset-picker-chevron">⌄</text></view>
        </picker>
      </view>
      <view v-if="form.spaceType === 'mechanical'" class="asset-form-row asset-form-row--stack">
        <text class="asset-label">机械层</text>
        <picker mode="selector" :range="mechanicalLabels" :value="mechanicalIndex" data-testid="space-form-mechanical" @change="onMechanicalChange">
          <view class="asset-input asset-input--picker"><text>{{ form.mechanicalLevel ? PARKING_MECHANICAL_LEVEL_LABELS[form.mechanicalLevel] : "请选择" }}</text><text class="asset-picker-chevron">⌄</text></view>
        </picker>
      </view>
      <text v-if="errorMessage" class="asset-error form-error">{{ errorMessage }}</text>
    </view>
    <BottomActionBar :actions="[{ label: '保存车位', type: 'primary', loading: saving, disabled: !contextStore.can('parking.write') }]" @action="save" />
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.location-row { display: grid; grid-template-columns: 1fr 1fr; gap: 20rpx; }
.asset-form-row--stack { display: flex; flex-direction: column; gap: 10rpx; }
.asset-input--picker { display: flex; align-items: center; justify-content: space-between; color: $color-text-primary; }
.asset-picker-chevron { color: $color-text-muted; }
.form-error { padding-bottom: 24rpx; }
</style>
