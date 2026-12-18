<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppSelectField from "@/components/base/AppSelectField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import {
  generateParkingBills,
  previewParkingBills,
  type GenerateParkingBillsData,
  type GenerateParkingBillsInput,
  type ParkingBillPreviewIssueData,
  type PreviewParkingBillsData,
} from "@/services/billing";
import type { ParkingLedgerStatus } from "@/services/parking";
import { useScopeStore } from "@/stores/scope";

type WorkbenchState = "closed" | "editing" | "previewing" | "ready" | "error" | "completed";

const props = defineProps<{
  ledgerId: string;
  ledgerName: string;
  ledgerStatus: ParkingLedgerStatus;
  totalSpaces: number;
  editable: boolean;
}>();

const emit = defineEmits<{
  completed: [];
  "open-space": [spaceId: string];
}>();

const scopeStore = useScopeStore();
const state = ref<WorkbenchState>("closed");
const errorMessage = ref("");
const preview = ref<PreviewParkingBillsData | null>(null);
const result = ref<GenerateParkingBillsData | null>(null);
const submitting = ref(false);

const draft = reactive({
  periodStart: "",
  periodEnd: "",
  fixedAmount: "1200.00",
  discountAmount: "0.00",
  billType: "management_fee" as "management_fee" | "rent",
  dueDate: "",
});

const canOpen = computed(
  () => props.editable && props.ledgerStatus === "active" && Boolean(scopeStore.businessYear),
);

const workflowCaption = `共 ${props.totalSpaces} 位；预检后直接生成已生效账单`;

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function moneyIsValid(value: string, allowZero = false): boolean {
  if (!/^\d{1,10}(?:\.\d{1,2})?$/.test(value.trim())) return false;
  return allowZero ? Number(value) >= 0 : Number(value) > 0;
}

function dateIsValid(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

function moneyLabel(value: string): string {
  const [integer = "0", decimal = ""] = value.split(".");
  return `¥${integer.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${decimal.padEnd(2, "0").slice(0, 2)}`;
}

function issueReasonLabel(issue: ParkingBillPreviewIssueData): string {
  return issue.reasons.includes("existing_bill") ? "同账期已有有效账单" : "需核实";
}


function resetPreview() {
  if (state.value === "ready" || state.value === "error") state.value = "editing";
  preview.value = null;
  errorMessage.value = "";
}

function initializePeriod() {
  const businessYear = scopeStore.businessYear;
  if (!businessYear) return false;
  draft.periodStart = `${businessYear}-01-01`;
  draft.periodEnd = `${businessYear}-12-31`;
  draft.dueDate = `${businessYear}-12-31`;
  return true;
}

function openWorkbench() {
  if (!canOpen.value || !initializePeriod()) return;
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

function buildScopeInput(): Pick<GenerateParkingBillsInput, "ledger_id" | "billing_period_start" | "billing_period_end"> | null {
  if (!dateIsValid(draft.periodStart) || !dateIsValid(draft.periodEnd)) {
    errorMessage.value = "计费开始和结束日期格式应为 YYYY-MM-DD";
    return null;
  }
  if (draft.periodEnd < draft.periodStart) {
    errorMessage.value = "计费结束日期不能早于开始日期";
    return null;
  }
  if (draft.periodStart.slice(0, 4) !== draft.periodEnd.slice(0, 4)) {
    errorMessage.value = "一个车位费账期不能跨自然年度";
    return null;
  }
  return {
    ledger_id: props.ledgerId,
    billing_period_start: draft.periodStart,
    billing_period_end: draft.periodEnd,
  };
}

function buildGenerateInput(): GenerateParkingBillsInput | null {
  const scopeInput = buildScopeInput();
  if (!scopeInput) return null;
  if (!dateIsValid(draft.dueDate)) {
    errorMessage.value = "到期日格式应为 YYYY-MM-DD";
    return null;
  }
  if (draft.dueDate < draft.periodStart) {
    errorMessage.value = "到期日不能早于计费开始日期";
    return null;
  }
  if (!moneyIsValid(draft.fixedAmount) || !moneyIsValid(draft.discountAmount, true)) {
    errorMessage.value = "默认金额和减免金额格式不正确";
    return null;
  }
  if (Number(draft.discountAmount) > Number(draft.fixedAmount)) {
    errorMessage.value = "默认减免不能超过默认应缴金额";
    return null;
  }
  return {
    ...scopeInput,
    fixed_amount: draft.fixedAmount,
    discount_amount: draft.discountAmount,
    bill_type: draft.billType,
    due_date: draft.dueDate,
  };
}

async function runPreview() {
  if (submitting.value) return;
  errorMessage.value = "";
  const input = buildGenerateInput();
  if (!input) {
    state.value = "error";
    return;
  }
  state.value = "previewing";
  try {
    preview.value = await previewParkingBills(input);
    state.value = "ready";
  } catch (error) {
    preview.value = null;
    errorMessage.value = readableError(error, "车位费生成预检失败，请稍后重试");
    state.value = "error";
  }
}


async function confirmGenerate() {
  const snapshot = preview.value;
  if (!snapshot?.can_generate || submitting.value) return;
  const input = buildGenerateInput();
  if (!input) {
    state.value = "error";
    return;
  }
  const confirmation = await uni.showModal({
    title: "生成车位费账单",
    content: `范围：${props.ledgerName}；账期：${snapshot.billing_period_start} 至 ${snapshot.billing_period_end}；将生成 ${snapshot.target_count} 张已生效账单，预计应收 ${moneyLabel(snapshot.amount_payable)}。确认继续？`,
    confirmText: "确认生成",
  });
  if (!confirmation.confirm) return;

  submitting.value = true;
  errorMessage.value = "";
  try {
    result.value = await generateParkingBills(input);
    state.value = "completed";
    emit("completed");
    uni.showToast({ title: "车位费账单已生效", icon: "success" });
  } catch (error) {
    preview.value = null;
    errorMessage.value = readableError(error, "生成失败，请重新预检后再试");
    state.value = "error";
  } finally {
    submitting.value = false;
  }
}



watch(
  () => [
    draft.periodStart,
    draft.periodEnd,
    draft.fixedAmount,
    draft.discountAmount,
    draft.dueDate,
  ],
  resetPreview,
);
</script>

<template>
  <view class="parking-billing-workbench" data-testid="parking-billing-workbench">
    <view class="parking-billing-workbench__heading">
      <view>
        <text class="parking-billing-workbench__title">车位费批量工作台</text>
        <text class="parking-billing-workbench__caption">{{ workflowCaption }}</text>
      </view>
      <view v-if="state === 'closed'" class="parking-billing-workbench__actions">
        <AppButton
          class="parking-billing-workbench__action"
          :block="false"
          variant="secondary"
          :disabled="!canOpen"
          data-testid="open-parking-billing-generate"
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
      description="可查看车位费用状态；生成账单需要车位费登记权限。"
    />
    <AppNotice
      v-else-if="state === 'closed' && ledgerStatus !== 'active'"
      tone="warning"
      title="车库不可用"
      description="只有有效车库可生成车位费账单。"
    />
    <AppNotice
      v-else-if="state === 'closed' && !scopeStore.businessYear"
      tone="warning"
      title="业务年度尚未同步"
      description="请刷新当前小区，业务日期恢复后即可批量处理。"
    />

    <template v-if="state !== 'closed'">
      <view class="parking-billing-workbench__form">
        <view class="parking-billing-workbench__field-grid">
          <AppFormField
            v-model="draft.periodStart"
            label="计费开始"
            placeholder="YYYY-MM-DD"
            :disabled="submitting"
          />
          <AppFormField
            v-model="draft.periodEnd"
            label="计费结束"
            placeholder="YYYY-MM-DD"
            :disabled="submitting"
          />
        </view>
        <template>
          <view class="parking-billing-workbench__field-grid">
            <AppFormField
              v-model="draft.fixedAmount"
              label="每车位应缴（元）"
              input-type="digit"
              :disabled="submitting"
            />
            <AppFormField
              v-model="draft.discountAmount"
              label="每车位减免（元）"
              input-type="digit"
              :disabled="submitting"
            />
          </view>
          <AppSelectField
            v-model="draft.billType"
            label="费用类型"
            :options="[
              { value: 'management_fee', label: '车位管理费' },
              { value: 'rent', label: '租金' },
            ]"
            :disabled="submitting"
            help="整批统一类型；选择后对应账单与导出口径同步。"
          />
          <AppFormField
            v-model="draft.dueDate"
            label="统一到期日"
            placeholder="YYYY-MM-DD"
            help="确认后账单将直接以已生效状态写入。"
            :disabled="submitting"
          />
        </template>
        <AppButton
          v-if="state !== 'completed'"
          :loading="state === 'previewing'"
          :disabled="submitting || state === 'previewing'"
          data-testid="preview-parking-billing-generate"
          @click="runPreview"
        >
          {{
            state === "previewing"
              ? "正在核对车位与账单…"
              : state === "error"
                ? "重新预检"
                : "预检生成范围"
          }}
        </AppButton>
      </view>

      <AppStatePanel
        v-if="state === 'previewing'"
        kind="loading"
        title="正在预检车位费账单"
        description="服务端正在核对有效车位、重复账单和预计金额。"
      />

      <AppNotice
        v-if="state === 'error'"
        tone="error"
        title="预检或生成未完成"
        :description="errorMessage"
      />

      <view
        v-if="state === 'ready' && preview"
        class="parking-billing-preview"
        aria-live="polite"
      >
        <view class="parking-billing-preview__heading">
          <view>
            <text class="parking-billing-preview__title">
              {{ preview.can_generate ? "生成范围核对通过" : "发现重复账单" }}
            </text>
            <text class="parking-billing-preview__caption">
              {{ ledgerName }} · {{ preview.billing_period_start }} 至 {{ preview.billing_period_end }}
            </text>
          </view>
          <text
            class="parking-billing-preview__status"
            :class="{ 'parking-billing-preview__status--warning': !preview.can_generate }"
          >
            {{ preview.can_generate ? "可生成" : "已阻止提交" }}
          </text>
        </view>

        <view class="parking-billing-metrics">
          <view><text>{{ preview.target_count }}</text><text>范围车位</text></view>
          <view><text>{{ preview.ready_count }}</text><text>可生成</text></view>
          <view><text>{{ preview.existing_bill_count }}</text><text>已有账单</text></view>
        </view>
        <view class="parking-billing-amounts">
          <view><text>预计应缴</text><text>{{ moneyLabel(preview.amount_due) }}</text></view>
          <view><text>预计减免</text><text>{{ moneyLabel(preview.discount_amount) }}</text></view>
          <view class="parking-billing-amounts__payable">
            <text>预计应收</text><text>{{ moneyLabel(preview.amount_payable) }}</text>
          </view>
        </view>

        <template v-if="preview.can_generate">
          <AppNotice
            tone="success"
            title="可以安全生成"
            description="确认后将在一个事务中生成全部已生效账单；任何车位失败都不会留下部分账单。"
          />
          <AppButton
            :loading="submitting"
            :disabled="submitting"
            data-testid="confirm-parking-billing-generate"
            @click="confirmGenerate"
          >
            {{ submitting ? "正在生成…" : `确认生成 ${preview.target_count} 张账单` }}
          </AppButton>
        </template>
        <template v-else>
          <AppNotice
            tone="warning"
            title="当前范围不能生成"
            description="同一车位同一账期只能存在一张有效账单；请先核实已有记录或调整账期。"
          />
          <view class="parking-billing-issues">
            <button
              v-for="issue in preview.issues"
              :key="issue.space_id"
              class="parking-billing-issue"
              @click="emit('open-space', issue.space_id)"
            >
              <text>{{ issue.space_no }}</text>
              <text>{{ issueReasonLabel(issue) }}</text>
              <text>查看</text>
            </button>
          </view>
          <text v-if="preview.issues_truncated" class="parking-billing-preview__caption">
            当前仅展示前 20 个问题车位，全部冲突已计入上方汇总。
          </text>
        </template>
      </view>

      <view
        v-if="state === 'completed' && result"
        class="parking-billing-completed"
        aria-live="polite"
      >
        <text class="parking-billing-completed__label">生成完成</text>
        <text class="parking-billing-completed__value">{{ result.created_count }} 张</text>
        <text class="parking-billing-completed__description">
          车位费账单已写入并生效。
        </text>
        <view class="parking-billing-completed__actions">
          <AppButton :block="false" variant="secondary" @click="closeWorkbench">稍后处理</AppButton>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.parking-billing-workbench {
  display: flex;
  padding: $spacing-2 0;
  flex-direction: column;
  gap: $spacing-2;
  border-bottom: 2rpx solid $color-border;
}

.parking-billing-workbench__heading,
.parking-billing-preview__heading,
.parking-billing-amounts > view,
.parking-billing-completed__actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
}

.parking-billing-workbench__heading > view:first-child,
.parking-billing-preview__heading > view {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: $spacing-half;
}

.parking-billing-workbench__actions,
.parking-billing-completed__actions {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: $spacing-1;
}

.parking-billing-workbench__title,
.parking-billing-preview__title {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 750;
}

.parking-billing-workbench__caption,
.parking-billing-preview__caption,
.parking-billing-completed__description {
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 36rpx;
}

.parking-billing-workbench__switch {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  overflow: hidden;
  border: 2rpx solid $color-border;
  border-radius: $radius-control;
}

.parking-billing-workbench__switch-item {
  display: flex;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1 $spacing-2;
  align-items: center;
  justify-content: center;
  gap: $spacing-1;
  color: $color-text-secondary;
  font-size: $font-body;
  font-weight: 650;
  background: $color-surface;
  border: 0;
  border-right: 2rpx solid $color-border;
  border-radius: 0;
}

.parking-billing-workbench__switch-item:last-child { border-right: 0; }
.parking-billing-workbench__switch-item::after,
.parking-billing-issue::after { border: 0; }
.parking-billing-workbench__switch-item > text:first-child {
  display: flex;
  width: 36rpx;
  height: 36rpx;
  align-items: center;
  justify-content: center;
  color: $color-text-muted;
  font-size: $font-caption;
  border: 2rpx solid $color-border;
  border-radius: 50%;
}
.parking-billing-workbench__switch-item--active {
  color: $color-primary-text;
  background: $color-primary-soft;
}
.parking-billing-workbench__switch-item--active > text:first-child {
  color: $color-surface;
  background: $color-primary;
  border-color: $color-primary;
}

.parking-billing-workbench__form,
.parking-billing-preview,
.parking-billing-completed {
  display: flex;
  flex-direction: column;
  gap: $spacing-2;
}

.parking-billing-workbench__form {
  padding-left: $spacing-2;
  border-left: 6rpx solid $color-primary;
}

.parking-billing-workbench__field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-2;
}

.parking-billing-preview {
  padding-top: $spacing-2;
  border-top: 2rpx solid $color-border;
}

.parking-billing-preview__status {
  flex: 0 0 auto;
  padding-left: $spacing-1;
  color: $color-success;
  font-size: $font-small;
  font-weight: 700;
  border-left: 4rpx solid $color-success;
}
.parking-billing-preview__status--warning {
  color: $color-warning;
  border-left-color: $color-warning;
}

.parking-billing-metrics,
.parking-billing-statuses {
  display: grid;
  border-top: 2rpx solid $color-border;
  border-left: 2rpx solid $color-border;
}
.parking-billing-metrics { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.parking-billing-statuses { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.parking-billing-metrics > view,
.parking-billing-statuses > view {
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
.parking-billing-metrics text:first-child,
.parking-billing-statuses text:first-child {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 750;
  font-variant-numeric: tabular-nums;
}
.parking-billing-metrics text:last-child,
.parking-billing-statuses text:last-child {
  color: $color-text-secondary;
  font-size: $font-caption;
}
.parking-billing-statuses__primary text:first-child { color: $color-primary-text; }

.parking-billing-amounts {
  display: flex;
  flex-direction: column;
  border-bottom: 2rpx solid $color-border;
}
.parking-billing-amounts > view {
  min-height: $touch-min;
  color: $color-text-secondary;
  font-size: $font-small;
  border-top: 2rpx solid $color-border;
}
.parking-billing-amounts > view > text:last-child {
  color: $color-text-primary;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.parking-billing-amounts__payable > text:last-child {
  color: $color-primary-text;
  font-size: $font-title-small;
}

.parking-billing-issues {
  display: flex;
  flex-direction: column;
  border-top: 2rpx solid $color-border;
}
.parking-billing-issue {
  display: grid;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1 0;
  align-items: center;
  grid-template-columns: minmax(112rpx, 0.8fr) minmax(0, 1.6fr) auto;
  gap: $spacing-1;
  color: $color-text-primary;
  text-align: left;
  background: transparent;
  border: 0;
  border-bottom: 2rpx solid $color-border;
  border-radius: 0;
}
.parking-billing-issue > text:first-child {
  overflow: hidden;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.parking-billing-issue > text:nth-child(2) {
  color: $color-warning;
  font-size: $font-caption;
}
.parking-billing-issue > text:last-child {
  color: $color-primary-text;
  font-size: $font-small;
  font-weight: 650;
}
.parking-billing-issue:active { background: $color-primary-soft; }

.parking-billing-completed {
  padding: $spacing-2 0 $spacing-1 $spacing-2;
  border-left: 6rpx solid $color-success;
}
.parking-billing-completed__label {
  color: $color-success;
  font-size: $font-small;
  font-weight: 700;
}
.parking-billing-completed__value {
  color: $color-text-primary;
  font-size: 52rpx;
  font-weight: 780;
  line-height: 1;
}
.parking-billing-completed__actions { justify-content: flex-start; }

@media (max-width: 600px) {
  .parking-billing-workbench__field-grid { grid-template-columns: 1fr; }
  .parking-billing-workbench__heading,
  .parking-billing-preview__heading { align-items: flex-start; }
  .parking-billing-workbench__heading { flex-direction: column; }
  .parking-billing-workbench__actions { width: 100%; }
  .parking-billing-workbench__action { flex: 1 1 220rpx; }
}

@media (max-width: 360px) {
  .parking-billing-statuses { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .parking-billing-issue { grid-template-columns: minmax(0, 1fr) auto; }
  .parking-billing-issue > text:nth-child(2) { grid-column: 1 / -1; grid-row: 2; }
  .parking-billing-issue > text:last-child { grid-column: 2; grid-row: 1; }
  .parking-billing-workbench__switch-item { padding-right: $spacing-1; padding-left: $spacing-1; }
}

@media (prefers-reduced-motion: reduce) {
  .parking-billing-workbench__switch-item,
  .parking-billing-issue { transition: none; }
}
</style>
