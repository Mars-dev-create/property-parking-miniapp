import { ParkingMapDomainError } from "./errors";
import type { DistanceCalibration, MapPoint } from "./types";

export const MIN_CALIBRATION_PIXEL_DISTANCE = 40;

export function pointDistance(first: MapPoint, second: MapPoint): number {
  return Math.hypot(second.x - first.x, second.y - first.y);
}
export function createDistanceCalibration(
  firstPoint: MapPoint,
  secondPoint: MapPoint,
  knownDistanceMeters: number,
  calibratedAt = new Date().toISOString(),
): DistanceCalibration {
  const pixelDistance = pointDistance(firstPoint, secondPoint);
  if (!Number.isFinite(knownDistanceMeters) || knownDistanceMeters <= 0) {
    throw new ParkingMapDomainError(
      "INVALID_CALIBRATION",
      "已知距离必须大于 0 米",
    );
  }
  if (pixelDistance < MIN_CALIBRATION_PIXEL_DISTANCE) {
    throw new ParkingMapDomainError(
      "INVALID_CALIBRATION",
      `校准点距离不能小于 ${MIN_CALIBRATION_PIXEL_DISTANCE}px`,
    );
  }
  return {
    firstPoint: { ...firstPoint },
    secondPoint: { ...secondPoint },
    knownDistanceMeters,
    metersPerSourcePixel: knownDistanceMeters / pixelDistance,
    calibratedAt,
  };
}

export function sourcePixelToMeters(
  pixelPoint: MapPoint,
  calibration: DistanceCalibration,
): MapPoint {
  return {
    x: pixelPoint.x * calibration.metersPerSourcePixel,
    y: pixelPoint.y * calibration.metersPerSourcePixel,
  };
}

export function metersToSourcePixel(
  mapPoint: MapPoint,
  calibration: DistanceCalibration,
): MapPoint {
  return {
    x: mapPoint.x / calibration.metersPerSourcePixel,
    y: mapPoint.y / calibration.metersPerSourcePixel,
  };
}
