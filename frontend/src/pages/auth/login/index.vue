<script setup lang="ts">
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
// #ifdef H5
import DevelopmentLoginPanel from "@/pages/auth/login/DevelopmentLoginPanel.vue";
// #endif
import { createPrivacyConsentDraft } from "@/auth/consent";
import AppButton from "@/components/base/AppButton.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import { appVersionLabel } from "@/config/app-info";
import { appConfig } from "@/config/env";
import {
  canStartWechatLogin,
  getLoginBlockedMessage,
  getPostLoginNavigation,
} from "@/pages/auth/login/model";
import { login } from "@/services/auth";
import {
  bindAvailableScope,
  bindLastUsedScope,
  listAvailableScopes,
  type AvailableScope,
} from "@/services/scopes";
import { rememberScope } from "@/services/scope-preferences";
import {
  getWechatLoginCapability,
  isDevelopmentLoginAvailable,
  requestWechatLoginCode,
} from "@/services/wechat";
import { getNativeNavigationStyle } from "@/services/navigation-layout";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";
import { runtimeTokens } from "@/styles/tokens";

const nativeNavigationStyle = getNativeNavigationStyle();

const privacyConsented = ref(false);
const submitting = ref(false);
const loginError = ref("");
const previewEnabled = computed(() => appConfig.previewEnabled);
const guestBrowseEnabled = computed(() => appConfig.guestBrowseEnabled);
const wechatCapability = computed(() => getWechatLoginCapability());
const developmentLoginReady = isDevelopmentLoginAvailable();
const authenticationAvailable = computed(
  () => wechatCapability.value.available || developmentLoginReady,
);
const loginDisabled = computed(
  () =>
    !wechatCapability.value.available ||
    !privacyConsented.value ||
    submitting.value,
);
const loginButtonLabel = computed(() => {
  if (submitting.value) return "登录中…";
  if (loginError.value) return "重新尝试";
  return "通过微信登录";
});
const sessionStore = useSessionStore();
const scopeStore = useScopeStore();
const developmentPreviewPermissions = [
  "building.read",
  "building.write",
  "building.delete",
  "room_feature.read",
  "room_feature.write",
  "room_feature.statistics",
  "parking.read",
  "parking.write",
  "parking.delete",
  "shop.read",
  "shop.write",
  "shop.delete",
  "statistics.read",
  "export.execute",
  "utility_fee.write",
  "member.manage",
  "property_fee.record",
  "shop_fee.record",
];

type ConsentChangeEvent = {
  detail: {
    value: string[];
  };
};

function onConsentChange(event: ConsentChangeEvent) {
  privacyConsented.value = event.detail.value.includes("agreed");
  if (privacyConsented.value) loginError.value = "";
}

async function completeLogin(code: string) {
  loginError.value = "";
  submitting.value = true;
  try {
    const result = await login(
      code,
      createPrivacyConsentDraft(),
      sessionStore,
      scopeStore,
    );
    let restoredLastScope = false;
    try {
      restoredLastScope = Boolean(
        await bindLastUsedScope(sessionStore.userId, scopeStore),
      );
    } catch {
      // 登录会话已经成功；作用域列表失败时仍进入可恢复的选择页。
    }
    if (restoredLastScope) {
      uni.showToast({ title: "已恢复上次工作小区", icon: "none" });
      uni.switchTab({ url: "/pages/building/index" });
      return;
    }
    let availableScopes: AvailableScope[] | null = null;
    try {
      availableScopes = await listAvailableScopes();
    } catch {
      // 登录会话已经成功；作用域列表失败时进入工作台，由页面显示可恢复状态。
    }
    const firstScope = availableScopes?.[0];
    if (firstScope) {
      try {
        await bindAvailableScope(firstScope, scopeStore);
        rememberScope(sessionStore.userId, firstScope);
        uni.showToast({ title: `已进入${firstScope.community_name}`, icon: "none" });
        uni.switchTab({ url: "/pages/building/index" });
        return;
      } catch {
        // 作用域绑定失败时保留选择页，让用户重新选择可用小区。
      }
    }
    if (availableScopes?.length === 0) {
      if (result.user.requires_onboarding) {
        uni.showToast({ title: "登录成功，请先创建物业组织", icon: "none" });
        uni.reLaunch({ url: "/pages/onboarding/index" });
        return;
      }
      uni.showToast({ title: "登录成功，请创建第一个小区", icon: "none" });
      uni.reLaunch({ url: "/pages/building/index" });
      return;
    }
    const navigation = getPostLoginNavigation(
      result.user.requires_onboarding,
      availableScopes === null ? null : availableScopes.length > 0,
    );
    uni.showToast({
      title:
        navigation.url === "/pages/building/index"
          ? "登录成功，请创建第一个小区"
          : "登录成功，请选择当前小区",
      icon: "none",
    });
    uni.reLaunch({ url: navigation.url });
  } catch (error) {
    loginError.value =
      error instanceof ApiClientError
        ? error.message
        : error instanceof Error
          ? error.message
          : "登录请求未完成，请稍后重试";
    uni.showToast({ title: loginError.value, icon: "none" });
  } finally {
    submitting.value = false;
  }
}

async function startWechatLogin() {
  const state = {
    capabilityAvailable: wechatCapability.value.available,
    privacyConsented: privacyConsented.value,
    submitting: submitting.value,
  };
  const blockedMessage = getLoginBlockedMessage(state);
  if (!canStartWechatLogin(state)) {
    if (blockedMessage) uni.showToast({ title: blockedMessage, icon: "none" });
    return;
  }

  try {
    const code = await requestWechatLoginCode();
    await completeLogin(code);
  } catch (error) {
    loginError.value =
      error instanceof ApiClientError
        ? error.message
        : error instanceof Error
          ? error.message
          : "微信登录请求未完成，请稍后重试";
    uni.showToast({ title: loginError.value, icon: "none" });
  }
}

async function startDevelopmentLogin(code: string) {
  const state = {
    capabilityAvailable: developmentLoginReady,
    privacyConsented: privacyConsented.value,
    submitting: submitting.value,
  };
  const blockedMessage = getLoginBlockedMessage(state);
  if (!canStartWechatLogin(state)) {
    if (blockedMessage) uni.showToast({ title: blockedMessage, icon: "none" });
    return;
  }
  await completeLogin(code);
}

async function openDevelopmentPreview() {
  if (!previewEnabled.value) return;
  const businessDate = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
  sessionStore.enableDevelopmentPreview();
  scopeStore.setScope(
    "00000000-0000-4000-8000-000000000001",
    "00000000-0000-4000-8000-000000000002",
    {
      tenantName: "功能预览物业",
      communityName: "演示小区",
      businessTimezone: "Asia/Shanghai",
      businessDate,
      businessYear: Number(businessDate.slice(0, 4)),
      roleCodes: ["OWNER"],
      permissions: developmentPreviewPermissions,
    },
  );
  uni.switchTab({ url: "/pages/building/index" });
}

function openPrivacyPolicy() {
  uni.navigateTo({ url: "/pages/auth/privacy/index" });
}

/** 取消登录：回到首页以游客身份继续浏览，不强制登录。 */
function cancelLogin() {
  const pages = getCurrentPages();
  if (pages.length > 1) {
    uni.navigateBack();
    return;
  }
  uni.switchTab({ url: "/pages/building/index" });
}

function openServiceTerms() {
  uni.navigateTo({ url: "/pages/auth/terms/index" });
}
</script>

<template>
  <view class="login-page" :style="nativeNavigationStyle">
    <!-- 登录页顶部保留返回入口：微信审核要求登录环节必须可取消或返回。 -->
    <view class="login-topbar">
      <view
        class="login-topbar__back"
        role="button"
        aria-label="返回"
        data-testid="login-back"
        @click="cancelLogin"
      >
        <text class="login-topbar__arrow">‹</text>
        <text class="login-topbar__text">返回</text>
      </view>
    </view>
    <view class="login-layout">
      <view class="brand-panel">
        <view class="brand-decor" aria-hidden="true">
          <view class="brand-bubble brand-bubble--1" />
          <view class="brand-bubble brand-bubble--2" />
          <view class="brand-bubble brand-bubble--3" />
          <view class="brand-bubble brand-bubble--4" />
          <view class="brand-bubble brand-bubble--5" />
        </view>
        <view class="brand-mark" aria-hidden="true">🏘️</view>
        <text class="brand-name">物业管理助手</text>
        <text class="brand-title">确认后继续使用小区管家</text>
        <view class="brand-capabilities" aria-label="产品能力">
          <text>楼栋与房屋</text>
          <text>人员与车辆</text>
          <text>费用与经营</text>
        </view>
        <text class="brand-trust">
          为物业企业提供统一、可信、可追溯的协作入口
        </text>
      </view>

      <view class="auth-column">
        <view class="auth-panel">
          <view class="auth-heading">
            <text class="auth-title">
              {{ loginError ? "重新登录" : "确认登录" }}
            </text>
          </view>

          <AppNotice
            v-if="loginError"
            class="capability-notice"
            tone="error"
            title="登录未完成"
            :description="loginError"
          />
          <AppNotice
            v-else-if="!developmentLoginReady && !wechatCapability.available"
            class="capability-notice"
            :tone="previewEnabled ? 'warning' : 'info'"
            :title="wechatCapability.title"
            :description="wechatCapability.description"
          />

          <checkbox-group
            v-if="authenticationAvailable"
            class="consent"
            @change="onConsentChange"
          >
            <label class="consent-label">
              <checkbox value="agreed" :color="runtimeTokens.colorPrimary" />
              <view class="consent-copy">
                <text>我已阅读并同意</text>
                <text class="legal-link" @click.stop="openPrivacyPolicy">
                  隐私协议
                </text>
                <text>与</text>
                <text class="legal-link" @click.stop="openServiceTerms">
                  用户服务协议
                </text>
              </view>
            </label>
          </checkbox-group>

          <!-- #ifdef H5 -->
          <DevelopmentLoginPanel
            v-if="developmentLoginReady"
            :submitting="submitting"
            :disabled="!privacyConsented || submitting"
            @submit="startDevelopmentLogin"
          />
          <!-- #endif -->

          <AppButton
            v-if="
              previewEnabled &&
              !wechatCapability.available &&
              !developmentLoginReady
            "
            class="primary-action"
            @click="openDevelopmentPreview"
          >
            进入功能预览
          </AppButton>

          <AppButton
            v-if="!developmentLoginReady"
            class="wechat-action"
            :class="{
              'wechat-action--secondary':
                previewEnabled && !wechatCapability.available,
            }"
            :variant="
              previewEnabled && !wechatCapability.available
                ? 'secondary'
                : 'primary'
            "
            :loading="submitting"
            :disabled="loginDisabled"
            @click="startWechatLogin"
          >
            {{ loginButtonLabel }}
          </AppButton>

          <text
            v-if="
              previewEnabled &&
              (wechatCapability.available || developmentLoginReady)
            "
            class="preview-link"
            role="button"
            @click="openDevelopmentPreview"
          >进入功能预览</text>

          <text
            v-if="previewEnabled && !developmentLoginReady"
            class="auth-boundary"
          >
            功能预览使用本地演示数据，不会创建正式账号。
          </text>

          <AppButton
            v-if="guestBrowseEnabled"
            class="guest-action"
            variant="secondary"
            data-testid="login-skip"
            @click="cancelLogin"
          >
            暂不登录，先浏览功能
          </AppButton>

          <text class="app-version">版本 {{ appVersionLabel }}</text>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.login-page {
  min-height: 100vh;
  min-height: 100dvh;
  padding-top: var(--native-navigation-top, #{$spacing-half});
  background: $color-background;
}

/* 登录页返回入口：命中区 88rpx，视觉保持轻量 */
.login-topbar {
  display: flex;
  padding: 0 $spacing-2;
  align-items: center;
}

.login-topbar__back {
  display: flex;
  min-width: 88rpx;
  min-height: 88rpx;
  align-items: center;
  gap: 4rpx;
  color: $color-text-secondary;
}

.login-topbar__arrow {
  font-size: 40rpx;
  line-height: 1;
}

.login-topbar__text {
  font-size: $font-caption;
}

.login-layout {
  display: flex;
  min-height: 100vh;
  min-height: 100dvh;
  flex-direction: column;
}

.brand-panel {
  display: flex;
  padding: $spacing-4 $spacing-3 $spacing-3;
  flex-direction: column;
  color: $color-text-primary;
}

.brand-heading {
  display: flex;
  align-items: center;
  gap: $spacing-1-5;
}

// v2.1.0 二改：00-login 规格 —— 居中 72px 圆形图标 + 左对齐标题
.brand-mark {
  display: flex;
  width: 144rpx;
  height: 144rpx;
  flex: 0 0 144rpx;
  margin: $spacing-4 auto $spacing-3;
  align-items: center;
  justify-content: center;
  font-size: 64rpx;
  line-height: 1;
  background: $color-primary-soft;
  border: 2rpx solid $color-border;
  border-radius: 40rpx;
}

.brand-name {
  display: block;
  font-size: 48rpx;
  font-weight: 800;
  line-height: 1.3;
  letter-spacing: -1rpx;
}

.brand-title {
  margin-top: $spacing-1;
  font-size: 28rpx;
  font-weight: 400;
  line-height: 1.4;
  color: $color-text-muted;
}

.brand-decor {
  position: absolute;
  inset: 0;
  overflow: hidden;
  pointer-events: none;
}

.brand-bubble {
  position: absolute;
  border-radius: 50%;
  background: rgba(234, 88, 12, 0.12);
}

.brand-bubble--1 {
  top: 64rpx;
  left: -40rpx;
  width: 112rpx;
  height: 112rpx;
}

.brand-bubble--2 {
  top: 176rpx;
  right: -24rpx;
  width: 160rpx;
  height: 160rpx;
}

.brand-bubble--3 {
  top: 336rpx;
  left: -64rpx;
  width: 72rpx;
  height: 72rpx;
}

.brand-bubble--4 {
  right: 88rpx;
  bottom: 120rpx;
  width: 48rpx;
  height: 48rpx;
}

.brand-bubble--5 {
  bottom: 320rpx;
  left: 48rpx;
  width: 88rpx;
  height: 88rpx;
}

.brand-capabilities,
.brand-trust {
  display: none;
}

.auth-column {
  display: flex;
  padding: 0 $spacing-3 calc($spacing-5 + constant(safe-area-inset-bottom));
  padding: 0 $spacing-3 calc($spacing-5 + env(safe-area-inset-bottom));
  flex: 1;
  align-items: center;
  justify-content: center;
}

.auth-panel {
  display: flex;
  width: 100%;
  min-height: 100%;
  padding: $spacing-3;
  flex-direction: column;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-lg;
  box-shadow: $shadow-card;
}

.auth-heading {
  display: flex;
  flex-direction: column;
  gap: $spacing-1;
}

.auth-title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 700;
  line-height: 48rpx;
}

.auth-boundary {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
}

.capability-notice {
  margin-top: $spacing-3;
}

.consent {
  margin-top: $spacing-2;
}

.consent-label {
  display: flex;
  min-height: $touch-min;
  align-items: center;
  gap: $spacing-1;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
}

.consent-copy {
  min-width: 0;
  flex: 1;
}

.legal-link {
  margin: 0 $spacing-half;
  color: $color-primary-text;
  font-weight: 600;
}

.primary-action,
.wechat-action {
  margin-top: auto;
}

.guest-action {
  margin-top: $spacing-1;
}

.wechat-action--secondary,
.preview-action {
  margin-top: $spacing-1;
}

.preview-link {
  display: block;
  margin-top: $spacing-1;
  padding: 8rpx 0;
  color: $color-primary-text;
  font-size: $font-small;
  font-weight: 700;
  line-height: 44rpx;
  text-align: center;

  &::after {
    content: " ›";
  }
}

.auth-boundary {
  margin-top: $spacing-2;
  padding-top: $spacing-2;
  border-top: 2rpx solid $color-border;
}

// v2.1.0 二改：版本页脚（00-login 规格 11px/400 #c9c3be）
.app-version {
  display: block;
  margin-top: $spacing-2;
  color: $color-text-faint;
  font-size: $font-caption;
  line-height: 36rpx;
  text-align: center;
}

// v2.1.0 二改：协议勾选框 18px（36rpx）
.consent-label :deep(.uni-checkbox-input) {
  width: 36rpx;
  height: 36rpx;
  border-radius: 10rpx;
}

@media (max-width: 360px) {
  .brand-panel,
  .auth-column {
    padding-right: $spacing-2;
    padding-left: $spacing-2;
  }

  .brand-panel {
    padding-top: $spacing-3;
  }

  .auth-panel {
    padding: $spacing-2;
  }
}

@media (min-width: 960px) {
  .login-layout {
    flex-direction: row;
  }

  .brand-panel,
  .auth-column {
    width: 50%;
    min-height: 100vh;
    min-height: 100dvh;
  }

  .brand-panel {
    padding: 80px clamp(48px, 7vw, 104px);
    justify-content: center;
    color: $color-text-inverse;
    background: $color-primary-strong;
  }

  .brand-mark {
    color: $color-primary-text;
    background: $color-surface;
  }

  .brand-name {
    color: $color-text-inverse;
  }

  .brand-title {
    max-width: 560px;
    margin-top: 48rpx;
    font-size: 42px;
    line-height: 1.28;
    color: rgba(255, 255, 255, 0.72);
  }

  .brand-capabilities {
    display: flex;
    margin-top: 64px;
    gap: 28px;
    color: rgba(255, 255, 255, 0.84);
    font-size: 14px;
  }

  .brand-trust {
    display: block;
    margin-top: 18px;
    color: rgba(255, 255, 255, 0.6);
    font-size: 13px;
  }

  .auth-column {
    padding: 72px clamp(48px, 8vw, 120px);
    align-items: center;
    justify-content: center;
  }

  .auth-panel {
    max-width: 456px;
    padding: 40px;
  }
}

</style>
