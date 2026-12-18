<script setup lang="ts">
import { computed, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSearchSelect, { type AppSearchOption } from "@/components/base/AppSearchSelect.vue";
import AppSelectField, { type AppSelectOption } from "@/components/base/AppSelectField.vue";
import {
  buildVehicleSearchInput,
  createVehicleDraft,
  validateOptionalUnbindReason,
  validateVehicleDraft,
  VEHICLE_PLATE_COLOR_OPTIONS,
  VEHICLE_SEARCH_MODE_OPTIONS,
  VEHICLE_TYPE_OPTIONS,
  vehiclePlateColorLabel,
  vehicleTypeLabel,
  type VehicleDraft,
  type VehicleDraftField,
  type VehicleSearchMode,
} from "@/pages/building/model";
import { searchVehicles, type VehicleSearchItemData } from "@/services/buildings";
import {
  bindParkingVehicle,
  listParkingVehicles,
  unbindParkingVehicle,
  type ParkingVehicleBindingData,
  type ParkingVehicleRelationType,
} from "@/services/parking";

type OperationMode = "create" | "bind" | "sensitive" | "unbind" | null;

const props = defineProps<{
  ledgerId: string;
  spaceId: string;
  items: readonly ParkingVehicleBindingData[];
  editable: boolean;
}>();

const emit = defineEmits<{ refresh: []; success: [message: string] }>();
const operationMode = ref<OperationMode>(null);
const activeBinding = ref<ParkingVehicleBindingData | null>(null);
const operationLoading = ref(false);
const loadingBindingId = ref("");
const operationError = ref("");
const invalidField = ref<VehicleDraftField | "vehicleId" | "reason" | null>(null);
const validationMessage = ref("");
const unbindReason = ref("");
const vehicleDraft = reactive<VehicleDraft>(createVehicleDraft());
const relationType = ref<ParkingVehicleRelationType>("resident");
const primaryValue = ref("yes");
const existingVehicleId = ref("");
const vehicleSearchMode = ref<VehicleSearchMode>("plate");
const vehicleSearchQuery = ref("");
const vehicleSearchLoading = ref(false);
const vehicleSearchLoadingMore = ref(false);
const vehicleSearchSearched = ref(false);
const vehicleSearchResults = ref<VehicleSearchItemData[]>([]);
const vehicleSearchNextCursor = ref<string | null>(null);
const vehicleSearchHasMore = ref(false);

const relationOptions: ReadonlyArray<AppSelectOption> = [
  { value: "resident", label: "常驻车辆" },
  { value: "tenant", label: "租户车辆" },
  { value: "visitor", label: "访客车辆" },
  { value: "other", label: "其他" },
];
const primaryOptions: ReadonlyArray<AppSelectOption> = [
  { value: "yes", label: "主要车辆" },
  { value: "no", label: "普通车辆" },
];
const vehicleFieldError = computed(() => (field: VehicleDraftField) =>
  invalidField.value === field ? validationMessage.value : "",
);
const searchOptions = computed<AppSearchOption[]>(() => {
  const boundIds = new Set(props.items.map((item) => item.vehicle.vehicle_id));
  return vehicleSearchResults.value
    .filter((item) => !boundIds.has(item.vehicle.vehicle_id))
    .map((item) => ({
      id: item.vehicle.vehicle_id,
      title: item.vehicle.display_plate_number,
      description: [
        vehiclePlateColorLabel(item.vehicle.plate_color),
        vehicleTypeLabel(item.vehicle.vehicle_type),
        item.vehicle.brand,
      ]
        .filter(Boolean)
        .join(" · "),
      meta: item.room_labels.length ? item.room_labels.join("；") : "当前小区已有车辆",
    }));
});
const operationTitle = computed(() => {
  if (operationMode.value === "create") return "新建车辆并绑定";
  if (operationMode.value === "bind") return "绑定已有车辆";
  if (operationMode.value === "sensitive") return "完整车牌";
  if (operationMode.value === "unbind") return "解除车辆关系";
  return "";
});

function relationLabel(value: ParkingVehicleRelationType): string {
  return relationOptions.find((item) => item.value === value)?.label ?? value;
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function replaceVehicleDraft(next: VehicleDraft) {
  vehicleDraft.plateNumber = next.plateNumber;
  vehicleDraft.plateColor = next.plateColor;
  vehicleDraft.vehicleType = next.vehicleType;
  vehicleDraft.brand = next.brand;
  vehicleDraft.relationType = next.relationType;
}

function resetValidation() {
  invalidField.value = null;
  validationMessage.value = "";
  operationError.value = "";
}

function closeOperation() {
  operationMode.value = null;
  activeBinding.value = null;
  existingVehicleId.value = "";
  vehicleSearchQuery.value = "";
  vehicleSearchResults.value = [];
  vehicleSearchNextCursor.value = null;
  vehicleSearchHasMore.value = false;
  vehicleSearchSearched.value = false;
  resetValidation();
}

function openCreate() {
  closeOperation();
  replaceVehicleDraft(createVehicleDraft());
  relationType.value = "resident";
  primaryValue.value = props.items.some((item) => item.is_primary) ? "no" : "yes";
  operationMode.value = "create";
}

function openBind() {
  closeOperation();
  relationType.value = "resident";
  primaryValue.value = props.items.some((item) => item.is_primary) ? "no" : "yes";
  operationMode.value = "bind";
  void runSearch();
}

async function openSensitive(binding: ParkingVehicleBindingData) {
  if (loadingBindingId.value || operationLoading.value) return;
  loadingBindingId.value = binding.binding_id;
  operationError.value = "";
  try {
    const data = await listParkingVehicles(props.ledgerId, props.spaceId, true);
    const sensitive = data.items.find((item) => item.binding_id === binding.binding_id);
    if (!sensitive?.vehicle.full_plate_number) throw new Error("vehicle missing");
    activeBinding.value = sensitive;
    operationMode.value = "sensitive";
  } catch (error) {
    operationError.value = errorText(error, "完整车牌加载失败，请稍后重试");
  } finally {
    loadingBindingId.value = "";
  }
}

function openUnbind(binding: ParkingVehicleBindingData) {
  closeOperation();
  activeBinding.value = binding;
  unbindReason.value = "";
  operationMode.value = "unbind";
}

async function runSearch() {
  const input = buildVehicleSearchInput(vehicleSearchMode.value, vehicleSearchQuery.value);
  if (!input.ok) {
    operationError.value = input.message;
    vehicleSearchResults.value = [];
    vehicleSearchNextCursor.value = null;
    vehicleSearchHasMore.value = false;
    vehicleSearchSearched.value = true;
    return;
  }
  vehicleSearchLoading.value = true;
  operationError.value = "";
  try {
    const result = await searchVehicles(input.value);
    vehicleSearchResults.value = result.items;
    vehicleSearchNextCursor.value = result.next_cursor;
    vehicleSearchHasMore.value = result.has_more;
    vehicleSearchSearched.value = true;
  } catch (error) {
    operationError.value = errorText(error, "车辆搜索失败，请稍后重试");
  } finally {
    vehicleSearchLoading.value = false;
  }
}

async function loadMoreVehicles() {
  if (!vehicleSearchHasMore.value || !vehicleSearchNextCursor.value) return;
  const input = buildVehicleSearchInput(vehicleSearchMode.value, vehicleSearchQuery.value);
  if (!input.ok) return;
  vehicleSearchLoadingMore.value = true;
  operationError.value = "";
  try {
    const result = await searchVehicles({
      ...input.value,
      cursor: vehicleSearchNextCursor.value,
    });
    const merged = [...vehicleSearchResults.value, ...result.items].slice(0, 100);
    vehicleSearchResults.value = merged;
    vehicleSearchNextCursor.value = result.next_cursor;
    vehicleSearchHasMore.value = result.has_more && merged.length < 100;
  } catch (error) {
    operationError.value = errorText(error, "更多车辆加载失败，请重试");
  } finally {
    vehicleSearchLoadingMore.value = false;
  }
}

async function finishMutation(message: string) {
  closeOperation();
  emit("success", message);
  emit("refresh");
}

async function submitCreate() {
  resetValidation();
  const result = validateVehicleDraft(vehicleDraft);
  if (!result.ok) {
    invalidField.value = result.field;
    validationMessage.value = result.message;
    return;
  }
  operationLoading.value = true;
  try {
    await bindParkingVehicle(props.ledgerId, props.spaceId, {
      vehicle: result.value.vehicle,
      relation_type: relationType.value,
      is_primary: primaryValue.value === "yes",
      source: "manual",
    });
    await finishMutation("车辆已创建并绑定");
  } catch (error) {
    operationError.value = errorText(error, "车辆绑定失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

async function submitExisting() {
  resetValidation();
  if (!existingVehicleId.value) {
    invalidField.value = "vehicleId";
    validationMessage.value = "请选择要绑定的车辆";
    return;
  }
  operationLoading.value = true;
  try {
    await bindParkingVehicle(props.ledgerId, props.spaceId, {
      vehicle_id: existingVehicleId.value,
      relation_type: relationType.value,
      is_primary: primaryValue.value === "yes",
      source: "manual",
    });
    await finishMutation("已有车辆已绑定");
  } catch (error) {
    operationError.value = errorText(error, "已有车辆绑定失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

async function submitUnbind() {
  if (!activeBinding.value) return;
  const result = validateOptionalUnbindReason(unbindReason.value);
  if (!result.ok) {
    invalidField.value = "reason";
    validationMessage.value = result.message;
    return;
  }
  operationLoading.value = true;
  try {
    await unbindParkingVehicle(
      props.ledgerId,
      props.spaceId,
      activeBinding.value.binding_id,
      { version: activeBinding.value.version, reason: result.value },
    );
    await finishMutation("车辆关系已解除");
  } catch (error) {
    operationError.value = errorText(error, "车辆关系解除失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}
</script>

<template>
  <section class="parking-relation" aria-labelledby="parking-vehicle-title">
    <view class="parking-relation__heading">
      <view>
        <text id="parking-vehicle-title" class="parking-relation__title">登记车辆</text>
        <text class="parking-relation__summary">
          {{ items.length ? `${items.length} 个有效关系` : "常驻、租户、访客与其他车辆" }}
        </text>
      </view>
      <view v-if="editable" class="parking-relation__actions">
        <view class="pill-action relation-chip" role="button" @click="openCreate">{{ items.length ? "+ 添加" : "新建车辆" }}</view>
        <view
          v-if="items.length"
          class="pill-action pill-action--ghost relation-chip relation-chip--ghost"
          role="button"
          @click="openBind"
        >绑定已有 ›</view>
      </view>
    </view>

    <view v-if="items.length" class="parking-relation__list" role="list">
      <view v-for="binding in items" :key="binding.binding_id" class="relation-row" role="listitem">
        <view class="relation-row__main">
          <view class="relation-row__identity">
            <text class="relation-row__name relation-row__plate">{{ binding.vehicle.display_plate_number }}</text>
            <text class="relation-row__tag">{{ relationLabel(binding.relation_type) }}</text>
            <text v-if="binding.is_primary" class="relation-row__tag relation-row__tag--primary">主要</text>
          </view>
          <text class="relation-row__meta">
            {{ vehiclePlateColorLabel(binding.vehicle.plate_color) }} ·
            {{ vehicleTypeLabel(binding.vehicle.vehicle_type) }}
            <template v-if="binding.vehicle.brand"> · {{ binding.vehicle.brand }}</template>
          </text>
        </view>
        <view v-if="editable" class="parking-relation__actions">
          <button class="pill-action relation-pill" :disabled="loadingBindingId === binding.binding_id" @click="openSensitive(binding)">{{ loadingBindingId === binding.binding_id ? "加载中…" : "完整车牌" }}</button>
          <button class="pill-action relation-pill relation-pill--danger" @click="openUnbind(binding)">解除</button>
        </view>
      </view>
    </view>
    <view v-else class="parking-relation__empty">
      <AppIcon class="parking-relation__empty-icon" name="car" tone="primary" :size="32" decorative />
      <text class="parking-relation__empty-text">尚未登记车辆；普通主体联系人不会误算为已占用。</text>
      <text
        v-if="editable"
        class="parking-relation__empty-link"
        role="button"
        @click="openBind"
      >绑定已有车辆 ›</text>
    </view>

    <view v-if="operationMode" class="operation-panel">
      <view class="parking-relation__heading">
        <view>
          <text class="parking-relation__title">{{ operationTitle }}</text>
          <text v-if="activeBinding" class="parking-relation__summary">{{ activeBinding.vehicle.display_plate_number }}</text>
        </view>
        <AppButton variant="ghost" :block="false" :disabled="operationLoading" @click="closeOperation">关闭</AppButton>
      </view>

      <template v-if="operationMode === 'create'">
        <AppFormField v-model="vehicleDraft.plateNumber" label="车牌号" placeholder="如 京A12345" uppercase :error="vehicleFieldError('plateNumber')" />
        <view class="operation-grid">
          <AppSelectField v-model="vehicleDraft.plateColor" label="车牌颜色" :options="VEHICLE_PLATE_COLOR_OPTIONS" />
          <AppSelectField v-model="vehicleDraft.vehicleType" label="车辆类型" :options="VEHICLE_TYPE_OPTIONS" />
        </view>
        <AppFormField v-model="vehicleDraft.brand" label="品牌车型" placeholder="选填，如 比亚迪 汉" :error="vehicleFieldError('brand')" />
      </template>

      <template v-else-if="operationMode === 'bind'">
        <AppSelectField v-model="vehicleSearchMode" label="搜索方式" :options="VEHICLE_SEARCH_MODE_OPTIONS" />
        <AppSearchSelect
          v-model:query="vehicleSearchQuery"
          label="搜索当前小区车辆"
          :placeholder="vehicleSearchMode === 'plate' ? '输入完整车牌号' : '输入品牌，可留空查看最近车辆'"
          :results="searchOptions"
          :selected-id="existingVehicleId"
          :loading="vehicleSearchLoading"
          :searched="vehicleSearchSearched"
          @search="runSearch"
          @select="existingVehicleId = $event"
        />
        <AppButton
          v-if="vehicleSearchHasMore"
          variant="secondary"
          :loading="vehicleSearchLoadingMore"
          :disabled="operationLoading"
          @click="loadMoreVehicles"
        >加载更多车辆</AppButton>
        <AppNotice v-if="invalidField === 'vehicleId'" tone="error" title="请选择车辆" :description="validationMessage" />
      </template>

      <template v-if="operationMode === 'create' || operationMode === 'bind'">
        <view class="operation-grid">
          <AppSelectField v-model="relationType" label="关系类型" :options="relationOptions" />
          <AppSelectField v-model="primaryValue" label="使用优先级" :options="primaryOptions" />
        </view>
        <AppNotice tone="info" title="主要车辆约束" description="同一车辆同一时段只能作为一个车位的主要车辆，避免重复占用。" />
      </template>

      <template v-else-if="operationMode === 'sensitive'">
        <AppNotice tone="warning" title="正在查看敏感资料" description="完整车牌只在本次显式操作中显示，请勿转发。" />
        <view class="sensitive-plate">{{ activeBinding?.vehicle.full_plate_number }}</view>
      </template>

      <template v-else-if="operationMode === 'unbind'">
        <AppNotice tone="warning" title="解除后保留历史" description="解除最后一个主要主体和主要车辆后，车位会自动回到空位。" />
        <AppFormField v-model="unbindReason" label="解除原因（选填）" placeholder="可选，例如：租户退租" :error="invalidField === 'reason' ? validationMessage : ''" />
      </template>

      <AppNotice v-if="operationError" tone="error" title="操作未完成" :description="operationError" />
      <AppButton
        v-if="operationMode !== 'sensitive'"
        :variant="operationMode === 'unbind' ? 'danger' : 'primary'"
        :loading="operationLoading"
        @click="operationMode === 'create' ? submitCreate() : operationMode === 'bind' ? submitExisting() : submitUnbind()"
      >{{ operationMode === 'create' ? '创建并绑定' : operationMode === 'bind' ? '绑定已有车辆' : '确认解除关系' }}</AppButton>
    </view>
  </section>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.parking-relation { display: flex; padding-top: $spacing-2; flex-direction: column; gap: $spacing-1-5; border-top: 2rpx solid $color-border; }
.parking-relation__heading, .relation-row, .relation-row__identity, .parking-relation__actions { display: flex; align-items: center; }
.parking-relation__heading, .relation-row { justify-content: space-between; gap: $spacing-2; }
.parking-relation__heading > view:first-child, .relation-row__main { display: flex; min-width: 0; flex-direction: column; gap: $spacing-half; }
.parking-relation__title, .relation-row__name { color: $color-text-primary; font-size: $font-body-large; font-weight: 750; }
.relation-row__plate { letter-spacing: 2rpx; }
.parking-relation__summary, .relation-row__meta { color: $color-text-secondary; font-size: $font-small; line-height: 36rpx; }
.parking-relation__actions, .relation-row__identity { flex-wrap: wrap; gap: $spacing-1; }
.parking-relation__list { border-top: 2rpx solid $color-border-subtle; }
.relation-row { min-height: 108rpx; padding: $spacing-1-5 0; border-bottom: 2rpx solid $color-border-subtle; }
.relation-row__tag { padding: 4rpx 10rpx; color: $color-text-secondary; font-size: $font-caption; background: $color-tag-neutral; border-radius: $radius-sm; }
.relation-row__tag--primary { color: $color-primary-text; background: $color-primary-soft; }
.parking-relation__empty {
  display: flex;
  min-height: 112rpx;
  padding: 0 28rpx;
  align-items: center;
  gap: 20rpx;
}
.parking-relation__empty-text { flex: 1; min-width: 0; }
.parking-relation__empty-link { color: #c2410c; font-size: 25rpx; font-weight: 800; line-height: 44rpx; white-space: nowrap; }
.operation-panel { display: flex; padding: $spacing-2; flex-direction: column; gap: $spacing-1-5; background: $color-surface-subtle; border: 2rpx solid $color-border; border-radius: $radius-md; }
.operation-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-1-5; }
.sensitive-plate { padding: $spacing-2; font-size: $font-title; font-weight: 800; letter-spacing: 8rpx; text-align: center; background: $color-warning-soft; border: 2rpx solid $color-warning; border-radius: $radius-md; }

@media (max-width: 520px) {
  .parking-relation__heading, .relation-row { align-items: stretch; flex-direction: column; }
  .parking-relation__actions { justify-content: flex-start; }
}

@media (max-width: 360px) { .operation-grid { grid-template-columns: 1fr; } }

.relation-pill { margin: 0; }
.relation-pill::after { border: 0; }
.relation-pill:disabled { opacity: 0.6; }
.relation-pill--danger { color: $color-error; background: transparent; border-color: transparent; }
</style>
