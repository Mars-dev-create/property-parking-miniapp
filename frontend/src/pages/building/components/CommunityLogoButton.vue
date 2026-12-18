<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from "vue";
import AppIcon from "@/components/base/AppIcon.vue";
import { chooseSingleImage } from "@/api/files";
import { ApiClientError } from "@/api/response";
import { downloadCommunityLogo, uploadCommunityLogo } from "@/services/communities";

const props = defineProps<{
  communityId: string | null;
  logoFileId?: string | null;
  editable?: boolean;
}>();

const logoPath = ref("");
const loading = ref(false);
const uploading = ref(false);
const knownLogoFileId = ref<string | null | undefined>(props.logoFileId);
let lastTapAt = 0;

async function loadLogo() {
  logoPath.value = "";
  if (!props.communityId || (props.logoFileId !== undefined && !knownLogoFileId.value)) return;
  loading.value = true;
  try {
    logoPath.value = await downloadCommunityLogo(props.communityId);
  } catch (error) {
    if (!(error instanceof ApiClientError && error.statusCode === 404)) {
      logoPath.value = "";
    }
  } finally {
    loading.value = false;
  }
}

async function chooseLogo() {
  if (!props.editable || uploading.value || !props.communityId) return;
  const selected = await chooseSingleImage("未读取到所选图片", "选择小区图标失败");
  if (!selected) return;
  uploading.value = true;
  try {
    if (selected.sizeBytes > 5 * 1024 * 1024) {
      await uni.showModal({
        title: "图片过大",
        content: "小区图标不能超过 5MB，请压缩图片后重试。",
        showCancel: false,
        confirmText: "知道了",
      });
      return;
    }
    const uploaded = await uploadCommunityLogo(props.communityId, selected.filePath);
    knownLogoFileId.value = uploaded.file_id;
    await loadLogo();
    uni.showToast({ title: "小区图标已更新", icon: "success" });
  } catch (error) {
    uni.showToast({ title: error instanceof Error ? error.message : "图标上传失败，请重试", icon: "none" });
  } finally {
    uploading.value = false;
  }
}

function handleTap() {
  const now = Date.now();
  if (now - lastTapAt <= 360) {
    lastTapAt = 0;
    void chooseLogo();
  } else {
    lastTapAt = now;
  }
}

watch(() => [props.communityId, props.logoFileId], () => {
  knownLogoFileId.value = props.logoFileId ?? null;
  void loadLogo();
}, { immediate: true });
onBeforeUnmount(() => { lastTapAt = 0; });
</script>

<template>
  <view
    class="community-logo-button"
    :class="{ 'community-logo-button--editable': editable, 'community-logo-button--loading': loading || uploading }"
    :aria-label="editable ? '当前小区图标，双击上传修改' : '当前小区图标'"
    role="img"
    @click="handleTap"
  >
    <image v-if="logoPath" class="community-logo-button__image" :src="logoPath" mode="aspectFill" alt="当前小区图标" />
    <AppIcon v-else name="buildings" tone="danger" :size="30" decorative />
    <view v-if="uploading" class="community-logo-button__loading">上传中</view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.community-logo-button { position: relative; display: flex; width: 88rpx; height: 88rpx; align-items: center; justify-content: center; overflow: hidden; border-radius: $radius-control; }
.community-logo-button--editable { cursor: pointer; }
.community-logo-button__image { width: 100%; height: 100%; }
.community-logo-button__loading { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; color: $color-text-inverse; font-size: 18rpx; background: rgb(0 0 0 / 45%); }
</style>
