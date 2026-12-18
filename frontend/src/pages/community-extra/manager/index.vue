<script setup lang="ts">
import { onShow } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  activateCommunity,
  deactivateCommunity,
  deleteCommunity,
  listCommunities,
  type CommunityListItem,
} from "@/services/communities";
import { useScopeStore } from "@/stores/scope";

useProtectedPage();

const scopeStore = useScopeStore();
const loading = ref(false);
const operation = ref("");
const operationError = ref("");
const managedCommunities = ref<CommunityListItem[]>([]);
const riskAction = ref<"activate" | "deactivate" | "delete" | "">("");
const riskTarget = ref<CommunityListItem | null>(null);
const riskReason = ref("");

const canManage = computed(() => scopeStore.hasPermission("community.manage"));
const pageState = computed(() => {
  if (loading.value && !managedCommunities.value.length) return "loading" as const;
  if (!canManage.value) return "no-permission" as const;
  return null;
});

function goBack() {
  uni.navigateBack();
}

async function loadList() {
  if (!scopeStore.hasActiveScope) return;
  loading.value = true;
  operationError.value = "";
  try {
    managedCommunities.value = await listCommunities();
  } catch (error) {
    operationError.value =
      error instanceof ApiClientError ? error.message : "小区列表加载失败，请稍后重试";
  } finally {
    loading.value = false;
  }
}

onShow(() => {
  void loadList();
});

function openEditor(item: CommunityListItem) {
  uni.navigateTo({
    url: `/pages/community-extra/editor/index?community_id=${encodeURIComponent(item.community_id)}`,
  });
}

function beginRisk(item: CommunityListItem, action: "activate" | "deactivate" | "delete") {
  riskTarget.value = item;
  riskAction.value = action;
  riskReason.value = "";
  operationError.value = "";
}

async function confirmRisk() {
  const target = riskTarget.value;
  const action = riskAction.value;
  const reason = riskReason.value.trim();
  if (!target || !action || reason.length < 2) {
    operationError.value = "请填写至少 2 个字符的操作原因";
    return;
  }
  operation.value = `${action}:${target.community_id}`;
  operationError.value = "";
  try {
    const payload = { expected_version: target.version, reason };
    if (action === "activate") await activateCommunity(target.community_id, payload);
    if (action === "deactivate") await deactivateCommunity(target.community_id, payload);
    if (action === "delete") await deleteCommunity(target.community_id, payload);
    riskAction.value = "";
    riskTarget.value = null;
    riskReason.value = "";
    await loadList();
    uni.showToast({ title: action === "delete" ? "小区已删除" : "小区状态已更新", icon: "none" });
  } catch (error) {
    const reasons =
      error instanceof ApiClientError && !Array.isArray(error.details)
        ? error.details.reasons
        : null;
    operationError.value = Array.isArray(reasons)
      ? reasons.filter((item): item is string => typeof item === "string").join("；")
      : error instanceof ApiClientError
        ? error.message
        : "小区状态操作未完成";
  } finally {
    operation.value = "";
  }
}
</script>

<template>
  <AppPage
    :state="pageState"
    state-title="正在加载小区列表"
    state-description="当前账号无权管理小区。"
    @state-action="loadList"
  >
    <view class="community-panel" data-testid="community-manager">
      <view class="community-panel__heading">
        <view>
          <text class="community-panel__title">小区管理</text>
          <text class="community-panel__description">停用当前小区前需要先切换；有业务数据或组织引用时不能删除。</text>
        </view>
      </view>
      <AppNotice
        v-if="operationError"
        tone="error"
        title="小区操作未完成"
        :description="operationError"
      />
      <view class="community-management-list">
        <view
          v-for="item in managedCommunities"
          :key="item.community_id"
          class="community-management-row"
          :data-testid="`community-row-${item.community_id}`"
        >
          <view class="community-management-row__copy">
            <view class="community-management-row__title-line">
              <text class="community-management-row__title">{{ item.name }}</text>
              <text class="community-management-row__status">{{ item.status === "active" ? "启用" : item.status === "inactive" ? "停用" : "归档" }}</text>
            </view>
            <text class="community-management-row__meta">
              {{ item.building_count }} 栋 · {{ item.room_count }} 户 · {{ item.shop_count }} 商铺 · {{ item.parking_ledger_count }} 个车库
            </text>
            <text v-if="item.protection.reasons.length" class="community-management-row__hint">{{ item.protection.reasons.join("；") }}</text>
          </view>
          <view class="community-management-row__actions">
            <view
              class="community-action-row"
              role="button"
              @click="openEditor(item)"
            >
              <text class="community-action-row__label">编辑</text>
              <text class="community-action-row__arrow" aria-hidden="true">›</text>
            </view>
            <view
              v-if="item.status === 'inactive'"
              class="community-action-row"
              role="button"
              @click="beginRisk(item, 'activate')"
            >
              <text class="community-action-row__label">启用</text>
              <text class="community-action-row__arrow" aria-hidden="true">›</text>
            </view>
            <view
              v-else-if="item.protection.can_deactivate"
              class="community-action-row"
              role="button"
              @click="beginRisk(item, 'deactivate')"
            >
              <text class="community-action-row__label">停用</text>
              <text class="community-action-row__arrow" aria-hidden="true">›</text>
            </view>
            <view
              v-if="item.protection.can_delete"
              class="community-action-row community-action-row--danger"
              role="button"
              @click="beginRisk(item, 'delete')"
            >
              <text class="community-action-row__label">删除</text>
              <text class="community-action-row__arrow" aria-hidden="true">›</text>
            </view>
          </view>
        </view>
      </view>
      <view v-if="riskTarget && riskAction" class="community-risk">
        <text class="community-risk__title">
          {{ riskAction === "delete" ? "确认删除" : riskAction === "activate" ? "确认启用" : "确认停用" }}：{{ riskTarget.name }}
        </text>
        <AppFormField v-model="riskReason" label="操作原因" placeholder="至少 2 个字符，将写入审计记录" :maxlength="200" />
        <view class="community-panel__actions">
          <AppButton variant="secondary" :block="false" @click="riskAction = ''; riskTarget = null">取消</AppButton>
          <AppButton
            :variant="riskAction === 'delete' ? 'danger' : 'primary'"
            :block="false"
            :loading="operation.includes(riskAction)"
            data-testid="confirm-community-risk"
            @click="confirmRisk"
          >确认操作</AppButton>
        </view>
      </view>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.community-panel {
  display: flex;
  margin-top: $spacing-2;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-card;
  box-shadow: $shadow-card;
}

.community-panel__heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: $spacing-2;
}

.community-panel__heading > view,
.community-management-row__copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: $spacing-half;
}

.community-panel__title,
.community-risk__title {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 750;
  line-height: 44rpx;
}

.community-panel__description {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 36rpx;
}

.community-panel__close {
  display: flex;
  width: $touch-min;
  min-width: $touch-min;
  height: $touch-min;
  min-height: $touch-min;
  margin: 0;
  padding: 0;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: 0;
}

.community-panel__close::after {
  border: 0;
}

.community-panel__actions {
  display: flex;
  justify-content: flex-end;
  gap: 24rpx;
}

.community-management-list {
  border-top: 2rpx solid $color-border-subtle;
}

.community-management-row {
  display: flex;
  min-height: 148rpx;
  padding: $spacing-1-5 0;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
  border-bottom: 2rpx solid $color-border-subtle;
}

.community-management-row__title-line {
  display: flex;
  align-items: center;
  gap: $spacing-1;
}

.community-management-row__title {
  overflow: hidden;
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 750;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.community-management-row__status {
  flex: 0 0 auto;
  padding: 2rpx 12rpx;
  color: $color-primary-text;
  font-size: $font-caption;
  background: $color-primary-soft;
  border-radius: $radius-pill;
}

.community-management-row__meta,
.community-management-row__hint {
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 34rpx;
}

.community-management-row__hint {
  color: $color-warning;
}

.community-management-row__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  flex-direction: column;
  align-items: stretch;
  gap: 0;
  min-width: 220rpx;
}

.community-risk {
  display: flex;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-2;
  background: $color-warning-soft;
  border: 2rpx solid $color-warning;
  border-radius: $radius-control;
}

.community-action-row {
  display: flex;
  min-height: 72rpx;
  padding: 0 4rpx;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
}
.community-action-row + .community-action-row { border-top: 2rpx solid #f5e7de; }
.community-action-row--danger .community-action-row__label { color: #c9363d; }
.community-action-row__label { color: #1f2329; font-size: $font-body; font-weight: 650; }
.community-action-row__arrow { color: #c8b3a8; font-size: 26rpx; }
</style>
