<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSelectField, { type AppSelectOption } from "@/components/base/AppSelectField.vue";
import { useAssetRepository } from "@/composables/useAssetRepository";
import { useScopeStore } from "@/stores/scope";
import {
  createSubjectDraft,
  createVehicleDraft,
  SUBJECT_CONTACT_LABEL_OPTIONS,
  validateSubjectDraft,
  validateVehicleDraft,
  VEHICLE_PLATE_COLOR_OPTIONS,
  VEHICLE_TYPE_OPTIONS,
  vehiclePlateColorLabel,
  vehicleTypeLabel,
  type SubjectContactDraft,
  type SubjectDraft,
  type SubjectDraftField,
  type VehicleDraft,
  type VehicleDraftField,
} from "@/pages/building/model";
import {
  bindParkingSubject,
  bindParkingVehicle,
  listParkingVehicles,
  updateParkingSpace,
  type ParkingSpaceWithUsage,
  type ParkingSubjectBindingData,
  type ParkingSubjectRelationType,
  type ParkingUsageType,
  type ParkingVehicleBindingData,
  type ParkingVehicleRelationType,
} from "@/services/parking";

type QuickView = "main" | "subject" | "vehicle" | "bills";
type UsageState = "owner" | "tenant" | "self";

const props = defineProps<{
  /** 车位号可能跨车库重号，面板上要带车库名。 */
  ledgerName?: string;
  space: ParkingSpaceWithUsage;
  subjects: readonly ParkingSubjectBindingData[];
  editable: boolean;
}>();

const emit = defineEmits<{
  close: [];
  changed: [];
}>();

const { repository } = useAssetRepository();

const view = ref<QuickView>("main");
// 使用情况初始值：显式 usage_type 优先，其次按关系推导（有租户→出租给租户）
function resolveInitialUsage(): UsageState {
  if (props.space.usageType === "owner_use") return "owner";
  if (props.space.usageType === "rented") return "tenant";
  if (props.space.usageType === "self_leased") return "self";
  return props.subjects.some((item) => item.relation_type === "tenant") ? "tenant" : "owner";
}
const initialUsage = resolveInitialUsage();
const usageState = ref<UsageState>(initialUsage);
const usageToType: Record<UsageState, ParkingUsageType> = {
  owner: "owner_use",
  tenant: "rented",
  self: "self_leased",
};
const sheetTitle = computed(() =>
  view.value === "subject"
    ? subjectMode.value === "tenant"
      ? "新增租户"
      : "新增业主"
    : view.value === "vehicle"
      ? "新增车辆"
      : "费用明细",
);

const usageOptions: ReadonlyArray<{ key: UsageState; label: string }> = [
  { key: "owner", label: "业主自用" },
  { key: "tenant", label: "出租给租户" },
  { key: "self", label: "物业自租" },
];
// 使用情况 → 费用名称 映射（已按口径确认：业主自用=车位管理费，出租给租户/物业自租=租金）
const feeLabel = computed(() => (usageState.value === "owner" ? "车位管理费" : "租金"));

// —— 关系与车辆行 ——
const ownerBindings = computed(() =>
  props.subjects.filter((item) => item.relation_type === "owner"),
);
const tenantBindings = computed(() =>
  props.subjects.filter((item) => item.relation_type === "tenant"),
);
function subjectLine(bindings: readonly ParkingSubjectBindingData[]): string | null {
  const binding = bindings.find((item) => item.is_primary) ?? bindings[0];
  if (!binding) return null;
  const phone = binding.subject.contacts.find((item) => item.is_primary)?.display_value;
  return phone ? `${binding.subject.display_name} · ${phone}` : binding.subject.display_name;
}
const ownerLine = computed(() => subjectLine(ownerBindings.value));
const tenantLine = computed(() => subjectLine(tenantBindings.value));

const vehicles = ref<ParkingVehicleBindingData[]>([]);
const vehicleLine = computed(() => {
  const first = vehicles.value[0];
  if (!first) return null;
  return `${first.vehicle.display_plate_number} · ${vehicleTypeLabel(first.vehicle.vehicle_type)}`;
});

// 摘要标的是哪一年，就只合计哪一年；跨年账单混加会让「当年应缴」虚高。
const scopeStore = useScopeStore();
const billingYear = computed(() => scopeStore.businessYear ?? new Date().getFullYear());
const billsSummary = ref<{ payable: number; outstanding: number } | null>(null);
const feeSummaryText = computed(() => {
  if (!billsSummary.value) return `${billingYear.value} 年账单`;
  const money = (value: number) => value.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${billingYear.value} 年 · 应缴 ¥${money(billsSummary.value.payable)} · 未缴 ¥${money(billsSummary.value.outstanding)}`;
});

const loadError = ref("");
const saving = ref(false);
const formError = ref("");
const invalidField = ref<SubjectDraftField | VehicleDraftField | null>(null);
const validationMessage = ref("");

// —— 二级：新增主体 ——
const subjectMode = ref<"owner" | "tenant">("tenant");
const subjectDraft = reactive<SubjectDraft>(createSubjectDraft());
// createSubjectDraft 保证至少一条联系人；取首条作为主电话编辑位
const primaryContact = subjectDraft.contacts[0] as SubjectContactDraft;
const subjectRelationType = ref<ParkingSubjectRelationType>("tenant");
const subjectRelationOptions: ReadonlyArray<AppSelectOption> = [
  { value: "tenant", label: "租户" },
  { value: "owner", label: "业主" },
];

// —— 二级：新增车辆 ——
const vehicleDraft = reactive<VehicleDraft>(createVehicleDraft());
const vehicleRelationType = ref<ParkingVehicleRelationType>("resident");
const vehicleRelationOptions: ReadonlyArray<AppSelectOption> = [
  { value: "resident", label: "常驻车辆" },
  { value: "tenant", label: "租户车辆" },
  { value: "visitor", label: "访客车辆" },
  { value: "other", label: "其他" },
];

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function fieldError(field: SubjectDraftField | VehicleDraftField): string {
  return invalidField.value === field ? validationMessage.value : "";
}

async function loadExtras(): Promise<void> {
  loadError.value = "";
  try {
    const [vehicleData, billData] = await Promise.all([
      listParkingVehicles(props.space.ledgerId, props.space.id),
      repository.value.listParkingBills(props.space.id),
    ]);
    vehicles.value = vehicleData.items;
    const active = billData.filter(
      (bill) => bill.status !== "void" && bill.billingYear === billingYear.value,
    );
    billsSummary.value = {
      payable: active.reduce((sum, bill) => sum + bill.amountPayableCents, 0) / 100,
      outstanding: active.reduce((sum, bill) => sum + bill.outstandingCents, 0) / 100,
    };
  } catch (error) {
    loadError.value = errorText(error, "车辆与账单摘要加载失败");
  }
}
onMounted(() => void loadExtras());

function openSubject(mode: "owner" | "tenant"): void {
  if (!props.editable || saving.value) return;
  subjectMode.value = mode;
  subjectRelationType.value = mode;
  Object.assign(subjectDraft, createSubjectDraft());
  invalidField.value = null;
  validationMessage.value = "";
  formError.value = "";
  view.value = "subject";
}

function openVehicle(): void {
  if (!props.editable || saving.value) return;
  Object.assign(vehicleDraft, createVehicleDraft());
  vehicleRelationType.value = "resident";
  invalidField.value = null;
  validationMessage.value = "";
  formError.value = "";
  view.value = "vehicle";
}

function openBills(): void {
  view.value = "bills";
}

function goBack(): void {
  if (saving.value) return;
  view.value = "main";
  formError.value = "";
}

function closePanel(): void {
  if (saving.value) return;
  emit("close");
}

function openFullBills(): void {
  uni.navigateTo({ url: `/pages/parking-extra/operations/index?id=${encodeURIComponent(props.space.id)}` });
}

// 使用情况已接线：由关系推导 + 显式 usage_type 落库（pause：物业自租方向/账单类型见第二步 3b）
// 保存：usage 有变化才调 updateParkingSpace，否则直接关闭
async function saveMain(): Promise<void> {
  if (saving.value) return;
  const nextType = usageToType[usageState.value];
  if (nextType === usageToType[initialUsage]) {
    emit("close");
    return;
  }
  saving.value = true;
  formError.value = "";
  try {
    await updateParkingSpace(props.space.ledgerId, props.space.id, {
      version: props.space.version,
      usage_type: nextType,
    });
    uni.showToast({ title: "使用情况已保存", icon: "success" });
    emit("changed");
    emit("close");
  } catch (error) {
    formError.value = errorText(error, "使用情况保存失败，请稍后重试");
  } finally {
    saving.value = false;
  }
}

async function submitSubject(): Promise<void> {
  if (!props.editable || saving.value) return;
  invalidField.value = null;
  validationMessage.value = "";
  formError.value = "";
  const result = validateSubjectDraft(subjectDraft);
  if (!result.ok) {
    invalidField.value = result.field;
    validationMessage.value = result.message;
    return;
  }
  saving.value = true;
  try {
    // 车位已有主要主体时不能再设一个，否则后端必按主主体冲突拒绝。
    const hasPrimary = props.subjects.some((item) => item.is_primary);
    await bindParkingSubject(props.space.ledgerId, props.space.id, {
      subject: result.value,
      relation_type: subjectRelationType.value,
      is_primary: subjectRelationType.value !== "contact" && !hasPrimary,
      source: "manual",
    });
    uni.showToast({ title: "主体已创建并绑定", icon: "success" });
    view.value = "main";
    emit("changed");
  } catch (error) {
    formError.value = errorText(error, "主体绑定失败，请稍后重试");
  } finally {
    saving.value = false;
  }
}

async function submitVehicle(): Promise<void> {
  if (!props.editable || saving.value) return;
  invalidField.value = null;
  validationMessage.value = "";
  formError.value = "";
  const result = validateVehicleDraft(vehicleDraft);
  if (!result.ok) {
    invalidField.value = result.field;
    validationMessage.value = result.message;
    return;
  }
  saving.value = true;
  try {
    await bindParkingVehicle(props.space.ledgerId, props.space.id, {
      vehicle: result.value.vehicle,
      relation_type: vehicleRelationType.value,
      is_primary: true,
      source: "manual",
    });
    uni.showToast({ title: "车辆已创建并绑定", icon: "success" });
    view.value = "main";
    await loadExtras();
    emit("changed");
  } catch (error) {
    formError.value = errorText(error, "车辆绑定失败，请稍后重试");
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <view class="parking-quick-sheet" data-testid="parking-quick-sheet">
    <view class="parking-quick-sheet__backdrop" @click="closePanel" @touchmove.stop />
    <view class="parking-quick-sheet__panel">
      <view class="parking-quick-sheet__bar" aria-hidden="true" />

      <view class="parking-quick-sheet__header">
        <text v-if="view !== 'main'" class="parking-quick-sheet__back" role="button" aria-label="返回车位" data-testid="parking-quick-back" @click="goBack">‹ 返回车位</text>
        <text v-else class="parking-quick-sheet__header-spacer" />
        <view class="parking-quick-sheet__heading">
          <text class="parking-quick-sheet__title">{{ view === 'main' ? props.space.spaceNo : sheetTitle }}</text>
          <text v-if="props.ledgerName" class="parking-quick-sheet__place">{{ props.ledgerName }}</text>
        </view>
        <view class="parking-quick-sheet__close" role="button" aria-label="关闭" data-testid="parking-quick-close" @click="closePanel">×</view>
      </view>

      <scroll-view class="parking-quick-sheet__content" scroll-y :show-scrollbar="true">
        <view class="parking-quick-sheet__content-inner">
          <template v-if="view === 'main'">
            <view class="parking-quick-sheet__section">
              <text class="parking-quick-sheet__section-title">车位使用情况</text>
              <view class="parking-quick-sheet__usage" data-testid="parking-quick-usage">
                <button
                  v-for="option in usageOptions"
                  :key="option.key"
                  class="parking-quick-sheet__usage-option"
                  :class="{ 'parking-quick-sheet__usage-option--active': usageState === option.key }"
                  :data-testid="`parking-quick-usage-${option.key}`"
                  @click="usageState = option.key as UsageState"
                >{{ option.label }}</button>
              </view>
              <text class="parking-quick-sheet__section-hint">选一项即可 —— 下方费用名称会跟着变（管理费 / 租金）</text>
            </view>

            <view class="parking-quick-sheet__rows">
              <view class="parking-quick-sheet__row" role="button" :aria-label="`业主${ownerLine ?? '未登记'}`" data-testid="parking-quick-row-owner" @click="openSubject('owner')">
                <text class="parking-quick-sheet__row-label">业主</text>
                <text class="parking-quick-sheet__row-value" :class="{ 'parking-quick-sheet__row-value--muted': !ownerLine }">{{ ownerLine ?? (props.editable ? '未登记' : '—') }}</text>
                <text class="parking-quick-sheet__row-arrow">›</text>
              </view>
              <view class="parking-quick-sheet__row" role="button" :aria-label="`租户${tenantLine ?? '未登记'}`" data-testid="parking-quick-row-tenant" @click="openSubject('tenant')">
                <text class="parking-quick-sheet__row-label">租户</text>
                <text class="parking-quick-sheet__row-value" :class="{ 'parking-quick-sheet__row-value--muted': !tenantLine }">{{ tenantLine ?? (props.editable ? '＋ 新增租户' : '—') }}</text>
                <text class="parking-quick-sheet__row-arrow">›</text>
              </view>
              <view class="parking-quick-sheet__row" role="button" :aria-label="`车辆${vehicleLine ?? '未登记'}`" data-testid="parking-quick-row-vehicle" @click="openVehicle">
                <text class="parking-quick-sheet__row-label">车辆</text>
                <text class="parking-quick-sheet__row-value" :class="{ 'parking-quick-sheet__row-value--muted': !vehicleLine }">{{ vehicleLine ?? (props.editable ? '＋ 新增车辆' : '—') }}</text>
                <text class="parking-quick-sheet__row-arrow">›</text>
              </view>
            </view>
            <text v-if="props.editable && vehicles.length" class="parking-quick-sheet__add-vehicle" role="button" data-testid="parking-quick-add-vehicle" @click="openVehicle">＋ 新增车辆</text>

            <view class="parking-quick-sheet__fee" role="button" data-testid="parking-quick-fee" @click="openBills">
              <text class="parking-quick-sheet__fee-name">{{ feeLabel }}</text>
              <text class="parking-quick-sheet__fee-summary">{{ feeSummaryText }} ›</text>
            </view>

            <AppNotice v-if="loadError" tone="error" title="摘要加载失败" :description="loadError" />
            <AppNotice v-if="formError" tone="error" title="操作未完成" :description="formError" />
          </template>

          <template v-else-if="view === 'subject'">
            <text class="parking-quick-sheet__form-title">{{ subjectMode === 'tenant' ? '新增租户' : '新增业主' }}</text>
            <AppSelectField v-model="subjectRelationType" label="关系类型" :options="subjectRelationOptions" :disabled="saving" />
            <view class="parking-quick-sheet__subject-type">
              <button
                class="pill-action parking-quick-sheet__subject-type-pill"
                :class="{ 'parking-quick-sheet__subject-type-pill--active': subjectDraft.subjectType === 'individual' }"
                :disabled="saving"
                @click="subjectDraft.subjectType = 'individual'"
              >自然人</button>
              <button
                class="pill-action parking-quick-sheet__subject-type-pill"
                :class="{ 'parking-quick-sheet__subject-type-pill--active': subjectDraft.subjectType === 'organization' }"
                :disabled="saving"
                @click="subjectDraft.subjectType = 'organization'"
              >企业主体</button>
            </view>
            <template v-if="subjectDraft.subjectType === 'individual'">
              <AppFormField
                v-model="subjectDraft.individualName"
                label="姓名"
                placeholder="请输入姓名"
                :maxlength="80"
                :disabled="saving"
                :error="fieldError('individualName')"
              />
            </template>
            <template v-else>
              <AppFormField
                v-model="subjectDraft.organizationName"
                label="企业名称"
                :maxlength="160"
                :disabled="saving"
                :error="fieldError('organizationName')"
              />
              <AppFormField
                v-model="subjectDraft.creditCode"
                label="统一社会信用代码"
                :maxlength="24"
                :disabled="saving"
                :error="fieldError('creditCode')"
              />
            </template>
            <AppFormField
              v-model="primaryContact.value"
              label="主电话"
              placeholder="手机号"
              :disabled="saving"
              :error="fieldError('contacts')"
            />
            <AppSelectField
              v-model="primaryContact.label"
              label="电话类型"
              :options="SUBJECT_CONTACT_LABEL_OPTIONS"
              :disabled="saving"
            />
            <AppNotice v-if="formError" tone="error" title="操作未完成" :description="formError" />
          </template>

          <template v-else-if="view === 'vehicle'">
            <text class="parking-quick-sheet__form-title">新增车辆</text>
            <AppFormField
              v-model="vehicleDraft.plateNumber"
              label="车牌号"
              placeholder="如 粤B12345"
              :maxlength="12"
              :disabled="saving"
              :error="fieldError('plateNumber')"
            />
            <AppSelectField
              v-model="vehicleDraft.plateColor"
              label="车牌颜色"
              :options="VEHICLE_PLATE_COLOR_OPTIONS"
              :disabled="saving"
            />
            <AppSelectField
              v-model="vehicleDraft.vehicleType"
              label="车辆类型"
              :options="VEHICLE_TYPE_OPTIONS"
              :disabled="saving"
            />
            <AppSelectField
              v-model="vehicleRelationType"
              label="车辆关系"
              :options="vehicleRelationOptions"
              :disabled="saving"
            />
            <AppNotice v-if="formError" tone="error" title="操作未完成" :description="formError" />
          </template>

          <template v-else>
            <text class="parking-quick-sheet__form-title">费用明细</text>
            <view class="parking-quick-sheet__fee-panel">
              <view>
                <text class="parking-quick-sheet__fee-panel-label">费用名称</text>
                <text class="parking-quick-sheet__fee-name">{{ feeLabel }}</text>
              </view>
              <text class="parking-quick-sheet__fee-summary">{{ feeSummaryText }}</text>
            </view>
            <AppButton :block="false" data-testid="parking-quick-full-bills" @click="openFullBills">打开完整账单 ›</AppButton>
            <text class="parking-quick-sheet__section-hint">账单明细仍在完整账单页维护，本面板仅展示摘要。</text>
          </template>
        </view>
      </scroll-view>

      <view class="parking-quick-sheet__footer">
        <AppButton
          v-if="view === 'main'"
          block
          :loading="saving"
          :disabled="saving"
          data-testid="parking-quick-save"
          @click="saveMain"
        >保存</AppButton>
        <AppButton
          v-else-if="view === 'bills'"
          block
          data-testid="parking-quick-bills-back"
          @click="goBack"
        >返回</AppButton>
        <AppButton
          v-else
          block
          :loading="saving"
          :disabled="saving"
          :data-testid="view === 'subject' ? 'parking-quick-subject-save' : 'parking-quick-vehicle-save'"
          @click="view === 'subject' ? submitSubject() : submitVehicle()"
        >保存并返回</AppButton>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.parking-quick-sheet {
  position: fixed;
  z-index: 1000;
  inset: 0;
}

.parking-quick-sheet__backdrop {
  position: absolute;
  inset: 0;
  background: rgba(31, 41, 51, 0.42);
}

.parking-quick-sheet__panel {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  /* 费用摘要与页脚要在一屏内可见，避免内容被页脚遮挡 */
  max-height: 84vh;
  max-height: 84dvh;
  padding: 8rpx 28rpx 40rpx;
  padding-bottom: calc(40rpx + constant(safe-area-inset-bottom));
  padding-bottom: calc(40rpx + env(safe-area-inset-bottom));
  flex-direction: column;
  overflow: hidden;
  background: $color-surface;
  border-radius: 40rpx 40rpx 0 0;
  box-shadow: 0 -8rpx 30rpx rgba(75, 39, 28, 0.18);
}

.parking-quick-sheet__bar {
  width: 80rpx;
  height: 8rpx;
  margin: 12rpx auto 20rpx;
  background: #e0d3ca;
  border-radius: $radius-pill;
}

.parking-quick-sheet__header {
  display: flex;
  min-height: 64rpx;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.parking-quick-sheet__back {
  color: $color-primary-text;
  font-size: 25rpx;
  font-weight: 800;
  line-height: 48rpx;
}

.parking-quick-sheet__header-spacer {
  flex: 0 0 auto;
  width: 120rpx;
}

.parking-quick-sheet__heading { display: flex; min-width: 0; flex: 1; flex-direction: column; align-items: center; gap: 2rpx; }
.parking-quick-sheet__place { overflow: hidden; max-width: 100%; color: $color-text-muted; font-size: 22rpx; text-overflow: ellipsis; white-space: nowrap; }
.parking-quick-sheet__title {
  overflow: hidden;
  flex: 1;
  color: $color-text-primary;
  font-size: 32rpx;
  font-weight: 800;
  text-align: center;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.parking-quick-sheet__close {
  display: flex;
  width: 64rpx;
  min-width: 64rpx;
  height: 64rpx;
  min-height: 64rpx;
  align-items: center;
  justify-content: center;
  color: $color-text-secondary;
  font-size: 36rpx;
  line-height: 1;
  border-radius: 50%;
  background: $color-surface-subtle;
}

/* 面板只有 max-height（没给固定高），内容用 flex-basis:0 会把面板塌成只剩头尾：
   0 基准不参与固有高度计算，实测面板 140px、内容区 0px。改成 auto 让内容先按自身高度撑开，
   超过 70dvh 时再靠 flex-shrink 收缩给 scroll-view 滚动。 */
.parking-quick-sheet__content {
  min-height: 0;
  margin-top: 16rpx;
  flex: 1 1 auto;
}

.parking-quick-sheet__content :deep(.uni-scroll-view),
.parking-quick-sheet__content :deep(.uni-scroll-view-content) {
  height: 100%;
}

.parking-quick-sheet__content-inner {
  display: flex;
  padding-bottom: 24rpx;
  flex-direction: column;
  gap: 20rpx;
}

.parking-quick-sheet__section {
  display: flex;
  flex-direction: column;
  gap: 14rpx;
}

.parking-quick-sheet__section-title {
  color: $color-text-primary;
  font-size: 26rpx;
  font-weight: 750;
  line-height: 40rpx;
}

.parking-quick-sheet__usage {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16rpx;
}

.parking-quick-sheet__usage-option {
  min-height: 76rpx;
  margin: 0;
  padding: 0 8rpx;
  color: $color-text-secondary;
  font-size: 22rpx;
  font-weight: 700;
  line-height: 72rpx;
  text-align: center;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: 20rpx;
}

.parking-quick-sheet__usage-option::after {
  border: 0;
}

.parking-quick-sheet__usage-option--active {
  color: $color-primary-text;
  background: $color-primary-soft;
  border-color: $color-primary;
  font-weight: 800;
}

.parking-quick-sheet__section-hint {
  color: $color-text-muted;
  font-size: 20rpx;
  line-height: 32rpx;
}

.parking-quick-sheet__rows {
  display: flex;
  overflow: hidden;
  flex-direction: column;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.parking-quick-sheet__row {
  display: flex;
  min-height: 96rpx;
  padding: 0 20rpx;
  align-items: center;
  gap: 16rpx;
}

.parking-quick-sheet__row + .parking-quick-sheet__row {
  border-top: 2rpx solid #f5e7de;
}

.parking-quick-sheet__row:active {
  background: $color-surface-subtle;
}

.parking-quick-sheet__row-label {
  flex: 0 0 auto;
  color: $color-text-primary;
  font-size: 26rpx;
  font-weight: 750;
}

.parking-quick-sheet__row-value {
  min-width: 0;
  overflow: hidden;
  flex: 1;
  color: $color-text-secondary;
  font-size: 24rpx;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.parking-quick-sheet__row-value--muted {
  color: $color-text-tertiary;
}

.parking-quick-sheet__row-arrow {
  flex: 0 0 auto;
  color: $color-text-tertiary;
  font-size: 28rpx;
  line-height: 1;
}

.parking-quick-sheet__add-vehicle {
  display: inline-flex;
  align-self: flex-start;
  min-height: 56rpx;
  padding: 0 20rpx;
  align-items: center;
  color: $color-primary-text;
  font-size: 23rpx;
  font-weight: 800;
  line-height: 56rpx;
  background: $color-primary-soft;
  border: 2rpx solid $color-primary-border;
  border-radius: 999rpx;
}

.parking-quick-sheet__fee {
  display: flex;
  padding: 20rpx 24rpx;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
  background: $color-primary-soft;
  border: 2rpx solid $color-primary-border;
  border-radius: 20rpx;
}

.parking-quick-sheet__fee:active {
  opacity: 0.8;
}

.parking-quick-sheet__fee-name {
  color: $color-primary-text;
  font-size: 26rpx;
  font-weight: 800;
  white-space: nowrap;
}

.parking-quick-sheet__fee-summary {
  min-width: 0;
  overflow: hidden;
  color: $color-text-secondary;
  font-size: 22rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.parking-quick-sheet__form-title {
  display: block;
  color: $color-text-primary;
  font-size: 30rpx;
  font-weight: 800;
  line-height: 44rpx;
}

.parking-quick-sheet__subject-type {
  display: flex;
  gap: 16rpx;
}

.parking-quick-sheet__subject-type-pill {
  flex: 1;
  margin: 0;
}

.parking-quick-sheet__subject-type-pill::after {
  border: 0;
}

.parking-quick-sheet__subject-type-pill--active {
  color: $color-text-inverse;
  background: $color-primary;
  border-color: $color-primary;
}

.parking-quick-sheet__fee-panel {
  display: flex;
  padding: 20rpx 24rpx;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
  background: $color-primary-soft;
  border: 2rpx solid $color-primary-border;
  border-radius: 20rpx;
}

.parking-quick-sheet__fee-panel-label {
  display: block;
  color: $color-text-muted;
  font-size: 20rpx;
  margin-bottom: 4rpx;
}

.parking-quick-sheet__footer {
  flex: 0 0 auto;
  padding-top: 16rpx;
  background: $color-surface;
}
</style>