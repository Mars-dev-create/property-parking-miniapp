<script setup lang="ts">
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFilterStatusBar from "@/components/base/AppFilterStatusBar.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import AppSelectField, { type AppSelectOption } from "@/components/base/AppSelectField.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  auditActionLabel,
  auditFilterOptions,
  auditResourceLabel,
  auditSummaryText,
  auditTimeLabel,
  copyableRequestId,
} from "@/pages/profile/audit/model";
import {
  getAuditLog,
  listAuditLogs,
  type AuditLogDetail,
  type AuditLogListItem,
} from "@/services/audit";

type PageStatus = "loading" | "ready" | "empty" | "error" | "no-permission";

useProtectedPage();

const status = ref<PageStatus>("loading");
const items = ref<AuditLogListItem[]>([]);
const nextCursor = ref<string | null>(null);
const hasMore = ref(false);
const loadingMore = ref(false);
const pageSize = 20;
const filtersOpen = ref(false);
const actionFilter = ref("");
const resourceFilter = ref("");
const actorFilter = ref("");
const errorMessage = ref("");
const selected = ref<AuditLogDetail | null>(null);
const detailLoadingId = ref("");

const options = computed(() => auditFilterOptions(items.value));
const actionOptions = computed<AppSelectOption[]>(() => [
  { value: "", label: "全部动作" },
  ...options.value.actions.map((action) => ({ value: action, label: auditActionLabel(action) })),
]);
const resourceOptions = computed<AppSelectOption[]>(() => [
  { value: "", label: "全部资源" },
  ...options.value.resources.map((resource) => ({
    value: resource,
    label: auditResourceLabel(resource),
  })),
]);
const actorOptions = computed<AppSelectOption[]>(() => [
  { value: "", label: "全部操作者" },
  ...options.value.actors.map(([value, label]) => ({ value, label })),
]);
const hasActiveFilters = computed(
  () => Boolean(actionFilter.value || resourceFilter.value || actorFilter.value),
);
/** 筛选为空时保留工具栏，用摘要说明当前生效的条件。 */
const activeFilterSummary = computed(() => {
  const parts: string[] = [];
  const action = actionOptions.value.find((item) => item.value === actionFilter.value)?.label;
  if (action) parts.push(`动作：${action}`);
  const resource = resourceOptions.value.find(
    (item) => item.value === resourceFilter.value,
  )?.label;
  if (resource) parts.push(`资源：${resource}`);
  const actor = actorOptions.value.find((item) => item.value === actorFilter.value)?.label;
  if (actor) parts.push(`操作者：${actor}`);
  return parts.join(" · ");
});
function activeFilters(cursor?: string) {
  return {
    ...(actionFilter.value ? { action: actionFilter.value } : {}),
    ...(resourceFilter.value ? { resource_type: resourceFilter.value } : {}),
    ...(actorFilter.value ? { actor_user_id: actorFilter.value } : {}),
    ...(cursor ? { cursor } : {}),
    page_size: pageSize,
  };
}

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

async function loadAuditLogs(reset = true) {
  if (reset) {
    status.value = "loading";
    items.value = [];
    nextCursor.value = null;
    hasMore.value = false;
  }
  errorMessage.value = "";
  selected.value = null;
  try {
    const result = await listAuditLogs(activeFilters());
    items.value = reset ? result.items : [...items.value, ...result.items];
    nextCursor.value = result.next_cursor;
    hasMore.value = result.has_more && items.value.length < 200;
    status.value = items.value.length ? "ready" : "empty";
  } catch (error) {
    items.value = [];
    nextCursor.value = null;
    hasMore.value = false;
    status.value =
      error instanceof ApiClientError && error.statusCode === 403
        ? "no-permission"
        : "error";
    errorMessage.value = readableError(error, "操作记录加载失败，请稍后重试");
  }
}

async function loadMore() {
  if (!hasMore.value || loadingMore.value || status.value !== "ready") return;
  loadingMore.value = true;
  try {
    const result = await listAuditLogs(activeFilters(nextCursor.value || undefined));
    items.value = [...items.value, ...result.items].slice(0, 200);
    nextCursor.value = result.next_cursor;
    hasMore.value = result.has_more && items.value.length < 200;
  } catch (error) {
    errorMessage.value = readableError(error, "更多操作记录加载失败");
  } finally {
    loadingMore.value = false;
  }
}

async function toggleDetail(item: AuditLogListItem) {
  if (selected.value?.audit_id === item.audit_id) {
    selected.value = null;
    return;
  }
  detailLoadingId.value = item.audit_id;
  errorMessage.value = "";
  try {
    selected.value = await getAuditLog(item.audit_id);
  } catch (error) {
    errorMessage.value = readableError(error, "操作详情加载失败");
  } finally {
    detailLoadingId.value = "";
  }
}

function resetFilters() {
  actionFilter.value = "";
  resourceFilter.value = "";
  actorFilter.value = "";
  void loadAuditLogs();
}

function copyRequestId() {
  const requestId = copyableRequestId(selected.value);
  if (requestId) uni.setClipboardData({ data: requestId });
}

void loadAuditLogs();
</script>

<template>
  <AppPage
    warm
    :show-scope-switcher="false"
    :show-scope-context="false"
    :state="status === 'ready' || (status === 'empty' && hasActiveFilters) ? null : status"
    :state-title="
      status === 'loading'
        ? '正在加载操作记录'
        : status === 'empty'
          ? '暂无操作记录'
          : status === 'no-permission'
            ? '无权查看操作记录'
            : '操作记录加载失败'
    "
    :state-description="
      status === 'empty'
        ? hasActiveFilters
          ? '没有符合当前筛选条件的记录。'
          : '当前小区还没有已记录的重要变更。'
        : errorMessage
    "
    :state-action-label="status === 'error' ? '重新加载' : ''"
    @state-action="loadAuditLogs()"
  >
    <view class="audit-toolbar">
      <view>
        <text class="audit-toolbar__value">{{ items.length }}</text>
        <text class="audit-toolbar__label">条已加载记录</text>
      </view>
      <AppButton variant="secondary" :block="false" @click="filtersOpen = !filtersOpen">
        {{ filtersOpen ? "收起筛选" : hasActiveFilters ? "筛选已生效" : "筛选" }}
      </AppButton>
    </view>

    <AppFilterStatusBar
      v-if="status === 'empty' && hasActiveFilters"
      class="audit-filter-status"
      :summary="activeFilterSummary"
      @clear="resetFilters"
    />

    <view v-if="filtersOpen" class="audit-filter-sheet">
      <view class="audit-filter-sheet__backdrop" @click="filtersOpen = false" />
      <view class="audit-filter-sheet__panel">
        <view class="audit-filter-sheet__header">
          <text class="audit-filter-sheet__title">筛选审计日志</text>
          <text class="audit-filter-sheet__close" role="button" aria-label="关闭筛选" @click="filtersOpen = false">×</text>
        </view>
        <AppSelectField v-model="actionFilter" label="操作动作" :options="actionOptions" />
        <AppSelectField v-model="resourceFilter" label="资源类型" :options="resourceOptions" />
        <AppSelectField v-model="actorFilter" label="操作者" :options="actorOptions" />
        <view class="audit-filter-sheet__actions">
          <AppButton variant="secondary" @click="resetFilters">清除</AppButton>
          <AppButton @click="loadAuditLogs()">应用筛选</AppButton>
        </view>
      </view>
    </view>

    <AppNotice
      v-if="errorMessage && status === 'ready'"
      tone="error"
      title="操作未完成"
      :description="errorMessage"
    />

    <view class="audit-list">
      <view v-for="item in items" :key="item.audit_id" class="audit-entry">
        <button class="audit-entry__button" @click="toggleDetail(item)">
          <view class="audit-entry__main">
            <view class="audit-entry__heading">
              <text class="audit-entry__title">{{ auditActionLabel(item.action) }}</text>
              <text class="audit-entry__result">成功</text>
            </view>
            <text class="audit-entry__meta">
              {{ item.actor_display_name }} · {{ auditTimeLabel(item.created_at) }}
            </text>
            <text class="audit-entry__resource">
              {{ auditResourceLabel(item.resource_type) }} · {{ item.resource_id.slice(0, 8) }}
            </text>
          </view>
          <text class="audit-entry__action" aria-hidden="true">›</text>
        </button>

        <view v-if="selected?.audit_id === item.audit_id" class="audit-detail">
          <view class="audit-detail__row">
            <text>操作原因</text>
            <text>{{ selected.reason || "未填写" }}</text>
          </view>
          <view class="audit-detail__row audit-detail__row--stack">
            <text>变更前</text>
            <text class="audit-detail__summary">{{ auditSummaryText(selected.before_summary) }}</text>
          </view>
          <view class="audit-detail__row audit-detail__row--stack">
            <text>变更后</text>
            <text class="audit-detail__summary">{{ auditSummaryText(selected.after_summary) }}</text>
          </view>
          <button class="audit-detail__request" @click="copyRequestId">
            <text>请求编号</text>
            <text>{{ selected.request_id }}</text>
            <text>复制</text>
          </button>
        </view>
      </view>
    </view>

    <view v-if="status === 'empty' && hasActiveFilters" class="audit-empty">
      没有符合当前筛选条件的记录。
    </view>

    <AppButton
      v-if="hasMore"
      class="audit-more"
      variant="secondary"
      :loading="loadingMore"
      @click="loadMore"
    >
      加载更多
    </AppButton>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.audit-toolbar {
  display: flex;
  min-height: $touch-min;
  padding: $spacing-1-5 0;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
  border-bottom: 2rpx solid $color-border;
}

.audit-toolbar > view { display: flex; align-items: baseline; gap: $spacing-1; }
.audit-toolbar__value { color: $color-text-primary; font-size: 40rpx; font-weight: 750; }
.audit-toolbar__label { color: $color-text-secondary; font-size: $font-small; }

.audit-filter-sheet,
.audit-filter-sheet__backdrop { position: fixed; z-index: 1000; top: 0; right: 0; bottom: 0; left: 0; }
.audit-filter-sheet__backdrop { background: rgb(20 33 61 / 36%); }
.audit-filter-sheet__panel {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  max-height: 70dvh;
  padding: 24rpx 28rpx calc(28rpx + env(safe-area-inset-bottom));
  overflow-y: auto;
  background: #fff;
  border-radius: 24rpx 24rpx 0 0;
  box-shadow: 0 -8rpx 30rpx rgb(75 39 28 / 18%);
}
.audit-filter-sheet__header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 18rpx; }
.audit-filter-sheet__title { color: #351b16; font-size: 30rpx; font-weight: 800; }
.audit-filter-sheet__close { padding: 4rpx 12rpx; color: #9c7d73; font-size: 40rpx; line-height: 1; }
.audit-filter-sheet__actions { display: flex; gap: 16rpx; margin-top: 22rpx; }

.audit-filters {
  display: grid;
  padding: $spacing-2 0 $spacing-3;
  gap: $spacing-2;
  border-bottom: 2rpx solid $color-border;
}

.audit-filters__actions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-1; }
.audit-list { border-bottom: 2rpx solid $color-border; }
.audit-filter-status { margin-bottom: $spacing-1; }
.audit-empty { padding: $spacing-3 0; color: $color-text-secondary; font-size: $font-small; text-align: center; }
.audit-entry { border-top: 2rpx solid $color-border; }

.audit-entry__button {
  display: flex;
  width: 100%;
  min-height: 144rpx;
  margin: 0;
  padding: $spacing-2 0;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
  color: $color-text-primary;
  text-align: left;
  background: transparent;
  border: 0;
  border-radius: 0;
}

.audit-entry__button::after, .audit-detail__request::after { border: 0; }
.audit-entry__button:active { background: $color-primary-soft; }
.audit-entry__main { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: $spacing-half; }
.audit-entry__heading { display: flex; align-items: center; gap: $spacing-1; }
.audit-entry__title { min-width: 0; overflow: hidden; flex: 1; font-size: $font-body-large; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.audit-entry__result { padding: 4rpx 12rpx; color: $color-success; font-size: $font-caption; font-weight: 700; background: $color-success-soft; border-radius: $radius-pill; }
.audit-entry__meta, .audit-entry__resource { color: $color-text-secondary; font-size: $font-small; line-height: 36rpx; }
.audit-entry__resource { color: $color-text-muted; }
.audit-entry__action { flex: 0 0 auto; color: $color-primary-text; font-size: $font-small; font-weight: 650; }

.audit-detail {
  display: flex;
  margin-bottom: $spacing-2;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-1-5;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-control;
}

.audit-detail__row { display: flex; justify-content: space-between; gap: $spacing-2; color: $color-text-secondary; font-size: $font-small; line-height: 38rpx; }
.audit-detail__row > text:last-child { color: $color-text-primary; text-align: right; }
.audit-detail__row--stack { align-items: flex-start; flex-direction: column; gap: $spacing-half; }
.audit-detail__row--stack > text:last-child { width: 100%; text-align: left; }
.audit-detail__summary { white-space: pre-wrap; word-break: break-all; }

.audit-detail__request {
  display: grid;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1 0 0;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: $spacing-1;
  color: $color-text-secondary;
  font-size: $font-small;
  text-align: left;
  background: transparent;
  border: 0;
  border-top: 2rpx solid $color-border-subtle;
  border-radius: 0;
}

.audit-detail__request text:nth-child(2) { overflow: hidden; color: $color-text-primary; text-overflow: ellipsis; white-space: nowrap; }
.audit-detail__request text:last-child { color: $color-primary-text; font-weight: 650; }
.audit-more { margin-top: $spacing-2; }

@media (min-width: 720px) {
  .audit-filters { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .audit-filters__actions { grid-column: 1 / -1; justify-self: end; grid-template-columns: repeat(2, 240rpx); }
}
</style>
