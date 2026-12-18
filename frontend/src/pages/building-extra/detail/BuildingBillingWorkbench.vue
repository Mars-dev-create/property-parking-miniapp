<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSelectField from "@/components/base/AppSelectField.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import {
  generatePropertyBills,
  previewPropertyBills,
  type GeneratePropertyBillsData,
  type GeneratePropertyBillsInput,
  type PreviewPropertyBillsData,
  type PricingMethod,
  type PropertyBillPreviewIssueReason,
} from "@/services/billing";
import type { BuildingStatus, BuildingUnit } from "@/services/buildings";
import { useScopeStore } from "@/stores/scope";

type WorkbenchState = "closed" | "editing" | "previewing" | "ready" | "error" | "completed";

const props = defineProps<{
  buildingId: string;
  buildingName: string;
  buildingStatus: BuildingStatus;
  units: BuildingUnit[];
  editable: boolean;
}>();

const emit = defineEmits<{
  completed: [];
}>();

const scopeStore = useScopeStore();
const state = ref<WorkbenchState>("closed");
const errorMessage = ref("");
const preview = ref<PreviewPropertyBillsData | null>(null);
const result = ref<GeneratePropertyBillsData | null>(null);
const submitting = ref(false);

const draft = reactive({
  periodStart: "",
  periodEnd: "",
  scopeKey: "building",
  pricingMethod: "fixed" as Exclude<PricingMethod, "custom">,
  fixedAmount: "1200.00",
  unitPrice: "2.50",
  discountAmount: "0.00",
});

const pricingOptions = [
  { value: "fixed", label: "每户固定金额" },
  { value: "area", label: "按建筑面积" },
] as const;

const scopeOptions = computed(() => [
  {
    key: "building",
    label: "整栋",
    detail: `${props.units.reduce((sum, unit) => sum + unit.room_count, 0)} 户`,
  },
  ...props.units.map((unit) => ({
    key: `unit:${unit.unit_id}`,
    label: unit.name,
    detail: `${unit.room_count} 户`,
  })),
]);

const selectedScope = computed(
  () => scopeOptions.value.find((option) => option.key === draft.scopeKey) ?? scopeOptions.value[0],
);

const canOpen = computed(
  () => props.editable && props.buildingStatus === "active" && Boolean(scopeStore.businessYear),
);

const completedPayable = computed(() => {
  if (!result.value) return "0.00";
  const totalCents = result.value.items.reduce(
    (sum, item) => sum + moneyToCents(item.amount_payable),
    0,
  );
  return `${Math.floor(totalCents / 100)}.${String(totalCents % 100).padStart(2, "0")}`;
});
const completedPeriodLabel = computed(() => {
  const items = result.value?.items ?? [];
  if (items.length === 0) return "所选账期";
  const first = items[0];
  const last = items[items.length - 1];
  if (!first || !last) return "所选账期";
  return periodLabel(first.billing_period_start, last.billing_period_start);
});

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function moneyIsValid(value: string, allowZero = false): boolean {
  if (!/^\d{1,10}(?:\.\d{1,2})?$/.test(value.trim())) return false;
  return allowZero ? Number(value) >= 0 : Number(value) > 0;
}

function moneyLabel(value: string | null): string {
  if (value === null) return "暂不可计算";
  const parts = value.split(".");
  const integer = parts[0] ?? "0";
  const decimal = (parts[1] ?? "").padEnd(2, "0").slice(0, 2);
  return `¥${integer.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${decimal}`;
}

function moneyToCents(value: string): number {
  const [integer = "0", decimal = ""] = value.split(".");
  return Number(integer) * 100 + Number(decimal.padEnd(2, "0").slice(0, 2));
}

function inclusiveMonthCount(start: string, end: string): number {
  const startYear = Number(start.slice(0, 4));
  const startMonth = Number(start.slice(5, 7));
  const endYear = Number(end.slice(0, 4));
  const endMonth = Number(end.slice(5, 7));
  return (endYear - startYear) * 12 + (endMonth - startMonth) + 1;
}

function reasonLabel(reasons: PropertyBillPreviewIssueReason[]): string {
  if (reasons.length === 0) return "正常";
  return reasons
    .map((reason) => (reason === "existing_bill" ? "已有相同账期账单" : "未登记建筑面积"))
    .join("、");
}

const previewMonths = computed(() =>
  preview.value
    ? inclusiveMonthCount(preview.value.billing_period_start, preview.value.billing_period_end)
    : 0,
);
const previewBillCount = computed(() =>
  preview.value ? preview.value.target_count * previewMonths.value : 0,
);
const previewScopeLabel = computed(() =>
  preview.value
    ? `范围 ${preview.value.target_count} 户 × ${previewMonths.value} 个月 = ${previewBillCount.value} 张`
    : "",
);
const canConfirmGenerate = computed(
  () =>
    Boolean(preview.value?.can_generate) &&
    (preview.value?.lines ?? []).every((line) => line.reasons.length === 0),
);

function resetPreview() {
  if (state.value === "ready" || state.value === "error") state.value = "editing";
  preview.value = null;
  errorMessage.value = "";
}

function openWorkbench() {
  if (!canOpen.value) return;
  const businessYear = scopeStore.businessYear;
  if (!businessYear) return;
  draft.periodStart = `${businessYear}-01`;
  draft.periodEnd = `${businessYear}-12`;
  draft.scopeKey = "building";
  preview.value = null;
  result.value = null;
  errorMessage.value = "";
  state.value = "editing";
}

function closeWorkbench() {
  if (submitting.value) return;
  state.value = "closed";
  preview.value = null;
  result.value = null;
  errorMessage.value = "";
}

function selectScope(scopeKey: string) {
  draft.scopeKey = scopeKey;
}

function buildScopeInput(): Pick<GeneratePropertyBillsInput, "building_id" | "unit_id"> {
  const input: Pick<GeneratePropertyBillsInput, "building_id" | "unit_id"> = { building_id: props.buildingId };
  if (draft.scopeKey.startsWith("unit:")) {
    delete input.building_id;
    input.unit_id = draft.scopeKey.slice("unit:".length);
  }
  return input;
}

function monthStart(value: string): string | null {
  return /^\d{4}-(0[1-9]|1[0-2])$/.test(value) ? `${value}-01` : null;
}

function periodLabel(start: string, end: string): string {
  return `${start.slice(0, 7)} 至 ${end.slice(0, 7)}`;
}

function buildInput(): GeneratePropertyBillsInput | null {
  const scopeInput = buildScopeInput();
  const periodStart = monthStart(draft.periodStart);
  const periodEnd = monthStart(draft.periodEnd);
  if (!periodStart || !periodEnd || periodEnd < periodStart) {
    errorMessage.value = "请选择有效的开始年月和结束年月";
    return null;
  }
  if (!moneyIsValid(draft.discountAmount, true)) {
    errorMessage.value = "每户减免金额格式不正确";
    return null;
  }

  const input: GeneratePropertyBillsInput = {
    ...scopeInput,
    billing_period_start: periodStart,
    billing_period_end: periodEnd,
    pricing_method: draft.pricingMethod,
    discount_amount: draft.discountAmount,
  };
  if (draft.pricingMethod === "fixed") {
    if (!moneyIsValid(draft.fixedAmount)) {
      errorMessage.value = "每户应缴金额格式不正确";
      return null;
    }
    if (Number(draft.discountAmount) > Number(draft.fixedAmount)) {
      errorMessage.value = "每户减免不能超过每户应缴金额";
      return null;
    }
    input.fixed_amount = draft.fixedAmount;
  } else {
    if (!moneyIsValid(draft.unitPrice)) {
      errorMessage.value = "面积单价格式不正确";
      return null;
    }
    input.unit_price = draft.unitPrice;
  }
  return input;
}

async function runPreview() {
  if (submitting.value) return;
  errorMessage.value = "";
  const input = buildInput();
  if (!input) {
    state.value = "error";
    return;
  }
  state.value = "previewing";
  try {
    preview.value = await previewPropertyBills(input);
    state.value = "ready";
  } catch (error) {
    preview.value = null;
    errorMessage.value = readableError(error, "账单预检失败，请稍后重试");
    state.value = "error";
  }
}

async function confirmGenerate() {
  const snapshot = preview.value;
  if (!snapshot || !canConfirmGenerate.value || submitting.value) return;
  const input = buildInput();
  if (!input) {
    state.value = "error";
    return;
  }
  const confirmation = await uni.showModal({
    title: "生成物业费账单",
    content: `账期：${periodLabel(snapshot.billing_period_start, snapshot.billing_period_end)}；${previewScopeLabel.value}。范围：${props.buildingName} · ${selectedScope.value?.label ?? "整栋"}。将直接生成账单，预计应收 ${moneyLabel(snapshot.amount_payable)}。实际张数以服务端返回为准。确认继续？`,
    confirmText: "确认生成",
  });
  if (!confirmation.confirm) return;

  submitting.value = true;
  errorMessage.value = "";
  try {
    result.value = await generatePropertyBills(input);
    state.value = "completed";
    emit("completed");
    uni.showToast({ title: "物业费账单已生效", icon: "success" });
  } catch (error) {
    preview.value = null;
    errorMessage.value = readableError(error, "生成失败，请重新预检后再试");
    state.value = "error";
  } finally {
    submitting.value = false;
  }
}

function openIssueRoom(roomId: string) {
  uni.navigateTo({
    url: `/pages/building-extra/room/index?room_id=${encodeURIComponent(roomId)}`,
  });
}

watch(
  () => [
    draft.periodStart,
    draft.periodEnd,
    draft.scopeKey,
    draft.pricingMethod,
    draft.fixedAmount,
    draft.unitPrice,
    draft.discountAmount,
  ],
  resetPreview,
);
</script>

<template>
  <view class="billing-workbench" data-testid="building-billing-workbench">
    <view class="billing-workbench__heading">
      <view class="billing-workbench__heading-copy">
        <text class="billing-workbench__title">物业费账单</text>
      </view>
      <view v-if="state === 'closed'" class="billing-workbench__heading-actions">
        <AppButton
          class="billing-workbench__heading-action"
          :block="false"
          variant="secondary"
          :disabled="!canOpen"
          @click="openWorkbench"
        >
          批量生成
        </AppButton>
      </view>
      <AppButton
        v-else
        :block="false"
        variant="ghost"
        :disabled="submitting"
        @click="closeWorkbench"
      >
        收起
      </AppButton>
    </view>

    <AppNotice
      v-if="state === 'closed' && !editable"
      tone="info"
      title="当前角色只读"
      description="可查看户号物业费状态，批量生成需要物业费登记权限。"
    />
    <AppNotice
      v-else-if="state === 'closed' && buildingStatus !== 'active'"
      tone="warning"
      title="楼栋尚未启用"
      description="仅有效户号可生成物业费账单，请先启用楼栋。"
    />
    <AppNotice
      v-else-if="state === 'closed' && !scopeStore.businessYear"
      tone="warning"
      title="业务年度尚未同步"
      description="请重新进入当前小区或刷新页面，业务日期恢复后即可批量生成。"
    />

    <template v-if="state !== 'closed'">
      <view class="billing-workbench__form">
        <view class="billing-workbench__field-grid">
          <AppFormField v-model="draft.periodStart" label="开始年月" placeholder="YYYY-MM" :disabled="submitting" />
          <AppFormField v-model="draft.periodEnd" label="结束年月" placeholder="YYYY-MM" :disabled="submitting" />
        </view>

        <view class="scope-selector" aria-label="账单操作范围">
          <text class="scope-selector__label">
            生成范围
          </text>
          <scroll-view class="scope-selector__scroll" scroll-x :show-scrollbar="false">
            <view class="scope-selector__items">
              <button
                v-for="option in scopeOptions"
                :key="option.key"
                class="scope-option"
                :class="{ 'scope-option--active': draft.scopeKey === option.key }"
                :disabled="submitting"
                @click="selectScope(option.key)"
              >
                <text>{{ option.label }}</text>
                <text>{{ option.detail }}</text>
              </button>
            </view>
          </scroll-view>
        </view>

        <AppSelectField
          v-model="draft.pricingMethod"
          label="计价方式"
          :options="pricingOptions"
          :disabled="submitting"
          help="确认后账单将直接以已生效状态写入。"
        />

        <view class="billing-workbench__field-grid">
          <AppFormField
            v-if="draft.pricingMethod === 'fixed'"
            v-model="draft.fixedAmount"
            label="每户应缴（元）"
            input-type="digit"
            :disabled="submitting"
          />
          <AppFormField
            v-else
            v-model="draft.unitPrice"
            label="面积单价（元/㎡）"
            input-type="digit"
            :disabled="submitting"
          />
          <AppFormField
            v-model="draft.discountAmount"
            label="每户减免（元）"
            input-type="digit"
            :disabled="submitting"
          />
        </view>

        <AppButton
          v-if="state !== 'completed'"
          :loading="state === 'previewing'"
          :disabled="submitting || state === 'previewing'"
          @click="runPreview"
        >
          {{
            state === "previewing"
              ? "正在核对户号与账单…"
              : state === "error"
                ? "重新预检"
                : "预检生成范围"
          }}
        </AppButton>
      </view>

      <AppStatePanel
        v-if="state === 'previewing'"
        class="billing-workbench__state"
        kind="loading"
        title="正在预检物业费账单"
        description="服务端正在核对有效户号、已有账单、面积与预计金额。"
      />

      <AppNotice
        v-if="state === 'error'"
        class="billing-workbench__notice"
        tone="error"
        title="预检或生成未完成"
        :description="errorMessage"
      />

      <view
        v-if="state === 'ready' && preview"
        class="preview-result"
        aria-live="polite"
      >
        <view class="preview-result__heading">
          <view>
            <text class="preview-result__title">
              {{ preview.can_generate ? "范围核对通过" : "发现需要处理的户号" }}
            </text>
            <text class="preview-result__caption">
              {{ buildingName }} · {{ selectedScope?.label }} · {{ periodLabel(preview.billing_period_start, preview.billing_period_end) }}
            </text>
          </view>
          <text class="preview-result__status" :class="{ 'preview-result__status--warning': !preview.can_generate }">
            {{ preview.can_generate ? "可生成" : "已阻止提交" }}
          </text>
        </view>

        <view class="preview-metrics">
          <view>
            <text>{{ preview.target_count }}</text>
            <text>范围户数</text>
          </view>
          <view>
            <text>{{ preview.ready_count }}</text>
            <text>无问题</text>
          </view>
          <view>
            <text>{{ preview.existing_bill_count }}</text>
            <text>已有账单</text>
          </view>
          <view>
            <text>{{ preview.missing_area_count }}</text>
            <text>缺少面积</text>
          </view>
        </view>

        <view class="amount-summary">
          <view><text>预计应缴</text><text>{{ moneyLabel(preview.amount_due) }}</text></view>
          <view><text>预计减免</text><text>{{ moneyLabel(preview.discount_amount) }}</text></view>
          <view class="amount-summary__payable"><text>预计应收</text><text>{{ moneyLabel(preview.amount_payable) }}</text></view>
        </view>

        <view class="preview-table" aria-label="逐户预检结果">
          <text class="preview-table__caption">下表金额为每户单月。{{ previewScopeLabel }}</text>
          <view class="preview-table__head">
            <text>户号</text>
            <text>应收</text>
            <text>减免</text>
            <text>应付</text>
            <text>状态</text>
          </view>
          <button
            v-for="line in preview.lines"
            :key="line.room_id"
            class="preview-table__row"
            :class="{ 'preview-table__row--error': line.reasons.length > 0 }"
            :disabled="line.reasons.length === 0"
            @click="line.reasons.length > 0 && openIssueRoom(line.room_id)"
          >
            <text>{{ line.display_name }}</text>
            <text>{{ line.amount_due === null ? "—" : moneyLabel(line.amount_due) }}</text>
            <text>{{ line.discount_amount === null ? "—" : moneyLabel(line.discount_amount) }}</text>
            <text>{{ line.amount_payable === null ? "—" : moneyLabel(line.amount_payable) }}</text>
            <text>{{ reasonLabel(line.reasons) }}</text>
          </button>
          <text v-if="preview.lines_truncated" class="preview-table__more">
            仅展示前 200 户，异常户排在前面。请按单元缩小范围后再核对。
          </text>
        </view>

        <AppNotice
          v-if="canConfirmGenerate"
          tone="success"
          title="可以安全生成"
          description="确认后将在一个事务中生成全部已生效账单；任何户号失败都不会保留部分账单。"
        />
        <AppNotice
          v-else
          tone="warning"
          title="当前范围不能生成"
          description="红色行需先处理。缺少面积请先补齐。已有账单时：旧账单正确请修改账期或缩小范围；旧账单录错请到该户先撤销流水再作废，然后回来重新预检。"
        />
        <text class="preview-scope">{{ previewScopeLabel }}</text>
        <AppButton
          :loading="submitting"
          :disabled="submitting || !canConfirmGenerate"
          @click="confirmGenerate"
        >
          {{ submitting ? "正在生成…" : "确认生成账单" }}
        </AppButton>
      </view>

      <view
        v-if="state === 'completed' && result"
        class="completed-result"
        aria-live="polite"
      >
        <text class="completed-result__eyebrow">生成完成</text>
        <text class="completed-result__value">{{ result.created_count }} 张</text>
        <text class="completed-result__description">
          服务端已生成 {{ result.created_count }} 张。{{ completedPeriodLabel }}物业费已写入，合计 {{ moneyLabel(completedPayable) }}。
        </text>
        <view class="completed-result__actions">
          <AppButton :block="false" variant="secondary" @click="closeWorkbench">稍后处理</AppButton>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.billing-workbench {
  display: flex;
  padding: $spacing-3 0;
  flex-direction: column;
  gap: $spacing-2;
  border-bottom: 2rpx solid $color-border;
}

.billing-workbench__heading,
.preview-result__heading,
.amount-summary > view,
.completed-result__actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
}

.billing-workbench__heading-copy,
.preview-result__heading > view:first-child {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: $spacing-half;
}

.billing-workbench__heading-copy {
  flex: 1 1 auto;
}

.billing-workbench__heading-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex: 0 0 auto;
  flex-direction: row;
  gap: $spacing-1;
}

.billing-workbench__title,
.preview-result__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 700;
}

.preview-result__caption,
.issue-list__more,
.completed-result__description {
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 36rpx;
}

.billing-workbench__form,
.preview-result,
.completed-result {
  display: flex;
  flex-direction: column;
  gap: $spacing-2;
}

.billing-workbench__form {
  padding-left: $spacing-2;
  border-left: 6rpx solid $color-primary;
}

.billing-workbench__field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-2;
}

.scope-selector {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: $spacing-1;
}

.scope-selector__label {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 600;
  line-height: 40rpx;
}

.scope-selector__scroll {
  width: 100%;
  white-space: nowrap;
}

.scope-selector__items {
  display: inline-flex;
  min-width: 100%;
  gap: $spacing-1;
}

.scope-option {
  display: inline-flex;
  min-width: 152rpx;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1 $spacing-1-5;
  align-items: flex-start;
  justify-content: center;
  flex-direction: column;
  gap: 2rpx;
  color: $color-text-secondary;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-control;
}

.scope-option::after,
.preview-table__row::after { border: 0; }
.scope-option > text:first-child { font-size: $font-body; font-weight: 650; }
.scope-option > text:last-child { color: $color-text-muted; font-size: $font-caption; }
.scope-option--active { color: $color-primary-text; background: $color-primary-soft; border-color: $color-primary; }
.scope-option--active > text:last-child { color: $color-primary-text; }

.preview-result {
  padding-top: $spacing-2;
  border-top: 2rpx solid $color-border;
}

.preview-result__status {
  flex: 0 0 auto;
  padding-left: $spacing-1;
  color: $color-success;
  font-size: $font-small;
  font-weight: 700;
  border-left: 4rpx solid $color-success;
}

.preview-result__status--warning { color: $color-warning; border-left-color: $color-warning; }

.preview-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  border-top: 2rpx solid $color-border;
  border-bottom: 2rpx solid $color-border;
}

.preview-metrics > view {
  display: flex;
  min-width: 0;
  min-height: 96rpx;
  padding: $spacing-1;
  justify-content: center;
  flex-direction: column;
  gap: $spacing-half;
  border-right: 2rpx solid $color-border;
}

.preview-metrics > view:last-child { border-right: 0; }
.preview-metrics > view > text:first-child { font-size: $font-title-small; font-weight: 750; }
.preview-metrics > view > text:last-child { color: $color-text-secondary; font-size: $font-caption; }

.issue-status-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border-top: 2rpx solid $color-border;
  border-left: 2rpx solid $color-border;
}

.issue-status-grid > view {
  display: flex;
  min-width: 0;
  min-height: 92rpx;
  padding: $spacing-1;
  justify-content: center;
  flex-direction: column;
  gap: $spacing-half;
  border-right: 2rpx solid $color-border;
  border-bottom: 2rpx solid $color-border;
}

.issue-status-grid > view > text:first-child {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-variant-numeric: tabular-nums;
  font-weight: 750;
}
.issue-status-grid > view > text:last-child {
  color: $color-text-secondary;
  font-size: $font-caption;
}
.issue-status-grid__primary > text:first-child { color: $color-primary-text; }

.amount-summary {
  display: flex;
  flex-direction: column;
  border-bottom: 2rpx solid $color-border;
}

.amount-summary > view {
  min-height: $touch-min;
  border-top: 2rpx solid $color-border;
  color: $color-text-secondary;
  font-size: $font-small;
}

.amount-summary > view > text:last-child {
  color: $color-text-primary;
  font-variant-numeric: tabular-nums;
  font-weight: 700;
}

.amount-summary__payable > text:last-child { color: $color-primary-text; font-size: $font-title-small; }

.preview-scope {
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 34rpx;
}

.preview-table {
  display: flex;
  flex-direction: column;
  border-top: 2rpx solid $color-border;
}

.preview-table__caption,
.preview-table__more {
  padding: $spacing-1 0;
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 34rpx;
}

.preview-table__head,
.preview-table__row {
  display: grid;
  grid-template-columns: minmax(88rpx, 1.1fr) repeat(3, minmax(72rpx, 0.9fr)) minmax(96rpx, 1.2fr);
  gap: $spacing-half;
  align-items: center;
}

.preview-table__head {
  min-height: 64rpx;
  color: $color-text-muted;
  font-size: $font-caption;
}

.preview-table__row {
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1 0;
  color: $color-text-primary;
  background: $color-surface;
  border: 0;
  border-bottom: 2rpx solid $color-border;
  border-radius: 0;
  font-size: $font-caption;
  line-height: 32rpx;
  text-align: left;
}

.preview-table__row[disabled] {
  color: $color-text-primary;
  background: $color-surface;
  opacity: 1;
}

.preview-table__row--error {
  color: $color-error;
  background: $color-error-soft;
}

.preview-table__row > text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.preview-table__row > text:first-child { font-weight: 650; }
.preview-table__row--error:active { background: $color-error-soft; }

.completed-result {
  padding: $spacing-2 0 $spacing-1 $spacing-2;
  border-left: 6rpx solid $color-success;
}

.completed-result__eyebrow { color: $color-success; font-size: $font-small; font-weight: 700; }
.completed-result__value { color: $color-text-primary; font-size: 52rpx; font-weight: 780; line-height: 1; }
.completed-result__actions { justify-content: flex-start; flex-wrap: wrap; }

@media (max-width: 600px) {
  .billing-workbench__field-grid { grid-template-columns: 1fr; }
  .billing-workbench__heading {
    align-items: flex-start;
    flex-direction: column;
  }
  .billing-workbench__heading-copy { width: 100%; }
  .billing-workbench__heading-actions {
    width: 100%;
    justify-content: stretch;
    flex-wrap: wrap;
  }
  .billing-workbench__heading-action { flex: 1 1 220rpx; }
}

@media (max-width: 360px) {
  .billing-workbench__heading,
  .preview-result__heading { align-items: flex-start; }
  .preview-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .preview-metrics > view:nth-child(2) { border-right: 0; }
  .preview-metrics > view:nth-child(-n + 2) { border-bottom: 2rpx solid $color-border; }
  .preview-table__head,
  .preview-table__row {
    grid-template-columns: minmax(0, 1.2fr) repeat(3, minmax(0, 0.8fr));
  }
  .preview-table__head > text:last-child,
  .preview-table__row > text:last-child {
    grid-column: 1 / -1;
  }
  .workflow-switch__item { padding-right: $spacing-1; padding-left: $spacing-1; }
  .issue-status-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
