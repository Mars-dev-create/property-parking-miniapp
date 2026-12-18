<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  STATISTICS_ROOM_FEATURE_CHIPS,
  resolveStatisticsRoomFeatureCode,
  statisticsRoomFeaturePageTitle,
  statisticsRoomFeatureValueLabel,
  type StatisticsRoomFeatureChipCode,
} from "@/pages/statistics/model";
import {
  listStatisticsRoomFeatureRooms,
  statisticsApi,
  type StatisticsNamedOption,
  type StatisticsRoomFeatureRoomData,
  type StatisticsRoomFeatureRoomListData,
} from "@/services/statistics";
import { useScopeStore } from "@/stores/scope";
import { useStatisticsStore } from "@/stores/statistics";

type PageStatus = "loading" | "ready" | "empty" | "error" | "no-permission";

const scopeStore = useScopeStore();
const statisticsStore = useStatisticsStore();
const featureCode = ref<StatisticsRoomFeatureChipCode>("pet");
const buildingId = ref("");
const status = ref<PageStatus>("loading");
const errorMessage = ref("");
const data = ref<StatisticsRoomFeatureRoomListData | null>(null);
const items = ref<StatisticsRoomFeatureRoomData[]>([]);
const loadingMore = ref(false);
const featureTotal = ref<number | null>(null);
const totalRooms = ref<number | null>(null);
const coverage = computed(() => {
  if (featureTotal.value == null || totalRooms.value == null || totalRooms.value <= 0) return null;
  return Math.round(featureTotal.value / totalRooms.value * 1000) / 10;
});
const gapRooms = computed(() => {
  if (featureTotal.value == null || totalRooms.value == null) return null;
  return Math.max(0, totalRooms.value - featureTotal.value);
});

const pageTitle = computed(() => statisticsRoomFeaturePageTitle(featureCode.value));
const pageState = computed(() =>
  status.value === "error" || status.value === "no-permission" ? status.value : null,
);
const buildingOptions = computed<StatisticsNamedOption[]>(() => [
  { id: "", label: "全部楼栋" },
  ...(statisticsStore.filterOptions?.buildings ?? []),
]);
const selectedBuildingLabel = computed(
  () =>
    buildingOptions.value.find((item) => item.id === buildingId.value)?.label ?? "全部楼栋",
);
const buildingPickerIndex = computed(() =>
  Math.max(
    0,
    buildingOptions.value.findIndex((item) => item.id === buildingId.value),
  ),
);

useProtectedPage({ onReady: loadFirstPage });

async function ensureFilterOptions() {
  if (!statisticsStore.filterOptions) {
    await statisticsStore.loadFilterOptions();
  }
}

async function loadFirstPage() {
  status.value = "loading";
  errorMessage.value = "";
  try {
    await ensureFilterOptions();
    const next = await listStatisticsRoomFeatureRooms({
      feature_code: featureCode.value,
      ...(buildingId.value ? { building_id: buildingId.value } : {}),
    });
    data.value = next;
    items.value = next.items;
    status.value = next.items.length ? "ready" : "empty";
    uni.setNavigationBarTitle({ title: pageTitle.value });
    void loadCoverage();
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
    loadingMore.value
  ) {
    return;
  }
  loadingMore.value = true;
  try {
    const next = await listStatisticsRoomFeatureRooms({
      feature_code: featureCode.value,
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

function selectChip(code: StatisticsRoomFeatureChipCode) {
  if (featureCode.value === code) return;
  featureCode.value = code;
  void loadFirstPage();
}

function changeBuilding(event: { detail: { value: number | string } }) {
  const selected = buildingOptions.value[Number(event.detail.value)];
  if (!selected || selected.id === buildingId.value) return;
  buildingId.value = selected.id;
  featureTotal.value = null;
  totalRooms.value = null;
  void loadFirstPage();
}

async function loadCoverage(): Promise<void> {
  try {
    if (totalRooms.value == null) {
      const detail = await statisticsApi.getRoomDetails(1, 1, buildingId.value ? { buildingId: buildingId.value } : {});
      totalRooms.value = detail.total;
    }
    let cursor: string | null = null;
    let count = 0;
    for (let index = 0; index < 10; index += 1) {
      const page = await listStatisticsRoomFeatureRooms({
        feature_code: featureCode.value,
        ...(buildingId.value ? { building_id: buildingId.value } : {}),
        ...(cursor ? { cursor } : {}),
      });
      count += page.items.length;
      if (!page.has_more) break;
      cursor = page.next_cursor;
    }
    featureTotal.value = count;
  } catch {
    featureTotal.value = null;
    totalRooms.value = null;
  }
}

function valueLabel(item: StatisticsRoomFeatureRoomData): string {
  return statisticsRoomFeatureValueLabel({
    chipCode: featureCode.value,
    valueKind: data.value?.value_kind ?? "flag",
    quantity: item.quantity,
    flagValue: item.flag_value,
    unit: data.value?.unit ?? null,
  });
}

function formatVerifiedAt(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "核实时间未知";
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: scopeStore.businessTimezone ?? "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(date);
}

function openRoom(roomId: string) {
  uni.navigateTo({ url: `/pages/building-extra/room/index?room_id=${encodeURIComponent(roomId)}` });
}

onLoad((options) => {
  featureCode.value = resolveStatisticsRoomFeatureCode(options?.feature_code);
  buildingId.value = typeof options?.building_id === "string" ? options.building_id : "";
  uni.setNavigationBarTitle({ title: pageTitle.value });
});
</script>

<template>
  <AppPage
    :show-scope-switcher="false"
    :show-scope-context="false"
    :title="pageTitle"
    :state="pageState"
    :state-title="
      status === 'no-permission' ? '无权查看居住特征明细' : '户号明细加载失败'
    "
    :state-description="errorMessage"
    :state-action-label="status === 'error' ? '重新加载' : ''"
    @state-action="loadFirstPage"
  >
    <view class="feature-detail">
      <view class="feature-chips" data-testid="statistics-room-feature-chips">
        <button
          v-for="chip in STATISTICS_ROOM_FEATURE_CHIPS"
          :key="chip.code"
          class="feature-chip"
          :class="{ 'feature-chip--active': featureCode === chip.code }"
          :aria-pressed="featureCode === chip.code ? 'true' : 'false'"
          @click="selectChip(chip.code)"
        >{{ chip.label }}</button>
      </view>

      <view class="feature-building">
        <text class="feature-building__label">楼栋</text>
        <picker
          mode="selector"
          :range="buildingOptions"
          range-key="label"
          :value="buildingPickerIndex"
          @change="changeBuilding"
        >
          <view class="feature-building__picker">
            <text>{{ selectedBuildingLabel }}</text>
            <text>⌄</text>
          </view>
        </picker>
      </view>

      <view v-if="status === 'loading'" class="feature-detail__status" role="status">正在加载户号明细</view>

      <template v-else-if="data">
        <view class="feature-detail__summary" role="status" data-testid="room-feature-coverage">
          <view>
            <text class="feature-detail__summary-value">{{ items.length }}</text>
            <text class="feature-detail__summary-label">当前已加载户号</text>
          </view>
          <view v-if="featureTotal != null">
            <text class="feature-detail__summary-value">{{ featureTotal }}</text>
            <text class="feature-detail__summary-label">已标记户数</text>
          </view>
          <view v-if="totalRooms != null">
            <text class="feature-detail__summary-value">{{ totalRooms }}</text>
            <text class="feature-detail__summary-label">总户数</text>
          </view>
          <view v-if="coverage != null">
            <text class="feature-detail__summary-value feature-detail__summary-value--primary">{{ coverage }}%</text>
            <text class="feature-detail__summary-label">完善率</text>
          </view>
          <view v-if="gapRooms != null">
            <text class="feature-detail__summary-value feature-detail__summary-value--warning">{{ gapRooms }}</text>
            <text class="feature-detail__summary-label">未标记缺口</text>
          </view>
        </view>

        <view class="feature-room-list">
          <button
            v-for="item in items"
            :key="item.room_id"
            class="feature-room-row"
            :aria-label="`查看 ${item.building_name} ${item.unit_name} ${item.room_display_name}`"
            @click="openRoom(item.room_id)"
          >
            <view class="feature-room-row__main">
              <view class="feature-room-row__title-line">
                <text class="feature-room-row__title">{{ item.room_display_name }}</text>
                <text class="feature-room-row__value">{{ valueLabel(item) }}</text>
              </view>
              <text class="feature-room-row__location">
                {{ item.building_name }} · {{ item.unit_name }} · {{ item.floor_no }} 层
              </text>
              <text class="feature-room-row__verified">
                最后核实 {{ formatVerifiedAt(item.verified_at) }}
              </text>
            </view>
            <AppIcon name="arrow-right" tone="muted" :size="18" decorative />
          </button>
        </view>

        <AppButton
          v-if="data.has_more"
          class="feature-detail__more"
          variant="secondary"
          :loading="loadingMore"
          @click="loadMore"
        >加载更多</AppButton>
      </template>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.feature-detail { display: flex; flex-direction: column; gap: $spacing-2; }
.feature-chips { display: flex; flex-wrap: wrap; gap: $spacing-half; }
.feature-chip {
  min-width: 96rpx;
  min-height: $touch-min;
  margin: 0;
  padding: 0 $spacing-1-5;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: $touch-min;
  background: $color-surface-subtle;
  border: 0;
  border-radius: 999rpx;
}
.feature-chip::after { border: 0; }
.feature-chip--active { color: $color-text-inverse; background: $color-text-primary; }
.feature-building { display: flex; flex-direction: column; gap: $spacing-half; }
.feature-building__label { color: $color-text-muted; font-size: $font-caption; }
.feature-building__picker {
  display: flex;
  min-height: $touch-min;
  padding: 0 $spacing-1;
  align-items: center;
  justify-content: space-between;
  color: $color-text-primary;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-control;
  font-size: $font-small;
}
.feature-detail__status {
  min-height: $touch-min;
  padding: $spacing-2 $spacing-1-5;
  color: $color-text-muted;
  font-size: $font-small;
  line-height: 40rpx;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}
.feature-detail__summary { display: flex; min-height: $touch-min; padding: $spacing-1-5; align-items: center; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; }
.feature-detail__summary > view { display: flex; align-items: baseline; gap: $spacing-half; font-variant-numeric: tabular-nums; }
.feature-detail__summary-value { color: $color-primary-text; font-size: $font-title-small; font-weight: 780; }.feature-detail__summary-value--primary { color: $color-primary; }.feature-detail__summary-value--warning { color: $color-warning; }
.feature-detail__summary-label { color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }

.feature-room-list { background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; overflow: hidden; }
.feature-room-row { display: flex; width: 100%; min-height: 148rpx; margin: 0; padding: $spacing-1-5 $spacing-2; align-items: center; justify-content: space-between; gap: $spacing-1; text-align: left; background: transparent; border: 0; border-bottom: 2rpx solid $color-border-subtle; border-radius: 0; }
.feature-room-row:last-child { border-bottom: 0; }
.feature-room-row::after { border: 0; }
.feature-room-row:active { background: $color-primary-soft; }
.feature-room-row__main { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: $spacing-half; }
.feature-room-row__title-line { display: flex; align-items: center; justify-content: space-between; gap: $spacing-1; }
.feature-room-row__title { min-width: 0; color: $color-text-primary; font-size: $font-body-large; font-weight: 750; overflow-wrap: anywhere; }
.feature-room-row__value { flex: 0 0 auto; color: $color-primary-text; font-size: $font-body-large; font-weight: 780; font-variant-numeric: tabular-nums; }
.feature-room-row__location { color: $color-text-secondary; font-size: $font-small; }
.feature-room-row__verified { color: $color-text-muted; font-size: $font-caption; font-variant-numeric: tabular-nums; }
.feature-detail__more { margin-top: 0; }

@media (max-width: 440px) {
  .feature-room-row { min-height: 168rpx; padding-right: $spacing-1-5; padding-left: $spacing-1-5; }
}
</style>
