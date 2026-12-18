<script setup lang="ts">
import { ref } from "vue";

import { downloadFile } from "@/api/download";
import { chooseSingleAssetDocument, type SelectedDocument } from "@/api/files";
import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import {
  parkingFileContentPath,
  unbindParkingFile,
  uploadParkingFile,
} from "@/services/parking";
import type { FileBindingData } from "@/services/shops";

const props = defineProps<{
  ledgerId: string;
  spaceId: string;
  items: readonly FileBindingData[];
  editable: boolean;
}>();

const emit = defineEmits<{ refresh: []; success: [message: string] }>();
const selectedFile = ref<SelectedDocument | null>(null);
const uploadLoading = ref(false);
const openingId = ref("");
const deletingId = ref("");
const operationError = ref("");

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError
    ? error.message
    : error instanceof Error
      ? error.message
      : fallback;
}

function fileSize(sizeBytes: number): string {
  if (sizeBytes < 1024) return `${sizeBytes} B`;
  if (sizeBytes < 1024 * 1024) return `${Math.ceil(sizeBytes / 1024)} KB`;
  return `${(sizeBytes / 1024 / 1024).toFixed(1)} MB`;
}

function openDocument(filePath: string): Promise<void> {
  return new Promise((resolve, reject) => {
    uni.openDocument({
      filePath,
      showMenu: true,
      success: () => resolve(),
      fail: (error) => reject(new Error(error.errMsg || "附件打开失败")),
    });
  });
}

async function chooseFile() {
  operationError.value = "";
  try {
    selectedFile.value = await chooseSingleAssetDocument();
  } catch (error) {
    operationError.value = errorText(error, "选择附件失败");
  }
}

async function submitUpload() {
  if (!selectedFile.value || uploadLoading.value) return;
  uploadLoading.value = true;
  operationError.value = "";
  try {
    await uploadParkingFile(props.ledgerId, props.spaceId, selectedFile.value.filePath);
    selectedFile.value = null;
    emit("success", "车位附件已上传");
    emit("refresh");
  } catch (error) {
    operationError.value = errorText(error, "附件上传失败，请重试");
  } finally {
    uploadLoading.value = false;
  }
}

async function openFile(binding: FileBindingData) {
  if (openingId.value) return;
  openingId.value = binding.file.file_id;
  operationError.value = "";
  try {
    const filePath = await downloadFile({
      path: parkingFileContentPath(props.ledgerId, props.spaceId, binding.file.file_id),
    });
    if (binding.file.content_type.startsWith("image/")) {
      await new Promise<void>((resolve, reject) => {
        uni.previewImage({
          current: filePath,
          urls: [filePath],
          success: () => resolve(),
          fail: (error) => reject(new Error(error.errMsg || "附件预览失败")),
        });
      });
    } else {
      await openDocument(filePath);
    }
  } catch (error) {
    operationError.value = errorText(error, "附件打开失败，请稍后重试");
  } finally {
    openingId.value = "";
  }
}

async function deleteFile(binding: FileBindingData) {
  if (deletingId.value) return;
  deletingId.value = binding.binding_id;
  operationError.value = "";
  try {
    await unbindParkingFile(props.ledgerId, props.spaceId, binding.binding_id, {
      version: binding.version,
      reason: "车位资料已替换或失效",
    });
    emit("success", "车位附件已移除");
    emit("refresh");
  } catch (error) {
    operationError.value = errorText(error, "附件删除失败，请稍后重试");
  } finally {
    deletingId.value = "";
  }
}
</script>

<template>
  <section class="parking-files" aria-labelledby="parking-files-title">
    <view class="parking-files__heading">
      <view>
        <text id="parking-files-title" class="parking-files__title">附件档案</text>
        <text class="parking-files__summary">
          {{ items.length ? `${items.length} 份有效附件` : "产权证明、租赁协议与现场资料" }}
        </text>
      </view>
      <AppButton v-if="editable" variant="secondary" :block="false" :disabled="items.length >= 12" @click="chooseFile">
        {{ selectedFile ? "重新选择" : "选择附件" }}
      </AppButton>
    </view>

    <AppNotice tone="info" title="文件边界" description="支持 JPG、PNG 与 PDF，服务端会校验文件签名、类型、大小和当前车位权限。" />
    <view v-if="selectedFile" class="upload-ready">
      <view>
        <text class="file-row__name">{{ selectedFile.fileName }}</text>
        <text class="parking-files__summary">{{ fileSize(selectedFile.sizeBytes) }} · 上传后通过授权接口读取</text>
      </view>
      <view class="file-row__actions">
        <AppButton variant="ghost" :block="false" @click="selectedFile = null">取消</AppButton>
        <AppButton :block="false" :loading="uploadLoading" @click="submitUpload">上传附件</AppButton>
      </view>
    </view>
    <AppNotice v-if="operationError" tone="error" title="附件操作未完成" :description="operationError" />

    <view v-if="items.length" class="file-list" role="list">
      <view v-for="binding in items" :key="binding.binding_id" class="file-row" role="listitem">
        <view class="file-row__main">
          <text class="file-row__name">{{ binding.file.original_name }}</text>
          <text class="parking-files__summary">{{ fileSize(binding.file.size_bytes) }} · 已校验 · 版本 {{ binding.version }}</text>
        </view>
        <view class="file-row__actions">
          <AppButton variant="ghost" :block="false" :loading="openingId === binding.file.file_id" @click="openFile(binding)">打开</AppButton>
          <AppButton v-if="editable" variant="danger" :block="false" :loading="deletingId === binding.binding_id" @click="deleteFile(binding)">删除</AppButton>
        </view>
      </view>
    </view>
    <view v-else class="parking-files__empty">尚未上传附件。文件不会通过公开静态地址暴露。</view>
  </section>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.parking-files { display: flex; padding-top: $spacing-2; flex-direction: column; gap: $spacing-1-5; border-top: 2rpx solid $color-border; }
.parking-files__heading, .upload-ready, .file-row, .file-row__actions { display: flex; align-items: center; }
.parking-files__heading, .upload-ready, .file-row { justify-content: space-between; gap: $spacing-2; }
.parking-files__heading > view, .upload-ready > view:first-child, .file-row__main { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: $spacing-half; }
.parking-files__title, .file-row__name { color: $color-text-primary; font-size: $font-body-large; font-weight: 750; overflow-wrap: anywhere; }
.parking-files__summary, .parking-files__empty { color: $color-text-secondary; font-size: $font-small; line-height: 36rpx; }
.upload-ready { padding: $spacing-1-5; background: $color-primary-soft; border: 2rpx solid $color-primary-border; border-radius: $radius-md; }
.file-list { border-top: 2rpx solid $color-border-subtle; }
.file-row { min-height: 108rpx; padding: $spacing-1-5 0; border-bottom: 2rpx solid $color-border-subtle; }
.file-row__actions { flex: 0 0 auto; gap: $spacing-1; }
.parking-files__empty { padding: $spacing-2; text-align: center; background: $color-surface-subtle; border-radius: $radius-md; }

@media (max-width: 520px) {
  .parking-files__heading, .upload-ready, .file-row { align-items: stretch; flex-direction: column; }
  .file-row__actions { justify-content: flex-start; }
}
</style>
