<script setup lang="ts">
import { onShow } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppPage from "@/components/base/AppPage.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import PageBackButton from "@/components/base/PageBackButton.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { appConfig } from "@/config/env";
import { getNativeNavigationStyle } from "@/services/navigation-layout";
import { groupAvailableScopes, scopeRoleLabel } from "@/pages/onboarding/scopes/model";
import { ensureAuthenticationRestored } from "@/services/auth";
import {
  createCommunity,
  downloadCommunityLogo,
  listCommunities,
  type CommunityListItem,
  type CommunityStatus,
} from "@/services/communities";
import {
  bindAvailableScope,
  listAvailableScopes,
  type AvailableScope,
} from "@/services/scopes";
import { getProfile } from "@/services/profile";
import { rememberScope } from "@/services/scope-preferences";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";

useProtectedPage({ requiresScope: false });

/** 小区状态接口只有启用/停用/归档三种，直接说清楚，不造「离线」这类词。 */
const STATUS_LABELS: Record<CommunityStatus, string> = {
  active: "正常",
  inactive: "停用",
  archived: "归档",
};

type ScopeRow = {
  key: string;
  tenantId: string;
  communityId: string;
  name: string;
  tenantName: string;
  roleLabel: string;
  permissionCount: number;
  isOwner: boolean;
  isCurrent: boolean;
  status: CommunityStatus | null;
  buildingCount: number | null;
  logoFileId: string | null;
  logoPath: string;
};

type ScopeFilter = "all" | "owner";

const sessionStore = useSessionStore();
const scopeStore = useScopeStore();
const nativeNavigationStyle = getNativeNavigationStyle();

const scopes = ref<AvailableScope[]>([]);
const communities = ref<Record<string, CommunityListItem>>({});
const logos = ref<Record<string, string>>({});
const defaultScopeKey = ref("");
const loading = ref(true);
const errorMessage = ref<string | null>(null);
const errorStatus = ref<number | null>(null);
const bindingKey = ref<string | null>(null);
const scopeFilter = ref<ScopeFilter>("all");
const scopeQuery = ref("");
const showBack = ref(false);

const createOpen = ref(false);
const createName = ref("");
const createError = ref("");
const createSubmitting = ref(false);
const createTenantId = ref("");

const tenantGroups = computed(() => groupAvailableScopes(scopes.value));
const manageableTenantGroups = computed(() =>
  tenantGroups.value.filter((group) =>
    group.scopes.some((scope) => scope.permissions.includes("community.manage")),
  ),
);
const canCreateCommunity = computed(() => manageableTenantGroups.value.length > 0);
const canManageCommunities = computed(() => scopeStore.hasPermission("community.manage"));
const activeScopeKey = computed(() =>
  scopeStore.communityId ? `${scopeStore.tenantId}:${scopeStore.communityId}` : "",
);

const allRows = computed<ScopeRow[]>(() =>
  scopes.value.map((scope) => {
    const key = `${scope.tenant_id}:${scope.community_id}`;
    const meta = communities.value[scope.community_id] ?? null;
    return {
      key,
      tenantId: scope.tenant_id,
      communityId: scope.community_id,
      name: scope.community_name,
      tenantName: scope.tenant_name,
      roleLabel: scopeRoleLabel(scope.role_codes),
      permissionCount: scope.permissions.length,
      isOwner: scope.role_codes.includes("OWNER"),
      isCurrent: key === activeScopeKey.value,
      status: meta?.status ?? null,
      buildingCount: meta?.building_count ?? null,
      logoFileId: meta?.logo_file_id ?? null,
      logoPath: logos.value[scope.community_id] ?? "",
    };
  }),
);

const currentRow = computed(() => allRows.value.find((row) => row.isCurrent) ?? null);

/** 重名的小区补上组织名，否则列表里两行同名时无法分辨该进哪个。 */
const duplicatedNames = computed(() => {
  const counts = new Map<string, number>();
  for (const row of allRows.value) {
    counts.set(row.name, (counts.get(row.name) ?? 0) + 1);
  }
  return new Set([...counts.entries()].filter(([, count]) => count > 1).map(([name]) => name));
});

function rowMeta(row: ScopeRow): string {
  const parts = [row.roleLabel, `${row.permissionCount} 项权限`];
  if (duplicatedNames.value.has(row.name)) parts.push(row.tenantName);
  return parts.join(" · ");
}

const visibleRows = computed(() => {
  const keyword = scopeQuery.value.trim().toLowerCase();
  return allRows.value.filter((row) => {
    if (scopeFilter.value === "owner" && !row.isOwner) return false;
    if (!keyword) return true;
    return (
      row.name.toLowerCase().includes(keyword) ||
      row.tenantName.toLowerCase().includes(keyword)
    );
  });
});

const pageState = computed(() => {
  if (loading.value) return "loading" as const;
  if (errorMessage.value) {
    return errorStatus.value === 403 ? ("no-permission" as const) : ("error" as const);
  }
  if (allRows.value.length === 0) return "empty" as const;
  return null;
});
const stateTitle = computed(() => {
  if (pageState.value === "loading") return "正在加载可用小区";
  if (pageState.value === "no-permission") return "无权访问小区列表";
  if (pageState.value === "error") return "暂时无法加载小区";
  return "暂无可用小区";
});
const stateDescription = computed(() => {
  if (pageState.value === "loading") return "正在验证成员关系、角色和数据范围。";
  if (errorMessage.value) return errorMessage.value;
  return "你可以创建新的物业组织，或使用 6 位邀请码加入团队。";
});
const stateActionLabel = computed(() => {
  if (pageState.value === "error") return "重新加载";
  if (pageState.value === "empty") return "创建或加入物业";
  return "";
});

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function handleScopeQueryInput(event: unknown) {
  scopeQuery.value = (event as { detail: { value: string } }).detail.value;
}

function switchScopeFilter(next: ScopeFilter) {
  scopeFilter.value = next;
}

/** 小区图标是可选资源：拿不到就不画缩略图，不影响选小区。 */
async function loadLogos(rows: ScopeRow[]) {
  const targets = rows.filter((row) => row.logoFileId && !logos.value[row.communityId]);
  await Promise.all(
    targets.map(async (row) => {
      try {
        const path = await downloadCommunityLogo(row.communityId);
        logos.value = { ...logos.value, [row.communityId]: path };
      } catch {
        // 没有图标或读取失败都按无图标处理
      }
    }),
  );
}

async function loadScopes() {
  await ensureAuthenticationRestored(sessionStore, scopeStore);
  if (!sessionStore.isAuthenticated) {
    loading.value = false;
    if (appConfig.environment === "development" && sessionStore.developmentPreview) {
      errorMessage.value = "工程预览没有真实会话，无法加载服务端小区列表";
      errorStatus.value = 0;
    }
    return;
  }

  loading.value = true;
  errorMessage.value = null;
  errorStatus.value = null;
  try {
    const [availableScopes, profile] = await Promise.all([
      listAvailableScopes(),
      getProfile().catch(() => null),
    ]);
    defaultScopeKey.value = profile?.default_scope
      ? `${profile.default_scope.tenant_id}:${profile.default_scope.community_id}`
      : "";
    scopes.value = [...availableScopes].sort((left, right) => {
      const leftDefault = `${left.tenant_id}:${left.community_id}` === defaultScopeKey.value;
      const rightDefault = `${right.tenant_id}:${right.community_id}` === defaultScopeKey.value;
      if (leftDefault === rightDefault) return 0;
      return leftDefault ? -1 : 1;
    });

    // 图标、状态和楼栋数来自小区档案；没权限就读不到，列表照常可用。
    try {
      const items = await listCommunities();
      communities.value = Object.fromEntries(items.map((item) => [item.community_id, item]));
    } catch {
      communities.value = {};
    }
    await loadLogos(allRows.value);
  } catch (error) {
    scopes.value = [];
    communities.value = {};
    errorStatus.value = error instanceof ApiClientError ? error.statusCode : 0;
    errorMessage.value = readableError(error, "小区列表加载失败，请重试");
  } finally {
    loading.value = false;
  }
}

async function selectScope(row: ScopeRow) {
  if (bindingKey.value) return;
  const scope = scopes.value.find(
    (item) => item.tenant_id === row.tenantId && item.community_id === row.communityId,
  );
  if (!scope) return;
  bindingKey.value = row.key;
  try {
    await bindAvailableScope(scope, scopeStore);
    rememberScope(sessionStore.userId, scope);
    uni.showToast({ title: `已进入${scope.community_name}`, icon: "none" });
    uni.switchTab({ url: "/pages/building/index" });
  } catch (error) {
    uni.showToast({
      title: error instanceof ApiClientError ? error.message : "小区绑定失败，请重试",
      icon: "none",
    });
  } finally {
    bindingKey.value = null;
  }
}

function goBack() {
  uni.navigateBack();
}

function openCommunityManager() {
  uni.navigateTo({ url: "/pages/community-extra/manager/index" });
}

function openCreate() {
  createError.value = "";
  createName.value = "";
  createTenantId.value = manageableTenantGroups.value[0]?.tenantId ?? "";
  createOpen.value = true;
}

function closeCreate() {
  if (createSubmitting.value) return;
  createOpen.value = false;
}

async function createCommunityFromSelection() {
  const name = createName.value.trim().replace(/\s+/g, " ");
  if (name.length < 2) {
    createError.value = "小区名称至少需要 2 个字符";
    return;
  }
  const target = scopes.value.find(
    (scope) =>
      scope.tenant_id === createTenantId.value &&
      scope.permissions.includes("community.manage"),
  );
  if (!target) {
    createError.value = "当前账号没有小区管理权限";
    return;
  }
  createSubmitting.value = true;
  createError.value = "";
  try {
    // 创建动作发生在目标组织的租户作用域里，但进入页面必须绑定新小区本身，
    // 否则会话仍停在创建前的旧小区。
    await bindAvailableScope(target, scopeStore);
    const created = await createCommunity({ name, timezone: "Asia/Shanghai" });
    const refreshed = await listAvailableScopes();
    const createdScope = refreshed.find(
      (scope) =>
        scope.tenant_id === target.tenant_id &&
        scope.community_id === created.community_id,
    );
    if (!createdScope) throw new Error("小区已创建，但访问范围尚未生效，请稍后重试");
    await bindAvailableScope(createdScope, scopeStore);
    rememberScope(sessionStore.userId, createdScope);
    createOpen.value = false;
    uni.showToast({ title: "小区已创建并进入", icon: "none" });
    uni.switchTab({ url: "/pages/building/index" });
  } catch (error) {
    createError.value = readableError(error, "小区创建失败，请重试");
  } finally {
    createSubmitting.value = false;
  }
}

function handleStateAction() {
  if (pageState.value === "empty") {
    uni.reLaunch({ url: "/pages/onboarding/index" });
    return;
  }
  void loadScopes();
}

onShow(() => {
  // 页面栈里没有下一层时不画返回箭头：点了也没地方可退。
  showBack.value = getCurrentPages().length > 1;
  void loadScopes();
});
</script>

<template>
  <view class="scope-page" :style="nativeNavigationStyle">
    <view class="page-nav-header">
      <PageBackButton v-if="showBack" class="page-nav-header__back" @click="goBack" />
      <text class="page-nav-header__title">选择小区</text>
      <button
        v-if="canManageCommunities"
        class="page-nav-header__action"
        data-testid="scope-manage-entry"
        @click="openCommunityManager"
      >管理</button>
    </view>

    <AppPage
      :show-scope-switcher="false"
      :show-scope-context="false"
      title=""
      :state="pageState"
      :state-title="stateTitle"
      :state-description="stateDescription"
      :state-action-label="stateActionLabel"
      @state-action="handleStateAction"
    >
      <view class="scope-search">
        <AppIcon name="magnifying-glass" tone="muted" :size="18" decorative />
        <input
          class="scope-search__input"
          :value="scopeQuery"
          placeholder="搜索小区或组织"
          @input="handleScopeQueryInput"
        />
      </view>

      <!-- 当前工作小区：独立一块，和下面的"我的小区"列表分开 -->
      <view v-if="currentRow" class="current-card" data-testid="scope-current-card">
        <view class="current-card__head">
          <text class="current-card__label">当前工作小区</text>
          <text class="current-card__badge">当前</text>
        </view>
        <button
          class="current-card__body"
          :loading="bindingKey === currentRow.key"
          @click="selectScope(currentRow)"
        >
          <image
            v-if="currentRow.logoPath"
            class="scope-thumb scope-thumb--lg"
            :src="currentRow.logoPath"
            mode="aspectFill"
            alt=""
          />
          <view v-else class="scope-thumb scope-thumb--lg scope-thumb--empty">
            <AppIcon name="buildings" tone="primary" :size="26" decorative />
          </view>
          <view class="scope-copy">
            <text class="scope-copy__name scope-copy__name--lg">{{ currentRow.name }}</text>
            <text class="scope-copy__meta">{{ rowMeta(currentRow) }}</text>
          </view>
          <AppIcon name="chevron-right" tone="muted" :size="18" decorative />
        </button>
        <view class="current-card__tags">
          <text v-if="currentRow.status" class="tag tag--ok">{{ STATUS_LABELS[currentRow.status] }}</text>
          <text class="tag">有权限</text>
          <text v-if="currentRow.buildingCount !== null" class="tag">{{ currentRow.buildingCount }} 栋楼</text>
        </view>
      </view>

      <view class="scope-section">
        <view class="scope-section__head">
          <text class="scope-section__title">我的小区（{{ visibleRows.length }}）</text>
        </view>

        <view class="scope-chips" role="tablist">
          <button
            class="scope-chip"
            :class="{ 'scope-chip--on': scopeFilter === 'all' }"
            data-testid="scope-filter-all"
            @click="switchScopeFilter('all')"
          >全部</button>
          <button
            class="scope-chip"
            :class="{ 'scope-chip--on': scopeFilter === 'owner' }"
            data-testid="scope-filter-owner"
            @click="switchScopeFilter('owner')"
          >我的负责</button>
        </view>

        <view v-if="visibleRows.length" class="scope-list">
          <button
            v-for="row in visibleRows"
            :key="row.key"
            class="scope-row"
            :class="{ 'scope-row--current': row.isCurrent }"
            :loading="bindingKey === row.key"
            :disabled="bindingKey !== null"
            :data-testid="`scope-row-${row.communityId}`"
            @click="selectScope(row)"
          >
            <image
              v-if="row.logoPath"
              class="scope-thumb"
              :src="row.logoPath"
              mode="aspectFill"
              alt=""
            />
            <view v-else class="scope-thumb scope-thumb--empty">
              <AppIcon name="buildings" tone="muted" :size="20" decorative />
            </view>
            <view class="scope-copy">
              <view class="scope-copy__line">
                <text class="scope-copy__name">{{ row.name }}</text>
                <text v-if="row.isCurrent" class="tag tag--primary">当前</text>
                <text v-else-if="row.status" class="tag tag--ok">{{ STATUS_LABELS[row.status] }}</text>
              </view>
              <text class="scope-copy__meta">{{ rowMeta(row) }}</text>
            </view>
            <view class="scope-row__end">
              <text v-if="row.buildingCount !== null" class="scope-row__count">{{ row.buildingCount }}</text>
              <AppIcon name="chevron-right" tone="muted" :size="18" decorative />
            </view>
          </button>
        </view>

        <AppStatePanel
          v-else
          kind="empty"
          :hide-icon="true"
          title="没有匹配的小区"
          :description="scopeFilter === 'owner' ? '「我的负责」里暂时没有小区，切到「全部」看看。' : '换个关键词，或用右下角「新增」新建一个。'"
        />
      </view>

      <button
        v-if="canCreateCommunity"
        class="scope-fab"
        data-testid="scope-create-fab"
        @click="openCreate"
      >
        <AppIcon name="plus" tone="inverse" :size="22" decorative />
        <text class="scope-fab__label">新增</text>
      </button>
    </AppPage>

    <view v-if="createOpen" class="create-layer" data-testid="selection-create-community">
      <view class="create-layer__scrim" @click="closeCreate" />
      <view class="create-layer__sheet">
        <view class="create-layer__grab" />
        <view class="create-layer__header">
          <text class="create-layer__title">新增小区</text>
          <button class="create-layer__close" aria-label="关闭新增小区" @click="closeCreate">
            <AppIcon name="x-circle" tone="muted" :size="28" decorative />
          </button>
        </view>
        <AppFormField
          v-model="createName"
          label="小区名称"
          placeholder="例如：晨光花园二期"
          :maxlength="100"
          :disabled="createSubmitting"
        />
        <view v-if="manageableTenantGroups.length > 1" class="create-layer__tenant">
          <text class="create-layer__tenant-label">归属物业</text>
          <view class="create-layer__tenant-options">
            <button
              v-for="tenant in manageableTenantGroups"
              :key="tenant.tenantId"
              class="create-layer__tenant-option"
              :class="{ 'create-layer__tenant-option--active': tenant.tenantId === createTenantId }"
              @click="createTenantId = tenant.tenantId"
            >{{ tenant.tenantName }}</button>
          </view>
        </view>
        <text v-if="createError" class="create-layer__error">{{ createError }}</text>
        <AppButton
          :loading="createSubmitting"
          :disabled="createSubmitting"
          @click="createCommunityFromSelection"
        >创建并进入</AppButton>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.scope-page {
  padding-top: var(--native-navigation-top, #{$spacing-half});
}

.scope-page :deep(.app-page) {
  padding-top: $spacing-half;
}

.page-nav-header {
  position: relative;
  display: flex;
  min-height: var(--native-navigation-height, 88rpx);
  padding: 0 $spacing-2;
  align-items: center;
  justify-content: center;
}

.page-nav-header__back {
  position: absolute;
  left: $spacing-1;
}

.page-nav-header__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 700;
}

.page-nav-header__action {
  position: absolute;
  right: $spacing-2;
  min-height: $touch-min;
  margin: 0;
  padding: 0 $spacing-1;
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 700;
  background: transparent;
  border: 0;
}

.page-nav-header__action::after {
  border: 0;
}

.scope-search {
  display: flex;
  min-height: $touch-min;
  padding: 0 $spacing-1-5;
  align-items: center;
  gap: $spacing-1;
  background: $color-surface-subtle;
  border-radius: $radius-input;
}

.scope-search__input {
  min-width: 0;
  min-height: $touch-min;
  flex: 1;
  color: $color-text-primary;
  font-size: $font-small;
}

/* 当前工作小区：浅蓝底独立卡，和下面的列表明确分开 */
.current-card {
  display: flex;
  margin-top: $spacing-2;
  padding: $spacing-1-5;
  flex-direction: column;
  gap: $spacing-1;
  background: $color-info-soft;
  border-radius: $radius-card;
}

.current-card__head {
  display: flex;
  align-items: center;
  gap: $spacing-1;
}

.current-card__label {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 800;
}

.current-card__badge {
  padding: 2rpx 12rpx;
  color: $color-text-inverse;
  font-size: $font-caption;
  font-weight: 800;
  background: $color-primary;
  border-radius: $radius-pill;
}

.current-card__body {
  display: flex;
  width: 100%;
  min-height: $touch-min;
  margin: 0;
  padding: 0;
  align-items: center;
  gap: $spacing-1-5;
  text-align: left;
  background: transparent;
  border: 0;
}

.current-card__body::after {
  border: 0;
}

.current-card__tags {
  display: flex;
  flex-wrap: wrap;
  gap: $spacing-1;
}

.scope-thumb {
  display: flex;
  width: 108rpx;
  height: 84rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: $color-surface;
  border-radius: $radius-md;
}

.scope-thumb--lg {
  width: 132rpx;
  height: 100rpx;
}

.scope-thumb--empty {
  background: $color-surface-subtle;
}

.scope-copy {
  display: flex;
  min-width: 0;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 2rpx;
}

.scope-copy__line {
  display: flex;
  align-items: center;
  gap: $spacing-1;
}

.scope-copy__name {
  overflow: hidden;
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.scope-copy__name--lg {
  font-size: $font-title-small;
  font-weight: 800;
}

.scope-copy__meta {
  overflow: hidden;
  color: $color-text-muted;
  font-size: $font-caption;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tag {
  padding: 2rpx 12rpx;
  flex: 0 0 auto;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 700;
  background: $color-surface;
  border-radius: $radius-pill;
}

.tag--ok {
  color: $color-success;
  background: $color-success-soft;
}

.tag--primary {
  color: $color-text-inverse;
  background: $color-primary;
}

.scope-section {
  margin-top: $spacing-3;
}

.scope-section__head {
  display: flex;
  min-height: $touch-min;
  align-items: center;
}

.scope-section__title {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 800;
}

.scope-chips {
  display: flex;
  margin-bottom: $spacing-1-5;
  gap: $spacing-1;
}

.scope-chip {
  display: flex;
  min-height: $touch-min;
  margin: 0;
  padding: 0 $spacing-2;
  align-items: center;
  justify-content: center;
  color: $color-text-secondary;
  font-size: $font-small;
  font-weight: 700;
  background: $color-surface-subtle;
  border: 0;
  border-radius: $radius-pill;
}

.scope-chip::after {
  border: 0;
}

.scope-chip--on {
  color: $color-text-inverse;
  background: $color-primary;
}

.scope-list {
  overflow: hidden;
  background: $color-surface;
  border-radius: $radius-card;
}

.scope-row {
  display: flex;
  width: 100%;
  min-height: 128rpx;
  margin: 0;
  padding: $spacing-1-5;
  align-items: center;
  gap: $spacing-1-5;
  text-align: left;
  background: transparent;
  border: 0;
  border-bottom: 2rpx solid $color-border-subtle;
  border-radius: 0;
}

.scope-row:last-child {
  border-bottom: 0;
}

.scope-row::after {
  border: 0;
}

.scope-row--current {
  background: $color-primary-soft;
}

.scope-row__end {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: $spacing-1;
}

.scope-row__count {
  min-width: 44rpx;
  padding: 2rpx 0;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 700;
  text-align: center;
  background: $color-surface-subtle;
  border-radius: $radius-pill;
}

.scope-fab {
  position: fixed;
  z-index: 30;
  right: $spacing-2;
  bottom: calc(#{$spacing-4} + constant(safe-area-inset-bottom));
  bottom: calc(#{$spacing-4} + env(safe-area-inset-bottom));
  display: flex;
  width: 120rpx;
  height: 120rpx;
  margin: 0;
  padding: 0;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2rpx;
  color: $color-text-inverse;
  background: $color-primary;
  border: 0;
  border-radius: $radius-pill;
  box-shadow: 0 12rpx 32rpx rgba(234, 88, 12, 0.35);
}

.scope-fab::after {
  border: 0;
}

.scope-fab__label {
  font-size: $font-caption;
  font-weight: 800;
}

.create-layer {
  position: fixed;
  z-index: 40;
  inset: 0;
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.create-layer__scrim {
  position: absolute;
  inset: 0;
  background: rgba(43, 31, 28, 0.38);
}

.create-layer__sheet {
  position: relative;
  display: flex;
  width: 100%;
  max-width: $page-max-width;
  padding: 0 $spacing-2 calc($spacing-2 + constant(safe-area-inset-bottom));
  padding: 0 $spacing-2 calc($spacing-2 + env(safe-area-inset-bottom));
  flex-direction: column;
  gap: $spacing-1-5;
  background: $color-surface;
  border-radius: $radius-sheet $radius-sheet 0 0;
}

.create-layer__grab {
  width: 72rpx;
  height: 8rpx;
  margin: $spacing-2 auto $spacing-1;
  background: $color-border;
  border-radius: $radius-pill;
}

.create-layer__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
}

.create-layer__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 800;
}

.create-layer__close {
  display: flex;
  width: $touch-min;
  height: $touch-min;
  margin: 0;
  padding: 0;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: 0;
  border-radius: $radius-pill;
}

.create-layer__close::after {
  border: 0;
}

.create-layer__tenant {
  display: flex;
  flex-direction: column;
  gap: $spacing-1;
}

.create-layer__tenant-label {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 700;
}

.create-layer__tenant-options {
  display: flex;
  flex-wrap: wrap;
  gap: $spacing-1;
}

.create-layer__tenant-option {
  min-height: $touch-min;
  margin: 0;
  padding: 0 $spacing-1-5;
  color: $color-text-secondary;
  font-size: $font-small;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border;
  border-radius: $radius-pill;
}

.create-layer__tenant-option::after {
  border: 0;
}

.create-layer__tenant-option--active {
  color: $color-text-inverse;
  background: $color-primary;
  border-color: $color-primary;
}

.create-layer__error {
  color: $color-error;
  font-size: $font-caption;
}
</style>
