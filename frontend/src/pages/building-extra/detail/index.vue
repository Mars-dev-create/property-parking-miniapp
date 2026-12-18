<script setup lang="ts">
import { onLoad, onShareAppMessage, onShow } from "@dcloudio/uni-app";
import { computed, nextTick, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { useScopeStore } from "@/stores/scope";
import { runtimeTokens } from "@/styles/tokens";
import BuildingBillingWorkbench from "./BuildingBillingWorkbench.vue";
import BuildingUtilityMeterWorkbench from "./BuildingUtilityMeterWorkbench.vue";
import BuildingUtilityWorkbench from "./BuildingUtilityWorkbench.vue";
import {
  availableBuildingActions,
  buildingStatusLabel,
  type BuildingAction,
} from "@/pages/building/model";
import {
  deleteBuilding,
  getBuilding,
  type BuildingDetail,
} from "@/services/buildings";
import type { UtilityType } from "@/services/utilities";

type PageStatus = "loading" | "ready" | "error" | "no-permission";
useProtectedPage();

const scopeStore = useScopeStore();

const status = ref<PageStatus>("loading");
const building = ref<BuildingDetail | null>(null);
const buildingId = ref("");
const errorMessage = ref("");

// 微信右上角转发：标题带楼栋名，路径只带楼栋 ID，接收方走自己的登录与权限校验。
onShareAppMessage(() => ({
  title: building.value ? `${building.value.name} · 楼栋详情` : "物业管理助手 · 楼栋详情",
  path: buildingId.value
    ? `/pages/building-extra/detail/index?id=${buildingId.value}`
    : "/pages/building/index",
}));
const actionMode = ref<BuildingAction | null>(null);
const operationError = ref("");
const busy = ref(false);
const confirming = ref(false);
const utilityWorkbenchRef = ref<{
  openWorkbench: (options?: { unitId?: string; utilityType?: UtilityType }) => void;
} | null>(null);

const billingYearLabel = computed(() =>
  String(scopeStore.businessYear ?? new Date().getFullYear()),
);

const readingMonthLabel = computed(
  () => `${String(new Date().getMonth() + 1).padStart(2, "0")} 月`,
);
const activeWorkbench = ref<"billing" | "meter" | "utility" | null>(null);
const canManageBilling = computed(() => scopeStore.hasPermission("property_fee.record"));
const canEditName = computed(
  () =>
    scopeStore.hasPermission("building.write") &&
    building.value?.status === "active",
);
const canManageUtilities = computed(() => scopeStore.hasPermission("utility_fee.write"));
const actions = computed(() =>
  building.value ? availableBuildingActions(building.value.status) : [],
);
function toggleWorkbench(name: "billing" | "meter" | "utility") {
  activeWorkbench.value = activeWorkbench.value === name ? null : name;
}
const visibleActions = computed(() => {
  if (!scopeStore.hasPermission("building.write")) return [];
  return actions.value.filter(
    (action) => action !== "delete" || scopeStore.hasPermission("building.delete"),
  );
});
const actionTitle = computed(() => {
  const labels: Record<BuildingAction, string> = {
    delete: "删除楼栋",
  };
  return actionMode.value ? labels[actionMode.value] : "";
});

function apiMessage(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

async function loadBuilding() {
  if (!buildingId.value) {
    status.value = "error";
    errorMessage.value = "缺少楼栋编号，无法加载详情";
    return;
  }
  status.value = "loading";
  errorMessage.value = "";
  try {
    const result = await getBuilding(buildingId.value);
    building.value = result;
    status.value = "ready";
    uni.setNavigationBarTitle({ title: result.name });
  } catch (error) {
    building.value = null;
    const permissionDenied = error instanceof ApiClientError && error.statusCode === 403;
    status.value = permissionDenied ? "no-permission" : "error";
    errorMessage.value = apiMessage(error, "楼栋详情加载失败，请稍后重试");
  }
}

function startNameEdit() {
  if (!building.value || !canEditName.value) return;
  uni.navigateTo({ url: `/pages/building-extra/create/index?building_id=${encodeURIComponent(building.value.building_id)}` });
}

async function openAction(action: BuildingAction) {
  if (busy.value || confirming.value) return;
  confirming.value = true;
  operationError.value = "";
  actionMode.value = action;
  try {
    if (!(await confirmAction())) return;
    await executeAction();
  } finally {
    confirming.value = false;
    actionMode.value = null;
  }
}

async function confirmAction(): Promise<boolean> {
  const result = await uni.showModal({
    title: actionTitle.value,
    content:
      actionMode.value === "delete"
        ? "删除后楼栋、单元和户号结构不可恢复。确认继续？"
        : `确认执行“${actionTitle.value}”？`,
    confirmText: actionMode.value === "delete" ? "确认删除" : "确认",
    confirmColor:
      actionMode.value === "delete"
        ? runtimeTokens.colorDanger
        : runtimeTokens.colorPrimary,
  });
  return result.confirm;
}

async function executeAction() {
  if (!building.value || !actionMode.value || busy.value) return;
  const action = actionMode.value;
  const completedTitle = actionTitle.value;
  busy.value = true;
  operationError.value = "";
  try {
    if (action === "delete") {
      await deleteBuilding(building.value.building_id, {
        version: building.value.version,
      });
      // 删除成功后立即卸掉详情，避免返回动画的 300ms 内再次点击删除或继续操作已删除楼栋。
      building.value = null;
      actionMode.value = null;
      status.value = "loading";
      uni.showToast({ title: "楼栋已删除", icon: "success" });
      setTimeout(() => {
        uni.switchTab({
          url: "/pages/building/index",
          fail: () => {
            status.value = "error";
            errorMessage.value = "楼栋已删除，返回列表失败，请手动返回";
          },
        });
      }, 300);
      return;
    }
    actionMode.value = null;
    await loadBuilding();
    uni.showToast({ title: `${completedTitle}完成`, icon: "success" });
  } catch (error) {
    operationError.value = apiMessage(error, `${actionTitle.value}失败`);
  } finally {
    busy.value = false;
  }
}

async function refreshVisibleBillingStatus() {
  // 工作台完成后静默刷新楼栋摘要（版本号、账期状态），不整页重载。
  if (!buildingId.value) return;
  try {
    building.value = await getBuilding(buildingId.value);
  } catch {
    // 刷新失败保留当前数据，不打断工作台流程。
  }
}

function continueUtilityReading(payload: { unitId: string; utilityType: UtilityType }) {
  // 抄表工作台只在 activeWorkbench === "utility" 时挂载，先切过去，等它渲染出来再调用。
  activeWorkbench.value = "utility";
  void nextTick(() => utilityWorkbenchRef.value?.openWorkbench(payload));
}

onShow(() => {
  // 从编辑名称等子页面返回时刷新楼栋数据与导航栏标题
  if (buildingId.value && building.value) {
    void loadBuilding();
  }
});

onLoad((options) => {
  buildingId.value = typeof options?.building_id === "string" ? options.building_id : "";
  void loadBuilding();
});
</script>

<template>
  <AppPage
    :show-scope-switcher="false"
    :show-scope-context="false"
    :state="status === 'ready' ? null : status"
    :state-title="
      status === 'loading'
        ? '正在加载楼栋详情'
        : status === 'no-permission'
          ? '无权查看楼栋详情'
          : '楼栋详情加载失败'
    "
    :state-description="errorMessage"
    :state-action-label="status === 'error' && buildingId ? '重新加载' : ''"
    @state-action="loadBuilding"
  >
    <template v-if="building">
      <view class="detail-summary">
        <view class="detail-summary__pills">
          <view class="detail-summary__status" :class="`detail-summary__status--${building.status}`">
            <text class="detail-summary__dot" />
            <text>{{ buildingStatusLabel(building.status) }}</text>
          </view>
          <text class="detail-summary__version">版本 v{{ building.version }}</text>
          <text class="detail-summary__community">{{ scopeStore.communityName }}</text>
        </view>
        <view class="detail-summary__metrics">
          <view class="detail-summary__metric">
            <text class="detail-summary__metric-label">单元</text>
            <text class="detail-summary__metric-value">{{ building.unit_count }}</text>
          </view>
          <view class="detail-summary__metric">
            <text class="detail-summary__metric-label">户号</text>
            <text class="detail-summary__metric-value">{{ building.room_count }}</text>
          </view>
          <view class="detail-summary__metric">
            <text class="detail-summary__metric-label">楼层</text>
            <text class="detail-summary__metric-value detail-summary__metric-value--range">{{ building.generation.start_floor }}-{{ building.generation.highest_floor }}F</text>
          </view>
        </view>
      </view>

      <view class="management-entries">
        <view
          class="management-entry"
          role="button"
          :aria-expanded="activeWorkbench === 'billing'"
          @click="toggleWorkbench('billing')"
        >
          <view class="management-entry__ic management-entry__ic--primary">
            <view class="entry-glyph" aria-hidden="true">
              <view class="entry-glyph__page">
                <view class="entry-glyph__rule entry-glyph__rule--long" />
                <view class="entry-glyph__rule entry-glyph__rule--short" />
              </view>
            </view>
          </view>
          <view class="management-entry__copy">
            <text class="management-entry__title">物业费批量生成</text>
            <text class="management-entry__desc">按年度与范围预检后批量生成账单</text>
          </view>
          <text v-if="billingYearLabel" class="management-entry__value">{{ billingYearLabel }}</text>
        </view>
        <view
          class="management-entry"
          role="button"
          :aria-expanded="activeWorkbench === 'utility'"
          @click="toggleWorkbench('utility')"
        >
          <view class="management-entry__ic management-entry__ic--info">
            <view class="entry-glyph entry-glyph--drop" aria-hidden="true">
              <view class="entry-glyph__drop" />
            </view>
          </view>
          <view class="management-entry__copy">
            <text class="management-entry__title">批量抄表</text>
            <text class="management-entry__desc">统一单价逐户录入读数</text>
          </view>
          <text v-if="readingMonthLabel" class="management-entry__value">{{ readingMonthLabel }}</text>
        </view>
        <view
          class="management-entry"
          role="button"
          :aria-expanded="activeWorkbench === 'meter'"
          @click="toggleWorkbench('meter')"
        >
          <view class="management-entry__ic management-entry__ic--muted">
            <view class="entry-glyph entry-glyph--clock" aria-hidden="true">
              <view class="entry-glyph__clock">
                <view class="entry-glyph__hand entry-glyph__hand--up" />
                <view class="entry-glyph__hand entry-glyph__hand--down" />
              </view>
            </view>
          </view>
          <view class="management-entry__copy">
            <text class="management-entry__title">表计初始化</text>
            <text class="management-entry__desc">按单元批量初始化水表电表</text>
          </view>
        </view>
      </view>

      <BuildingBillingWorkbench
        v-if="activeWorkbench === 'billing'"
        :building-id="building.building_id"
        :building-name="building.name"
        :building-status="building.status"
        :units="building.units"
        :editable="canManageBilling"
        @completed="refreshVisibleBillingStatus"
      />

      <BuildingUtilityMeterWorkbench
        v-if="activeWorkbench === 'meter'"
        :building-name="building.name"
        :building-status="building.status"
        :units="building.units"
        :editable="canManageUtilities"
        @completed="refreshVisibleBillingStatus"
        @continue-reading="continueUtilityReading"
      />

      <BuildingUtilityWorkbench
        v-if="activeWorkbench === 'utility'"
        ref="utilityWorkbenchRef"
        :building-name="building.name"
        :building-status="building.status"
        :units="building.units"
        :editable="canManageUtilities"
        @completed="refreshVisibleBillingStatus"
      />

      <AppNotice
        v-if="operationError"
        tone="error"
        title="操作未完成"
        :description="operationError"
      />

      <view v-if="canEditName" class="manage-float-spacer" />

      <view v-if="canEditName" class="manage-float">
        <view
          class="manage-float__btn manage-float__btn--ghost"
          role="button"
          aria-label="修改楼栋名称"
          @click="startNameEdit"
        >
          <text>修改名称</text>
        </view>
        <view
          v-for="action in visibleActions"
          :key="action"
          class="manage-float__btn manage-float__btn--danger"
          role="button"
          aria-label="删除楼栋"
          @click="openAction(action)"
        >
          <text>删除楼栋</text>
        </view>
      </view>
    </template>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.detail-summary {
  display: flex;
  margin-bottom: $spacing-2;
  padding: 32rpx 32rpx 24rpx;
  flex-direction: column;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-card;
  box-shadow: $shadow-card-soft;
}

.detail-summary__pills {
  display: flex;
  align-items: center;
  gap: 16rpx;
}

.detail-summary__status {
  display: inline-flex;
  height: 44rpx;
  padding: 0 16rpx;
  align-items: center;
  gap: 10rpx;
  color: $color-success;
  font-size: $font-caption;
  font-weight: 600;
  background: $color-success-soft;
  border-radius: $radius-sm;
}

.detail-summary__dot {
  width: 12rpx;
  height: 12rpx;
  background: currentColor;
  border-radius: 50%;
}

.detail-summary__status--inactive,
.detail-summary__status--draft {
  color: $color-text-secondary;
  background: $color-surface-warm;
}

.detail-summary__version {
  display: inline-flex;
  height: 44rpx;
  padding: 0 16rpx;
  align-items: center;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 600;
  background: $color-surface-warm;
  border-radius: $radius-sm;
}

.detail-summary__community {
  margin-left: auto;
  overflow: hidden;
  color: $color-text-muted;
  font-size: $font-caption;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-summary__metrics {
  display: flex;
  margin-top: 24rpx;
  align-items: stretch;
}

.detail-summary__metric {
  display: flex;
  min-width: 0;
  flex: 1;
  padding: 0 16rpx;
  flex-direction: column;
  align-items: center;
  text-align: center;
}

.detail-summary__metric + .detail-summary__metric {
  border-left: 2rpx solid $color-border-subtle;
}

.detail-summary__metric:first-child {
  padding-left: 0;
}

.detail-summary__metric:last-child {
  padding-right: 0;
}

.detail-summary__metric-label {
  color: $color-text-muted;
  font-size: $font-caption;
}

.detail-summary__metric-value {
  margin-top: 6rpx;
  color: $color-text-primary;
  font-size: $font-title;
  font-weight: 700;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
}

.detail-summary__metric-value--range {
  font-size: 34rpx;
}

/* 底部固定操作栏会盖住最后一段内容：给它等高的留白，滚到底时内容完整可见。
 * 操作栏高度 = 88rpx 按钮 + 20rpx*2 内边距 + 2rpx*2 边框 + 24rpx 底边距 ≈ 156rpx。 */
.manage-float-spacer {
  height: 180rpx;
}

.manage-float {
  position: fixed;
  z-index: 800;
  right: 24rpx;
  bottom: calc(24rpx + constant(safe-area-inset-bottom));
  bottom: calc(24rpx + env(safe-area-inset-bottom));
  left: 24rpx;
  display: flex;
  padding: 20rpx;
  gap: 16rpx;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-sheet;
  box-shadow: 0 12rpx 44rpx rgba(53, 27, 22, 0.16);
}

.manage-float__btn {
  display: flex;
  min-height: 88rpx;
  flex: 1;
  align-items: center;
  justify-content: center;
  padding: 0 24rpx;
  font-size: 28rpx;
  font-weight: 700;
  border-radius: $radius-control;
}

.manage-float__btn--ghost {
  color: $color-text-secondary;
  background: $color-surface;
  border: 2rpx solid $color-border;
}

.manage-float__btn--danger {
  color: $color-error;
  background: $color-surface;
  border: 2rpx solid $color-error-border;
}

.management-entries {
  display: flex;
  margin-bottom: $spacing-2;
  flex-direction: column;
  overflow: hidden;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-card;
}

.management-entry {
  display: flex;
  min-height: 96rpx;
  padding: $spacing-1-5 28rpx;
  align-items: center;
  gap: 20rpx;
}

.management-entry + .management-entry {
  border-top: 2rpx solid #f5e7de;
}

.management-entry:active { background: $color-surface-subtle; }

.management-entry__ic {
  display: flex;
  width: 60rpx;
  height: 60rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 18rpx;
}

.management-entry__ic--primary { background: $color-primary-soft; color: $color-primary-text; }
.management-entry__ic--info { background: $color-info-soft; color: $color-info; }
.management-entry__ic--muted { background: $color-surface-warm; color: $color-text-secondary; }

.management-entry__ic--primary .entry-glyph__page,
.management-entry__ic--primary .entry-glyph__drop,
.management-entry__ic--primary .entry-glyph__clock { border-color: $color-primary-text; }
.management-entry__ic--primary .entry-glyph__rule,
.management-entry__ic--primary .entry-glyph__hand { background: $color-primary-text; }

.management-entry__ic--info .entry-glyph__page,
.management-entry__ic--info .entry-glyph__drop,
.management-entry__ic--info .entry-glyph__clock { border-color: $color-info; }
.management-entry__ic--info .entry-glyph__rule,
.management-entry__ic--info .entry-glyph__hand { background: $color-info; }

.management-entry__ic--muted .entry-glyph__page,
.management-entry__ic--muted .entry-glyph__drop,
.management-entry__ic--muted .entry-glyph__clock { border-color: $color-text-secondary; }
.management-entry__ic--muted .entry-glyph__rule,
.management-entry__ic--muted .entry-glyph__hand { background: $color-text-secondary; }

.entry-glyph {
  display: flex;
  width: 32rpx;
  height: 32rpx;
  align-items: center;
  justify-content: center;
}

.entry-glyph__page {
  position: relative;
  width: 20rpx;
  height: 26rpx;
  border: 3rpx solid transparent;
  border-radius: 4rpx;
}

.entry-glyph__rule {
  position: absolute;
  left: 3rpx;
  height: 2rpx;
  background: transparent;
  border-radius: 2rpx;
}

.entry-glyph__rule--long { top: 7rpx; width: 10rpx; }
.entry-glyph__rule--short { top: 13rpx; width: 6rpx; }

.entry-glyph__drop {
  width: 16rpx;
  height: 16rpx;
  margin-top: 4rpx;
  border: 3rpx solid transparent;
  border-radius: 0 70% 70% 70%;
  transform: rotate(45deg);
}

.entry-glyph__clock {
  position: relative;
  width: 26rpx;
  height: 26rpx;
  border: 3rpx solid transparent;
  border-radius: 50%;
}

.entry-glyph__hand {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 3rpx;
  height: 8rpx;
  margin-left: -1rpx;
  background: transparent;
  border-radius: 2rpx;
  transform-origin: center top;
}

.entry-glyph__hand--up { transform: rotate(180deg); }
.entry-glyph__hand--down { height: 7rpx; transform: rotate(45deg); }

.management-entry__copy { display: flex; min-width: 0; flex: 1 1 auto; flex-direction: column; gap: 4rpx; }

.management-entry__title { color: $color-text-primary; font-size: 26rpx; font-weight: 700; }

.management-entry__desc { color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }

.management-entry__value { color: $color-text-secondary; font-size: 26rpx; flex: 0 0 auto; font-variant-numeric: tabular-nums; }

@media (min-width: 560px) {
}

@media (min-width: 760px) {
}

@media (max-width: 360px) {
}
</style>
