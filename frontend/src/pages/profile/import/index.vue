<script setup lang="ts">
import { computed, ref } from "vue";

import { chooseSingleImportWorkbook, type SelectedDocument } from "@/api/files";
import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  formatExpiry,
  formatFileSize,
  importSummaryItems,
  validateImportWorkbook,
} from "@/pages/profile/import/model";
import {
  confirmImport,
  downloadExplicitImportTemplate,
  downloadImportErrors,
  downloadImportTemplate,
  preflightImport,
  type ImportConfirmData,
  type ImportPreflightData,
} from "@/services/imports";
import { useScopeStore } from "@/stores/scope";

type PageStatus = "ready" | "no-permission";

useProtectedPage();

const scopeStore = useScopeStore();
const status = ref<PageStatus>("ready");
const selectedFile = ref<SelectedDocument | null>(null);
const preflight = ref<ImportPreflightData | null>(null);
const completed = ref<ImportConfirmData | null>(null);
const choosing = ref(false);
const downloadingTemplate = ref(false);
const downloadingExplicitTemplate = ref(false);
const uploading = ref(false);
const downloadingErrors = ref(false);
const confirming = ref(false);
const operationError = ref("");

const activeSummary = computed(
  () => completed.value?.summary ?? preflight.value?.summary ?? null,
);
const summaryItems = computed(() =>
  activeSummary.value ? importSummaryItems(activeSummary.value) : [],
);
const visibleErrors = computed(() => preflight.value?.errors.slice(0, 20) ?? []);
const flowState = computed(() => {
  if (completed.value) return "completed";
  if (preflight.value?.can_confirm) return "confirm";
  if (preflight.value) return "invalid";
  if (selectedFile.value) return "selected";
  return "template";
});
const flowSteps = [
  { key: "template", label: "准备模板" },
  { key: "upload", label: "上传预检" },
  { key: "confirm", label: "确认导入" },
] as const;
const currentStepIndex = computed(() => {
  if (flowState.value === "completed") return flowSteps.length;
  if (flowState.value === "confirm") return 2;
  if (flowState.value === "selected" || flowState.value === "invalid") return 1;
  return 0;
});
const currentStepNumber = computed(() =>
  Math.min(currentStepIndex.value + 1, flowSteps.length),
);
const stepProgressLabel = computed(() =>
  completed.value
    ? "已完成"
    : `第 ${currentStepNumber.value} / ${flowSteps.length} 步`,
);

function stepIsActive(index: number): boolean {
  return currentStepIndex.value === index;
}

function stepIsComplete(index: number): boolean {
  return currentStepIndex.value > index;
}

function stepIsReached(index: number): boolean {
  return currentStepIndex.value >= index;
}

const templateHelp = {
  general: {
    title: "如何选择模板",
    content: "按楼栋情况选择一种模板，填写完成后在下方上传。",
  },
  rule: {
    title: "规则模板",
    content: "适合房型规律的楼栋。按单元、楼层和每层户数批量生成房号，填写楼栋规则即可。",
  },
  explicit: {
    title: "逐户模板",
    content: "适合房号不规律的楼栋。每一户单独填写楼栋、单元、房号和人员、车辆关系。",
  },
} as const;

function showTemplateHelp(kind: keyof typeof templateHelp) {
  const help = templateHelp[kind];
  void uni.showModal({
    title: help.title,
    content: help.content,
    showCancel: false,
    confirmText: "知道了",
  });
}

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function handlePermission(error: unknown): boolean {
  if (error instanceof ApiClientError && error.statusCode === 403) {
    status.value = "no-permission";
    operationError.value = error.message;
    return true;
  }
  return false;
}

function resetResult() {
  preflight.value = null;
  completed.value = null;
  operationError.value = "";
}

async function handleDownloadTemplate() {
  if (downloadingTemplate.value) return;
  downloadingTemplate.value = true;
  operationError.value = "";
  try {
    await downloadImportTemplate();
  } catch (error) {
    if (!handlePermission(error)) {
      operationError.value = readableError(error, "模板下载失败，请稍后重试");
    }
  } finally {
    downloadingTemplate.value = false;
  }
}

async function handleDownloadExplicitTemplate() {
  if (downloadingExplicitTemplate.value) return;
  downloadingExplicitTemplate.value = true;
  operationError.value = "";
  try {
    await downloadExplicitImportTemplate();
  } catch (error) {
    if (!handlePermission(error)) {
      operationError.value = readableError(error, "逐户模板下载失败，请稍后重试");
    }
  } finally {
    downloadingExplicitTemplate.value = false;
  }
}

async function handleChooseFile() {
  if (choosing.value || uploading.value || confirming.value) return;
  choosing.value = true;
  operationError.value = "";
  try {
    const selected = await chooseSingleImportWorkbook();
    if (!selected) return;
    const validation = validateImportWorkbook(selected);
    if (!validation.ok) {
      operationError.value = validation.message;
      return;
    }
    selectedFile.value = selected;
    resetResult();
  } catch (error) {
    operationError.value =
      error instanceof Error ? error.message : "选择 Excel 文件失败";
  } finally {
    choosing.value = false;
  }
}

async function handlePreflight() {
  const file = selectedFile.value;
  if (!file || uploading.value) return;
  uploading.value = true;
  operationError.value = "";
  preflight.value = null;
  completed.value = null;
  try {
    preflight.value = await preflightImport(file.filePath);
    if (preflight.value.can_confirm) {
      uni.showToast({ title: "预检通过", icon: "success" });
    }
  } catch (error) {
    if (!handlePermission(error)) {
      operationError.value = readableError(error, "文件预检失败，请稍后重试");
    }
  } finally {
    uploading.value = false;
  }
}

async function handleDownloadErrors() {
  const result = preflight.value;
  if (!result || downloadingErrors.value) return;
  downloadingErrors.value = true;
  operationError.value = "";
  try {
    await downloadImportErrors(result.import_id);
  } catch (error) {
    if (!handlePermission(error)) {
      operationError.value = readableError(error, "错误报告下载失败，请稍后重试");
    }
  } finally {
    downloadingErrors.value = false;
  }
}

async function handleConfirm() {
  const result = preflight.value;
  if (!result?.can_confirm || confirming.value) return;
  const confirmation = await uni.showModal({
    title: "确认导入基础数据",
    content: `将向“${scopeStore.displayCommunityName}”导入 ${result.summary.building_count} 栋楼、${result.summary.room_count} 户、${result.summary.person_count} 人和 ${result.summary.vehicle_count} 辆车。确认后将一次性写入。`,
    confirmText: "确认导入",
  });
  if (!confirmation.confirm) return;

  confirming.value = true;
  operationError.value = "";
  try {
    completed.value = await confirmImport(result.import_id);
    preflight.value = null;
    uni.showToast({ title: "基础数据已导入", icon: "success" });
  } catch (error) {
    if (!handlePermission(error)) {
      operationError.value = readableError(error, "确认导入失败，请重新预检后再试");
    }
  } finally {
    confirming.value = false;
  }
}

function openBuildings() {
  uni.switchTab({ url: "/pages/building/index" });
}

function startAnotherImport() {
  selectedFile.value = null;
  resetResult();
}
</script>

<template>
  <AppPage
    warm
    :show-scope-switcher="false"
    :show-scope-context="false"
  >
    <AppStatePanel
      v-if="status === 'no-permission'"
      class="import-state"
      kind="no-permission"
      title="无权导入基础数据"
      :description="operationError || '当前角色没有楼栋编辑权限，请联系物业负责人调整。'"
    />

    <template v-else>
      <view class="import-flow" aria-label="导入流程">
        <view class="import-flow__head">
          <text class="import-flow__eyebrow">导入进度</text>
          <text class="import-flow__count">{{ stepProgressLabel }}</text>
        </view>
        <view class="import-flow__steps">
          <view
            v-for="(step, index) in flowSteps"
            :key="step.key"
            class="import-flow__item"
            :class="{
              'import-flow__item--active': stepIsActive(index),
              'import-flow__item--complete': stepIsComplete(index),
            }"
            :aria-label="`第 ${index + 1} 步 ${step.label}${stepIsActive(index) ? '，当前步骤' : stepIsComplete(index) ? '，已完成' : ''}`"
          >
            <view class="import-flow__track">
              <view
                v-if="index > 0"
                class="import-flow__line"
                :class="{ 'import-flow__line--complete': stepIsReached(index) }"
              />
              <view class="import-flow__badge">{{ index + 1 }}</view>
              <view
                v-if="index < flowSteps.length - 1"
                class="import-flow__line"
                :class="{ 'import-flow__line--complete': stepIsComplete(index) }"
              />
            </view>
            <text class="import-flow__label">{{ step.label }}</text>
          </view>
        </view>
      </view>

      <view class="import-section import-section--template">
        <view class="template-heading">
          <view class="template-heading__title-row">
            <text class="import-section__title">下载导入模板</text>
            <view
              class="template-help"
              role="button"
              aria-label="查看模板选择说明"
              @click="showTemplateHelp('general')"
            >
              <text class="template-help__dot">?</text>
            </view>
          </view>
        </view>
        <view class="template-options">
          <view
            class="template-option"
            role="button"
            hover-class="template-option--pressed"
            :aria-busy="downloadingTemplate"
            @click="handleDownloadTemplate"
          >
            <view class="template-option__icon">
              <AppIcon name="buildings" tone="navy" :size="24" decorative />
            </view>
            <view class="template-option__copy">
              <view class="template-option__title-row">
                <text class="template-option__name">规则模板</text>
                <view
                  class="template-help"
                  role="button"
                  aria-label="查看规则模板说明"
                  @click.stop="showTemplateHelp('rule')"
                >
                  <text class="template-help__dot">?</text>
                </view>
              </view>
            </view>
            <view class="template-option__action">
              <AppIcon name="download-simple" tone="navy" :size="18" decorative />
              <text>{{ downloadingTemplate ? "下载中" : "下载" }}</text>
            </view>
          </view>
          <view
            class="template-option"
            role="button"
            hover-class="template-option--pressed"
            :aria-busy="downloadingExplicitTemplate"
            @click="handleDownloadExplicitTemplate"
          >
            <view class="template-option__icon">
              <AppIcon name="house-simple" tone="navy" :size="24" decorative />
            </view>
            <view class="template-option__copy">
              <view class="template-option__title-row">
                <text class="template-option__name">逐户模板</text>
                <view
                  class="template-help"
                  role="button"
                  aria-label="查看逐户模板说明"
                  @click.stop="showTemplateHelp('explicit')"
                >
                  <text class="template-help__dot">?</text>
                </view>
              </view>
            </view>
            <view class="template-option__action">
              <AppIcon name="download-simple" tone="navy" :size="18" decorative />
              <text>{{ downloadingExplicitTemplate ? "下载中" : "下载" }}</text>
            </view>
          </view>
        </view>
      </view>

      <view class="import-section import-section--upload">
        <view class="import-section__heading">
          <view>
            <text class="import-section__title">选择填写完成的文件</text>
            <text class="import-section__description">仅支持 .xlsx，文件大小不超过 5MB。</text>
          </view>
          <AppButton
            variant="secondary"
            :block="false"
            :loading="choosing"
            :disabled="choosing || uploading || confirming"
            @click="handleChooseFile"
          >
            {{ selectedFile ? "重新选择" : "选择文件" }}
          </AppButton>
        </view>

        <view v-if="selectedFile" class="selected-file">
          <AppIcon name="file-xls" tone="navy" :size="28" decorative />
          <view class="selected-file__copy">
            <text class="selected-file__name">{{ selectedFile.fileName }}</text>
            <text class="selected-file__meta">{{ formatFileSize(selectedFile.sizeBytes) }}</text>
          </view>
        </view>

        <AppButton
          v-if="selectedFile && !completed"
          class="import-primary-action"
          :loading="uploading"
          :disabled="uploading || confirming"
          @click="handlePreflight"
        >
          {{ uploading ? "正在上传并检查…" : "上传并预检" }}
        </AppButton>
      </view>

      <AppNotice
        v-if="operationError"
        class="import-notice"
        tone="error"
        title="操作未完成"
        :description="operationError"
      />

      <view v-if="preflight" class="import-result">
        <view class="import-result__heading">
          <view>
            <text class="import-result__title">
              {{ preflight.can_confirm ? "预检通过" : "发现需要修正的问题" }}
            </text>
            <text class="import-result__description">
              文件：{{ preflight.original_name }}
            </text>
          </view>
          <text class="import-result__expiry">有效至 {{ formatExpiry(preflight.expires_at) }}</text>
        </view>

        <view class="summary-grid">
          <view v-for="item in summaryItems" :key="item.key" class="summary-grid__item">
            <text class="summary-grid__value">{{ item.value }}</text>
            <text class="summary-grid__label">{{ item.label }}</text>
          </view>
        </view>

        <template v-if="preflight.can_confirm">
          <AppNotice
            tone="success"
            title="数据结构与业务关系检查通过"
            description="确认后楼栋、户号、人员、车辆和关系将在同一个事务中写入。任何一步失败都不会保留部分数据。"
          />
          <AppButton
            class="import-primary-action"
            :loading="confirming"
            :disabled="confirming || uploading"
            @click="handleConfirm"
          >
            {{ confirming ? "正在原子导入…" : "确认导入当前小区" }}
          </AppButton>
        </template>

        <template v-else>
          <AppNotice
            tone="warning"
            :title="`预检发现 ${preflight.summary.error_count} 个问题`"
            description="请按工作表、行号和列名修正原文件，再重新上传。错误报告不会回显手机号、车牌或备注原文。"
          />
          <view class="error-list">
            <view v-for="error in visibleErrors" :key="`${error.sheet}-${error.row}-${error.column}-${error.message}`" class="error-row">
              <view class="error-row__location">
                <text>{{ error.sheet }}</text>
                <text>第 {{ error.row }} 行</text>
                <text>{{ error.column }}</text>
              </view>
              <text class="error-row__message">{{ error.message }}</text>
            </view>
          </view>
          <text v-if="preflight.errors.length > visibleErrors.length" class="error-list__more">
            页面展示前 {{ visibleErrors.length }} 条，请下载完整错误报告。
          </text>
          <AppButton
            class="import-primary-action"
            variant="secondary"
            :loading="downloadingErrors"
            :disabled="downloadingErrors || uploading"
            @click="handleDownloadErrors"
          >
            {{ downloadingErrors ? "正在下载…" : "下载错误报告" }}
          </AppButton>
        </template>
      </view>

      <view v-if="completed" class="import-complete">
        <AppIcon name="check-circle" tone="success" :size="44" decorative />
        <text class="import-complete__title">基础数据已导入</text>
        <text class="import-complete__description">
          楼栋和户号已创建并可直接使用，人员与车辆关系已保存到当前小区。
        </text>
        <view class="summary-grid summary-grid--complete">
          <view v-for="item in summaryItems" :key="item.key" class="summary-grid__item">
            <text class="summary-grid__value">{{ item.value }}</text>
            <text class="summary-grid__label">{{ item.label }}</text>
          </view>
        </view>
        <view class="import-complete__actions">
          <AppButton :block="false" @click="openBuildings">查看楼栋</AppButton>
          <AppButton variant="secondary" :block="false" @click="startAnotherImport">
            继续导入
          </AppButton>
        </view>
      </view>
    </template>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.import-state,
.import-notice {
  margin-top: $spacing-3;
}

.import-flow {
  padding: $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-lg;
}

.import-flow__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  margin-bottom: $spacing-2;
}

.import-flow__eyebrow {
  color: $color-text-muted;
  font-size: $font-caption;
  font-weight: 650;
}

.import-flow__count {
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
}

.import-flow__steps {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.import-flow__item {
  display: flex;
  min-width: 0;
  align-items: center;
  flex-direction: column;
  gap: 8rpx;
  color: $color-text-muted;
  font-size: $font-caption;
  font-weight: 650;
  text-align: center;
}

.import-flow__track {
  display: flex;
  width: 100%;
  align-items: center;
}

.import-flow__line {
  height: 2rpx;
  flex: 1;
  background: $color-border;
}

.import-flow__line--complete {
  background: $color-success;
}

.import-flow__badge {
  display: flex;
  width: 48rpx;
  height: 48rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: $color-text-secondary;
  font-size: 24rpx;
  font-weight: 800;
  line-height: 1;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: 50%;
}

.import-flow__item--active .import-flow__badge {
  color: #ffffff;
  background: $color-primary;
  border-color: $color-primary;
  box-shadow: 0 0 0 6rpx $color-primary-soft;
}

.import-flow__item--complete .import-flow__badge {
  color: #ffffff;
  background: $color-success;
  border-color: $color-success;
}

.import-flow__item--active .import-flow__label {
  color: $color-primary-text;
}

.import-flow__item--complete .import-flow__label {
  color: $color-success;
}

.import-section {
  display: flex;
  margin-top: $spacing-2;
  padding: $spacing-2;
  gap: $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-lg;
}

.import-section--template {
  flex-direction: column;
}

.import-section--upload,
.import-result {
  flex-direction: column;
}

.template-heading {
  display: flex;
  flex-direction: column;
  gap: $spacing-half;
}

.template-heading__title-row,
.template-option__title-row {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: $spacing-half;
}

.template-help {
  display: flex;
  width: 88rpx;
  height: 88rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  margin: -18rpx;
}

.template-help__dot {
  display: flex;
  width: 30rpx;
  height: 30rpx;
  align-items: center;
  justify-content: center;
  color: $color-text-muted;
  font-size: 20rpx;
  font-weight: 700;
  line-height: 1;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: 50%;
}

.template-options {
  display: flex;
  flex-direction: column;
  gap: $spacing-1;
}

.template-option {
  display: flex;
  min-height: $touch-min;
  padding: $spacing-1-5;
  align-items: center;
  gap: $spacing-1-5;
  background: $color-background;
  border: 2rpx solid $color-border;
  border-radius: $radius-control;
}

.template-option--pressed {
  background: $color-primary-soft;
}

.template-option__icon {
  display: flex;
  width: 64rpx;
  height: 64rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: $color-surface;
  border: 1rpx solid $color-border;
  border-radius: 16rpx;
}

.template-option__copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 2rpx;
}

.template-option__name {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 700;
  line-height: 36rpx;
}

.template-option__action {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 4rpx;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
}

.import-section__heading > view,
.selected-file__copy,
.import-result__heading > view {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: $spacing-half;
}

.import-section__title,
.import-result__title,
.import-complete__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 700;
  line-height: 48rpx;
}

.import-section__description,
.import-result__description,
.import-complete__description {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 40rpx;
}

.import-section__heading,
.import-result__heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: $spacing-2;
}

.selected-file {
  display: flex;
  min-height: $touch-min;
  padding: $spacing-1-5 $spacing-2;
  align-items: center;
  gap: $spacing-1-5;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-lg;
}

.selected-file__name {
  overflow: hidden;
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.selected-file__meta,
.import-result__expiry,
.error-list__more {
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 36rpx;
}

.import-primary-action {
  margin-top: $spacing-1;
}

.import-result {
  display: flex;
  margin-top: $spacing-4;
  gap: $spacing-2;
}

.import-result__expiry {
  flex: 0 0 auto;
  text-align: right;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-lg;
  overflow: hidden;
}

.summary-grid__item {
  display: flex;
  min-height: 112rpx;
  padding: $spacing-1-5;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: $spacing-half;
  border-right: 2rpx solid $color-border;
  border-bottom: 2rpx solid $color-border;
}

.summary-grid__item:nth-child(3n) {
  border-right: 0;
}

.summary-grid__item:nth-last-child(-n + 3) {
  border-bottom: 0;
}

.summary-grid__value {
  color: $color-text-primary;
  font-size: 38rpx;
  font-weight: 750;
  line-height: 48rpx;
}

.summary-grid__label {
  color: $color-text-secondary;
  font-size: $font-caption;
}

.error-list {
  border-top: 2rpx solid $color-border;
}

.error-row {
  display: grid;
  padding: $spacing-1-5 0;
  grid-template-columns: minmax(220rpx, 0.8fr) minmax(0, 2fr);
  gap: $spacing-2;
  border-bottom: 2rpx solid $color-border;
}

.error-row__location {
  display: flex;
  flex-wrap: wrap;
  align-content: flex-start;
  gap: $spacing-half $spacing-1;
  color: $color-error;
  font-size: $font-caption;
  font-weight: 650;
}

.error-row__message {
  color: $color-text-primary;
  font-size: $font-small;
  line-height: 40rpx;
}

.import-complete {
  display: flex;
  margin-top: $spacing-4;
  padding: $spacing-4 $spacing-3;
  align-items: center;
  flex-direction: column;
  text-align: center;
  background: $color-surface;
  border: 2rpx solid $color-success;
  border-radius: $radius-lg;
}

.import-complete__title {
  margin-top: $spacing-1-5;
}

.import-complete__description {
  max-width: 760rpx;
  margin-top: $spacing-1;
}

.summary-grid--complete {
  width: 100%;
  margin-top: $spacing-2;
}

.import-complete__actions {
  display: flex;
  margin-top: $spacing-2;
  gap: $spacing-1;
}

@media (max-width: 640px) {
  .import-section__heading,
  .import-result__heading {
    align-items: stretch;
    flex-direction: column;
  }

  .import-section__action {
    align-self: stretch;
  }

  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .summary-grid__item,
  .summary-grid__item:nth-child(3n) {
    border-right: 2rpx solid $color-border;
    border-bottom: 2rpx solid $color-border;
  }

  .summary-grid__item:nth-child(2n) {
    border-right: 0;
  }

  .summary-grid__item:nth-last-child(-n + 2) {
    border-bottom: 0;
  }

  .error-row {
    grid-template-columns: 1fr;
    gap: $spacing-half;
  }

  .import-result__expiry {
    text-align: left;
  }

  .import-complete__actions {
    width: 100%;
    flex-direction: column;
  }
}

@media (max-width: 360px) {
  .import-flow {
    padding: $spacing-1-5 $spacing-1;
  }

  .import-flow__badge {
    width: 44rpx;
    height: 44rpx;
    font-size: 22rpx;
  }

  .import-flow__label {
    font-size: 22rpx;
  }

  .summary-grid {
    grid-template-columns: 1fr;
  }

  .summary-grid__item,
  .summary-grid__item:nth-child(2n),
  .summary-grid__item:nth-child(3n),
  .summary-grid__item:nth-last-child(-n + 2) {
    border-right: 0;
    border-bottom: 2rpx solid $color-border;
  }

  .summary-grid__item:last-child {
    border-bottom: 0;
  }
}
</style>
