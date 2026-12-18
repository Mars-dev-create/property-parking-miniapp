<script setup lang="ts">
import { computed, getCurrentInstance, nextTick, onBeforeUnmount, reactive, ref, watch } from "vue";

import { downloadFile } from "@/api/download";
import { chooseSingleImage } from "@/api/files";
import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import {
  shopImageContentPath,
  unbindShopImage,
  uploadShopImage,
  type FileBindingData,
} from "@/services/shops";
import {
  exportStorefrontJpeg,
  getStorefrontImageInfo,
  STOREFRONT_CROP_CANVAS_ID,
} from "@/pages/shop/shop-storefront-export";
import {
  coverCropRect,
  imageStyleForCrop,
  panStorefrontCrop,
  scaleStorefrontCrop,
  STOREFRONT_HEIGHT,
  STOREFRONT_MAX_ACTIVE,
  STOREFRONT_WIDTH,
  storefrontMatchesTarget,
  type StorefrontCropRect,
} from "@/pages/shop/storefront-image";
import { runtimeTokens } from "@/styles/tokens";

const props = defineProps<{
  shopId: string;
  items: readonly FileBindingData[];
  editable: boolean;
}>();

const emit = defineEmits<{ refresh: []; success: [message: string] }>();

const instance = getCurrentInstance();
const uploadLoading = ref(false);
const previewingId = ref("");
const deletingId = ref("");
const operationError = ref("");
const thumbPaths = reactive<Record<string, string>>({});
const cropOpen = ref(false);
const cropSourcePath = ref("");
const cropSourceWidth = ref(0);
const cropSourceHeight = ref(0);
const cropRect = ref<StorefrontCropRect>({ x: 0, y: 0, width: 0, height: 0 });
const cropViewportWidth = ref(STOREFRONT_WIDTH);
const dragging = ref(false);
let dragLastX = 0;
let dragLastY = 0;

const canAdd = computed(
  () => props.editable && !uploadLoading.value && props.items.length < STOREFRONT_MAX_ACTIVE,
);

const cropFrame = computed(() =>
  imageStyleForCrop(
    cropSourceWidth.value,
    cropSourceHeight.value,
    cropRect.value,
    cropViewportWidth.value,
    cropViewportWidth.value * (STOREFRONT_HEIGHT / STOREFRONT_WIDTH),
  ),
);

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError
    ? error.message
    : error instanceof Error
      ? error.message
      : fallback;
}

async function loadThumb(binding: FileBindingData) {
  const fileId = binding.file.file_id;
  if (thumbPaths[fileId]) return;
  try {
    thumbPaths[fileId] = await downloadFile({
      path: shopImageContentPath(props.shopId, fileId),
    });
  } catch {
    thumbPaths[fileId] = "";
  }
}

watch(
  () => props.items.map((item) => item.file.file_id).join(","),
  () => {
    for (const binding of props.items) void loadThumb(binding);
  },
  { immediate: true },
);

watch(cropOpen, async (open) => {
  if (!open) return;
  await nextTick();
  uni
    .createSelectorQuery()
    .select("#shop-storefront-crop-viewport")
    .boundingClientRect((rect) => {
      const box = rect as { width?: number } | null;
      if (box && typeof box.width === "number" && box.width > 0) {
        cropViewportWidth.value = box.width;
      }
    })
    .exec();
});

function closeCrop() {
  cropOpen.value = false;
  cropSourcePath.value = "";
  cropSourceWidth.value = 0;
  cropSourceHeight.value = 0;
  dragging.value = false;
}

async function uploadPath(filePath: string) {
  uploadLoading.value = true;
  operationError.value = "";
  try {
    await uploadShopImage(props.shopId, filePath);
    closeCrop();
    emit("success", "商铺图片已上传");
    emit("refresh");
  } catch (error) {
    operationError.value = errorText(error, "图片上传失败，请重试");
  } finally {
    uploadLoading.value = false;
  }
}

async function chooseImage() {
  if (!canAdd.value) return;
  operationError.value = "";
  try {
    const image = await chooseSingleImage();
    if (!image) return;
    if (image.sizeBytes > 5 * 1024 * 1024) {
      operationError.value = "商铺图片不能超过 5MB";
      return;
    }
    const info = await getStorefrontImageInfo(image.filePath);
    if (storefrontMatchesTarget(info.width, info.height)) {
      await uploadPath(image.filePath);
      return;
    }
    cropSourcePath.value = image.filePath;
    cropSourceWidth.value = info.width;
    cropSourceHeight.value = info.height;
    cropRect.value = coverCropRect(info.width, info.height);
    cropOpen.value = true;
  } catch (error) {
    operationError.value = errorText(error, "未能读取相册图片");
  }
}

async function confirmCrop() {
  if (!cropSourcePath.value || uploadLoading.value) return;
  uploadLoading.value = true;
  operationError.value = "";
  try {
    await nextTick();
    const cropped = await exportStorefrontJpeg({
      proxy: instance?.proxy ?? null,
      filePath: cropSourcePath.value,
      crop: cropRect.value,
      sourceWidth: cropSourceWidth.value,
      sourceHeight: cropSourceHeight.value,
    });
    await uploadShopImage(props.shopId, cropped);
    closeCrop();
    emit("success", "商铺图片已上传");
    emit("refresh");
  } catch (error) {
    operationError.value = errorText(error, "图片上传失败，请重试");
  } finally {
    uploadLoading.value = false;
  }
}

function beginDrag(clientX: number, clientY: number) {
  dragging.value = true;
  dragLastX = clientX;
  dragLastY = clientY;
}

function moveDrag(clientX: number, clientY: number) {
  if (!dragging.value) return;
  const dx = clientX - dragLastX;
  const dy = clientY - dragLastY;
  dragLastX = clientX;
  dragLastY = clientY;
  const scale = cropFrame.value.scale || 1;
  cropRect.value = panStorefrontCrop(
    cropSourceWidth.value,
    cropSourceHeight.value,
    cropRect.value,
    -dx / scale,
    -dy / scale,
  );
}

function endDrag() {
  dragging.value = false;
}

type PointerLike = { clientX: number; clientY: number };
type TouchLikeEvent = { touches?: PointerLike[] };

function onTouchStart(event: Event) {
  const touch = (event as unknown as TouchLikeEvent).touches?.[0];
  if (!touch) return;
  beginDrag(touch.clientX, touch.clientY);
}

function onTouchMove(event: Event) {
  const touch = (event as unknown as TouchLikeEvent).touches?.[0];
  if (!touch) return;
  moveDrag(touch.clientX, touch.clientY);
}

function onMouseDown(event: Event) {
  const point = event as unknown as PointerLike;
  beginDrag(point.clientX, point.clientY);
}

function onMouseMove(event: Event) {
  const point = event as unknown as PointerLike;
  moveDrag(point.clientX, point.clientY);
}

function zoomCrop(factor: number) {
  cropRect.value = scaleStorefrontCrop(
    cropSourceWidth.value,
    cropSourceHeight.value,
    cropRect.value,
    factor,
  );
}

async function previewImage(binding: FileBindingData) {
  if (previewingId.value) return;
  previewingId.value = binding.file.file_id;
  operationError.value = "";
  try {
    const filePath =
      thumbPaths[binding.file.file_id] ||
      (await downloadFile({
        path: shopImageContentPath(props.shopId, binding.file.file_id),
      }));
    await new Promise<void>((resolve, reject) => {
      uni.previewImage({
        current: filePath,
        urls: [filePath],
        success: () => resolve(),
        fail: (error) => reject(new Error(error.errMsg || "图片预览失败")),
      });
    });
  } catch (error) {
    operationError.value = errorText(error, "图片预览失败，请稍后重试");
  } finally {
    previewingId.value = "";
  }
}

function confirmDelete(name: string): Promise<boolean> {
  return new Promise((resolve) => {
    uni.showModal({
      title: "确认删除图片",
      content: `将从当前商铺移除“${name}”，解绑历史会保留。`,
      confirmText: "删除图片",
      confirmColor: runtimeTokens.colorDanger,
      success: (result) => resolve(result.confirm),
      fail: () => resolve(false),
    });
  });
}

async function deleteImage(binding: FileBindingData) {
  if (deletingId.value || !(await confirmDelete(binding.file.original_name))) return;
  deletingId.value = binding.binding_id;
  operationError.value = "";
  try {
    await unbindShopImage(props.shopId, binding.binding_id, {
      version: binding.version,
      reason: "用户在商铺详情删除图片",
    });
    delete thumbPaths[binding.file.file_id];
    emit("success", "商铺图片已删除");
    emit("refresh");
  } catch (error) {
    operationError.value = errorText(error, "图片删除失败，请稍后重试");
  } finally {
    deletingId.value = "";
  }
}

onBeforeUnmount(() => {
  dragging.value = false;
});
</script>

<template>
  <section class="shop-files" aria-labelledby="shop-files-title">
    <view class="shop-files__heading">
      <text id="shop-files-title" class="shop-files__title">图片档案</text>
      <text v-if="items.length" class="shop-files__summary">{{ items.length }} 张门头图</text>
    </view>

    <AppNotice
      v-if="!editable"
      tone="info"
      title="图片档案只读"
      description="当前商铺状态或权限范围只允许查看已授权图片。"
    />
    <AppNotice
      v-if="items.length >= STOREFRONT_MAX_ACTIVE"
      tone="warning"
      title="已达到图片上限"
      description="每个商铺最多保留 12 张有效图片，删除旧图片后可继续上传。"
    />
    <AppNotice v-if="operationError" tone="error" title="图片操作未完成" :description="operationError" />

    <view class="shop-files__grid" role="list">
      <view
        v-for="binding in items"
        :key="binding.binding_id"
        class="shop-file-tile file-row"
        role="listitem"
        :data-testid="`shop-file-row-${binding.file.file_id}`"
      >
        <image
          v-if="thumbPaths[binding.file.file_id]"
          class="shop-file-tile__image"
          :src="thumbPaths[binding.file.file_id]"
          mode="aspectFill"
          :alt="binding.file.original_name"
          @click="previewImage(binding)"
        />
        <view v-else class="shop-file-tile__loading">加载中</view>
        <text class="file-row__name shop-file-tile__name">{{ binding.file.original_name }}</text>
        <view
          v-if="editable"
          class="shop-file-tile__remove"
          role="button"
          :data-testid="`delete-shop-image-${binding.file.file_id}`"
          :aria-label="`删除 ${binding.file.original_name}`"
          @click.stop="deleteImage(binding)"
        >
          ×
        </view>
      </view>

      <view
        v-if="canAdd"
        class="shop-file-tile shop-file-tile--add"
        role="button"
        data-testid="choose-shop-image"
        aria-label="上传门头图"
        @click="chooseImage"
      >
        <view class="shop-file-tile__plus">+</view>
      </view>
    </view>

    <!-- #ifdef H5 -->
    <teleport to="body">
    <!-- #endif -->
    <!-- #ifdef MP-WEIXIN -->
    <root-portal>
    <!-- #endif -->
    <view v-if="cropOpen" class="shop-crop" role="dialog" aria-label="裁剪门头图">
      <view class="shop-crop__panel">
        <text class="shop-crop__title">调整门头图</text>
        <view
          id="shop-storefront-crop-viewport"
          class="shop-crop__viewport"
          @touchstart.stop.prevent="onTouchStart"
          @touchmove.stop.prevent="onTouchMove"
          @touchend.stop.prevent="endDrag"
          @mousedown.stop.prevent="onMouseDown"
          @mousemove="onMouseMove"
          @mouseup="endDrag"
          @mouseleave="endDrag"
        >
          <image
            class="shop-crop__image"
            :src="cropSourcePath"
            mode="scaleToFill"
            :style="{
              width: `${cropFrame.width}px`,
              height: `${cropFrame.height}px`,
              left: `${cropFrame.left}px`,
              top: `${cropFrame.top}px`,
            }"
          />
        </view>
        <view class="shop-crop__zoom">
          <view class="shop-crop__zoom-btn" role="button" @click="zoomCrop(1.12)">放大</view>
          <view class="shop-crop__zoom-btn" role="button" @click="zoomCrop(0.9)">缩小</view>
        </view>
        <view class="shop-crop__actions">
          <AppButton variant="ghost" :block="false" :disabled="uploadLoading" @click="closeCrop">取消</AppButton>
          <AppButton
            :block="false"
            :loading="uploadLoading"
            data-testid="upload-shop-image"
            @click="confirmCrop"
          >
            使用此裁剪
          </AppButton>
        </view>
      </view>
    </view>
    <!-- #ifdef MP-WEIXIN -->
    </root-portal>
    <!-- #endif -->
    <!-- #ifdef H5 -->
    </teleport>
    <!-- #endif -->

    <canvas
      :canvas-id="STOREFRONT_CROP_CANVAS_ID"
      :id="STOREFRONT_CROP_CANVAS_ID"
      class="shop-files__crop-canvas"
      :style="{ width: `${STOREFRONT_WIDTH}px`, height: `${STOREFRONT_HEIGHT}px` }"
      :width="STOREFRONT_WIDTH"
      :height="STOREFRONT_HEIGHT"
    />
  </section>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.shop-files { display: flex; padding-top: $spacing-2; flex-direction: column; gap: $spacing-1-5; border-top: 2rpx solid $color-border; }
.shop-files__heading { display: flex; align-items: baseline; gap: $spacing-1; }
.shop-files__title { color: $color-text-primary; font-size: $font-body-large; font-weight: 700; line-height: 42rpx; }
.shop-files__summary { color: $color-text-secondary; font-size: $font-small; line-height: 36rpx; }
.shop-files__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-1-5; }
.shop-file-tile {
  position: relative;
  overflow: hidden;
  width: 100%;
  padding-top: 75%;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border;
  border-radius: $radius-md;
}
.shop-file-tile--add {
  border-style: dashed;
  border-color: $color-primary-border;
  background: $color-primary-soft;
}
.shop-file-tile__plus {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: $color-primary-text;
  font-size: 72rpx;
  font-weight: 300;
  line-height: 1;
}
.shop-file-tile__image, .shop-file-tile__loading {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.shop-file-tile__loading { display: flex; align-items: center; justify-content: center; color: $color-text-muted; font-size: $font-small; }
.shop-file-tile__name {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  color: transparent;
}
.shop-file-tile__remove {
  position: absolute;
  top: 8rpx;
  right: 8rpx;
  z-index: 1;
  display: flex;
  width: 44rpx;
  height: 44rpx;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 28rpx;
  background: rgb(20 33 61 / 55%);
  border-radius: 50%;
}
.shop-files__crop-canvas {
  position: fixed;
  left: -9999px;
  top: 0;
  z-index: 0;
  width: 400px;
  height: 300px;
  pointer-events: none;
  opacity: 0.01;
}

@media (min-width: 720px) {
  .shop-files__grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
</style>

<style lang="scss">
@use "@/styles/tokens.scss" as *;

.shop-crop {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: flex;
  padding: $spacing-3;
  align-items: center;
  justify-content: center;
  background: rgb(20 33 61 / 45%);
}
.shop-crop__panel {
  display: flex;
  width: 100%;
  max-width: 640rpx;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-1-5;
  background: $color-surface;
  border-radius: $radius-card;
}
.shop-crop__title { color: $color-text-primary; font-size: $font-body-large; font-weight: 700; }
.shop-crop__viewport {
  position: relative;
  overflow: hidden;
  width: 100%;
  padding-top: 75%;
  background: #1f2329;
  border-radius: $radius-md;
}
.shop-crop__image { position: absolute; max-width: none; }
.shop-crop__zoom, .shop-crop__actions { display: flex; justify-content: flex-end; gap: $spacing-1; }
.shop-crop__zoom-btn {
  display: flex;
  min-height: $touch-min;
  padding: 0 $spacing-2;
  align-items: center;
  color: $color-primary-text;
  font-size: $font-small;
}
</style>
