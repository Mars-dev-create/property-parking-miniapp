import type { ComponentPublicInstance } from "vue";

import {
  STOREFRONT_HEIGHT,
  STOREFRONT_WIDTH,
  integerStorefrontCrop,
  type StorefrontCropRect,
} from "@/pages/shop/storefront-image";

export const STOREFRONT_CROP_CANVAS_ID = "shop-storefront-crop";

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

export function getStorefrontImageInfo(
  src: string,
): Promise<{ width: number; height: number; path: string }> {
  return new Promise((resolve, reject) => {
    uni.getImageInfo({
      src,
      success(info) {
        resolve({
          width: info.width,
          height: info.height,
          path: info.path || src,
        });
      },
      fail(error) {
        reject(new Error(error.errMsg || "读取图片尺寸失败"));
      },
    });
  });
}

export async function exportStorefrontJpeg(options: {
  canvasId?: string;
  proxy?: ComponentPublicInstance | null;
  filePath: string;
  crop: StorefrontCropRect;
  sourceWidth: number;
  sourceHeight: number;
}): Promise<string> {
  const canvasId = options.canvasId ?? STOREFRONT_CROP_CANVAS_ID;
  const crop = integerStorefrontCrop(
    options.sourceWidth,
    options.sourceHeight,
    options.crop,
  );
  const ctx = uni.createCanvasContext(canvasId, options.proxy ?? undefined);
  ctx.clearRect(0, 0, STOREFRONT_WIDTH, STOREFRONT_HEIGHT);
  ctx.drawImage(
    options.filePath,
    crop.x,
    crop.y,
    crop.width,
    crop.height,
    0,
    0,
    STOREFRONT_WIDTH,
    STOREFRONT_HEIGHT,
  );
  await new Promise<void>((resolve) => {
    ctx.draw(false, () => resolve());
    void wait(120).then(() => resolve());
  });
  return new Promise((resolve, reject) => {
    uni.canvasToTempFilePath(
      {
        canvasId,
        x: 0,
        y: 0,
        width: STOREFRONT_WIDTH,
        height: STOREFRONT_HEIGHT,
        destWidth: STOREFRONT_WIDTH,
        destHeight: STOREFRONT_HEIGHT,
        fileType: "jpg",
        quality: 0.92,
        success(result) {
          resolve(result.tempFilePath);
        },
        fail(error) {
          reject(new Error(error.errMsg || "门头图裁剪失败"));
        },
      },
      options.proxy ?? undefined,
    );
  });
}
