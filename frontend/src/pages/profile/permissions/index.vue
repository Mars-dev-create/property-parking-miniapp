<script setup lang="ts">
import { onLoad, onShow } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  permissionDisplayLabel,
  permissionDisplayState,
} from "@/pages/profile/permissions/model";
import {
  getProfileAccessSummary,
  type ProfileAccessSummaryData,
  type ProfilePermissionAccessData,
} from "@/services/profile";

type PageState = "loading" | "ready" | "error";

useProtectedPage();

const status = ref<PageState>("loading");
const summary = ref<ProfileAccessSummaryData | null>(null);
const errorMessage = ref("");
const highlightedPermission = ref("");

const categories = computed(() => {
  const grouped = new Map<string, ProfilePermissionAccessData[]>();
  for (const permission of summary.value?.permissions ?? []) {
    const items = grouped.get(permission.category) ?? [];
    items.push(permission);
    grouped.set(permission.category, items);
  }
  return [...grouped.entries()].map(([name, permissions]) => ({ name, permissions }));
});
const availableCount = computed(
  () =>
    summary.value?.permissions.filter(
      (permission) => permissionDisplayState(permission) === "available",
    ).length ?? 0,
);
const restrictedCount = computed(
  () => (summary.value?.permissions.length ?? 0) - availableCount.value,
);
const roleText = computed(
  () => summary.value?.roles.map((role) => role.name).join(" · ") || "未分配角色",
);
const planText = computed(() =>
  summary.value?.plan
    ? `${summary.value.plan.name} · ${summary.value.plan.access_mode === "read_only" ? "只读" : "完整访问"}`
    : "当前物业未配置套餐",
);

function readableError(error: unknown): string {
  return error instanceof ApiClientError ? error.message : "权限说明加载失败，请稍后重试";
}

async function load() {
  status.value = "loading";
  errorMessage.value = "";
  try {
    summary.value = await getProfileAccessSummary();
    status.value = "ready";
  } catch (error) {
    summary.value = null;
    status.value = "error";
    errorMessage.value = readableError(error);
  }
}

function openRoleManagement() {
  uni.navigateTo({ url: "/pages/profile/roles/index" });
}

onLoad((query) => {
  highlightedPermission.value = typeof query?.permission === "string" ? query.permission : "";
});
onShow(() => void load());
</script>

<template>
  <AppPage
    warm
    :show-scope-switcher="false"
    :show-scope-context="false"
    :state="status === 'ready' ? null : status"
    :state-title="status === 'loading' ? '正在读取权限' : '权限说明加载失败'"
    :state-description="errorMessage || '正在核对当前角色、套餐和权限目录。'"
    :state-action-label="status === 'error' ? '重新加载' : ''"
    @state-action="load"
  >
    <template v-if="summary">
      <view class="access-hero">
        <view class="access-hero__identity">
          <view class="access-hero__icon">
            <AppIcon name="identification-card" tone="white" :size="28" decorative />
          </view>
          <view class="access-hero__copy">
            <text class="access-hero__label">当前角色</text>
            <text class="access-hero__role">{{ roleText }}</text>
            <text class="access-hero__plan">{{ planText }}</text>
          </view>
        </view>
        <view class="access-hero__counts">
          <view>
            <text>{{ availableCount }}</text>
            <text>可用权限</text>
          </view>
          <view>
            <text>{{ restrictedCount }}</text>
            <text>受限权限</text>
          </view>
        </view>
      </view>

      <section
        v-for="category in categories"
        :key="category.name"
        class="permission-section"
      >
        <view class="permission-section__heading">
          <text>{{ category.name }}</text>
          <text>{{ category.permissions.length }} 项</text>
        </view>
        <view class="permission-list">
          <view
            v-for="permission in category.permissions"
            :key="permission.code"
            class="permission-row"
            :class="{
              'permission-row--highlighted': permission.code === highlightedPermission,
            }"
            :data-testid="`permission-${permission.code}`"
          >
            <AppIcon
              :name="permissionDisplayState(permission) === 'available' ? 'check-circle' : 'lock-simple'"
              :tone="permissionDisplayState(permission) === 'available' ? 'success' : 'muted'"
              :size="22"
              decorative
            />
            <view class="permission-row__copy">
              <view class="permission-row__heading">
                <text class="permission-row__title">{{ permission.name }}</text>
              </view>
            </view>
            <text
              class="permission-row__state"
              :class="`permission-row__state--${permissionDisplayState(permission)}`"
            >
              {{ permissionDisplayLabel(permissionDisplayState(permission)) }}
            </text>
          </view>
        </view>
      </section>

      <AppButton
        v-if="summary.can_manage_roles"
        class="permission-manage"
        variant="secondary"
        data-testid="permission-manage-roles"
        @click="openRoleManagement"
      >
        管理角色权限
      </AppButton>
    </template>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.access-hero {
  display: flex;
  padding: $spacing-2;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
  color: $color-text-inverse;
  background: $color-primary;
  border-radius: $radius-card;
}

.access-hero__identity {
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: center;
  gap: $spacing-1-5;
}

.access-hero__icon {
  display: flex;
  width: 88rpx;
  height: 88rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: rgba(255, 255, 255, 0.15);
  border-radius: $radius-pill;
}

.access-hero__copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
}

.access-hero__label,
.access-hero__plan {
  color: rgba(255, 255, 255, 0.82);
  font-size: $font-small;
  line-height: 36rpx;
}

.access-hero__role {
  font-size: $font-title-small;
  font-weight: 750;
  line-height: 48rpx;
}

.access-hero__counts {
  display: grid;
  flex: 0 0 auto;
  grid-template-columns: repeat(2, minmax(112rpx, 1fr));
  background: rgba(255, 255, 255, 0.12);
  border-radius: $radius-md;
}

.access-hero__counts > view {
  display: flex;
  min-height: 96rpx;
  padding: $spacing-1;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  border-right: 2rpx solid rgba(255, 255, 255, 0.18);
}

.access-hero__counts > view:last-child {
  border-right: 0;
}

.access-hero__counts text:first-child {
  font-size: 38rpx;
  font-weight: 750;
  line-height: 44rpx;
}

.access-hero__counts text:last-child {
  color: rgba(255, 255, 255, 0.78);
  font-size: $font-caption;
  line-height: 32rpx;
}

.permission-section {
  overflow: hidden;
  margin-top: $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.permission-section__heading {
  display: flex;
  min-height: 88rpx;
  padding: 0 $spacing-2;
  align-items: center;
  justify-content: space-between;
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 700;
  border-bottom: 2rpx solid $color-border-subtle;
}

.permission-section__heading text:last-child {
  color: $color-text-muted;
  font-size: $font-small;
  font-weight: 600;
}

.permission-row {
  display: flex;
  min-height: 120rpx;
  padding: $spacing-1-5 $spacing-2;
  align-items: flex-start;
  gap: $spacing-1-5;
  border-bottom: 2rpx solid $color-border-subtle;
}

.permission-row:last-child {
  border-bottom: 0;
}

.permission-row--highlighted {
  background: $color-primary-soft;
}

.permission-row__copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
}

.permission-row__heading {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: $spacing-1;
}

.permission-row__title {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 700;
  line-height: 42rpx;
}

.permission-row__state {
  flex: 0 0 auto;
  font-size: $font-small;
  font-weight: 700;
  line-height: 38rpx;
}

.permission-row__state--available {
  color: $color-success;
}

.permission-row__state--role-denied,
.permission-row__state--plan-locked {
  color: $color-text-muted;
}

.permission-row__state--read-only {
  color: $color-warning;
}

.permission-manage {
  margin-top: $spacing-2;
}

@media (max-width: 600px) {
  .access-hero {
    align-items: stretch;
    flex-direction: column;
  }

  .access-hero__counts {
    width: 100%;
  }

  .permission-row {
    padding-right: $spacing-1-5;
    padding-left: $spacing-1-5;
    flex-wrap: wrap;
  }

  .permission-row__state {
    width: 100%;
    padding-left: 68rpx;
  }
}
</style>
