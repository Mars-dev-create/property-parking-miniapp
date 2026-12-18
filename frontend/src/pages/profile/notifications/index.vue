<script setup lang="ts">
import { onShow } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  getNotificationUnreadCount,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  type NotificationListItemData,
  type NotificationType,
} from "@/services/notifications";
import { useScopeStore } from "@/stores/scope";

type FilterValue = "all" | NotificationType;
type PageStatus = "loading" | "ready" | "empty" | "error";

const filters: ReadonlyArray<{ value: FilterValue; label: string }> = [
  { value: "all", label: "全部" },
  { value: "system", label: "系统通知" },
  { value: "payment", label: "缴费提醒" },
  { value: "team", label: "群组消息" },
];

useProtectedPage();

const scopeStore = useScopeStore();
const status = ref<PageStatus>("loading");
const selectedType = ref<FilterValue>("all");
const items = ref<NotificationListItemData[]>([]);
const unreadCount = ref(0);
const nextCursor = ref<string | null>(null);
const hasMore = ref(false);
const pageSize = 20;
const loadingMore = ref(false);
const readingId = ref("");
const readingAll = ref(false);
const errorMessage = ref("");
const actionMessage = ref("");

const currentType = computed<NotificationType | undefined>(() =>
  selectedType.value === "all" ? undefined : selectedType.value,
);

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError
    ? error.message
    : error instanceof Error
      ? error.message
      : fallback;
}

function belongsToCurrentScope(item: NotificationListItemData): boolean {
  return (
    item.tenant_id === scopeStore.tenantId &&
    (item.community_id === null || item.community_id === scopeStore.communityId)
  );
}

async function load(reset = true) {
  if (reset) {
    status.value = "loading";
    items.value = [];
    nextCursor.value = null;
    hasMore.value = false;
  }
  errorMessage.value = "";
  actionMessage.value = "";
  try {
    const [list, unread] = await Promise.all([
      listNotifications(undefined, pageSize, currentType.value),
      getNotificationUnreadCount(currentType.value),
    ]);
    items.value = reset ? list.items : [...items.value, ...list.items];
    nextCursor.value = list.next_cursor;
    hasMore.value = list.has_more && items.value.length < 200;
    unreadCount.value = unread.count;
    status.value = items.value.length ? "ready" : "empty";
  } catch (error) {
    if (reset) {
      items.value = [];
      nextCursor.value = null;
      hasMore.value = false;
      unreadCount.value = 0;
      status.value = "error";
    }
    errorMessage.value = readableError(error, "消息加载失败，请稍后重试");
  }
}

async function selectFilter(filter: FilterValue) {
  if (selectedType.value === filter || status.value === "loading") return;
  selectedType.value = filter;
  await load();
}

async function loadMore() {
  if (!hasMore.value || loadingMore.value) return;
  loadingMore.value = true;
  errorMessage.value = "";
  try {
    const list = await listNotifications(
      nextCursor.value || undefined,
      pageSize,
      currentType.value,
    );
    items.value = [...items.value, ...list.items].slice(0, 200);
    nextCursor.value = list.next_cursor;
    hasMore.value = list.has_more && items.value.length < 200;
  } catch (error) {
    errorMessage.value = readableError(error, "更多消息加载失败，请重试");
  } finally {
    loadingMore.value = false;
  }
}

async function readItem(item: NotificationListItemData) {
  if (item.is_read || readingId.value) return;
  readingId.value = item.notification_id;
  errorMessage.value = "";
  try {
    const result = await markNotificationRead(item.notification_id);
    item.is_read = true;
    item.read_at = result.read_at;
    unreadCount.value = Math.max(0, unreadCount.value - 1);
  } catch (error) {
    errorMessage.value = readableError(error, "消息已读状态更新失败");
  } finally {
    readingId.value = "";
  }
}

async function readAll() {
  if (!unreadCount.value || readingAll.value) return;
  readingAll.value = true;
  errorMessage.value = "";
  actionMessage.value = "";
  try {
    const result = await markAllNotificationsRead(currentType.value);
    if (result.updated_count) {
      for (const item of items.value) {
        item.is_read = true;
        item.read_at = item.read_at || result.read_at;
      }
    }
    unreadCount.value = 0;
    actionMessage.value = result.updated_count
      ? `已将 ${result.updated_count} 条消息标记为已读。`
      : "当前筛选没有新的未读消息。";
  } catch (error) {
    errorMessage.value = readableError(error, "全部已读操作失败");
  } finally {
    readingAll.value = false;
  }
}

/** 相对时间：今天按分钟/小时，昨天带「昨天」，更早给日期——绝对时间扫读起来太慢。 */
function relativeTime(iso: string): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return iso.slice(0, 16).replace("T", " ");
  const diffMs = Date.now() - at.getTime();
  const minutes = Math.floor(diffMs / 60000);
  if (minutes < 1) return "刚刚";
  if (minutes < 60) return `${minutes} 分钟前`;
  const hours = Math.floor(minutes / 60);
  const dayKey = (value: Date) => `${value.getFullYear()}-${value.getMonth()}-${value.getDate()}`;
  const today = dayKey(new Date());
  if (dayKey(at) === today && hours < 24) return `${hours} 小时前`;
  const yesterday = new Date();
  yesterday.setDate(yesterday.getDate() - 1);
  const clock = `${String(at.getHours()).padStart(2, "0")}:${String(at.getMinutes()).padStart(2, "0")}`;
  if (dayKey(at) === dayKey(yesterday)) return `昨天 ${clock}`;
  return `${String(at.getMonth() + 1).padStart(2, "0")}-${String(at.getDate()).padStart(2, "0")} ${clock}`;
}

/** 按天分组，分组标题带未读计数。 */
const groupedItems = computed(() => {
  const groups: Array<{ key: string; label: string; items: NotificationListItemData[] }> = [];
  for (const item of items.value) {
    const at = new Date(item.created_at);
    const key = Number.isNaN(at.getTime())
      ? "unknown"
      : `${at.getFullYear()}-${at.getMonth()}-${at.getDate()}`;
    const today = new Date();
    const todayKey = `${today.getFullYear()}-${today.getMonth()}-${today.getDate()}`;
    const yesterday = new Date();
    yesterday.setDate(yesterday.getDate() - 1);
    const yesterdayKey = `${yesterday.getFullYear()}-${yesterday.getMonth()}-${yesterday.getDate()}`;
    const base = key === todayKey ? "今天" : key === yesterdayKey ? "昨天" : key === "unknown" ? "更早" : `${at.getMonth() + 1} 月 ${at.getDate()} 日`;
    let group = groups.find((entry) => entry.key === key);
    if (!group) {
      group = { key, label: base, items: [] };
      groups.push(group);
    }
    group.items.push(item);
  }
  return groups.map((group) => {
    const unread = group.items.filter((item) => !item.is_read).length;
    return { ...group, label: unread ? `${group.label} · ${unread} 条未读` : group.label };
  });
});

async function openTarget(item: NotificationListItemData) {
  await readItem(item);
  if (!item.target) return;
  if (!belongsToCurrentScope(item)) {
    await uni.showModal({
      title: "请先切换小区",
      content: `这条消息属于${item.community_name || item.tenant_name}。为避免误操作，请先在“我的”切换到对应小区。`,
      showCancel: false,
      confirmText: "我知道了",
    });
    return;
  }
  const tabRoutes = new Set([
    "/pages/building/index",
    "/pages/shop/index",
    "/pages/parking/index",
    "/pages/statistics/index",
    "/pages/profile/index",
  ]);
  if (tabRoutes.has(item.target.route)) {
    uni.switchTab({ url: item.target.route });
    return;
  }
  uni.navigateTo({ url: item.target.route });
}

onShow(() => {
  void load();
});
</script>

<template>
  <AppPage
    warm
    :show-scope-switcher="false"
    :show-scope-context="false"
    :state="status === 'loading' || status === 'error' ? status : null"
    :state-title="
      status === 'loading'
        ? '正在加载消息'
        : status === 'empty'
          ? '暂无消息'
          : '消息加载失败'
    "
    :state-description="
      status === 'empty'
        ? selectedType === 'all'
          ? '真实业务动作产生通知后，会按时间显示在这里。'
          : `当前没有${filters.find((item) => item.value === selectedType)?.label || ''}消息。`
        : errorMessage
    "
    :state-action-label="status === 'error' ? '重新加载' : ''"
    @state-action="load()"
  >
    <view class="notifications-filters" aria-label="消息类型筛选">
      <button
        v-for="filter in filters"
        :key="filter.value"
        class="notifications-filter"
        :class="{ 'notifications-filter--active': selectedType === filter.value }"
        :aria-pressed="selectedType === filter.value"
        :data-testid="`notifications-filter-${filter.value}`"
        @click="selectFilter(filter.value)"
      >
        {{ filter.label }}
      </button>
    </view>

    <view v-if="unreadCount > 0" class="notifications-actions">
      <text
        class="notifications-actions__action"
        role="button"
        data-testid="notifications-read-all"
        @click="readingAll ? undefined : readAll()"
      >{{ readingAll ? "处理中…" : "全部已读" }}</text>
    </view>

    <AppStatePanel
      v-if="status === 'empty'"
      kind="empty"
      title="暂无消息"
      :description="
        selectedType === 'all'
          ? '真实业务动作产生通知后，会按时间显示在这里。'
          : `当前没有${filters.find((item) => item.value === selectedType)?.label || ''}消息。`
      "
    />

    <AppNotice
      v-else-if="errorMessage && status === 'ready'"
      tone="error"
      title="操作未完成"
      :description="errorMessage"
    />
    <AppNotice
      v-else-if="actionMessage"
      tone="success"
      title="已更新消息状态"
      :description="actionMessage"
    />

    <view v-if="status === 'ready'" class="notifications-list" aria-label="消息列表">
      <template v-for="group in groupedItems" :key="group.key">
        <text class="notifications-day">{{ group.label }}</text>
        <view class="notifications-day-rows">
          <button
            v-for="item in group.items"
            :key="item.notification_id"
            class="notification-row"
            :class="{ 'notification-row--unread': !item.is_read }"
            :data-testid="`notification-${item.notification_id}`"
            @click="openTarget(item)"
          >
            <view class="notification-row__state" :aria-label="item.is_read ? '已读消息' : '未读消息'">
              <AppIcon
                name="bell-simple"
                :tone="item.is_read ? 'muted' : 'primary'"
                :size="24"
                decorative
              />
            </view>
            <view class="notification-row__body">
              <text class="notification-row__title">{{ item.title }}</text>
              <text class="notification-row__meta">{{ relativeTime(item.created_at) }}{{ item.community_name ? ` · ${item.community_name}` : "" }}</text>
              <view v-if="item.target" class="notification-row__target">
                <text>{{ item.target.label }}</text>
                <AppIcon name="arrow-right" tone="primary" :size="16" decorative />
              </view>
            </view>
            <text v-if="!item.is_read" class="notification-row__unread">未读</text>
          </button>
        </view>
      </template>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.notifications-actions { display: flex; justify-content: flex-end; margin: -$spacing-1 4rpx $spacing-1; }
.notifications-actions__action { padding: 8rpx 4rpx; color: $color-primary-text; font-size: $font-small; font-weight: 700; }

.notifications-filters,
.notification-row,
.notification-row__target {
  display: flex;
  align-items: center;
}

.notifications-filters {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin: 0 0 $spacing-2;
  padding: $spacing-half;
  gap: $spacing-half;
  background: $color-tag-neutral;
  border-radius: $radius-control;
}

.notifications-filter {
  min-width: 0;
  min-height: 44px;
  margin: 0;
  padding: $spacing-half $spacing-1;
  color: $color-text-secondary;
  font-size: $font-small;
  font-weight: 650;
  line-height: 36rpx;
  background: transparent;
  border: 2rpx solid transparent;
  border-radius: $radius-md;
}

.notifications-filter--active {
  color: $color-primary-text;
  background: $color-surface;
  border-color: $color-primary-border;
  box-shadow: $shadow-segment;
}

.notifications-filter:active,
.notification-row__action:active {
  opacity: 0.78;
}

/* 按天分组：组标题 + 一张组卡 */
.notifications-list { display: flex; flex-direction: column; gap: $spacing-2; }
.notifications-day { padding: 0 4rpx; color: $color-text-muted; font-size: $font-caption; font-weight: 700; }
.notifications-day-rows { overflow: hidden; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-card; }
.notification-row__meta { display: block; margin-top: 4rpx; color: $color-text-muted; font-size: $font-caption; line-height: 32rpx; }
.notification-row__unread { padding: 4rpx 14rpx; flex: 0 0 auto; color: $color-error; font-size: $font-caption; font-weight: 700; background: $color-error-soft; border-radius: $radius-pill; }

.notification-row {
  width: 100%;
  margin: 0;
  min-width: 0;
  padding: $spacing-2;
  align-items: flex-start;
  gap: $spacing-1-5;
  border-bottom: 2rpx solid $color-border-subtle;
  text-align: left;
  background: $color-surface;
  border-top: 0;
  border-right: 0;
  border-left: 0;
  border-radius: 0;
}

.notification-row::after {
  border: 0;
}

.notification-row:last-child {
  border-bottom: 0;
}

.notification-row--unread {
  background: $color-primary-soft;
}

.notification-row__state {
  display: flex;
  width: 64rpx;
  height: 64rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-md;
}

.notification-row__body {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
}


.notification-row__title {
  min-width: 0;
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 650;
  line-height: 44rpx;
}

.notification-row--unread .notification-row__title {
  font-weight: 750;
}



.notification-row__target {
  margin-top: $spacing-1;
  align-self: flex-start;
  gap: $spacing-1;
  color: $color-primary-text;
  font-size: $font-small;
  font-weight: 700;
  line-height: 36rpx;
}

.notifications-more {
  margin-top: $spacing-2;
}

@media (max-width: 360px) {
  .notification-row {
    padding: $spacing-1-5;
  }

  .notification-row__state {
    width: 56rpx;
    height: 56rpx;
  }

}

@media (prefers-reduced-motion: reduce) {
  .notifications-filter,
  .notification-row {
    transition: none;
  }
}
</style>
