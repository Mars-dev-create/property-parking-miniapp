<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import { chooseSingleImage, type SelectedImage } from "@/api/files";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  downloadCommunityLogo,
  getCommunity,
  updateCommunity,
  uploadCommunityLogo,
  type CommunityDetailData,
} from "@/services/communities";
import { useScopeStore } from "@/stores/scope";

useProtectedPage();
const scopeStore = useScopeStore();
const communityId = ref("");
const detail = ref<CommunityDetailData | null>(null);
const selectedLogo = ref<SelectedImage | null>(null);
const logoPath = ref("");
const logoLoadError = ref("");
const loading = ref(true);
const submitting = ref(false);
const errorMessage = ref("");
const successMessage = ref("");
const draft = reactive({ name: "", cityCode: "", address: "", timezone: "Asia/Shanghai" });

useProtectedPage({ onReady: load });

async function load() {
  if (!communityId.value) {
    communityId.value = scopeStore.communityId ?? "";
  }
  if (!communityId.value) {
    loading.value = false;
    errorMessage.value = "当前没有可编辑的小区";
    return;
  }
  try {
    detail.value = await getCommunity(communityId.value);
    draft.name = detail.value.name;
    draft.cityCode = detail.value.city_code ?? "";
    draft.address = detail.value.address ?? "";
    draft.timezone = detail.value.timezone;
    selectedLogo.value = null;
    logoPath.value = "";
    logoLoadError.value = "";
    if (detail.value.logo_file_id) {
      try {
        logoPath.value = await downloadCommunityLogo(communityId.value);
      } catch {
        logoLoadError.value = "商标图片暂时无法读取，可以重新上传后再试。";
      }
    }
  } catch (error) {
    errorMessage.value = error instanceof ApiClientError ? error.message : "小区资料加载失败，请稍后重试";
  } finally {
    loading.value = false;
  }
}

async function chooseLogo() {
  try {
    const selected = await chooseSingleImage("未读取到商标图片", "选择商标图片失败");
    if (selected) {
      selectedLogo.value = selected;
      logoPath.value = selected.filePath;
      logoLoadError.value = "";
    }
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "选择商标图片失败";
  }
}

async function save() {
  if (!detail.value || submitting.value) return;
  const name = draft.name.trim().replace(/\s+/g, " ");
  if (name.length < 2) {
    errorMessage.value = "小区名称至少需要 2 个字符";
    return;
  }
  submitting.value = true;
  errorMessage.value = "";
  try {
    const updated = await updateCommunity(communityId.value, {
      name,
      city_code: draft.cityCode.trim() || null,
      address: draft.address.trim() || null,
      timezone: draft.timezone.trim() || "Asia/Shanghai",
      expected_version: detail.value.version,
      reason: "更新小区资料与展示信息",
    });
    if (selectedLogo.value) {
      const uploaded = await uploadCommunityLogo(communityId.value, selectedLogo.value.filePath);
      updated.logo_file_id = uploaded.file_id;
      selectedLogo.value = null;
      logoPath.value = await downloadCommunityLogo(communityId.value);
    }
    detail.value = updated;
    scopeStore.setScope(updated.tenant_id, updated.community_id, { communityName: updated.name, businessTimezone: updated.timezone });
    successMessage.value = "小区资料已保存";
    uni.showToast({ title: "资料已保存", icon: "success" });
  } catch (error) {
    errorMessage.value = error instanceof ApiClientError ? error.message : "小区资料保存失败，请稍后重试";
  } finally {
    submitting.value = false;
  }
}

function cancel() {
  uni.navigateBack();
}

onLoad((options: { community_id?: string } = {}) => {
  communityId.value = options.community_id ?? scopeStore.communityId ?? "";
});
</script>

<template>
  <AppPage :show-scope-switcher="false" :show-scope-context="false" :state="loading ? 'loading' : errorMessage && !detail ? 'error' : null" :state-title="loading ? '正在加载小区资料' : '小区资料加载失败'" :state-description="errorMessage">
    <view class="profile-form">
      <view class="logo-card"><view v-if="logoPath" class="logo-preview"><image :src="logoPath" mode="aspectFill" /></view><view v-else class="logo-placeholder">商标</view><view class="logo-copy"><text class="logo-title">小区商标</text><text class="logo-help">建议使用清晰的 JPG 或 PNG 图片，保存后所有设备可见</text></view><AppButton variant="secondary" :block="false" @click="chooseLogo">{{ logoPath ? "更换" : "上传" }}</AppButton></view>
      <AppFormField v-model="draft.name" label="小区名称 *" :maxlength="100" :disabled="submitting" />
      <view class="field-grid"><AppFormField v-model="draft.cityCode" label="城市编码" :disabled="submitting" /><AppFormField v-model="draft.timezone" label="业务时区" :disabled="submitting" /></view>
      <label class="textarea-field"><text>地址</text><textarea v-model="draft.address" maxlength="200" placeholder="填写小区地址" :disabled="submitting" /></label>
      <AppNotice v-if="selectedLogo" tone="info" title="商标待保存" description="点击保存后会上传并绑定到当前小区。" />
      <AppNotice v-if="logoLoadError" tone="warning" title="商标读取失败" :description="logoLoadError" />
      <AppNotice v-if="errorMessage && detail" tone="error" title="保存未完成" :description="errorMessage" />
      <AppNotice v-if="successMessage" tone="success" title="操作完成" :description="successMessage" />
      <view class="actions"><AppButton variant="secondary" :disabled="submitting" @click="cancel">取消</AppButton><AppButton :loading="submitting" @click="save">保存</AppButton></view>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.profile-form { display: flex; padding-bottom: $spacing-3; flex-direction: column; gap: $spacing-2; }.logo-card { display: flex; min-height: 144rpx; padding: $spacing-1-5; align-items: center; gap: $spacing-1-5; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }.logo-preview, .logo-placeholder { display: grid; width: 96rpx; height: 96rpx; flex: 0 0 96rpx; place-items: center; overflow: hidden; color: $color-primary-text; background: $color-primary-soft; border-radius: $radius-control; }.logo-preview image { width: 100%; height: 100%; }.logo-copy { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: 4rpx; }.logo-title { color: $color-text-primary; font-size: $font-body; font-weight: 700; }.logo-help { color: $color-text-muted; font-size: $font-caption; line-height: 32rpx; }.field-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-2; }.textarea-field { display: flex; flex-direction: column; gap: $spacing-1; color: $color-text-primary; font-size: $font-small; font-weight: 650; }.textarea-field textarea { width: 100%; min-height: 160rpx; padding: $spacing-1-5; color: $color-text-primary; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-input; font-size: $font-body; }.actions { display: flex; gap: $spacing-2; }.actions :deep(.app-button) { flex: 1; }.actions :deep(.app-button--secondary) { flex: 0 0 184rpx; }@media (max-width: 420px) { .field-grid { grid-template-columns: 1fr; } }
</style>
