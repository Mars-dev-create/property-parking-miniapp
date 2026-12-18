import { describe, expect, it } from "vitest";

import {
  STOREFRONT_ASPECT,
  STOREFRONT_HEIGHT,
  STOREFRONT_WIDTH,
  clampStorefrontCrop,
  coverCropRect,
  cropPreviewOnViewport,
  imageStyleForCrop,
  integerStorefrontCrop,
  panStorefrontCrop,
  scaleStorefrontCrop,
  storefrontMatchesTarget,
  viewportDeltaToSource,
} from "@/pages/shop/storefront-image";

describe("商铺门头图裁剪", () => {
  it("400×300 和 4:3 视为符合尺寸", () => {
    expect(storefrontMatchesTarget(400, 300)).toBe(true);
    expect(storefrontMatchesTarget(800, 600)).toBe(true);
    expect(storefrontMatchesTarget(1200, 900)).toBe(true);
    expect(storefrontMatchesTarget(401, 300)).toBe(true);
    expect(storefrontMatchesTarget(1, 1)).toBe(false);
    expect(storefrontMatchesTarget(390, 844)).toBe(false);
    expect(storefrontMatchesTarget(0, 300)).toBe(false);
  });

  it("cover 裁剪取居中 4:3", () => {
    expect(coverCropRect(800, 600)).toEqual({ x: 0, y: 0, width: 800, height: 600 });
    expect(coverCropRect(1000, 600)).toEqual({ x: 100, y: 0, width: 800, height: 600 });
    expect(coverCropRect(400, 400)).toEqual({ x: 0, y: 50, width: 400, height: 300 });
    expect(coverCropRect(1, 1)).toEqual({ x: 0, y: 0.125, width: 1, height: 0.75 });
  });

  it("平移和缩放不越出原图并保持 4:3", () => {
    const crop = coverCropRect(1000, 600);
    const panned = panStorefrontCrop(1000, 600, crop, 999, -40);
    expect(panned.x + panned.width).toBeLessThanOrEqual(1000);
    expect(panned.y).toBeGreaterThanOrEqual(0);
    expect(panned.width / panned.height).toBeCloseTo(STOREFRONT_ASPECT);
    const zoomed = scaleStorefrontCrop(1000, 600, crop, 2);
    expect(zoomed.width).toBeLessThanOrEqual(1000);
    expect(zoomed.height).toBeLessThanOrEqual(600);
    expect(zoomed.width / zoomed.height).toBeCloseTo(STOREFRONT_ASPECT);
    const clamped = clampStorefrontCrop(400, 300, { x: -20, y: -20, width: 900, height: 10 });
    expect(clamped).toEqual({ x: 0, y: 0, width: 400, height: 300 });
  });

  it("视口拖动换算回原图像素", () => {
    const preview = cropPreviewOnViewport(
      STOREFRONT_WIDTH,
      STOREFRONT_HEIGHT,
      { x: 0, y: 0, width: STOREFRONT_WIDTH, height: STOREFRONT_HEIGHT },
      200,
      150,
    );
    expect(preview.scale).toBe(0.5);
    expect(preview).toMatchObject({ x: 0, y: 0, width: 200, height: 150 });
    expect(viewportDeltaToSource(10, 6, preview.scale)).toEqual({ x: 20, y: 12 });
  });

  it("裁剪视口把取景框铺满并保持原图比例", () => {
    const crop = { x: 100, y: 0, width: 800, height: 600 };
    const frame = imageStyleForCrop(1000, 600, crop, 400, 300);
    expect(frame.scale).toBe(0.5);
    expect(frame).toMatchObject({ width: 500, height: 300, left: -50, top: 0 });
  });

  it("导出裁剪取整后仍落在原图内", () => {
    expect(integerStorefrontCrop(1000, 600, { x: 100.6, y: 0.4, width: 800.2, height: 600.1 })).toEqual({
      x: 100,
      y: 0,
      width: 800,
      height: 600,
    });
  });
});
