<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSearchSelect, {
  type AppSearchOption,
} from "@/components/base/AppSearchSelect.vue";
import AppSelectField from "@/components/base/AppSelectField.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import {
  buildVehicleSearchInput,
  createVehicleDraft,
  validateExistingVehicleBinding,
  validateUnbindReason,
  validateVehicleDraft,
  VEHICLE_PLATE_COLOR_OPTIONS,
  VEHICLE_RELATION_OPTIONS,
  VEHICLE_SEARCH_MODE_OPTIONS,
  VEHICLE_TYPE_OPTIONS,
  vehiclePlateColorLabel,
  vehicleRelationLabel,
  vehicleTypeLabel,
  type VehicleDraft,
  type VehicleDraftField,
  type VehicleSearchMode,
} from "@/pages/building/model";
import {
  bindRoomVehicle,
  listRoomVehicles,
  searchVehicles,
  unbindRoomVehicle,
  type RoomVehicleBindingData,
  type RoomVehicleRelationType,
  type VehicleSearchItemData,
} from "@/services/buildings";

type VehicleStatus = "loading" | "ready" | "empty" | "error" | "no-permission";
type OperationMode = "create" | "bind" | "sensitive" | "unbind" | null;

const props = defineProps<{
  roomId: string;
  editable: boolean;
}>();

const status = ref<VehicleStatus>("loading");
const items = ref<RoomVehicleBindingData[]>([]);
const listError = ref("");
const operationMode = ref<OperationMode>(null);
const activeBinding = ref<RoomVehicleBindingData | null>(null);
const loadingBindingId = ref("");
const operationLoading = ref(false);
const operationError = ref("");
const invalidField = ref<VehicleDraftField | "vehicleId" | "reason" | null>(null);
const validationMessage = ref("");
const unbindReason = ref("");
const vehicleDraft = reactive<VehicleDraft>(createVehicleDraft());
const existingVehicleDraft = reactive({
  vehicleId: "",
  relationType: "resident" as RoomVehicleRelationType,
});
const vehicleSearchMode = ref<VehicleSearchMode>("plate");
const vehicleSearchQuery = ref("");
const vehicleSearchLoading = ref(false);
const vehicleSearchLoadingMore = ref(false);
const vehicleSearchSearched = ref(false);
const vehicleSearchResults = ref<VehicleSearchItemData[]>([]);
const vehicleSearchNextCursor = ref<string | null>(null);
const vehicleSearchHasMore = ref(false);
let vehicleSearchTimer: ReturnType<typeof setTimeout> | null = null;
let vehicleSearchSequence = 0;

const sectionSummary = computed(() =>
  status.value === "ready" ? `${items.value.length} 辆有效车辆` : "",
);
const operationTitle = computed(() => {
  if (operationMode.value === "create") return "新建车辆并绑定";
  if (operationMode.value === "bind") return "绑定已有车辆";
  if (operationMode.value === "sensitive") return "查看完整车牌";
  if (operationMode.value === "unbind") return "解除车辆关系";
  return "";
});
const vehicleFieldError = computed(() => (field: VehicleDraftField) =>
  invalidField.value === field ? validationMessage.value : "",
);
const vehicleSearchOptions = computed<AppSearchOption[]>(() => {
  const boundIds = new Set(items.value.map((item) => item.vehicle.vehicle_id));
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
      meta: item.room_labels.length
        ? item.room_labels.join("；")
        : "当前小区已有车辆",
    }));
});

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function resetValidation() {
  invalidField.value = null;
  validationMessage.value = "";
  operationError.value = "";
}

function closeOperation() {
  operationMode.value = null;
  activeBinding.value = null;
  vehicleSearchResults.value = [];
  vehicleSearchNextCursor.value = null;
  vehicleSearchHasMore.value = false;
  vehicleSearchQuery.value = "";
  vehicleSearchSearched.value = false;
  vehicleSearchSequence += 1;
  resetValidation();
}

function replaceVehicleDraft(next: VehicleDraft) {
  Object.assign(vehicleDraft, next);
}

async function loadVehicles() {
  if (!props.roomId) return;
  status.value = "loading";
  listError.value = "";
  try {
    const data = await listRoomVehicles(props.roomId);
    items.value = data.items;
    status.value = data.items.length ? "ready" : "empty";
  } catch (error) {
    items.value = [];
    status.value =
      error instanceof ApiClientError && error.statusCode === 403
        ? "no-permission"
        : "error";
    listError.value = errorMessage(error, "车辆关系加载失败，请稍后重试");
  }
}

function openCreate() {
  resetValidation();
  activeBinding.value = null;
  replaceVehicleDraft(createVehicleDraft());
  operationMode.value = "create";
}

function openBind() {
  resetValidation();
  activeBinding.value = null;
  existingVehicleDraft.vehicleId = "";
  existingVehicleDraft.relationType = "resident";
  vehicleSearchMode.value = "plate";
  vehicleSearchQuery.value = "";
  vehicleSearchResults.value = [];
  vehicleSearchNextCursor.value = null;
  vehicleSearchHasMore.value = false;
  vehicleSearchSearched.value = false;
  operationMode.value = "bind";
  void runVehicleSearch();
}

async function runVehicleSearch() {
  if (operationMode.value !== "bind") return;
  const input = buildVehicleSearchInput(
    vehicleSearchMode.value,
    vehicleSearchQuery.value,
  );
  if (!input.ok) {
    operationError.value = input.message;
    vehicleSearchResults.value = [];
    vehicleSearchNextCursor.value = null;
    vehicleSearchHasMore.value = false;
    vehicleSearchSearched.value = true;
    return;
  }
  const sequence = ++vehicleSearchSequence;
  vehicleSearchLoading.value = true;
  operationError.value = "";
  try {
    const data = await searchVehicles(input.value);
    if (sequence !== vehicleSearchSequence) return;
    vehicleSearchResults.value = data.items;
    vehicleSearchNextCursor.value = data.next_cursor;
    vehicleSearchHasMore.value = data.has_more;
    vehicleSearchSearched.value = true;
    if (
      existingVehicleDraft.vehicleId &&
      !data.items.some(
        (item) => item.vehicle.vehicle_id === existingVehicleDraft.vehicleId,
      )
    ) {
      existingVehicleDraft.vehicleId = "";
    }
  } catch (error) {
    if (sequence !== vehicleSearchSequence) return;
    vehicleSearchResults.value = [];
    vehicleSearchNextCursor.value = null;
    vehicleSearchHasMore.value = false;
    vehicleSearchSearched.value = true;
    operationError.value = errorMessage(error, "车辆搜索失败，请稍后重试");
  } finally {
    if (sequence === vehicleSearchSequence) {
      vehicleSearchLoading.value = false;
    }
  }
}

async function loadMoreVehicles() {
  if (!vehicleSearchHasMore.value || !vehicleSearchNextCursor.value) return;
  const input = buildVehicleSearchInput(vehicleSearchMode.value, vehicleSearchQuery.value);
  if (!input.ok) return;
  const sequence = vehicleSearchSequence;
  vehicleSearchLoadingMore.value = true;
  operationError.value = "";
  try {
    const data = await searchVehicles({
      ...input.value,
      cursor: vehicleSearchNextCursor.value,
    });
    if (sequence !== vehicleSearchSequence) return;
    const merged = [...vehicleSearchResults.value, ...data.items].slice(0, 100);
    vehicleSearchResults.value = merged;
    vehicleSearchNextCursor.value = data.next_cursor;
    vehicleSearchHasMore.value = data.has_more && merged.length < 100;
  } catch (error) {
    if (sequence === vehicleSearchSequence) {
      operationError.value = errorMessage(error, "更多车辆加载失败，请重试");
    }
  } finally {
    vehicleSearchLoadingMore.value = false;
  }
}

function selectVehicle(vehicleId: string) {
  existingVehicleDraft.vehicleId = vehicleId;
  operationError.value = "";
}

async function openSensitive(binding: RoomVehicleBindingData) {
  if (loadingBindingId.value || operationLoading.value) return;
  resetValidation();
  loadingBindingId.value = binding.binding_id;
  try {
    const data = await listRoomVehicles(props.roomId, true);
    const sensitiveBinding = data.items.find(
      (item) => item.binding_id === binding.binding_id,
    );
    if (!sensitiveBinding?.vehicle.full_plate_number) {
      operationError.value = "完整车牌未返回，请刷新后重试";
      return;
    }
    activeBinding.value = sensitiveBinding;
    operationMode.value = "sensitive";
  } catch (error) {
    operationError.value = errorMessage(error, "完整车牌加载失败，请稍后重试");
  } finally {
    loadingBindingId.value = "";
  }
}

function openUnbind(binding: RoomVehicleBindingData) {
  resetValidation();
  activeBinding.value = binding;
  unbindReason.value = "";
  operationMode.value = "unbind";
}

function confirmAction(title: string, content: string): Promise<boolean> {
  return new Promise((resolve) => {
    uni.showModal({
      title,
      content,
      confirmText: "确认",
      cancelText: "取消",
      success: (result) => resolve(result.confirm),
      fail: () => resolve(false),
    });
  });
}

async function finishMutation(successMessage: string) {
  closeOperation();
  await loadVehicles();
  uni.showToast({ title: successMessage, icon: "success" });
}

async function submitCreate() {
  if (operationLoading.value) return;
  resetValidation();
  const result = validateVehicleDraft(vehicleDraft);
  if (!result.ok) {
    invalidField.value = result.field;
    validationMessage.value = result.message;
    return;
  }
  operationLoading.value = true;
  try {
    await bindRoomVehicle(props.roomId, result.value);
    await finishMutation("车辆已绑定");
  } catch (error) {
    operationError.value = errorMessage(error, "车辆绑定失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

async function submitExistingBinding() {
  if (operationLoading.value) return;
  resetValidation();
  const result = validateExistingVehicleBinding(existingVehicleDraft);
  if (!result.ok) {
    invalidField.value = result.field;
    validationMessage.value = result.message;
    return;
  }
  operationLoading.value = true;
  try {
    await bindRoomVehicle(props.roomId, result.value);
    await finishMutation("已有车辆已绑定");
  } catch (error) {
    operationError.value = errorMessage(error, "已有车辆绑定失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

async function submitUnbind() {
  if (!activeBinding.value || operationLoading.value) return;
  resetValidation();
  const result = validateUnbindReason(unbindReason.value);
  if (!result.ok) {
    invalidField.value = "reason";
    validationMessage.value = result.message;
    return;
  }
  const confirmed = await confirmAction(
    "确认解除关系",
    `将解除${activeBinding.value.vehicle.display_plate_number}与当前户号的有效关系，历史记录仍会保留。`,
  );
  if (!confirmed) return;
  operationLoading.value = true;
  try {
    await unbindRoomVehicle(props.roomId, activeBinding.value.binding_id, {
      version: activeBinding.value.version,
      reason: result.value,
    });
    await finishMutation("车辆关系已解除");
  } catch (error) {
    operationError.value = errorMessage(error, "车辆关系解除失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

function submitOperation() {
  if (operationMode.value === "create") return submitCreate();
  if (operationMode.value === "bind") return submitExistingBinding();
  if (operationMode.value === "unbind") return submitUnbind();
}

watch(
  () => props.roomId,
  () => {
    closeOperation();
    void loadVehicles();
  },
  { immediate: true },
);

watch([vehicleSearchQuery, vehicleSearchMode], () => {
  if (operationMode.value !== "bind") return;
  if (vehicleSearchTimer) clearTimeout(vehicleSearchTimer);
  vehicleSearchTimer = setTimeout(() => {
    void runVehicleSearch();
  }, 350);
});

onBeforeUnmount(() => {
  if (vehicleSearchTimer) clearTimeout(vehicleSearchTimer);
});
</script>

<template>
  <section class="vehicles-section" aria-labelledby="room-vehicles-title">
    <view class="vehicles-section__heading">
      <view>
        <text id="room-vehicles-title" class="vehicles-section__title">户号车辆</text>
        <text v-if="sectionSummary" class="vehicles-section__summary">{{ sectionSummary }}</text>
      </view>
      <view v-if="editable" class="vehicles-section__heading-actions">
        <text
          class="vehicles-section__pill"
          role="button"
          :aria-disabled="operationLoading"
          data-testid="create-vehicle"
          @click="openCreate"
        >{{ status === "empty" || !items.length ? "新建车辆" : "+ 添加" }}</text>
        <text
          v-if="status === 'ready' && items.length"
          class="vehicles-section__ghost-link"
          role="button"
          data-testid="bind-existing-vehicle"
          @click="openBind"
        >绑定已有 ›</text>
      </view>
    </view>

    <AppNotice
      v-if="!editable"
      tone="info"
      title="车辆关系只读"
      description="当前户号状态不允许修改，也不能读取完整车牌，但仍可查看已有脱敏关系。"
    />

    <AppNotice
      v-if="operationError && !operationMode"
      tone="error"
      title="操作未完成"
      :description="operationError"
    />

    <AppStatePanel
      v-if="status === 'loading'"
      kind="loading"
      title="正在加载户号车辆"
      description="正在获取最新有效关系和脱敏车牌。"
    />
    <AppStatePanel
      v-else-if="status === 'empty'"
      kind="empty"
      compact
      icon-name="car"
      title="尚未登记户号车辆"
      action-label="绑定已有车辆"
      action-test-id="bind-existing-vehicle"
      @action="openBind"
    />
    <AppStatePanel
      v-else-if="status === 'no-permission'"
      kind="no-permission"
      title="无权查看户号车辆"
      :description="listError"
    />
    <AppStatePanel
      v-else-if="status === 'error'"
      kind="error"
      title="户号车辆加载失败"
      :description="listError"
      action-label="重新加载"
      @action="loadVehicles"
    />

    <view v-else class="vehicle-list" role="list">
      <view
        v-for="binding in items"
        :key="binding.binding_id"
        class="vehicle-row"
        role="listitem"
        :data-testid="`vehicle-row-${binding.vehicle.vehicle_id}`"
      >
        <view class="vehicle-row__main">
          <view class="vehicle-row__identity">
            <text class="vehicle-row__plate">
              {{ binding.vehicle.display_plate_number }}
            </text>
            <text class="vehicle-row__relation">
              {{ vehicleRelationLabel(binding.relation_type) }}
            </text>
          </view>
          <text class="vehicle-row__details">
            {{ vehiclePlateColorLabel(binding.vehicle.plate_color) }} ·
            {{ vehicleTypeLabel(binding.vehicle.vehicle_type) }}<template v-if="binding.vehicle.brand">
              · {{ binding.vehicle.brand }}</template
            >
          </text>
          <text class="vehicle-row__meta">
            车牌默认脱敏，完整号码仅在显式操作中显示
          </text>
        </view>
        <view v-if="editable" class="vehicle-row__actions">
          <AppButton
            variant="ghost"
            :block="false"
            :loading="loadingBindingId === binding.binding_id"
            :disabled="Boolean(loadingBindingId) || operationLoading"
            :data-testid="`sensitive-vehicle-${binding.vehicle.vehicle_id}`"
            @click="openSensitive(binding)"
          >
            完整车牌
          </AppButton>
          <AppButton
            variant="danger"
            :block="false"
            :disabled="Boolean(loadingBindingId) || operationLoading"
            :data-testid="`unbind-vehicle-${binding.vehicle.vehicle_id}`"
            @click="openUnbind(binding)"
          >
            解除
          </AppButton>
        </view>
      </view>
    </view>

    <view v-if="operationMode" class="operation-panel">
      <view class="operation-panel__heading">
        <view>
          <text class="operation-panel__title">{{ operationTitle }}</text>
          <text v-if="activeBinding" class="operation-panel__subject">
            {{ activeBinding.vehicle.display_plate_number }} ·
            {{ vehicleRelationLabel(activeBinding.relation_type) }}
          </text>
        </view>
        <AppButton
          variant="ghost"
          :block="false"
          :disabled="operationLoading"
          @click="closeOperation"
        >
          关闭
        </AppButton>
      </view>

      <template v-if="operationMode === 'create'">
        <AppFormField
          v-model="vehicleDraft.plateNumber"
          label="车牌号"
          placeholder="如 粤B12345"
          help="系统会自动去除空格和分隔符并转为大写"
          :maxlength="24"
          :disabled="operationLoading"
          :error="vehicleFieldError('plateNumber')"
          data-testid="vehicle-plate-field"
        />
        <view class="vehicle-form__grid">
          <AppSelectField
            v-model="vehicleDraft.plateColor"
            label="车牌颜色"
            :options="VEHICLE_PLATE_COLOR_OPTIONS"
            :disabled="operationLoading"
          />
          <AppSelectField
            v-model="vehicleDraft.vehicleType"
            label="车辆类型"
            :options="VEHICLE_TYPE_OPTIONS"
            :disabled="operationLoading"
          />
        </view>
        <AppFormField
          v-model="vehicleDraft.brand"
          label="品牌车型"
          placeholder="选填，如 比亚迪 海豚"
          :maxlength="80"
          :disabled="operationLoading"
          :error="vehicleFieldError('brand')"
          data-testid="vehicle-brand-field"
        />
        <AppSelectField
          v-model="vehicleDraft.relationType"
          label="户号关系"
          :options="VEHICLE_RELATION_OPTIONS"
          :disabled="operationLoading"
        />
      </template>

      <template v-else-if="operationMode === 'bind'">
        <AppSelectField
          v-model="vehicleSearchMode"
          label="搜索方式"
          :options="VEHICLE_SEARCH_MODE_OPTIONS"
          :disabled="operationLoading || vehicleSearchLoading"
        />
        <AppSearchSelect
          v-model:query="vehicleSearchQuery"
          label="搜索当前小区车辆"
          :placeholder="
            vehicleSearchMode === 'plate'
              ? '输入完整车牌号'
              : '输入品牌，可留空查看最近车辆'
          "
          :help="
            vehicleSearchMode === 'plate'
              ? '完整车牌只用于服务端 HMAC 精确匹配，不会返回或记录明文。'
              : '结果只展示脱敏车牌和已有户号，避免重复创建车辆。'
          "
          :results="vehicleSearchOptions"
          :selected-id="existingVehicleDraft.vehicleId"
          :loading="vehicleSearchLoading"
          :disabled="operationLoading"
          :searched="vehicleSearchSearched"
          data-testid="existing-vehicle-search"
          @search="runVehicleSearch"
          @select="selectVehicle"
        />
        <AppButton
          v-if="vehicleSearchHasMore"
          variant="secondary"
          :loading="vehicleSearchLoadingMore"
          :disabled="operationLoading"
          @click="loadMoreVehicles"
        >加载更多车辆</AppButton>
        <AppNotice
          v-if="existingVehicleDraft.vehicleId"
          tone="success"
          title="已选择车辆"
          description="提交后会把该车辆绑定到当前户号，不会创建重复主数据。"
        />
        <AppSelectField
          v-model="existingVehicleDraft.relationType"
          label="户号关系"
          :options="VEHICLE_RELATION_OPTIONS"
          :disabled="operationLoading"
        />
      </template>

      <template v-else-if="operationMode === 'sensitive'">
        <AppNotice
          tone="warning"
          title="正在查看敏感资料"
          description="完整车牌只在本次显式操作中显示，请勿截图、转发或记录到非授权渠道。"
        />
        <view class="sensitive-plate" data-testid="full-vehicle-plate">
          <text class="sensitive-plate__label">完整车牌</text>
          <text class="sensitive-plate__value">
            {{ activeBinding?.vehicle.full_plate_number }}
          </text>
        </view>
      </template>

      <template v-else-if="operationMode === 'unbind'">
        <AppNotice
          tone="warning"
          title="解除后不删除历史"
          description="该关系会变为停用状态，并记录结束时间和解除原因。车辆主数据不会被删除。"
        />
        <AppFormField
          v-model="unbindReason"
          label="解除原因"
          placeholder="至少填写 2 个字符"
          :maxlength="500"
          :disabled="operationLoading"
          :error="invalidField === 'reason' ? validationMessage : ''"
          data-testid="unbind-vehicle-reason-field"
        />
      </template>

      <AppNotice
        v-if="operationError"
        tone="error"
        title="操作未完成"
        :description="operationError"
      />

      <AppButton
        v-if="operationMode !== 'sensitive'"
        :variant="operationMode === 'unbind' ? 'danger' : 'primary'"
        :loading="operationLoading"
        :disabled="operationLoading"
        data-testid="submit-vehicle-operation"
        @click="submitOperation"
      >
        {{
          operationLoading
            ? '正在提交…'
            : operationMode === 'create'
              ? '创建并绑定'
              : operationMode === 'bind'
                ? '绑定已有车辆'
                : '确认解除关系'
        }}
      </AppButton>
    </view>
  </section>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.vehicles-section {
  display: flex;
  margin-top: $spacing-5;
  padding-top: $spacing-3;
  flex-direction: column;
  gap: $spacing-2;
  border-top: 4rpx solid $color-text-primary;
}

.vehicles-section__heading,
.operation-panel__heading,
.vehicle-row__identity,
.vehicle-row__actions,
.vehicles-section__heading-actions {
  display: flex;
  align-items: center;
}

.vehicles-section__heading,
.operation-panel__heading {
  justify-content: space-between;
  gap: $spacing-2;
}

.vehicles-section__heading > view:first-child,
.operation-panel__heading > view:first-child,
.vehicle-row__main {
  display: flex;
  min-width: 0;
  flex-direction: column;
}

.vehicles-section__heading > view:first-child,
.operation-panel__heading > view:first-child {
  gap: $spacing-half;
}

.vehicles-section__title,
.operation-panel__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 750;
  line-height: 48rpx;
}

.vehicles-section__summary,
.operation-panel__subject,
.vehicle-row__meta,
.sensitive-plate__label {
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 36rpx;
}

.vehicles-section__heading-actions,
.vehicle-row__actions {
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: $spacing-1;
}

.vehicles-section__ghost-link {
  display: inline-flex;
  align-items: center;
  color: #c2410c;
  font-size: 23rpx;
  font-weight: 800;
  line-height: 56rpx;
  white-space: nowrap;
}

.vehicles-section__pill {
  display: inline-flex;
  height: 56rpx;
  padding: 0 24rpx;
  align-items: center;
  justify-content: center;
  color: #c2410c;
  font-size: 23rpx;
  font-weight: 800;
  background: #fff1e6;
  border: 1rpx solid #f5c9a8;
  border-radius: $radius-pill;
  white-space: nowrap;
}

.vehicles-section__heading-actions :deep(.app-button),
.vehicle-row__actions :deep(.app-button),
.operation-panel__heading :deep(.app-button) {
  min-height: $touch-min;
  padding: $spacing-half $spacing-1-5;
  font-size: $font-small;
}

.vehicle-list {
  border-top: 2rpx solid $color-border;
}

.vehicle-row {
  display: flex;
  padding: $spacing-2 0;
  align-items: flex-start;
  justify-content: space-between;
  gap: $spacing-2;
  border-bottom: 2rpx solid $color-border;
}

.vehicle-row__main {
  flex: 1;
  gap: $spacing-half;
}

.vehicle-row__identity {
  flex-wrap: wrap;
  gap: $spacing-1;
}

.vehicle-row__plate {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 750;
  line-height: 44rpx;
  letter-spacing: 2rpx;
}

.vehicle-row__relation {
  padding: 4rpx $spacing-1;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 650;
  line-height: 32rpx;
  background: $color-primary-soft;
  border-radius: $radius-sm;
}

.vehicle-row__details {
  color: $color-text-primary;
  font-size: $font-small;
  line-height: 38rpx;
}

.vehicle-row__meta {
  overflow-wrap: anywhere;
}

.vehicle-row__actions {
  flex: 0 0 auto;
  max-width: 280rpx;
}

.operation-panel {
  display: flex;
  margin-top: $spacing-1;
  padding: $spacing-3 0;
  flex-direction: column;
  gap: $spacing-2;
  border-top: 2rpx solid $color-border;
  border-bottom: 2rpx solid $color-border;
}

.vehicle-form__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-2;
}

.sensitive-plate {
  display: flex;
  min-height: 112rpx;
  padding: $spacing-2 0;
  justify-content: center;
  flex-direction: column;
  gap: $spacing-half;
  border-top: 2rpx solid $color-border;
  border-bottom: 2rpx solid $color-border;
}

.sensitive-plate__value {
  color: $color-text-primary;
  font-size: $font-title;
  font-weight: 800;
  line-height: 60rpx;
  letter-spacing: 8rpx;
}

@media (max-width: 520px) {
  .vehicles-section__heading,
  .operation-panel__heading,
  .vehicle-row {
    align-items: stretch;
    flex-direction: column;
  }

  .vehicles-section__heading-actions,
  .vehicle-row__actions {
    width: 100%;
    justify-content: flex-start;
  }

  .vehicle-row__actions {
    max-width: none;
  }
}

@media (max-width: 360px) {
  .vehicle-form__grid {
    grid-template-columns: 1fr;
  }
}
</style>
