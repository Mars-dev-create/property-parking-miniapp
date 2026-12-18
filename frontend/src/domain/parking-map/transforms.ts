import type { MapBounds, MapPoint, ViewportTransform } from "./types";

export interface FitViewportOptions {
  padding?: number;
  minScale?: number;
  maxScale?: number;
}

export function mapToScreen(
  point: MapPoint,
  transform: ViewportTransform,
): MapPoint {
  return {
    x: point.x * transform.scale + transform.offsetX,
    y: point.y * transform.scale + transform.offsetY,
  };
}

export function screenToMap(
  point: MapPoint,
  transform: ViewportTransform,
): MapPoint {
  return {
    x: (point.x - transform.offsetX) / transform.scale,
    y: (point.y - transform.offsetY) / transform.scale,
  };
}

export function screenDistanceToMap(
  distance: number,
  transform: ViewportTransform,
): number {
  const safeDistance = Math.max(0, distance);
  const safeScale = Math.max(Math.abs(transform.scale), Number.EPSILON);
  return safeDistance / safeScale;
}

export function fitBoundsToViewport(
  bounds: MapBounds,
  viewportWidth: number,
  viewportHeight: number,
  options: FitViewportOptions = {},
): ViewportTransform {
  const padding = Math.max(0, options.padding ?? 24);
  const minScale = options.minScale ?? 0.01;
  const maxScale = options.maxScale ?? 100;
  const contentWidth = Math.max(bounds.maxX - bounds.minX, Number.EPSILON);
  const contentHeight = Math.max(bounds.maxY - bounds.minY, Number.EPSILON);
  const availableWidth = Math.max(viewportWidth - padding * 2, 1);
  const availableHeight = Math.max(viewportHeight - padding * 2, 1);
  const scale = Math.min(
    maxScale,
    Math.max(
      minScale,
      Math.min(availableWidth / contentWidth, availableHeight / contentHeight),
    ),
  );
  const renderedWidth = contentWidth * scale;
  const renderedHeight = contentHeight * scale;
  return {
    scale,
    offsetX:
      (viewportWidth - renderedWidth) / 2 - bounds.minX * scale,
    offsetY:
      (viewportHeight - renderedHeight) / 2 - bounds.minY * scale,
  };
}

export function zoomViewportAtPoint(
  transform: ViewportTransform,
  screenAnchor: MapPoint,
  nextScale: number,
  minScale: number,
  maxScale: number,
): ViewportTransform {
  const clampedScale = Math.min(maxScale, Math.max(minScale, nextScale));
  const mapAnchor = screenToMap(screenAnchor, transform);
  return {
    scale: clampedScale,
    offsetX: screenAnchor.x - mapAnchor.x * clampedScale,
    offsetY: screenAnchor.y - mapAnchor.y * clampedScale,
  };
}

export function panViewport(
  transform: ViewportTransform,
  deltaX: number,
  deltaY: number,
): ViewportTransform {
  return {
    ...transform,
    offsetX: transform.offsetX + deltaX,
    offsetY: transform.offsetY + deltaY,
  };
}
