<script setup lang="ts">
import { onShow } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { chooseSingleImage, type SelectedImage } from "@/api/files";
import { showOperationError } from "@/utils/feedback";
import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppPage from "@/components/base/AppPage.vue";
import AppSelectField, {
  type AppSelectOption,
} from "@/components/base/AppSelectField.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { roleNames } from "@/pages/profile/model";
import {
  downloadAvatar,
  getProfile,
  updateProfile,
  uploadAvatar,
  type ProfileData,
} from "@/services/profile";
import { listAvailableScopes, type AvailableScope } from "@/services/scopes";
import { useScopeStore } from "@/stores/scope";

useProtectedPage();

const scopeStore = useScopeStore();
const loading = ref(true);
const saving = ref(false);
const choosingAvatar = ref(false);
const uploadingAvatar = ref(false);
const previewingAvatar = ref(false);
const profile = ref<ProfileData | null>(null);
const scopes = ref<AvailableScope[]>([]);
const nickname = ref("");
const cityCode = ref("");
const defaultScopeKey = ref("");
const selectedImage = ref<SelectedImage | null>(null);
const avatarPath = ref("");
const errorMessage = ref("");
const nicknameError = ref("");
const cityCodeError = ref("");
let loadVersion = 0;

const pageState = computed(() => {
  if (loading.value) return "loading" as const;
  if (errorMessage.value && !profile.value) return "error" as const;
  return null;
});
const scopeOptions = computed<readonly AppSelectOption[]>(() => [
  { value: "", label: "不设置默认小区" },
  ...scopes.value.map((scope) => ({
    value: `${scope.tenant_id}:${scope.community_id}`,
    label: `${scope.community_name} · ${scope.tenant_name}`,
  })),
]);
const initial = computed(() => profile.value?.nickname?.trim().slice(0, 1) || "物");
const roleLabel = computed(() => roleNames(scopeStore.roleCodes));

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError
    ? error.message
    : error instanceof Error
      ? error.message
      : fallback;
}

function hydrateForm(next: ProfileData) {
  profile.value = next;
  nickname.value = next.nickname ?? "";
  cityCode.value = next.city_code ?? "";
  defaultScopeKey.value = next.default_scope
    ? `${next.default_scope.tenant_id}:${next.default_scope.community_id}`
    : "";
}

async function loadSavedAvatar(fileId: string | null, version: number) {
  if (!fileId) {
    if (version === loadVersion) avatarPath.value = "";
    return;
  }
  try {
    const nextAvatar = await downloadAvatar();
    if (version === loadVersion) avatarPath.value = nextAvatar;
  } catch {
    if (version === loadVersion) avatarPath.value = "";
  }
}

async function load() {
  const version = ++loadVersion;
  loading.value = true;
  errorMessage.value = "";
  try {
    const [nextProfile, availableScopes] = await Promise.all([
      getProfile(),
      listAvailableScopes(),
    ]);
    if (version !== loadVersion) return;
    scopes.value = availableScopes;
    hydrateForm(nextProfile);
    loading.value = false;
    await loadSavedAvatar(nextProfile.avatar_file_id, version);
  } catch (error) {
    if (version !== loadVersion) return;
    showOperationError(errorText(error, "个人资料加载失败，请重试"), "读取失败");
    loading.value = false;
  }
}

function validate(): boolean {
  nicknameError.value = "";
  cityCodeError.value = "";
  const normalizedNickname = nickname.value.trim().replace(/\s+/g, " ");
  if (normalizedNickname && normalizedNickname.length < 2) {
    nicknameError.value = "小区管家名称至少需要 2 个字符";
  }
  const normalizedCityCode = cityCode.value.trim();
  if (normalizedCityCode && !/^\d{6}$/.test(normalizedCityCode)) {
    cityCodeError.value = "城市编码应为 6 位行政区划代码";
  }
  return !nicknameError.value && !cityCodeError.value;
}

/** 取消：直接返回上一页，不提交任何改动。 */
function cancel() {
  uni.navigateBack();
}

async function save() {
  if (!profile.value || saving.value || uploadingAvatar.value || !validate()) return;
  const selectedScope = scopes.value.find(
    (scope) => `${scope.tenant_id}:${scope.community_id}` === defaultScopeKey.value,
  );
  saving.value = true;
  errorMessage.value = "";
  try {
    const updated = await updateProfile({
      version: profile.value.version,
      nickname: nickname.value.trim().replace(/\s+/g, " ") || null,
      city_code: cityCode.value.trim() || null,
      default_scope: selectedScope
        ? {
            tenant_id: selectedScope.tenant_id,
            community_id: selectedScope.community_id,
          }
        : null,
    });
    hydrateForm(updated);
    uni.showToast({ title: "个人资料已保存", icon: "success" });
  } catch (error) {
    showOperationError(errorText(error, "个人资料保存失败，请重试"), "保存失败");
  } finally {
    saving.value = false;
  }
}

async function chooseAvatar() {
  if (choosingAvatar.value || uploadingAvatar.value || saving.value) return;
  choosingAvatar.value = true;
  errorMessage.value = "";
  try {
    const image = await chooseSingleImage("未读取到 Logo 图片", "选择 Logo 失败");
    if (!image) return;
    if (image.sizeBytes > 5 * 1024 * 1024) {
      showOperationError("Logo 图片不能超过 5MB", "更换失败");
      return;
    }
    selectedImage.value = image;
    // 选好就直接上传：不再让用户按第二次「上传 Logo」
    await submitAvatar();
  } catch (error) {
    showOperationError(errorText(error, "选择 Logo 失败"), "更换失败");
  } finally {
    choosingAvatar.value = false;
  }
}

async function submitAvatar() {
  if (!selectedImage.value || !profile.value || uploadingAvatar.value || saving.value) return;
  uploadingAvatar.value = true;
  errorMessage.value = "";
  try {
    const localPath = selectedImage.value.filePath;
    const uploaded = await uploadAvatar(localPath);
    selectedImage.value = null;
    profile.value = {
      ...profile.value,
      avatar_file_id: uploaded.file_id,
      version: uploaded.profile_version,
    };
    avatarPath.value = localPath;
    uni.showToast({ title: "Logo 已更新", icon: "success" });
  } catch (error) {
    // 上传失败必须撤掉本地预览，否则用户会以为头像已经换好了
    selectedImage.value = null;
    showOperationError(errorText(error, "Logo 上传失败，请重试"), "更换失败");
  } finally {
    uploadingAvatar.value = false;
  }
}

async function previewAvatar() {
  if (!profile.value?.avatar_file_id || previewingAvatar.value) return;
  previewingAvatar.value = true;
  errorMessage.value = "";
  try {
    const filePath = avatarPath.value || (await downloadAvatar());
    await new Promise<void>((resolve, reject) => {
      uni.previewImage({
        current: filePath,
        urls: [filePath],
        success: () => resolve(),
        fail: (error) => reject(new Error(error.errMsg || "头像预览失败")),
      });
    });
  } catch (error) {
    showOperationError(errorText(error, "Logo 预览失败，请稍后重试"), "预览失败");
  } finally {
    previewingAvatar.value = false;
  }
}

onShow(load);
</script>

<template>
  <AppPage
    warm
    :show-scope-switcher="false"
    :show-scope-context="false"
    :state="pageState"
    :state-title="pageState === 'loading' ? '正在加载个人资料' : '个人资料加载失败'"
    :state-description="errorMessage || '正在核对账号和可用小区。'"
    :state-action-label="pageState === 'error' ? '重新加载' : ''"
    @state-action="load"
  >
    <view class="account-identity">
      <button
        class="account-avatar"
        :disabled="!profile?.avatar_file_id || previewingAvatar"
        aria-label="预览当前 Logo"
        data-testid="profile-avatar-preview"
        @click="previewAvatar"
      >
        <image
          v-if="selectedImage || avatarPath"
          class="account-avatar__image"
          :src="selectedImage?.filePath ?? avatarPath"
          mode="aspectFill"
          :alt="selectedImage ? '待上传 Logo 预览' : `${nickname || '微信用户'}的 Logo`"
        />
        <text v-else>{{ initial }}</text>
      </button>
      <view class="account-identity__copy">
        <text class="account-identity__name">{{ nickname || "微信用户" }}</text>
        <text class="account-identity__role">{{ roleLabel }}</text>
      </view>
      <button
        class="account-identity__action"
        :disabled="uploadingAvatar || saving"
        :loading="choosingAvatar"
        data-testid="choose-profile-avatar"
        @click="chooseAvatar"
      >{{ choosingAvatar ? "读取中…" : "更换" }}</button>
    </view>

    <section class="account-section" aria-labelledby="basic-title">
      <view class="account-section__heading">
        <text id="basic-title" class="account-section__title">名称与 Logo</text>
      </view>
      <view class="account-form">
        <AppFormField
          v-model="nickname"
          :disabled="saving || uploadingAvatar"
          label="小区管家名称"
          :error="nicknameError"
          :maxlength="80"
        />
        <AppFormField
          v-model="cityCode"
          :disabled="saving || uploadingAvatar"
          label="城市编码"
          :error="cityCodeError"
          :maxlength="6"
          input-type="number"
        />
        <AppSelectField
          v-model="defaultScopeKey"
          :disabled="saving || uploadingAvatar"
          label="默认进入的小区"
          :options="scopeOptions"
        />
      </view>
      <view class="account-form__actions">
        <AppButton variant="secondary" :block="false" :disabled="saving || uploadingAvatar" data-testid="cancel-profile" @click="cancel">
          取消
        </AppButton>
        <AppButton :block="false" :loading="saving" :disabled="uploadingAvatar" data-testid="save-profile" @click="save">
          {{ saving ? "正在保存…" : "保存资料" }}
        </AppButton>
      </view>
    </section>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;


/* 身份块改成浅色卡：和「我的」页的个人卡同一形态，橙色只留在头像与主按钮上 */
.account-identity {
  display: flex;
  min-height: 176rpx;
  padding: $spacing-2;
  align-items: center;
  gap: $spacing-2;
  color: $color-text-primary;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-card;
}

.account-avatar {
  overflow: hidden;
  display: flex;
  width: 112rpx;
  height: 112rpx;
  margin: 0;
  padding: 0;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: $color-text-inverse;
  font-size: 42rpx;
  font-weight: 750;
  background: linear-gradient(135deg, #f97316, #c2410c);
  border: 0;
  border-radius: $radius-pill;
}

.account-avatar::after {
  border: 0;
}

.account-avatar__image {
  width: 100%;
  height: 100%;
}

/* 名称与职位必须分成两行：<text> 默认行内，容器不设纵向 flex 会挤在同一行 */
.account-identity__copy {
  display: flex;
  flex: 1 1 auto;
  min-width: 0;
  flex-direction: column;
}

.account-identity__name {
  overflow: hidden;
  font-size: $font-title;
  font-weight: 800;
  line-height: 52rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.account-identity__role {
  margin-top: 2rpx;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 36rpx;
}

.account-identity__action { min-height: $touch-min; margin: 0; padding: 0 22rpx; flex: 0 0 auto; color: $color-primary-text; font-size: $font-caption; font-weight: 700; line-height: 60rpx; background: $color-primary-soft; border: 0; border-radius: $radius-pill; }
.account-identity__action::after { border: 0; }
.account-identity__action[disabled] { color: $color-text-muted; background: $color-surface-subtle; }
.account-identity :deep(.app-button--secondary) {
  color: $color-primary-text;
  background: $color-surface;
  border-color: $color-surface;
}





.account-section {
  display: flex;
  margin-top: $spacing-2;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.account-section__heading {
  display: flex;
  flex-direction: column;
  gap: $spacing-half;
}

.account-section__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 700;
  line-height: 48rpx;
}

.account-form__actions { display: flex; margin-top: $spacing-2; justify-content: flex-end; gap: $spacing-1-5; }
.account-form {
  display: flex;
  flex-direction: column;
  gap: $spacing-2;
}

@media (max-width: 480px) {
  .account-identity {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .account-identity :deep(.app-button) {
    width: 100%;
  }


}
</style>
