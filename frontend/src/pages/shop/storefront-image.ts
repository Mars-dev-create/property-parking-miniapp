export const STOREFRONT_WIDTH = 400;
export const STOREFRONT_HEIGHT = 300;
export const STOREFRONT_ASPECT = STOREFRONT_WIDTH / STOREFRONT_HEIGHT;
export const STOREFRONT_ASPECT_TOLERANCE = 0.02;
export const STOREFRONT_MAX_ACTIVE = 12;

export type StorefrontCropRect = {
  x: number;
  y: number;
  width: number;
  height: number;
};

export type StorefrontCropPreview = StorefrontCropRect & {
  scale: number;
};

export function storefrontMatchesTarget(
  width: number,
  height: number,
  tolerance = STOREFRONT_ASPECT_TOLERANCE,
): boolean {
  if (!Number.isFinite(width) || !Number.isFinite(height) || width <= 0 || height <= 0) {
    return false;
  }
  if (width === STOREFRONT_WIDTH && height === STOREFRONT_HEIGHT) return true;
  const aspect = width / height;
  return Math.abs(aspect - STOREFRONT_ASPECT) <= tolerance;
}

export function coverCropRect(
  sourceWidth: number,
  sourceHeight: number,
  targetAspect = STOREFRONT_ASPECT,
): StorefrontCropRect {
  if (sourceWidth <= 0 || sourceHeight <= 0) {
    return { x: 0, y: 0, width: 0, height: 0 };
  }
  const sourceAspect = sourceWidth / sourceHeight;
  if (sourceAspect > targetAspect) {
    const width = sourceHeight * targetAspect;
    return {
      x: (sourceWidth - width) / 2,
      y: 0,
      width,
      height: sourceHeight,
    };
  }
  const height = sourceWidth / targetAspect;
  return {
    x: 0,
    y: (sourceHeight - height) / 2,
    width: sourceWidth,
    height,
  };
}

export function clampStorefrontCrop(
  sourceWidth: number,
  sourceHeight: number,
  crop: StorefrontCropRect,
  targetAspect = STOREFRONT_ASPECT,
): StorefrontCropRect {
  const maxWidth = sourceWidth;
  const maxHeight = sourceHeight;
  let width = Math.min(Math.max(crop.width, 1), maxWidth);
  let height = width / targetAspect;
  if (height > maxHeight) {
    height = maxHeight;
    width = height * targetAspect;
  }
  if (width > maxWidth) {
    width = maxWidth;
    height = width / targetAspect;
  }
  const x = Math.min(Math.max(crop.x, 0), Math.max(sourceWidth - width, 0));
  const y = Math.min(Math.max(crop.y, 0), Math.max(sourceHeight - height, 0));
  return { x, y, width, height };
}

export function panStorefrontCrop(
  sourceWidth: number,
  sourceHeight: number,
  crop: StorefrontCropRect,
  deltaX: number,
  deltaY: number,
): StorefrontCropRect {
  return clampStorefrontCrop(sourceWidth, sourceHeight, {
    ...crop,
    x: crop.x + deltaX,
    y: crop.y + deltaY,
  });
}

export function scaleStorefrontCrop(
  sourceWidth: number,
  sourceHeight: number,
  crop: StorefrontCropRect,
  factor: number,
): StorefrontCropRect {
  const nextWidth = crop.width * factor;
  const nextHeight = crop.height * factor;
  const x = crop.x - (nextWidth - crop.width) / 2;
  const y = crop.y - (nextHeight - crop.height) / 2;
  return clampStorefrontCrop(sourceWidth, sourceHeight, {
    x,
    y,
    width: nextWidth,
    height: nextHeight,
  });
}

export function cropPreviewOnViewport(
  sourceWidth: number,
  sourceHeight: number,
  crop: StorefrontCropRect,
  viewportWidth: number,
  viewportHeight: number,
): StorefrontCropPreview {
  if (viewportWidth <= 0 || viewportHeight <= 0 || crop.width <= 0 || crop.height <= 0) {
    return { x: 0, y: 0, width: 0, height: 0, scale: 1 };
  }
  const scale = Math.min(viewportWidth / sourceWidth, viewportHeight / sourceHeight);
  const drawnWidth = sourceWidth * scale;
  const drawnHeight = sourceHeight * scale;
  const offsetX = (viewportWidth - drawnWidth) / 2;
  const offsetY = (viewportHeight - drawnHeight) / 2;
  return {
    x: offsetX + crop.x * scale,
    y: offsetY + crop.y * scale,
    width: crop.width * scale,
    height: crop.height * scale,
    scale,
  };
}

export function viewportDeltaToSource(
  deltaX: number,
  deltaY: number,
  scale: number,
): { x: number; y: number } {
  if (!scale) return { x: 0, y: 0 };
  return { x: deltaX / scale, y: deltaY / scale };
}

export type StorefrontImageFrame = {
  width: number;
  height: number;
  left: number;
  top: number;
  scale: number;
};

export function integerStorefrontCrop(
  sourceWidth: number,
  sourceHeight: number,
  crop: StorefrontCropRect,
): StorefrontCropRect {
  const x = Math.min(Math.max(Math.floor(crop.x), 0), Math.max(sourceWidth - 1, 0));
  const y = Math.min(Math.max(Math.floor(crop.y), 0), Math.max(sourceHeight - 1, 0));
  const width = Math.min(Math.max(Math.round(crop.width), 1), Math.max(sourceWidth - x, 1));
  const height = Math.min(Math.max(Math.round(crop.height), 1), Math.max(sourceHeight - y, 1));
  return { x, y, width, height };
}

export function imageStyleForCrop(
  sourceWidth: number,
  sourceHeight: number,
  crop: StorefrontCropRect,
  viewportWidth: number,
  viewportHeight: number,
): StorefrontImageFrame {
  if (crop.width <= 0 || crop.height <= 0 || viewportWidth <= 0 || viewportHeight <= 0) {
    return { width: 0, height: 0, left: 0, top: 0, scale: 1 };
  }
  const scale = viewportWidth / crop.width;
  const left = -crop.x * scale;
  const top = -crop.y * scale;
  return {
    width: sourceWidth * scale,
    height: sourceHeight * scale,
    left: left === 0 ? 0 : left,
    top: top === 0 ? 0 : top,
    scale,
  };
}
