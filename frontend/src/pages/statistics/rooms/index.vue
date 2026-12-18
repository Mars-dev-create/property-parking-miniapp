<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  listStatisticsRoomGroupRooms,
  type StatisticsRoomGroupCode,
  type StatisticsRoomGroupRoomData,
  type StatisticsRoomGroupRoomListData,
} from "@/services/statistics";
import { useScopeStore } from "@/stores/scope";

type PageStatus = "loading" | "ready" | "empty" | "error" | "no-permission";

const scopeStore = useScopeStore();
const groupCode = ref<StatisticsRoomGroupCode | "">("");
const buildingId = ref("");
const year = ref(0);
const status = ref<PageStatus>("loading");
const errorMessage = ref("");
const data = ref<StatisticsRoomGroupRoomListData | null>(null);
const items = ref<StatisticsRoomGroupRoomData[]>([]);
const loadingMore = ref(false);

const pageTitle = computed(() => data.value?.group_label ?? "统计户号明细");
const pageDescription = computed(() =>
  data.value
    ? `${data.value.definition} 这里只展示户号与结构化状态，不展示备注正文。`
    : "按当前角色的数据范围读取户号明细。",
);

useProtectedPage({ onReady: loadFirstPage });

function isGroupCode(value: unknown): value is StatisticsRoomGroupCode {
  return [
    "property_unbilled",
    "property_due",
    "property_partial",
    "property_overdue",
    "property_paid",
    "room_status_pending",
    "care_households",
  ].includes(String(value));
}

async function loadFirstPage() {
  if (!groupCode.value || !year.value) {
    status.value = "error";
    errorMessage.value = "缺少统计分组或年度，无法加载户号明细";
    return;
  }
  status.value = "loading";
  errorMessage.value = "";
  try {
    const next = await listStatisticsRoomGroupRooms({
      group_code: groupCode.value,
      year: year.value,
      ...(buildingId.value ? { building_id: buildingId.value } : {}),
    });
    data.value = next;
    items.value = next.items;
    status.value = next.items.length ? "ready" : "empty";
    uni.setNavigationBarTitle({ title: next.group_label });
  } catch (error) {
    data.value = null;
    items.value = [];
    status.value =
      error instanceof ApiClientError && error.statusCode === 403
        ? "no-permission"
        : "error";
    errorMessage.value =
      error instanceof ApiClientError ? error.message : "户号明细加载失败，请稍后重试";
  }
}

async function loadMore() {
  if (
    !data.value?.has_more ||
    !data.value.next_cursor ||
    !groupCode.value ||
    !year.value ||
    loadingMore.value
  ) {
    return;
  }
  loadingMore.value = true;
  try {
    const next = await listStatisticsRoomGroupRooms({
      group_code: groupCode.value,
      year: year.value,
      ...(buildingId.value ? { building_id: buildingId.value } : {}),
      cursor: data.value.next_cursor,
    });
    items.value = [...items.value, ...next.items];
    data.value = next;
  } catch (error) {
    uni.showToast({
      title: error instanceof ApiClientError ? error.message : "更多户号加载失败",
      icon: "none",
    });
  } finally {
    loadingMore.value = false;
  }
}

function openRoom(roomId: string) {
  uni.navigateTo({ url: `/pages/building-extra/room/index?room_id=${encodeURIComponent(roomId)}` });
}

function roomIsOverdue(item: { payment_status: string | null; is_overdue?: boolean }): boolean {
  if (typeof item.is_overdue === "boolean") return item.is_overdue;
  return item.payment_status === "overdue";
}

function settlementLabel(value: string | null): string {
  if (value === "overdue") return "";
  return paymentLabel(value);
}

function paymentLabel(value: string | null): string {
  return (
    {
      unbilled: "未出账",
      due: "待缴",
      partial: "部分缴",
      overdue: "逾期",
      paid: "已结清",
    }[value ?? ""] ?? ""
  );
}

function usageLabel(value: string | null): string {
  return (
    {
      unknown: "居住状态未登记",
      unverified: "待核验",
      long_stay: "长住",
      vacation: "度假",
      rented: "已出租",
      awaiting_rental: "待租",
      vacant: "空置",
      delivered: "已收楼",
      undelivered: "未收楼",
      renovating: "装修中",
    }[value ?? ""] ?? ""
  );
}

onLoad((options) => {
  groupCode.value = isGroupCode(options?.group_code) ? options.group_code : "";
  buildingId.value = typeof options?.building_id === "string" ? options.building_id : "";
  year.value = Number(options?.year ?? scopeStore.businessYear ?? 0);
});
</script>

<template>
  <AppPage
    :show-scope-switcher="false"
    :show-scope-context="false"
    :title="pageTitle"
    :description="pageDescription"
    :state="status === 'ready' ? null : status"
    :state-title="status === 'loading' ? '正在加载户号明细' : status === 'empty' ? '当前范围没有对应户号' : status === 'no-permission' ? '无权查看统计户号' : '户号明细加载失败'"
    :state-description="status === 'empty' ? '当前分组没有符合条件的户号。' : errorMessage"
    :state-action-label="status === 'error' ? '重新加载' : ''"
    @state-action="loadFirstPage"
  >
    <view v-if="data" class="group-detail">
      <view class="group-detail__summary" role="status"><view><text class="group-detail__summary-value">{{ items.length }}</text><text class="group-detail__summary-label">当前已加载户号</text></view><text class="group-detail__privacy">{{ data.definition }}</text></view>
      <view class="group-room-list">
        <button v-for="item in items" :key="item.room_id" class="group-room-row" :aria-label="`查看 ${item.building_name} ${item.unit_name} ${item.room_display_name}`" @click="openRoom(item.room_id)">
          <view class="group-room-row__main"><view class="group-room-row__title-line"><text class="group-room-row__title">{{ item.room_display_name }}</text><text v-if="settlementLabel(item.payment_status)" class="group-room-row__status">{{ settlementLabel(item.payment_status) }}</text><text v-if="roomIsOverdue(item)" class="group-room-row__overdue">逾期</text></view><text class="group-room-row__location">{{ item.building_name }} · {{ item.unit_name }} · {{ item.floor_no }} 层</text><text class="group-room-row__reason">{{ item.reason }}<template v-if="item.usage_status"> · {{ usageLabel(item.usage_status) }}</template></text></view><AppIcon name="arrow-right" tone="muted" :size="18" decorative />
        </button>
      </view>
      <AppButton v-if="data.has_more" class="group-detail__more" variant="secondary" :loading="loadingMore" @click="loadMore">加载更多</AppButton>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.group-detail { display: flex; flex-direction: column; gap: $spacing-2; }
.group-detail__summary { display: flex; min-height: $touch-min; padding: $spacing-1-5; align-items: center; justify-content: space-between; gap: $spacing-2; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; }
.group-detail__summary > view { display: flex; align-items: baseline; gap: $spacing-half; font-variant-numeric: tabular-nums; }
.group-detail__summary-value { color: $color-primary-text; font-size: $font-title-small; font-weight: 780; }
.group-detail__summary-label, .group-detail__privacy { color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }
.group-detail__privacy { max-width: 500rpx; text-align: right; }
.group-room-list { background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; overflow: hidden; }
.group-room-row { display: flex; width: 100%; min-height: 148rpx; margin: 0; padding: $spacing-1-5 $spacing-2; align-items: center; justify-content: space-between; gap: $spacing-1; text-align: left; background: transparent; border: 0; border-bottom: 2rpx solid $color-border-subtle; border-radius: 0; }
.group-room-row:last-child { border-bottom: 0; }
.group-room-row::after { border: 0; }
.group-room-row:active { background: $color-primary-soft; }
.group-room-row__main { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: $spacing-half; }
.group-room-row__title-line { display: flex; align-items: center; justify-content: space-between; gap: $spacing-1; }
.group-room-row__title { min-width: 0; color: $color-text-primary; font-size: $font-body-large; font-weight: 750; overflow-wrap: anywhere; }
.group-room-row__status, .group-room-row__overdue { flex: 0 0 auto; color: $color-primary-text; font-size: $font-small; font-weight: 750; }
.group-room-row__overdue { color: $color-error; }
.group-room-row__location { color: $color-text-secondary; font-size: $font-small; }
.group-room-row__reason { color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }
.group-detail__more { margin-top: 0; }

@media (max-width: 440px) {
  .group-detail__summary { align-items: flex-start; flex-direction: column; }
  .group-detail__privacy { max-width: none; text-align: left; }
  .group-room-row { min-height: 168rpx; padding-right: $spacing-1-5; padding-left: $spacing-1-5; }
}
</style>
