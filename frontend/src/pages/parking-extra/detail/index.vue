<script setup lang="ts">
import { computed, ref } from "vue";
import { onLoad, onShareAppMessage, onShow } from "@dcloudio/uni-app";

import AssetStatusTag from "@/components/assets/AssetStatusTag.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import BottomActionBar from "@/pages/parking-extra/components/BottomActionBar.vue";
import VipLockedOverlay from "@/components/vip/VipLockedOverlay.vue";
import { useAssetRepository } from "@/composables/useAssetRepository";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { useVipAccess } from "@/composables/useVipAccess";
import { useSessionStore } from "@/stores/session";
import { getAssetErrorMessage } from "@/domain/assets/errors";
import {
  PARKING_DISPLAY_LABELS,
  parkingDisplayTone,
  parkingSpaceGradeLabel,
} from "@/domain/assets/presentation";
import { getParkingDisplayStatus } from "@/domain/assets/rules";
import type { ParkingSpace } from "@/domain/assets/types";
import ParkingSubjectSummary from "@/pages/parking-extra/components/ParkingSubjectSummary.vue";
import ParkingQuickSheet from "@/pages/parking-extra/components/ParkingQuickSheet.vue";
import { buildParkingSubjectsUrl } from "@/pages/parking/layout/navigation";
import { listAuditLogs, type AuditLogListItem } from "@/services/audit";
import {
  listParkingSubjects,
  type ParkingSpaceWithUsage,
  type ParkingSubjectBindingData,
} from "@/services/parking";
import { useAssetContextStore } from "@/stores/asset-context";

useProtectedPage();
const { repository } = useAssetRepository();
const contextStore = useAssetContextStore();
const vip = useVipAccess();
const sessionStore = useSessionStore();

/** 订阅摘要未加载完成时不锁页；加载后仍无 parking.write 才整页锁定。 */
const parkingLocked = computed(
  () =>
    !sessionStore.developmentPreview &&
    vip.summary.value !== null &&
    !vip.can("parking.write"),
);
const spaceId = ref("");
const loadError = ref("");
const space = ref<ParkingSpaceWithUsage>();

// 微信右上角转发：标题带车位编号，路径只带车位 ID，接收方走自己的登录与权限校验。
onShareAppMessage(() => ({
  title: space.value?.spaceNo ? `车位 ${space.value.spaceNo}` : "物业管理助手 · 车位详情",
  path: spaceId.value
    ? `/pages/parking-extra/detail/index?id=${spaceId.value}`
    : "/pages/parking/index",
}));
const subjects = ref<ParkingSubjectBindingData[]>([]);
const quickSheetOpen = ref(false);

/** 基础信息网格：只放后端确实存在的字段，产权性质这类没有的字段不上屏。 */
/** 车位号在同一小区里可能跨车库重号：离开车库列表后，页面自己要把车库带上。 */
const ledgerName = ref("");
const heroSubtitle = computed(() => {
  const current = space.value;
  if (!current) return "";
  const place = [ledgerName.value, `${current.floorNo} · ${current.zoneCode}`].filter(Boolean);
  return [parkingSpaceGradeLabel(current), ...place].join(" · ");
});

const baseFacts = computed(() => {
  const current = space.value;
  if (!current) return [];
  return [
    { key: "车位编号", value: current.spaceNo },
    { key: "车位类型", value: parkingSpaceGradeLabel(current) },
    { key: "区域位置", value: `${current.floorNo} · ${current.zoneCode}` },
    { key: "使用状态", value: PARKING_DISPLAY_LABELS[getParkingDisplayStatus(current)] },
    { key: "车位费状态", value: parkingFeeStatusLabel(current.parkingFeeStatus) },
    { key: "显示顺序", value: String(current.positionOrder) },
  ];
});

function parkingFeeStatusLabel(status: ParkingSpace["parkingFeeStatus"]): string {
  return { none: "无账单", paid: "已缴清", overdue: "逾期" }[status] ?? "—";
}

/** 车位的操作记录：审计接口只支持按 resource_type 过滤，resource_id 在客户端再筛一次。 */
const history = ref<AuditLogListItem[]>([]);

const HISTORY_ACTION_LABELS: Record<string, string> = {
  "parking_space.created": "车位创建",
  "parking_space.updated": "车位信息更新",
  "parking_subject.bound": "绑定主体",
  "parking_subject.unbound": "解绑主体",
  "parking_vehicle.bound": "绑定车辆",
  "parking_vehicle.unbound": "解绑车辆",
  "parking_bill.created": "生成车位费账单",
  "parking_payment.registered": "登记缴费",
};

function historyLabel(entry: AuditLogListItem): string {
  return HISTORY_ACTION_LABELS[entry.action] ?? entry.action;
}

function historyTime(entry: AuditLogListItem): string {
  return entry.created_at.slice(0, 16).replace("T", " ");
}

function openAuditLogs() {
  uni.navigateTo({ url: "/pages/profile/audit/index" });
}

async function loadHistory(spaceId: string) {
  // 审计接口的门是 member.manage（不是随便能读的），没有这个权限就整段不显示
  if (!contextStore.can("member.manage")) return;
  try {
    const page = await listAuditLogs({ resource_type: "parking_space", page_size: 50 });
    history.value = page.items.filter((entry) => entry.resource_id === spaceId).slice(0, 3);
  } catch {
    // 审计读不到就不显示这一段，不要让它影响车位本身
    history.value = [];
  }
}

const canEditRelationships = computed(
  () =>
    !!space.value &&
    contextStore.can("parking.write") &&
    vip.can("parking.write"),
);

function clearSpaceView() {
  space.value = undefined;
  subjects.value = [];
  history.value = [];
  ledgerName.value = "";
}

async function load() {
  loadError.value = "";
  if (!spaceId.value) {
    clearSpaceView();
    loadError.value = "缺少车位编号，无法加载详情";
    return;
  }
  let current: Awaited<ReturnType<typeof repository.value.getParkingSpace>>;
  try {
    current = await repository.value.getParkingSpace(spaceId.value);
  } catch (error) {
    // 车位本体读不到才是整页失败；主体、历史、车库名都是附属数据。
    clearSpaceView();
    loadError.value = getAssetErrorMessage(error);
    return;
  }
  space.value = current as ParkingSpaceWithUsage;
  if (current.ledgerId) {
    try {
      const ledger = await repository.value.getParkingLedger(current.ledgerId);
      ledgerName.value = ledger.ledgerName;
    } catch {
      ledgerName.value = "";
    }
  }
  void loadHistory(current.id);
  try {
    const currentSubjects = await listParkingSubjects(current.ledgerId, current.id);
    subjects.value = currentSubjects.items;
  } catch {
    subjects.value = [];
  }
}

onLoad((query) => {
  if (typeof query?.id === "string") spaceId.value = query.id;
});
onShow(async () => {
  await vip.refresh();
  await load();
});

function openSubjectPage(relationType: "owner" | "tenant") {
  if (!space.value || !canEditRelationships.value) return;
  uni.navigateTo({ url: buildParkingSubjectsUrl(space.value.id, relationType) });
}

function openQuickSheet() {
  if (!space.value || !contextStore.can("parking.write")) return;
  if (!vip.can("parking.write")) {
    vip.openBenefits(
      "parking",
      `/pages/parking-extra/detail/index?id=${encodeURIComponent(space.value.id)}`,
    );
    return;
  }
  quickSheetOpen.value = true;
}

function openSubjectDetail() {
  if (!space.value) return;
  uni.navigateTo({ url: buildParkingSubjectsUrl(space.value.id) });
}

function edit() {
  if (!space.value || !contextStore.can("parking.write")) return;
  if (!vip.can("parking.write")) {
    vip.openBenefits(
      "parking",
      `/pages/parking-extra/detail/index?id=${encodeURIComponent(space.value.id)}`,
    );
    return;
  }
  uni.navigateTo({ url: `/pages/parking-extra/space-form/index?id=${encodeURIComponent(space.value.id)}` });
}

</script>

<template>
  <view v-if="space" class="asset-page asset-page--with-actions">
    <view class="space-hero">
      <view class="space-hero__body">
        <text class="asset-hero-no space-hero__no">{{ space.spaceNo }}</text>
        <text class="space-hero__meta">{{ heroSubtitle }}</text>
        <view class="space-hero__pills">
          <text class="space-hero__pill">{{ PARKING_DISPLAY_LABELS[getParkingDisplayStatus(space)] }}</text>
          <text v-if="space.parkingFeeStatus === 'overdue'" class="space-hero__pill space-hero__pill--alert">欠费</text>
          <text v-else-if="space.parkingFeeStatus === 'paid'" class="space-hero__pill space-hero__pill--ok">已缴清</text>
        </view>
      </view>
      <AppIcon class="space-hero__mark" name="car" tone="white" :size="120" decorative />
    </view>
    <view class="space-card">
      <view class="space-card__head">
        <text class="space-card__title">车位基础信息</text>
        <text v-if="contextStore.can('parking.write')" class="space-card__edit" role="button" data-testid="parking-detail-edit" @click="edit">编辑</text>
      </view>
      <view class="space-card__grid">
        <view v-for="fact in baseFacts" :key="fact.key" class="space-fact">
          <text class="space-fact__k">{{ fact.key }}</text>
          <text class="space-fact__v">{{ fact.value }}</text>
        </view>
      </view>
    </view>

    <view v-if="!subjects.length" class="space-card">
      <view class="space-card__head">
        <text class="space-card__title">住户信息</text>
        <text v-if="canEditRelationships" class="space-card__edit" role="button" data-testid="parking-detail-bind-subject" @click="openSubjectPage('owner')">绑定</text>
      </view>
      <view class="space-empty">
        <text class="space-empty__title">尚未绑定住户，车位按空位口径展示</text>
        <text class="space-empty__hint">绑定业主或租户后，车位会标记为已登记，费用按所选口径计算。</text>
      </view>
    </view>

    <ParkingSubjectSummary
      v-else
      :items="subjects"
      :editable="canEditRelationships"
      @add="openSubjectPage"
      @open="openSubjectDetail"
    />

    <view class="space-card">
      <view class="space-card__head">
        <text class="space-card__title">绑定车辆</text>
        <text v-if="canEditRelationships" class="space-card__edit" role="button" data-testid="parking-detail-vehicle" @click="openQuickSheet">绑定车辆</text>
      </view>
      <text class="space-card__hint">{{ space.vehicleSummary || "暂无绑定车辆" }}</text>
    </view>

    <view v-if="history.length" class="space-card">
      <view class="space-card__head">
        <text class="space-card__title">操作记录</text>
        <text class="space-card__edit" role="button" data-testid="parking-detail-history" @click="openAuditLogs">查看全部</text>
      </view>
      <view v-for="entry in history" :key="entry.audit_id" class="space-history">
        <text class="space-history__dot" aria-hidden="true" />
        <view class="space-history__copy">
          <text class="space-history__title">{{ historyLabel(entry) }}</text>
          <text class="space-history__meta">{{ historyTime(entry) }}</text>
        </view>
      </view>
    </view>
    <BottomActionBar
      :actions="[
         { label: '车位操作', type: 'primary', disabled: !contextStore.can('parking.write') },
       ]"
       @action="() => openQuickSheet()"
    />
    <ParkingQuickSheet
      v-if="quickSheetOpen && space"
      :space="space"
      :subjects="subjects"
      :ledger-name="ledgerName"
      :editable="canEditRelationships"
      @close="quickSheetOpen = false"
      @changed="load"
    />
    <VipLockedOverlay
      v-if="parkingLocked"
      scene="parking"
      :reserve-tab-bar="false"
      :redirect="`/pages/parking-extra/detail/index?id=${encodeURIComponent(space.id)}`"
    />
  </view>
  <AppStatePanel
    v-else-if="loadError"
    class="asset-page"
    kind="error"
    title="车位详情加载失败"
    :description="loadError"
    action-label="重新加载"
    @action="load"
  />
  <view v-else class="asset-page">
    正在加载车位详情…
    <VipLockedOverlay
      v-if="parkingLocked"
      scene="parking"
      :reserve-tab-bar="false"
      redirect="/pages/parking-extra/detail/index"
    />
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.hero-tags { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8rpx; margin-left: 16rpx; }

/* 车位基础信息：两列网格，只读；编辑入口在段标题右侧 */
/* 车位卡：设计稿是橙色主角卡 + 状态胶囊在卡内 + 车图标水印 */
.space-hero { position: relative; display: flex; margin-bottom: 18rpx; padding: 28rpx 24rpx; align-items: flex-start; justify-content: space-between; gap: $spacing-1; overflow: hidden; background: linear-gradient(135deg, #f97316 0%, #ea580c 62%, #c2410c 100%); border-radius: $radius-card; box-shadow: 0 12rpx 32rpx -18rpx rgba(194, 65, 12, 0.65); }
.space-hero__body { position: relative; z-index: 1; display: flex; min-width: 0; flex-direction: column; gap: 8rpx; }
.space-hero__no { color: #fff; }
.space-hero__meta { color: rgba(255, 255, 255, 0.88); font-size: $font-caption; line-height: 32rpx; }
.space-hero__pills { display: flex; flex-wrap: wrap; gap: 8rpx; margin-top: 4rpx; }
.space-hero__pill { padding: 4rpx 16rpx; color: #7c2d12; font-size: $font-caption; font-weight: 700; background: rgba(255, 255, 255, 0.92); border-radius: $radius-pill; }
.space-hero__pill--ok { color: $color-success; }
.space-hero__pill--alert { color: $color-error; }
.space-hero__mark { position: absolute; right: -12rpx; bottom: -20rpx; opacity: 0.16; }
.space-empty { margin-top: 10rpx; padding: 20rpx; background: $color-surface-subtle; border: 2rpx dashed $color-border; border-radius: $radius-control; }
.space-empty__title { display: block; color: $color-text-secondary; font-size: $font-small; font-weight: 700; }
.space-empty__hint { display: block; margin-top: 6rpx; color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }
.space-history { display: flex; margin-top: 12rpx; align-items: flex-start; gap: 12rpx; }
.space-history__dot { width: 14rpx; height: 14rpx; margin-top: 12rpx; flex: 0 0 auto; background: $color-primary; border-radius: 50%; }
.space-history__copy { display: flex; min-width: 0; flex-direction: column; gap: 2rpx; }
.space-history__title { color: $color-text-primary; font-size: $font-small; font-weight: 700; }
.space-history__meta { color: $color-text-muted; font-size: $font-caption; }

.space-card { margin-bottom: 18rpx; padding: 20rpx 24rpx; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-card; }
.space-card__head { display: flex; align-items: center; justify-content: space-between; gap: $spacing-1; }
.space-card__title { color: $color-text-primary; font-size: $font-title-small; font-weight: 750; }
.space-card__edit { padding: 6rpx 16rpx; color: $color-primary-text; font-size: $font-caption; font-weight: 700; background: $color-primary-soft; border-radius: $radius-pill; }
.space-card__grid { display: grid; margin-top: 12rpx; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16rpx 24rpx; }
.space-fact { display: flex; min-width: 0; flex-direction: column; gap: 4rpx; }
.space-fact__k { color: $color-text-muted; font-size: $font-caption; }
.space-fact__v { color: $color-text-primary; font-size: $font-body; font-weight: 700; }
.space-card__hint { display: block; margin-top: 10rpx; color: $color-text-secondary; font-size: $font-small; line-height: 38rpx; }
</style>
