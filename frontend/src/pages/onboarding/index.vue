<script setup lang="ts">
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  type OnboardingMode,
  validateCreatePropertyDraft,
  validateJoinPropertyDraft,
} from "@/pages/onboarding/model";
import { acceptInvitation } from "@/services/invitations";
import { createWorkspace } from "@/services/workspaces";
import { useScopeStore } from "@/stores/scope";

useProtectedPage({ requiresScope: false });

const mode = ref<OnboardingMode>("create");
const tenantName = ref("");
const communityName = ref("");
const invitationCode = ref("");
const createSubmitting = ref(false);
const joinSubmitting = ref(false);
const createError = ref("");
const joinError = ref("");
const createPermissionDenied = ref(false);
const joinPermissionDenied = ref(false);
const scopeStore = useScopeStore();

const modeTitle = computed(() =>
  mode.value === "create" ? "创建物业组织" : "加入已有物业",
);
const currentError = computed(() =>
  mode.value === "create" ? createError.value : joinError.value,
);
const permissionDenied = computed(() =>
  mode.value === "create"
    ? createPermissionDenied.value
    : joinPermissionDenied.value,
);
const submitting = computed(() =>
  mode.value === "create" ? createSubmitting.value : joinSubmitting.value,
);

function selectMode(nextMode: OnboardingMode) {
  mode.value = nextMode;
  createError.value = "";
  joinError.value = "";
  createPermissionDenied.value = false;
  joinPermissionDenied.value = false;
}

function goBack() {
  // 设计稿「上一步」：第 1 步已在进入时自动完成，回退到登录入口。
  const pages = getCurrentPages();
  if (pages.length > 1) {
    uni.navigateBack();
    return;
  }
  uni.reLaunch({ url: "/pages/auth/login/index" });
}

async function submitCreateDraft() {
  if (createSubmitting.value) {
    return;
  }
  createError.value = "";
  createPermissionDenied.value = false;
  const result = validateCreatePropertyDraft({
    tenantName: tenantName.value,
    communityName: communityName.value,
  });
  if (!result.ok) {
    uni.showToast({ title: result.message, icon: "none" });
    return;
  }
  tenantName.value = result.value.tenantName;
  communityName.value = result.value.communityName;
  createSubmitting.value = true;
  try {
    await createWorkspace(result.value, scopeStore);
    uni.showToast({ title: "物业工作空间创建成功", icon: "success" });
    uni.switchTab({ url: "/pages/building/index" });
  } catch (error) {
    createPermissionDenied.value =
      error instanceof ApiClientError && error.statusCode === 403;
    createError.value =
      error instanceof ApiClientError
        ? error.message
        : "物业工作空间创建失败，请稍后重试";
    uni.showToast({ title: createError.value, icon: "none" });
  } finally {
    createSubmitting.value = false;
  }
}

async function submitJoinDraft() {
  if (joinSubmitting.value) {
    return;
  }
  joinError.value = "";
  joinPermissionDenied.value = false;
  const result = validateJoinPropertyDraft({
    invitationCode: invitationCode.value,
  });
  if (!result.ok) {
    uni.showToast({ title: result.message, icon: "none" });
    return;
  }
  invitationCode.value = result.value.invitationCode;
  joinSubmitting.value = true;
  try {
    await acceptInvitation(result.value.invitationCode, scopeStore);
    uni.showToast({ title: "已加入物业团队", icon: "success" });
    uni.switchTab({ url: "/pages/building/index" });
  } catch (error) {
    joinPermissionDenied.value =
      error instanceof ApiClientError && error.statusCode === 403;
    joinError.value =
      error instanceof ApiClientError
        ? error.message
        : "加入物业失败，请稍后重试";
    uni.showToast({ title: joinError.value, icon: "none" });
  } finally {
    joinSubmitting.value = false;
  }
}
</script>

<template>
  <AppPage
    title="建立你的物业工作空间"
    description="创建新物业，或使用 6 位邀请码加入团队。"
    :scope-label="scopeStore.displayCommunityName"
    :show-scope-switcher="false"
    :show-scope-context="false"
  >
    <view class="setup-steps" data-testid="setup-progress" aria-label="初始化进度">
      <view class="setup-steps__body">
        <view class="setup-step setup-step--done" aria-label="第 1 步已完成">
          <text class="setup-step__mark">✓</text>
        </view>
        <view class="setup-step setup-step--current" aria-label="第 2 步">
          <text class="setup-step__mark">2</text>
        </view>
        <view class="setup-step" aria-label="第 3 步">
          <text class="setup-step__mark">3</text>
        </view>
      </view>
      <text class="setup-steps__label">第 2 步 / 共 3 步</text>
    </view>
    <view class="mode-switch" aria-label="初始化方式">
      <button
        class="mode-switch__button"
        :class="{ 'mode-switch__button--active': mode === 'create' }"
        @click="selectMode('create')"
      >
        创建物业
      </button>
      <button
        class="mode-switch__button"
        :class="{ 'mode-switch__button--active': mode === 'join' }"
        @click="selectMode('join')"
      >
        加入物业
      </button>
    </view>

    <view class="form-section">
      <view class="form-heading">
        <text class="form-title">{{ modeTitle }}</text>
        <text class="form-caption">
          {{
            mode === "create"
              ? "创建组织并设置首个小区"
              : "使用团队提供的 6 位邀请码"
          }}
        </text>
      </view>

      <template v-if="mode === 'create'">
        <AppFormField
          v-model="tenantName"
          label="物业组织名称"
          placeholder="请输入物业组织名称"
          help="将作为团队与成员协作的组织名称"
          :maxlength="100"
          :disabled="submitting"
          required
        />
        <AppFormField
          v-model="communityName"
          label="小区名称"
          placeholder="例：幸福里社区"
          help="后续楼栋、商铺和车位都归属该小区"
          :maxlength="100"
          :disabled="submitting"
          required
        />
      </template>

      <template v-else>
        <AppFormField
          v-model="invitationCode"
          label="6 位邀请码"
          placeholder="A1B2C3"
          help="邀请码由物业团队管理员提供"
          :maxlength="6"
          :disabled="submitting"
          uppercase
        />
        <AppNotice
          tone="info"
          title="不会在本地推断权限"
          description="加入成功后的角色、小区范围和权限只使用服务端返回结果。"
        />
      </template>

      <AppNotice
        v-if="currentError"
        class="form-error"
        :tone="permissionDenied ? 'warning' : 'error'"
        :title="permissionDenied ? '无权执行此操作' : mode === 'create' ? '创建失败' : '加入失败'"
        :description="currentError"
      />

      <view class="form-actions">
        <AppButton
          class="form-actions__secondary"
          variant="secondary"
          :disabled="submitting"
          @click="goBack"
        >
          上一步
        </AppButton>
        <AppButton
          class="primary-button"
          :loading="submitting"
          :disabled="submitting"
          @click="mode === 'create' ? submitCreateDraft() : submitJoinDraft()"
        >
          <template v-if="mode === 'create'">
            {{ createSubmitting ? "创建中…" : "创建工作空间" }}
          </template>
          <template v-else>
            {{ joinSubmitting ? "加入中…" : "加入物业" }}
          </template>
        </AppButton>
      </view>
    </view>

    <template #footer>
      <text class="stage-note">
        角色、权限、邀请码状态和套餐权益只使用服务端返回结果。
      </text>
    </template>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.setup-progress { display: flex; margin-top: $spacing-2; flex-direction: column; gap: 8rpx; }
.setup-progress__track { height: 8rpx; overflow: hidden; background: $color-border-subtle; border-radius: 999rpx; }
.setup-progress__fill { height: 100%; background: $color-primary; border-radius: inherit; }
.setup-progress__label { color: $color-text-muted; font-size: $font-caption; }

// v2.1.0 二改：02-onboard 规格 —— 三步圆点指示器
.setup-steps {
  display: flex;
  margin-top: $spacing-2;
  flex-direction: column;
  gap: $spacing-1;
}

.setup-steps__body {
  display: flex;
  align-items: center;
  gap: $spacing-1;
}

.setup-step {
  display: flex;
  width: 36rpx;
  height: 36rpx;
  align-items: center;
  justify-content: center;
  background: $color-slate;
  border-radius: 50%;
}

.setup-step__mark {
  color: $color-text-secondary;
  font-size: $font-micro;
  font-weight: 700;
  line-height: 1;
}

.setup-step--done {
  background: $color-success;
}

.setup-step--done .setup-step__mark {
  color: $color-surface;
}

.setup-step--current {
  background: $color-primary;
}

.setup-step--current .setup-step__mark {
  color: $color-surface;
}

.setup-steps__label {
  color: $color-text-muted;
  font-size: $font-small;
  line-height: 36rpx;
}
// v2.1.0 二改：分段控件（SegmentedControl 规格：高 34px，选中橙底白字）
.mode-switch {
  display: grid;
  min-height: $touch-min;
  margin-top: $spacing-2;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  overflow: hidden;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-control;
}

.mode-switch__button {
  display: flex;
  min-height: $touch-min;
  margin: 0;
  padding: 0 $spacing-1-5;
  align-items: center;
  justify-content: center;
  color: $color-text-secondary;
  font-size: 26rpx;
  font-weight: 400;
  background: transparent;
  border: 0;
  border-radius: 0;
  transition:
    color $transition-fast,
    background $transition-fast;
}

.mode-switch__button--active {
  color: $color-surface;
  font-weight: 700;
  background: $color-primary;
}

.mode-switch__button::after {
  border: 0;
}

// v2.1.0 二改：底部双按钮（上一步 117px + 主按钮 200px）
.form-actions {
  display: flex;
  align-items: center;
  gap: $spacing-1-5;
}

.form-actions__secondary {
  flex: 1;
}

.primary-button {
  flex: 1.8;
}

.form-section {
  display: flex;
  margin-top: $spacing-2;
  flex-direction: column;
  gap: $spacing-3;
}

.form-heading {
  display: flex;
  flex-direction: column;
  gap: $spacing-half;
}

.form-title {
  font-size: $font-title-small;
  font-weight: 700;
  line-height: 48rpx;
}

.form-caption {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
}

.form-error {
  margin-top: -$spacing-1;
}

.primary-button {
  margin-top: -$spacing-1;
}

.stage-note {
  display: block;
  margin-top: $spacing-2;
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 36rpx;
  text-align: center;
}

@media (prefers-reduced-motion: reduce) {
  .mode-switch__button {
    transition: none;
  }
}
</style>
