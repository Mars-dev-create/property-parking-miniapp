import { elementBounds, normalizeRotation } from "../geometry";
import type {
  MapBounds,
  MapPoint,
  ParkingMapEditorElement,
  ParkingMapGridConfig,
  ViewportTransform,
} from "../types";

export interface ParkingMapSnapGuide {
  axis: "x" | "y";
  value: number;
  source: "element" | "grid";
}

export interface ParkingMapSnapResult {
  delta: MapPoint;
  guides: ParkingMapSnapGuide[];
}

export interface SnapTranslationInput {
  selectionBounds: MapBounds;
  delta: MapPoint;
  otherElements: readonly ParkingMapEditorElement[];
  grid: ParkingMapGridConfig;
  transform: ViewportTransform;
  thresholdPx?: number;
}

function axes(bounds: MapBounds, axis: "x" | "y"): number[] {
  const minimum = axis === "x" ? bounds.minX : bounds.minY;
  const maximum = axis === "x" ? bounds.maxX : bounds.maxY;
  return [minimum, (minimum + maximum) / 2, maximum];
}

function nearestElementCorrection(
  moving: readonly number[],
  targets: readonly number[],
  threshold: number,
): { correction: number; value: number } | undefined {
  let best: { correction: number; value: number } | undefined;
  for (const source of moving) {
    for (const target of targets) {
      const correction = target - source;
      if (Math.abs(correction) > threshold) continue;
      if (!best || Math.abs(correction) < Math.abs(best.correction)) {
        best = { correction, value: target };
      }
    }
  }
  return best;
}

function gridCorrection(
  value: number,
  spacing: number,
  threshold: number,
): { correction: number; value: number } | undefined {
  const target = Math.round(value / spacing) * spacing;
  const correction = target - value;
  return Math.abs(correction) <= threshold ? { correction, value: target } : undefined;
}

export function snapParkingMapTranslation(
  input: SnapTranslationInput,
): ParkingMapSnapResult {
  const scale = Math.max(Math.abs(input.transform.scale), Number.EPSILON);
  const threshold = (input.thresholdPx ?? 8) / scale;
  const movedBounds = {
    minX: input.selectionBounds.minX + input.delta.x,
    minY: input.selectionBounds.minY + input.delta.y,
    maxX: input.selectionBounds.maxX + input.delta.x,
    maxY: input.selectionBounds.maxY + input.delta.y,
  };
  const targetBounds = input.otherElements.map(elementBounds);
  const guides: ParkingMapSnapGuide[] = [];
  const result = { ...input.delta };

  for (const axis of ["x", "y"] as const) {
    const movingAxes = axes(movedBounds, axis);
    const targetAxes = targetBounds.flatMap((bounds) => axes(bounds, axis));
    const elementSnap = nearestElementCorrection(movingAxes, targetAxes, threshold);
    const center = movingAxes[1]!;
    const gridSnap = input.grid.snapping
      ? gridCorrection(center, Math.max(0.1, input.grid.spacing), threshold)
      : undefined;
    const snap = elementSnap ?? gridSnap;
    if (!snap) continue;
    result[axis] += snap.correction;
    guides.push({
      axis,
      value: snap.value,
      source: elementSnap ? "element" : "grid",
    });
  }
  return { delta: result, guides };
}

export function constrainParkingMapVectorAngle(
  delta: MapPoint,
  stepDegrees = 45,
  thresholdDegrees = 6,
): MapPoint {
  const length = Math.hypot(delta.x, delta.y);
  if (length === 0) return delta;
  const angle = Math.atan2(delta.y, delta.x) * 180 / Math.PI;
  const snapped = Math.round(angle / stepDegrees) * stepDegrees;
  if (Math.abs(angle - snapped) > thresholdDegrees) return delta;
  const radians = snapped * Math.PI / 180;
  return { x: Math.cos(radians) * length, y: Math.sin(radians) * length };
}

export function snapParkingMapRotation(
  rotation: number,
  stepDegrees = 45,
  thresholdDegrees = 6,
): number {
  const normalized = normalizeRotation(rotation);
  const snapped = normalizeRotation(Math.round(normalized / stepDegrees) * stepDegrees);
  const distance = Math.min(
    Math.abs(normalized - snapped),
    360 - Math.abs(normalized - snapped),
  );
  return distance <= thresholdDegrees ? snapped : normalized;
}
