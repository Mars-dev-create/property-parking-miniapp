import type { MapPoint } from "@/domain/parking-map/types";

import type { ParkingMapScene, ParkingMapSceneSlot } from "./scene";

function distanceToSlot(point: MapPoint, slot: ParkingMapSceneSlot): number {
  const minX = slot.x;
  const maxX = slot.x + slot.width;
  const minY = slot.y;
  const maxY = slot.y + slot.height;
  const deltaX = point.x < minX ? minX - point.x : point.x > maxX ? point.x - maxX : 0;
  const deltaY = point.y < minY ? minY - point.y : point.y > maxY ? point.y - maxY : 0;
  return Math.hypot(deltaX, deltaY);
}

export function hitTestParkingMapScene(
  scene: ParkingMapScene,
  point: MapPoint,
  tolerance = 0,
): ParkingMapSceneSlot | undefined {
  const safeTolerance = Math.max(0, tolerance);
  return scene.slotIndex
    .queryPoint(point, safeTolerance)
    .map((slot) => ({ slot, distance: distanceToSlot(point, slot) }))
    .filter((candidate) => candidate.distance <= safeTolerance)
    .sort(
      (left, right) =>
        left.distance - right.distance ||
        right.slot.space.positionOrder - left.slot.space.positionOrder ||
        left.slot.space.id.localeCompare(right.slot.space.id),
    )[0]?.slot;
}
