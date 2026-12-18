<script setup lang="ts">
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import { scopeRoleLabel } from "@/pages/onboarding/scopes/model";
import { bindAvailableScope, listAvailableScopes, type AvailableScope } from "@/services/scopes";
import { createCommunity, type CommunityInput } from "@/services/communities";
import { getRecentScopes, rememberScope } from "@/services/scope-preferences";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";

const props = withDefaults(
  defineProps<{
    visible?: boolean;
    compact?: boolean;
    hideContextText?: boolean;
  }>(),
  { visible: true, compact: false, hideContextText: false },
);

const emit = defineEmits<{
  close: [];
  changed: [scope: AvailableScope];
}>();

const sessionStore = useSessionStore();
const scopeStore = useScopeStore();
const open = ref(false);
const loading = ref(false);
const loadingCreate = ref(false);
const errorMessage = ref("");
const query = ref("");
const scopes = ref<AvailableScope[]>([]);
const createOpen = ref(false);
const createError = ref("");
const createDraft = ref<CommunityInput>({ name: "", timezone: "Asia/Shanghai" });
const switchingKey = ref("");

const groupedScopes = computed(() => {
  const groups = new Map<string, { tenantId: string; tenantName: string; scopes: AvailableScope[] }>();
  const needle = query.value.trim().toLowerCase();
  for (const scope of scopes.value) {
    if (needle && !`${scope.tenant_name} ${scope.community_name}`.toLowerCase().includes(needle)) continue;
    const group = groups.get(scope.tenant_id);
    if (group) group.scopes.push(scope);
    else groups.set(scope.tenant_id, { tenantId: scope.tenant_id, tenantName: scope.tenant_name, scopes: [scope] });
  }
  return [...groups.values()];
});

const recentOptions = computed(() => {
  const recentKeys = getRecentScopes(sessionStore.userId);
  const needle = query.value.trim().toLowerCase();
  return recentKeys
    .map((recent) =>
      scopes.value.find(
        (scope) =>
          scope.tenant_id === recent.tenantId &&
          scope.community_id === recent.communityId,
      ),
    )
    .filter((scope): scope is AvailableScope => Boolean(scope))
    .filter((scope) =>
      needle
        ? `${scope.tenant_name} ${scope.community_name}`
            .toLowerCase()
            .includes(needle)
        : true,
    );
});

const canManageCommunities = computed(() => scopeStore.hasPermission("community.manage"));
const activeLabel = computed(() => scopeStore.communityName || scopeStore.displayCommunityName);

function scopeKey(scope: AvailableScope): string {
  return `${scope.tenant_id}:${scope.community_id}`;
}

async function loadScopes() {
  loading.value = true;
  errorMessage.value = "";
  try {
    scopes.value = await listAvailableScopes();
  } catch (error) {
    errorMessage.value = error instanceof ApiClientError ? error.message : "小区列表加载失败，请重试";
  } finally {
    loading.value = false;
  }
}

function openPanel() {
  open.value = true;
  query.value = "";
  void loadScopes();
}

function closePanel() {
  if (switchingKey.value || loadingCreate.value) return;
  open.value = false;
  createOpen.value = false;
  emit("close");
}

function refreshCurrentModule() {
  const pages = getCurrentPages();
  const current = pages[pages.length - 1] as
    | { route?: string; options?: Record<string, string | number | undefined> }
    | undefined;
  const route = current?.route;
  if (!route) return;
  const tabRoutes = new Set([
    "pages/building/index",
    "pages/shop/index",
    "pages/parking/index",
    "pages/statistics/index",
    "pages/profile/index",
  ]);
  const query = Object.entries(current.options ?? {})
    .filter(([, value]) => value !== undefined && value !== "")
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
    .join("&");
  const url = `/${route}${query ? `?${query}` : ""}`;
  if (tabRoutes.has(route)) uni.switchTab({ url: `/${route}` });
  else uni.redirectTo({ url });
}

async function switchScope(scope: AvailableScope) {
  if (switchingKey.value || scope.community_id === scopeStore.communityId) return;
  switchingKey.value = scopeKey(scope);
  errorMessage.value = "";
  try {
    await bindAvailableScope(scope, scopeStore);
    rememberScope(sessionStore.userId, scope);
    open.value = false;
    createOpen.value = false;
    emit("changed", scope);
    refreshCurrentModule();
    uni.showToast({ title: `已进入${scope.community_name}`, icon: "none" });
  } catch (error) {
    errorMessage.value = error instanceof ApiClientError ? error.message : "小区切换失败，请重试";
  } finally {
    switchingKey.value = "";
  }
}

function openCreate() {
  createError.value = "";
  createDraft.value = { name: "", timezone: "Asia/Shanghai" };
  createOpen.value = true;
}

function openCommunityProfile() {
  if (!scopeStore.communityId) return;
  open.value = false;
  uni.navigateTo({ url: `/pages/community-extra/profile/index?community_id=${encodeURIComponent(scopeStore.communityId)}` });
}

async function submitCreate() {
  const name = createDraft.value.name?.trim().replace(/\s+/g, " ") ?? "";
  if (name.length < 2) {
    createError.value = "小区名称至少需要 2 个字符";
    return;
  }
  loadingCreate.value = true;
  createError.value = "";
  try {
    const input: CommunityInput = {
      name,
      timezone: createDraft.value.timezone?.trim() || "Asia/Shanghai",
    };
    const created = await createCommunity(input);
    const refreshed = await listAvailableScopes();
    scopes.value = refreshed;
    const createdScope = refreshed.find((scope) => scope.community_id === created.community_id);
    if (!createdScope) throw new Error("小区已创建，但访问范围尚未生效，请稍后重试");
    await switchScope(createdScope);
  } catch (error) {
    createError.value = error instanceof ApiClientError ? error.message : error instanceof Error ? error.message : "小区创建失败，请重试";
  } finally {
    loadingCreate.value = false;
  }
}
</script>

<template>
  <view v-if="props.visible" class="scope-context" :class="{ 'scope-context--icon-only': props.hideContextText }">
    <button class="scope-context__trigger" data-testid="scope-context-trigger" aria-label="切换工作小区" @click="openPanel">
      <view v-if="!props.hideContextText" class="scope-context__copy">
        <text class="scope-context__label">当前小区</text>
        <text class="scope-context__value">{{ activeLabel }}</text>
      </view>
      <AppIcon name="caret-down" tone="muted" :size="18" decorative />
    </button>

    <view v-if="open" class="scope-drawer" data-testid="scope-drawer">
      <view class="scope-drawer__backdrop" @click="closePanel" />
      <view class="scope-drawer__sheet">
        <view class="scope-drawer__handle" />
        <view class="scope-drawer__header">
          <view>
            <text class="scope-drawer__title">切换工作小区</text>
            <text class="scope-drawer__subtitle">切换后保留当前业务模块</text>
          </view>
          <view
            class="scope-drawer__close"
            role="button"
            aria-label="关闭小区切换"
            data-testid="scope-drawer-close"
            @click="closePanel"
          >
            <AppIcon name="x-circle" tone="muted" :size="22" decorative />
          </view>
        </view>

        <view class="scope-search">
          <AppIcon name="magnifying-glass" tone="muted" :size="18" decorative />
          <input v-model="query" class="scope-search__input" placeholder="搜索物业或小区" confirm-type="search" />
        </view>

        <view v-if="loading" class="scope-drawer__state">正在读取可用小区…</view>
        <view v-else-if="errorMessage" class="scope-drawer__state scope-drawer__state--error">{{ errorMessage }}</view>
        <scroll-view v-else class="scope-drawer__list" scroll-y>
          <view v-if="recentOptions.length" class="scope-group scope-group--recent">
            <view class="scope-group__heading">
              <text class="scope-group__name">最近使用</text>
              <text class="scope-group__count">{{ recentOptions.length }} 个</text>
            </view>
            <button v-for="scope in recentOptions" :key="`recent-${scopeKey(scope)}`" class="scope-option" :class="{ 'scope-option--active': scope.community_id === scopeStore.communityId }" :disabled="Boolean(switchingKey)" @click="switchScope(scope)">
              <view class="scope-option__copy">
                <text class="scope-option__name">{{ scope.community_name }}</text>
                <text class="scope-option__meta">{{ scope.tenant_name }} · {{ scopeRoleLabel(scope.role_codes) }}</text>
              </view>
              <text v-if="scope.community_id === scopeStore.communityId" class="scope-option__active">当前</text>
              <AppIcon v-else name="arrow-right" tone="muted" :size="18" decorative />
            </button>
          </view>
          <view v-for="group in groupedScopes" :key="group.tenantId" class="scope-group">
            <view class="scope-group__heading">
              <text class="scope-group__name">{{ group.tenantName }}</text>
              <text class="scope-group__count">{{ group.scopes.length }} 个小区</text>
            </view>
            <button v-for="scope in group.scopes" :key="scopeKey(scope)" class="scope-option" :class="{ 'scope-option--active': scope.community_id === scopeStore.communityId }" :disabled="Boolean(switchingKey)" @click="switchScope(scope)">
              <view class="scope-option__copy">
                <text class="scope-option__name">{{ scope.community_name }}</text>
                <text class="scope-option__meta">{{ scopeRoleLabel(scope.role_codes) }} · {{ scope.permissions.includes('community.manage') ? '可管理小区' : '业务范围已授权' }}</text>
              </view>
              <text v-if="scope.community_id === scopeStore.communityId" class="scope-option__active">当前</text>
              <text v-else-if="switchingKey === scopeKey(scope)" class="scope-option__active">切换中</text>
              <AppIcon v-else name="arrow-right" tone="muted" :size="18" decorative />
            </button>
          </view>
          <view v-if="!groupedScopes.length" class="scope-drawer__empty">没有匹配的小区</view>
        </scroll-view>

        <view class="scope-drawer__footer">
          <button v-if="canManageCommunities" class="scope-create-link" data-testid="scope-create" @click="openCreate">
            <AppIcon name="plus" tone="primary" :size="18" decorative />
            <text>新增小区</text>
          </button>
          <button v-if="canManageCommunities && scopeStore.communityId" class="scope-create-link" data-testid="scope-profile" @click="openCommunityProfile">
            <AppIcon name="edit" tone="primary" :size="18" decorative />
            <text>小区资料与商标</text>
          </button>
          <text v-else class="scope-drawer__permission-note">小区新增与管理由物业管理员负责</text>
        </view>

        <view v-if="createOpen" class="scope-create" data-testid="scope-create-form">
          <view class="scope-create__heading">
            <view>
              <text class="scope-create__title">快速新增小区</text>
              <text class="scope-create__caption">先创建工作区，楼栋和户号可稍后配置</text>
            </view>
            <view
              class="scope-drawer__close"
              role="button"
              aria-label="关闭新增小区"
              data-testid="scope-create-close"
              @click="createOpen = false"
            >
              <AppIcon name="x-circle" tone="muted" :size="18" decorative />
            </view>
          </view>
          <AppFormField v-model="createDraft.name" label="小区名称" placeholder="例如：晨光花园二期" :maxlength="100" :disabled="loadingCreate" />
          <text v-if="createError" class="scope-create__error">{{ createError }}</text>
          <AppButton :loading="loadingCreate" :disabled="loadingCreate" @click="submitCreate">创建并进入</AppButton>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.scope-context { position: relative; margin-bottom: $spacing-2; }
.scope-context--icon-only { display: flex; justify-content: flex-end; }
.scope-context--icon-only .scope-context__trigger { width: 96rpx; padding-right: 0; padding-left: 0; justify-content: center; }
.scope-context__trigger { display: flex; width: 100%; min-height: $touch-min; margin: 0; padding: $spacing-1 $spacing-1-5; align-items: center; justify-content: space-between; gap: $spacing-2; color: $color-text-primary; text-align: left; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; }
.scope-context__trigger::after, .scope-drawer__close::after, .scope-create-link::after { border: 0; }
.scope-context__copy { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: 2rpx; }
.scope-context__label { color: $color-text-muted; font-size: $font-caption; line-height: 32rpx; }
.scope-context__value { overflow: hidden; font-size: $font-small; font-weight: 700; line-height: 36rpx; text-overflow: ellipsis; white-space: nowrap; }
.scope-drawer { position: fixed; z-index: 100; inset: 0; }
.scope-drawer__backdrop { position: absolute; inset: 0; background: rgba(20, 33, 61, 0.36); }
.scope-drawer__sheet { position: absolute; right: 0; bottom: 0; left: 0; display: flex; max-height: 70vh; max-height: 70dvh; padding: $spacing-1-5 $spacing-2 calc($spacing-2 + constant(safe-area-inset-bottom)); padding: $spacing-1-5 $spacing-2 calc($spacing-2 + env(safe-area-inset-bottom)); overflow: hidden; flex-direction: column; background: $color-background; border-radius: $radius-xl $radius-xl 0 0; box-shadow: 0 -16rpx 48rpx rgba(20, 33, 61, 0.18); }
.scope-drawer__handle { width: 72rpx; height: 8rpx; margin: 0 auto $spacing-2; background: $color-border; border-radius: $radius-pill; }
.scope-drawer__header, .scope-create__heading { display: flex; align-items: flex-start; justify-content: space-between; gap: $spacing-2; }
.scope-drawer__title, .scope-create__title { display: block; font-size: $font-title-small; font-weight: 750; line-height: 44rpx; }
.scope-drawer__subtitle, .scope-create__caption { display: block; margin-top: 4rpx; color: $color-text-secondary; font-size: $font-caption; line-height: 32rpx; }
.scope-drawer__close { display: flex; width: $touch-min; min-width: $touch-min; height: $touch-min; min-height: $touch-min; margin: -$spacing-half (-$spacing-half) 0 0; align-items: center; justify-content: center; }
.scope-search { display: flex; height: $control-height; margin-top: $spacing-2; padding: 0 $spacing-1-5; align-items: center; gap: $spacing-1; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-control; }
.scope-search__input { min-width: 0; flex: 1; height: 100%; color: $color-text-primary; font-size: $font-small; }
.scope-drawer__list { min-height: 0; max-height: none; margin-top: $spacing-1-5; flex: 1; overflow-y: auto; }
.scope-group + .scope-group { margin-top: $spacing-2; }
.scope-group__heading { display: flex; min-height: 36rpx; align-items: center; justify-content: space-between; }
.scope-group__name { color: $color-text-secondary; font-size: $font-caption; font-weight: 700; }
.scope-group__count { color: $color-text-muted; font-size: $font-caption; }
.scope-option { display: flex; width: 100%; min-height: $touch-min; margin-top: $spacing-half; padding: $spacing-1 $spacing-1-5; align-items: center; justify-content: space-between; gap: $spacing-1; color: $color-text-primary; text-align: left; background: $color-surface; border: 2rpx solid transparent; border-radius: $radius-control; }
.scope-option::after { border: 0; }
.scope-option--active { background: $color-primary-soft; border-color: $color-primary-border; }
.scope-option__copy { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: 2rpx; }
.scope-option__name { overflow: hidden; font-size: $font-small; font-weight: 700; line-height: 34rpx; text-overflow: ellipsis; white-space: nowrap; }
.scope-option__meta { overflow: hidden; color: $color-text-muted; font-size: 20rpx; line-height: 30rpx; text-overflow: ellipsis; white-space: nowrap; }
.scope-option__active { flex: 0 0 auto; color: $color-primary-text; font-size: $font-caption; font-weight: 700; }
.scope-drawer__state, .scope-drawer__empty { padding: $spacing-4 0; color: $color-text-muted; font-size: $font-small; text-align: center; }
.scope-drawer__state--error, .scope-create__error { color: $color-error; }
.scope-drawer__footer { margin-top: $spacing-1-5; padding-top: $spacing-1-5; border-top: 2rpx solid $color-border-subtle; }
.scope-create-link { display: inline-flex; min-height: $touch-min; margin: 0; padding: 0; align-items: center; gap: $spacing-1; color: $color-primary-text; font-size: $font-small; font-weight: 700; background: transparent; border: 0; }
.scope-drawer__permission-note { color: $color-text-muted; font-size: $font-caption; }
.scope-create { display: flex; margin-top: $spacing-2; padding-top: $spacing-2; flex-direction: column; gap: $spacing-1-5; border-top: 2rpx solid $color-border; }
.scope-create__error { font-size: $font-caption; line-height: 32rpx; }
@media (prefers-reduced-motion: reduce) { .scope-drawer__sheet { transition: none; } }
@media (min-width: 960px) {
  .scope-drawer__sheet {
    right: auto;
    left: 50%;
    width: min(960px, calc(100% - 64px));
    transform: translateX(-50%);
    border-radius: $radius-xl $radius-xl 0 0;
  }
}
</style>
