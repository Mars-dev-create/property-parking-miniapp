<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import type { ChatReportAction, ChatReportData } from "@/services/chat";
import { useChatStore } from "@/stores/chat";

useProtectedPage();

type ReportsPageState =
  | "loading"
  | "ready"
  | "empty"
  | "error"
  | "no-permission";

const chatStore = useChatStore();
const groupId = ref("");
const actingReportId = ref("");
const actingAction = ref<ChatReportAction | null>(null);

const pageStatus = computed<ReportsPageState>(() => {
  if (!groupId.value) return "error";
  const status = chatStore.reportsStatusFor(groupId.value);
  if (status === "idle") return "loading";
  return status;
});

const reports = computed(() => chatStore.reportsFor(groupId.value));
const errorMessage = computed(() => {
  if (!groupId.value) return "缺少群组信息，请从群组配置重新进入。";
  return chatStore.reportsErrorFor(groupId.value);
});
const stateTitle = computed(() => {
  switch (pageStatus.value) {
    case "loading":
      return "正在加载举报";
    case "empty":
      return "没有待处理的举报";
    case "no-permission":
      return "无法处理该群组举报";
    case "error":
      return "举报列表加载失败";
    default:
      return "";
  }
});
const stateDescription = computed(() => {
  switch (pageStatus.value) {
    case "loading":
      return "正在获取待处理举报。";
    case "empty":
      return "当前群组没有待处理的举报。";
    case "no-permission":
      return (
        errorMessage.value ||
        "只有具备成员管理权限的群组管理员可以处理举报。"
      );
    case "error":
      return errorMessage.value;
    default:
      return "";
  }
});
const stateActionLabel = computed(() => {
  if (pageStatus.value === "error") return "重新加载";
  if (pageStatus.value === "no-permission") return "返回";
  return "";
});

function isActing(reportId: string): boolean {
  return actingReportId.value === reportId;
}

function messagePreview(report: ChatReportData): string {
  if (report.message.type === "image") return "[图片]";
  const preview = report.message.preview?.trim() ?? "";
  if (!preview) return "[消息]";
  return preview.length > 40 ? `${preview.slice(0, 40)}…` : preview;
}

function formatTime(value: string): string {
  const at = new Date(value);
  if (Number.isNaN(at.getTime())) return "";
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${pad(at.getMonth() + 1)}/${pad(at.getDate())} ${pad(
    at.getHours(),
  )}:${pad(at.getMinutes())}`;
}

function loadReports(): void {
  if (!groupId.value) return;
  void chatStore.loadReports(groupId.value);
}

function handleStateAction(): void {
  if (pageStatus.value === "error") {
    loadReports();
    return;
  }
  if (pageStatus.value === "no-permission") {
    uni.navigateBack();
  }
}

async function handleAction(
  report: ChatReportData,
  action: ChatReportAction,
): Promise<void> {
  if (actingReportId.value) return;
  const isHide = action === "hide";
  const modal = await uni.showModal({
    title: isHide ? "隐藏消息" : "忽略举报",
    content: isHide
      ? "隐藏后群成员将看不到这条消息，且无法在此恢复。"
      : "忽略后这条举报将标记为已忽略。",
    confirmText: isHide ? "隐藏消息" : "忽略",
  });
  if (!modal.confirm) return;
  actingReportId.value = report.report_id;
  actingAction.value = action;
  try {
    const ok = await chatStore.resolveReport(
      groupId.value,
      report.report_id,
      action,
    );
    uni.showToast({
      title: ok
        ? isHide
          ? "已隐藏消息"
          : "已忽略举报"
        : chatStore.reportActionError || "操作失败，请稍后重试",
      icon: "none",
    });
  } finally {
    actingReportId.value = "";
    actingAction.value = null;
  }
}

onLoad((options) => {
  const query = (options ?? {}) as Record<string, string | undefined>;
  groupId.value = query.group_id ?? "";
  uni.setNavigationBarTitle({ title: "举报处理" });
  loadReports();
});
</script>

<template>
  <view class="reports-page" data-testid="chat-reports-page">
    <AppPage
      warm
      :show-scope-switcher="false"
      :show-scope-context="false"
      description="处理群成员提交的举报，隐藏违规消息或忽略误报。"
      :state="pageStatus === 'ready' ? null : pageStatus"
      :state-title="stateTitle"
      :state-description="stateDescription"
      :state-action-label="stateActionLabel"
      @state-action="handleStateAction"
    >
      <view class="reports-list" data-testid="report-list">
        <article
          v-for="report in reports"
          :key="report.report_id"
          class="report-row"
          data-testid="report-row"
        >
          <view class="report-row__head">
            <view class="report-row__reporter">
              <AppIcon name="user" tone="navy" :size="20" decorative />
              <text class="report-row__name">{{ report.reporter_name }}</text>
            </view>
            <text class="report-row__time">{{ formatTime(report.created_at) }}</text>
          </view>

          <text class="report-row__reason">{{ report.reason }}</text>

          <view class="report-row__preview">
            <AppIcon
              :name="report.message.type === 'image' ? 'file-xls' : 'chat-circle-text'"
              :tone="report.message.type === 'image' ? 'muted' : 'primary'"
              :size="18"
              decorative
            />
            <text class="report-row__preview-text">{{ messagePreview(report) }}</text>
          </view>

          <view class="report-row__actions">
            <AppButton
              variant="danger"
              :block="false"
              :disabled="isActing(report.report_id)"
              :loading="isActing(report.report_id) && actingAction === 'hide'"
              data-testid="report-hide"
              @click="handleAction(report, 'hide')"
            >隐藏消息</AppButton>
            <AppButton
              variant="secondary"
              :block="false"
              :disabled="isActing(report.report_id)"
              :loading="isActing(report.report_id) && actingAction === 'dismiss'"
              data-testid="report-dismiss"
              @click="handleAction(report, 'dismiss')"
            >忽略</AppButton>
          </view>
        </article>
      </view>
    </AppPage>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.reports-page {
  min-height: 100vh;
  min-height: 100dvh;
  background: $color-warm-background;
}

.reports-list {
  display: flex;
  flex-direction: column;
  gap: $spacing-1-5;
}

.report-row {
  display: flex;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-1;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.report-row__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
}

.report-row__reporter {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: $spacing-half;
}

.report-row__name {
  overflow: hidden;
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.report-row__time {
  flex: 0 0 auto;
  color: $color-text-muted;
  font-size: $font-caption;
  font-variant-numeric: tabular-nums;
}

.report-row__reason {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
  word-break: break-word;
}

.report-row__preview {
  display: flex;
  padding: $spacing-1 $spacing-1-5;
  align-items: center;
  gap: $spacing-half;
  background: $color-surface-subtle;
  border-radius: $radius-control;
}

.report-row__preview-text {
  min-width: 0;
  overflow: hidden;
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 34rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.report-row__actions {
  display: flex;
  margin-top: $spacing-half;
  justify-content: flex-end;
  gap: $spacing-1;
}

.report-row__actions :deep(.app-button) {
  min-width: 160rpx;
}
</style>
