import type { MapPoint } from "@/domain/parking-map/types";

const FALLBACK_START_LABEL = "先点击画布确定起点";

function readFinitePoint(value: unknown): MapPoint | undefined {
  if (!value || typeof value !== "object") return undefined;
  const candidate = value as { x?: unknown; y?: unknown };
  if (typeof candidate.x !== "number" || typeof candidate.y !== "number") {
    return undefined;
  }
  if (!Number.isFinite(candidate.x) || !Number.isFinite(candidate.y)) {
    return undefined;
  }
  return { x: candidate.x, y: candidate.y };
}

export function resolveParkingMapPoint(input: unknown): MapPoint | undefined {
  const direct = readFinitePoint(input);
  if (direct) return direct;
  if (!input || typeof input !== "object") return undefined;
  const detail = (input as { detail?: unknown }).detail;
  if (Array.isArray(detail)) return readFinitePoint(detail[0]);
  return readFinitePoint(detail);
}

export function parkingMapBatchStartLabel(point: MapPoint | undefined): string {
  if (!point) return FALLBACK_START_LABEL;
  return `起点 (${point.x.toFixed(1)}, ${point.y.toFixed(1)})`;
}
