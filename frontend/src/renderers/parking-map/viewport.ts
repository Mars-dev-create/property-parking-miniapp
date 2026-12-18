import {
  fitBoundsToViewport,
  screenToMap,
} from "@/domain/parking-map/transforms";
import type {
  MapBounds,
  ViewportTransform,
} from "@/domain/parking-map/types";

import type { ParkingMapScene } from "./scene";

export const PARKING_MAP_MIN_SCALE = 0.32;
export const PARKING_MAP_MAX_FIT_SCALE = 1.2;
export const PARKING_MAP_MAX_ZOOM_SCALE = 1.8;

export function fitParkingMapSceneViewport(
  scene: ParkingMapScene,
  viewportWidth: number,
  viewportHeight: number,
): ViewportTransform {
  return fitBoundsToViewport(scene.bounds, viewportWidth, viewportHeight, {
    padding: 14,
    minScale: PARKING_MAP_MIN_SCALE,
    maxScale: PARKING_MAP_MAX_FIT_SCALE,
  });
}
export function visibleMapBounds(
  transform: ViewportTransform,
  viewportWidth: number,
  viewportHeight: number,
  overscan = 20,
): MapBounds {
  const first = screenToMap(
    { x: -overscan, y: -overscan },
    transform,
  );
  const second = screenToMap(
    { x: viewportWidth + overscan, y: viewportHeight + overscan },
    transform,
  );
  return {
    minX: Math.min(first.x, second.x),
    minY: Math.min(first.y, second.y),
    maxX: Math.max(first.x, second.x),
    maxY: Math.max(first.y, second.y),
  };
}
