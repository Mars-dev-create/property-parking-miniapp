<script setup lang="ts">
import { onHide, onShareAppMessage, onShow } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import type { AppIconName } from "@/components/base/icon";
import AppPage from "@/components/base/AppPage.vue";
import { usePullDownRefresh } from "@/composables/usePullDownRefresh";
import { appVersionLabel } from "@/config/app-info";
import { appConfig } from "@/config/env";
import {
  roleNames,
} from "@/pages/profile/model";
import { ensureAuthenticationRestored, logout } from "@/services/auth";
import { getNotificationUnreadCount } from "@/services/notifications";
import { chooseSingleImage } from "@/api/files";
import { ApiClientError } from "@/api/response";
import { showOperationError } from "@/utils/feedback";
import {
  downloadAvatar,
  getProfile,
  updateProfile,
  uploadAvatar,
  type ProfileData,
} from "@/services/profile";
import {
  getCurrentSubscription,
  planPriceLabel,
  subscriptionDateLabel,
  subscriptionStatusLabel,
  type CurrentSubscription,
} from "@/services/subscriptions";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";

type SliceState = "loading" | "ready" | "error" | "empty";
type PageAccessState = "checking" | "guest" | "ready";
type StaticEntry = {
  id: string;
  title: string;
  icon: AppIconName;
  route: string;
  meta?: string;
};

const sessionStore = useSessionStore();
const scopeStore = useScopeStore();

// 微信小程序右上角转发：只分享小程序首页名片，不携带业务或个人信息。
onShareAppMessage(() => ({
  title: "物业管理助手 · 小区管家",
  path: "/pages/building/index",
}));
const pageAccessState = ref<PageAccessState>("checking");
const profileState = ref<SliceState>("loading");
const subscriptionState = ref<SliceState>("loading");
const unreadState = ref<SliceState>("loading");
const profile = ref<ProfileData | null>(null);
const subscription = ref<CurrentSubscription | null>(null);
const avatarPath = ref("");
const unreadCount = ref<number | null>(null);
const loggingOut = ref(false);
let pageVersion = 0;
let lastContext = "";

/** 账户管理只留协作相关入口：个人资料改到个人卡上直接编辑，小区切换交给各模块页顶部的小区切换器。 */
const accountEntries = computed<readonly StaticEntry[]>(() => [
  {
    id: "groups",
    title: "我的群组",
    icon: "users",
    route: "/pages/profile/groups/index",
  },
  {
    id: "members",
    title: "成员与权限",
    icon: "members",
    route: "/pages/profile/members/index",
  },
]);

const systemEntries = computed<readonly StaticEntry[]>(() => [
  {
    id: "settings",
    title: "系统设置",
    icon: "gear-six",
    route: "/pages/profile/settings/index",
  },
  {
    id: "notifications",
    title: "消息通知",
    icon: "chat-circle-text",
    route: "/pages/profile/notifications/index",
    meta: unreadState.value === "error"
      ? "待同步"
      : unreadState.value === "loading"
        ? "正在同步"
        : unreadCount.value
          ? `${unreadCount.value > 99 ? "99+" : unreadCount.value} 条未读`
          : "",
  },
  {
    id: "permissions",
    title: "权限说明",
    icon: "identification-card",
    route: "/pages/profile/permissions/index",
  },
  {
    id: "privacy",
    title: "隐私协议",
    icon: "shield-check",
    route: "/pages/auth/privacy/index",
  },
]);

const identityName = computed(() => profile.value?.nickname?.trim() || "微信用户");
const identityInitial = computed(() => identityName.value.slice(0, 1) || "物");
const identityRoles = computed(() => roleNames(scopeStore.roleCodes));
/** 套餐条的状态徽标：试用 / 生效 / 待同步，三态够用，不再造词。 */
const planBadge = computed(() => {
  if (subscriptionState.value === "error") return "待同步";
  if (subscriptionState.value === "loading") return "读取中";
  if (!subscription.value) return "未开通";
  return { trial: "试用中", active: "已开通", grace: "宽限期", cancelled: "已取消", expired: "已过期" }[
    subscription.value.status
  ] ?? "已开通";
});

/** 副标题只说"接下来会发生什么"：可购买套餐给价格与周期，试用/宽限给剩余天数与可用截止日。    状态已经由徽标表达，标题里出现过的试用天数也不在这里重复（如「30 天试用版」+「30 天试用」）。 */
const planSubline = computed(() => {
  const current = subscription.value;
  if (!current) return planStatus.value;
  if (current.plan.price.purchasable) return planPriceLabel(current.plan);
  const until = `可用至 ${subscriptionDateLabel(current.access_ends_at)}`;
  return current.remaining_days > 0 ? `剩余 ${current.remaining_days} 天 · ${until}` : until;
});

const planTitle = computed(() => subscription.value?.plan.name ?? "VIP会员");
const planStatus = computed(() =>
  subscriptionState.value === "error"
      ? "服务状态待同步"
      : subscriptionState.value === "loading"
        ? "正在读取权益"
        : subscription.value ? subscriptionStatusLabel(subscription.value.status) : "了解可用服务",
);
function openScopeSelector() {
  // 保留「我的」这一层页面栈，原生导航栏才会显示返回箭头（‹）并退回「我的」。
  // reLaunch 会清空页面栈，微信会把返回箭头换成「返回首页」的 home 图标。
  uni.navigateTo({ url: "/pages/onboarding/scopes/index" });
}

function openWechatLogin() {
  uni.navigateTo({ url: "/pages/auth/login/index" });
}

function openRoute(route: string) {
  uni.navigateTo({ url: route });
}

async function signOut() {
  if (loggingOut.value) return;
  const confirmation = await uni.showModal({
    title: "确认退出登录",
    content: "退出后将撤销当前会话并清理本机登录状态。",
    confirmText: "退出登录",
  });
  if (!confirmation.confirm) return;
  loggingOut.value = true;
  try {
    await logout(sessionStore, scopeStore);
    uni.reLaunch({ url: "/pages/auth/login/index" });
  } finally {
    loggingOut.value = false;
  }
}

async function loadProfile() {
  const version = pageVersion;
  profileState.value = "loading";
  try {
    const result = await getProfile();
    if (version !== pageVersion) return;
    profile.value = result;
    profileState.value = "ready";
    avatarPath.value = "";
    if (result.avatar_file_id) {
      try {
        const nextAvatar = await downloadAvatar();
        if (version === pageVersion) avatarPath.value = nextAvatar;
      } catch {
        if (version === pageVersion) avatarPath.value = "";
      }
    }
  } catch {
    if (version !== pageVersion) return;
    profileState.value = "error";
  }
}

async function loadSubscription() {
  const version = pageVersion;
  subscriptionState.value = "loading";
  try {
    const nextSubscription = await getCurrentSubscription();
    if (version !== pageVersion) return;
    subscription.value = nextSubscription;
    subscriptionState.value = "ready";
  } catch (error) {
    if (version !== pageVersion) return;
    const statusCode = (error as { statusCode?: number }).statusCode;
    if (statusCode === 404 || statusCode === 403) subscription.value = null;
    subscriptionState.value = statusCode === 404 ? "empty" : "error";
  }
}

async function loadUnread() {
  const version = pageVersion;
  unreadState.value = "loading";
  try {
    const result = await getNotificationUnreadCount();
    if (version !== pageVersion) return;
    unreadCount.value = result.count;
    unreadState.value = "ready";
  } catch {
    if (version !== pageVersion) return;
    unreadState.value = "error";
  }
}

async function prepareProfilePage() {
  const version = ++pageVersion;
  pageAccessState.value = "checking";
  if (!sessionStore.isAuthenticated && !sessionStore.developmentPreview) {
    await ensureAuthenticationRestored(sessionStore, scopeStore);
  }
  // 游客浏览：未登录也进入演示态，和首页保持一致，让用户能浏览完整界面。
  if (!sessionStore.isAuthenticated && appConfig.guestBrowseEnabled && !sessionStore.developmentPreview) {
    sessionStore.enableGuestBrowse();
  }
  if (version !== pageVersion) return;
  const context = `${sessionStore.userId}:${scopeStore.tenantId}:${scopeStore.communityId}`;
  if (context !== lastContext) {
    profile.value = null;
    subscription.value = null;
    avatarPath.value = "";
    unreadCount.value = null;
    lastContext = context;
  }
  if (!sessionStore.isAuthenticated && !sessionStore.developmentPreview) {
    pageAccessState.value = "guest";
    return;
  }
  pageAccessState.value = "ready";
  // 游客浏览态没有真实会话，直接给一份演示资料，避免页面停在加载/错误状态。
  if (!sessionStore.isAuthenticated) {
    profile.value = null;
    subscription.value = null;
    unreadCount.value = 0;
    profileState.value = "ready";
    subscriptionState.value = "ready";
    unreadState.value = "ready";
    return;
  }
  await Promise.all([
    loadProfile(),
    appConfig.vipEnabled ? loadSubscription() : Promise.resolve(),
    loadUnread(),
  ]);
}

const uploadingAvatar = ref(false);
const nameEditorOpen = ref(false);
const nameDraft = ref("");
const nameSaving = ref(false);
const nameError = ref("");

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError
    ? error.message
    : error instanceof Error
      ? error.message
      : fallback;
}

/** 需求：点头像直接换图。整个选图+上传过程只处理一次，连点不会重复触发。 */
async function chooseAvatar() {
  if (!sessionStore.isAuthenticated) {
    openWechatLogin();
    return;
  }
  if (uploadingAvatar.value) return;
  uploadingAvatar.value = true;
  try {
    const image = await chooseSingleImage("未读取到头像图片", "选择头像失败");
    if (!image) return;
    if (image.sizeBytes > 5 * 1024 * 1024) {
      showOperationError("头像图片不能超过 5MB", "更换失败");
      return;
    }
    const uploaded = await uploadAvatar(image.filePath);
    if (profile.value) {
      profile.value = {
        ...profile.value,
        avatar_file_id: uploaded.file_id,
        version: uploaded.profile_version,
      };
    }
    avatarPath.value = image.filePath;
    uni.showToast({ title: "头像已更新", icon: "success" });
  } catch (error) {
    showOperationError(readableError(error, "头像上传失败，请重试"), "更换失败");
  } finally {
    uploadingAvatar.value = false;
  }
}

function openNameEditor() {
  if (!sessionStore.isAuthenticated) {
    openWechatLogin();
    return;
  }
  nameDraft.value = profile.value?.nickname ?? "";
  nameError.value = "";
  nameEditorOpen.value = true;
}

function closeNameEditor() {
  if (nameSaving.value) return;
  nameEditorOpen.value = false;
}

/** 需求：点姓名（含旁边空白）直接改名字，只提交昵称，不动其它资料。 */
async function saveName() {
  if (!profile.value || nameSaving.value) return;
  const normalized = nameDraft.value.trim().replace(/\s+/g, " ");
  if (normalized && normalized.length < 2) {
    nameError.value = "名称至少需要 2 个字符";
    return;
  }
  nameSaving.value = true;
  nameError.value = "";
  try {
    const updated = await updateProfile({
      version: profile.value.version,
      nickname: normalized || null,
      city_code: profile.value.city_code,
      // 服务端 default_scope 只接受两个 UUID；带名称会被 extra=forbid 拒绝。
      default_scope: profile.value.default_scope
        ? {
            tenant_id: profile.value.default_scope.tenant_id,
            community_id: profile.value.default_scope.community_id,
          }
        : null,
    });
    profile.value = updated;
    nameEditorOpen.value = false;
    uni.showToast({ title: "名称已更新", icon: "success" });
  } catch (error) {
    nameError.value = readableError(error, "名称保存失败，请重试");
  } finally {
    nameSaving.value = false;
  }
}

onShow(() => {
  void prepareProfilePage();
});
usePullDownRefresh(prepareProfilePage);
onHide(() => { pageVersion += 1; });
</script>

<template>
  <AppPage
    v-if="pageAccessState === 'checking'"
    warm
    state="loading"
    state-title="正在恢复登录状态"
    state-description="请稍候，正在确认本机是否有可用的微信会话。"
    :show-scope-context="false"
    :show-scope-switcher="false"
  />

  <AppPage
    v-else-if="pageAccessState === 'guest'"
    warm
    :show-scope-context="false"
    :show-scope-switcher="false"
  >
    <view class="profile-guest" data-testid="profile-guest-login">
      <view class="profile-guest__mark" aria-hidden="true">
        <AppIcon name="buildings" tone="danger" :size="38" decorative />
      </view>
      <text class="profile-guest__title">登录后管理你的小区</text>
      <text class="profile-guest__description">
        楼栋、商铺、车位和账单会按你的权限安全展示。
      </text>
      <AppButton class="profile-guest__action" @click="openWechatLogin">
        微信一键登录
      </AppButton>
      <text class="profile-guest__hint">下一步确认协议后，通过微信登录</text>
    </view>
  </AppPage>

  <AppPage
    v-else
    warm
    :show-scope-context="false"
    :show-scope-switcher="false"
  >
    <template #header>
      <view class="profile-shell">
        <!-- 个人卡：橙色只留在头像与进度条上，不再整块铺色 -->
        <view class="me-card">
          <view class="me">
            <!-- 点头像直接换图，不再绕到个人资料页 -->
            <button
              class="me__avatar"
              :class="{ 'me__avatar--loading': profileState === 'loading' }"
              data-testid="profile-avatar-edit"
              aria-label="更换头像"
              :disabled="uploadingAvatar"
              @click="chooseAvatar"
            >
              <image
                v-if="avatarPath"
                class="me__avatar-image"
                :src="avatarPath"
                mode="aspectFill"
                :alt="`${identityName}的头像`"
              />
              <text v-else>{{ identityInitial }}</text>
              <view class="me__avatar-badge" aria-hidden="true">
                <AppIcon name="upload-simple" tone="inverse" :size="14" decorative />
              </view>
            </button>
            <!-- 姓名与旁边空白都可点，点了直接改名字 -->
            <button
              class="me__copy"
              data-testid="profile-name-edit"
              aria-label="修改名称"
              @click="openNameEditor"
            >
              <view class="me__title-row">
                <text class="me__name">{{ profileState === "loading" && !profile ? "正在读取资料" : identityName }}</text>
                <text v-if="identityRoles" class="me__role">{{ identityRoles }}</text>
                <!-- 图标资源里没有铅笔，edit 又被别名成齿轮；照商铺漏斗的先例用两条形状拼一支 -->
                <view class="pencil" aria-hidden="true">
                  <view class="pencil__body" />
                  <view class="pencil__tip" />
                </view>
              </view>
              <text class="me__sub">{{ scopeStore.hasActiveScope ? scopeStore.displayCommunityName : "请选择工作小区" }}</text>
            </button>
          </view>
        </view>

        <!-- 套餐条：一行说清状态、价格与入口 -->
        <button v-if="appConfig.vipEnabled" class="plan-card" data-testid="profile-vip-card" @click="openRoute('/pages/profile/subscription/index')">
          <view class="plan__row">
            <text class="plan__badge">{{ planBadge }}</text>
            <view class="plan__copy">
              <text class="plan__title">{{ planTitle }}</text>
              <text class="plan__sub">{{ planSubline }}</text>
            </view>
            <text class="plan__cta">{{ subscription ? "查看权益" : "了解开通" }}</text>
          </view>
        </button>
      </view>
    </template>

    <view class="profile-shell profile-shell--body">
      <view v-if="profileState === 'error'" class="profile-retry" data-testid="profile-error">
        <text>资料更新失败，其他功能可继续使用</text>
        <AppButton variant="secondary" :block="false" @click="loadProfile">重试资料</AppButton>
      </view>
      <view v-if="subscriptionState === 'error'" class="profile-retry" data-testid="profile-subscription-error">
        <text>套餐状态待同步，请重试刷新</text>
        <AppButton variant="secondary" :block="false" @click="loadSubscription">重试套餐</AppButton>
      </view>
      <view class="profile-section" data-testid="profile-menu-account">
        <view class="profile-menu__head">
          <text class="profile-menu__heading">账户管理</text>
          <text class="profile-menu__hint">名称、小区与成员</text>
        </view>
        <view class="profile-menu">
          <button
            v-for="entry in accountEntries"
            :key="entry.id"
            class="profile-menu__row"
            :data-testid="`profile-action-${entry.id}`"
            @click="entry.id === 'scope' ? openScopeSelector() : openRoute(entry.route)"
          >
            <AppIcon :name="entry.icon" tone="primary" :size="23" decorative />
            <text class="profile-menu__title">{{ entry.title }}</text>
            <text v-if="entry.meta" class="profile-menu__meta">{{ entry.meta }}</text>
            <AppIcon name="arrow-right" tone="muted" :size="17" decorative />
          </button>
        </view>
      </view>

      <view class="profile-section" data-testid="profile-menu-system">
        <view class="profile-menu__head">
          <text class="profile-menu__heading">设置与支持</text>
          <text class="profile-menu__hint">通知、导入与隐私</text>
        </view>
        <view class="profile-menu">
          <button
            v-for="entry in systemEntries"
            :key="entry.id"
            class="profile-menu__row"
            :data-testid="`profile-action-${entry.id}`"
            @click="openRoute(entry.route)"
          >
            <AppIcon :name="entry.icon" tone="primary" :size="23" decorative />
            <text class="profile-menu__title">{{ entry.title }}</text>
            <text v-if="entry.meta" class="profile-menu__meta">{{ entry.meta }}</text>
            <AppIcon name="arrow-right" tone="muted" :size="17" decorative />
          </button>
        </view>
      </view>
      <view v-if="unreadState === 'error'" class="profile-retry" data-testid="profile-unread-error">
        <text>未读消息暂未同步</text>
        <AppButton variant="secondary" :block="false" @click="loadUnread">重试消息</AppButton>
      </view>

      <button
        v-if="sessionStore.isAuthenticated"
        class="profile-logout"
        :disabled="loggingOut"
        data-testid="profile-logout"
        @click="signOut"
      >
        <AppIcon name="sign-out" tone="danger" :size="23" decorative />
        <text>{{ loggingOut ? "正在退出…" : "退出登录" }}</text>
      </button>
      <view v-else class="profile-guest-entry" data-testid="profile-guest-entry">
        <text class="profile-guest-entry__hint">当前为功能预览，数据为演示内容</text>
        <AppButton class="profile-guest-entry__action" @click="openWechatLogin">
          微信一键登录
        </AppButton>
      </view>
      <text class="profile-version">物业管理助手 {{ appVersionLabel }}</text>
    </view>

    <view v-if="nameEditorOpen" class="name-layer" data-testid="profile-name-sheet">
      <view class="name-layer__scrim" @click="closeNameEditor" />
      <view class="name-layer__sheet">
        <view class="name-layer__grab" />
        <view class="name-layer__header">
          <text class="name-layer__title">修改名称</text>
          <button class="name-layer__close" aria-label="关闭修改名称" @click="closeNameEditor">
            <AppIcon name="x-circle" tone="muted" :size="28" decorative />
          </button>
        </view>
        <view class="name-layer__field">
          <input
            v-model="nameDraft"
            class="name-layer__input"
            placeholder="请输入名称"
            :maxlength="40"
            :disabled="nameSaving"
            data-testid="profile-name-input"
          />
        </view>
        <text v-if="nameError" class="name-layer__error">{{ nameError }}</text>
        <view class="name-layer__actions">
          <AppButton variant="secondary" :disabled="nameSaving" @click="closeNameEditor">取消</AppButton>
          <AppButton
            :loading="nameSaving"
            :disabled="nameSaving"
            data-testid="profile-name-save"
            @click="saveName"
          >保存</AppButton>
        </view>
      </view>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.profile-shell {
  width: 100%;
  max-width: 1440rpx;
  margin: 0 auto;
}

.profile-guest {
  display: flex;
  min-height: calc(100vh - 240rpx);
  min-height: calc(100dvh - 240rpx);
  padding: $spacing-6 0 calc($spacing-6 + constant(safe-area-inset-bottom));
  padding: $spacing-6 0 calc($spacing-6 + env(safe-area-inset-bottom));
  align-items: center;
  flex-direction: column;
  justify-content: center;
  text-align: center;
}

.profile-guest__mark {
  display: grid;
  width: 128rpx;
  height: 128rpx;
  place-items: center;
  background: $color-warm-primary-soft;
  border: 2rpx solid $color-warm-primary-border;
  border-radius: $radius-card;
}

.profile-guest__title {
  margin-top: $spacing-3;
  color: $color-warm-text-primary;
  font-size: $font-title;
  font-weight: 760;
  line-height: 56rpx;
}

.profile-guest__description {
  max-width: 560rpx;
  margin-top: $spacing-1;
  color: $color-warm-text-secondary;
  font-size: $font-body;
  line-height: 44rpx;
}

.profile-guest__action {
  width: min(100%, 560rpx);
  margin-top: $spacing-4;
}

:deep(.profile-guest__action .app-button--primary) {
  color: $color-text-inverse;
  background: $color-warm-primary;
  border-color: $color-warm-primary;
}

:deep(.profile-guest__action .app-button--primary:not([disabled]):hover) {
  background: $color-warm-primary-hover;
}

.profile-guest__hint {
  margin-top: $spacing-2;
  color: $color-warm-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
}

.profile-shell--body {
  display: flex;
  padding-top: $spacing-2;
  flex-direction: column;
  gap: $spacing-2;
}

































.profile-menu {
  overflow: hidden;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

/* 按钮重置：清理旧 hero 样式时这条共享重置被连带删掉，菜单行与退出按钮都需要它，
   否则原生 button 会把标题居中、还带默认内边距 */
.profile-menu__row,
.profile-logout {
  margin: 0;
  padding: 0;
  text-align: left;
  border: 0;
  border-radius: 0;
}
.profile-menu__row::after,
.profile-logout::after {
  border: 0;
}

.profile-section { margin-top: $spacing-2; }
.profile-menu__heading {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 800;
}


.profile-retry {
  display: flex;
  padding: $spacing-1;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: $spacing-1;
  color: $color-text-secondary;
  font-size: $font-small;
  background: $color-warm-surface;
  border-radius: $radius-control;
}

.profile-menu__row {
  display: flex;
  width: 100%;
  min-height: 108rpx;
  padding: 0 $spacing-2;
  align-items: center;
  gap: $spacing-1-5;
  color: $color-text-primary;
  background: $color-surface;
  border-bottom: 2rpx solid $color-border-subtle;
  transition: background $transition-fast;
}

.profile-menu__row:last-child {
  border-bottom: 0;
}

.profile-menu__row:active,
.profile-logout:active {
  background: $color-surface-subtle;
}

.profile-menu__row--locked,
.profile-menu__row--no-permission,
.profile-menu__row--syncing {
  color: $color-text-muted;
}

.profile-menu__title {
  min-width: 0;
  flex: 1;
  color: inherit;
  font-size: $font-body-large;
  font-weight: 600;
  line-height: 42rpx;
}

.profile-menu__meta,
.profile-menu__locked {
  flex: 0 0 auto;
  color: $color-text-muted;
  font-size: $font-small;
  font-weight: 650;
}

.profile-menu__meta--vip {
  padding: 4rpx $spacing-1;
  color: $color-membership-strong;
  background: $color-membership-soft;
  border-radius: $radius-pill;
}

.profile-menu__locked {
  display: flex;
  align-items: center;
  gap: $spacing-half;
}

.profile-logout {
  display: flex;
  width: 100%;
  min-height: 104rpx;
  align-items: center;
  justify-content: center;
  gap: $spacing-1;
  color: $color-error;
  font-size: $font-body-large;
  font-weight: 700;
  background: $color-surface;
  border: 2rpx solid $color-error-border;
  border-radius: $radius-card;
}

.profile-logout[disabled] {
  opacity: 0.6;
}

.profile-guest-entry {
  display: flex;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-1;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-card;
}

.profile-guest-entry__hint {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
  text-align: center;
}

/* 铅笔：斜置的笔杆 + 三角笔尖，颜色继承 .me__copy 的次要色 */
.pencil { display: flex; width: 26rpx; height: 26rpx; flex: 0 0 auto; align-items: center; justify-content: center; flex-direction: column; color: $color-text-muted; transform: rotate(-40deg); }
.pencil__body { width: 8rpx; height: 15rpx; background: currentColor; border-radius: 1rpx; }
.pencil__tip { width: 0; height: 0; border-left: 4rpx solid transparent; border-right: 4rpx solid transparent; border-top: 7rpx solid currentColor; }

.profile-version {
  display: block;
  margin-top: $spacing-2;
  color: $color-text-faint;
  font-size: $font-micro;
  line-height: 32rpx;
  text-align: center;
}

@media (max-width: 360px) {




  .profile-menu__row {
    padding-right: $spacing-1-5;
    padding-left: $spacing-1-5;
    gap: $spacing-1;
  }
}

@media (min-width: 760px) {
  .profile-shell--body {
    padding-right: $spacing-2;
    padding-left: $spacing-2;
  }
}

@media (prefers-reduced-motion: reduce) {
}
/* ── 改版：浅色个人卡 + 套餐条 + 通栏入口 ── */
.me-card { padding: 18rpx 24rpx 20rpx; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-card; }
/* 命中区按 px 给：320px 宽时 96rpx 只有 41px，会低于 44px 触控下限 */
.me { display: flex; width: 100%; min-height: 48px; margin: 0; padding: 0; align-items: center; gap: 20rpx; background: transparent; border: 0; text-align: left; }
.me::after { border: 0; }
/* 头像现在是按钮：rpx 在 320px 屏上不足 44px，补 px 下限 */
.me__avatar { display: flex; width: 96rpx; height: 96rpx; min-width: $touch-min; min-height: $touch-min; flex: 0 0 auto; align-items: center; justify-content: center; overflow: hidden; color: #fff; font-size: 36rpx; font-weight: 800; background: linear-gradient(135deg, #f97316, #c2410c); border-radius: 50%; }
.me__avatar--loading { opacity: 0.6; }
.me__avatar-image { width: 100%; height: 100%; }
.me__copy { display: flex; min-width: 0; flex: 1 1 auto; flex-direction: column; gap: 6rpx; }
.me__title-row { display: flex; min-width: 0; align-items: center; gap: 12rpx; overflow: hidden; }
.me__title-row .me__name { min-width: 0; flex: 0 1 auto; }
.me__name { overflow: hidden; color: $color-text-primary; font-size: $font-title-small; font-weight: 800; text-overflow: ellipsis; white-space: nowrap; }
/* 头像右下角一个小上传角标，提示"这里可以换图" */
.me__avatar-badge { position: absolute; right: -4rpx; bottom: -4rpx; display: flex; width: 40rpx; height: 40rpx; align-items: center; justify-content: center; background: $color-primary; border: 4rpx solid $color-surface; border-radius: $radius-pill; }
.me__avatar { position: relative; }
/* 姓名与右侧空白整块可点，点了改名 */
.me__copy { min-height: $touch-min; margin: 0; padding: 0; align-items: flex-start; justify-content: center; text-align: left; background: transparent; border: 0; }
.me__copy::after { border: 0; }
.me__role { padding: 2rpx 14rpx; flex: 0 0 auto; color: $color-primary-text; font-size: $font-caption; font-weight: 700; background: $color-primary-soft; border-radius: $radius-pill; }
.me__sub { overflow: hidden; color: $color-text-muted; font-size: $font-caption; text-overflow: ellipsis; white-space: nowrap; }

.plan-card { display: flex; width: 100%; margin: 18rpx 0 0; padding: 18rpx 24rpx; flex-direction: column; gap: 16rpx; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-card; text-align: left; }
.plan-card::after { border: 0; }
.plan__row { display: flex; align-items: center; gap: 16rpx; }
.plan__badge { padding: 4rpx 14rpx; flex: 0 0 auto; color: $color-primary-text; font-size: $font-caption; font-weight: 800; background: $color-primary-soft; border-radius: $radius-pill; white-space: nowrap; }
.plan__copy { display: flex; min-width: 0; flex: 1 1 auto; flex-direction: column; gap: 4rpx; }
.plan__title { overflow: hidden; color: $color-text-primary; font-size: $font-body; font-weight: 800; text-overflow: ellipsis; white-space: nowrap; }
.plan__sub { overflow: hidden; color: $color-text-muted; font-size: $font-caption; text-overflow: ellipsis; white-space: nowrap; }
.plan__cta { padding: 14rpx 24rpx; flex: 0 0 auto; color: #fff; font-size: $font-small; font-weight: 700; background: $color-primary; border-radius: $radius-pill; white-space: nowrap; }


.profile-menu__head { display: flex; align-items: baseline; justify-content: space-between; gap: $spacing-1; padding: 0 4rpx 10rpx; }
.profile-menu__hint { color: $color-text-muted; font-size: $font-caption; }


/* 改名弹层：点姓名或旁边空白打开 */
.name-layer { position: fixed; z-index: 40; inset: 0; display: flex; align-items: flex-end; justify-content: center; }
.name-layer__scrim { position: absolute; inset: 0; background: rgba(43, 31, 28, 0.38); }
.name-layer__sheet { position: relative; display: flex; width: 100%; max-width: $page-max-width; padding: 0 $spacing-2 calc($spacing-2 + constant(safe-area-inset-bottom)); padding: 0 $spacing-2 calc($spacing-2 + env(safe-area-inset-bottom)); flex-direction: column; gap: $spacing-1-5; background: $color-surface; border-radius: $radius-sheet $radius-sheet 0 0; }
.name-layer__grab { width: 72rpx; height: 8rpx; margin: $spacing-2 auto $spacing-1; background: $color-border; border-radius: $radius-pill; }
.name-layer__header { display: flex; align-items: center; justify-content: space-between; gap: $spacing-2; }
.name-layer__title { color: $color-text-primary; font-size: $font-title-small; font-weight: 800; }
.name-layer__close { display: flex; width: $touch-min; height: $touch-min; margin: 0; padding: 0; align-items: center; justify-content: center; background: transparent; border: 0; border-radius: $radius-pill; }
.name-layer__close::after { border: 0; }
.name-layer__field { display: flex; min-height: $touch-min; padding: 0 $spacing-1-5; align-items: center; background: $color-surface-subtle; border: 2rpx solid $color-border; border-radius: $radius-input; }
.name-layer__input { min-width: 0; min-height: $touch-min; flex: 1; color: $color-text-primary; font-size: $font-body; }
.name-layer__error { color: $color-error; font-size: $font-caption; }
.name-layer__actions { display: grid; grid-template-columns: 1fr 1fr; gap: $spacing-1-5; }
</style>
