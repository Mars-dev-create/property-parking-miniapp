import type {
  CreateParkingMapInput,
  ParkingMapDocument,
  ParkingMapElement,
} from "./types";

export const PARKING_MAP_SCHEMA_VERSION = 1 as const;

export function cloneParkingMapDocument(
  document: ParkingMapDocument,
): ParkingMapDocument {
  return JSON.parse(JSON.stringify(document)) as ParkingMapDocument;
}
export function createEmptyParkingMapDocument(
  mapId: string,
  input: Omit<CreateParkingMapInput, "idempotencyKey">,
  now = new Date().toISOString(),
): ParkingMapDocument {
  return {
    schemaVersion: PARKING_MAP_SCHEMA_VERSION,
    mapId,
    ledgerId: input.ledgerId,
    floorNo: input.floorNo.trim().toUpperCase(),
    ...(input.zoneCode
      ? { zoneCode: input.zoneCode.trim().toUpperCase() }
      : {}),
    coordinateUnit: "meter",
    accuracy: input.accuracy ?? "visual",
    bounds: { ...input.bounds },
    elements: [],
    updatedAt: now,
  };
}

function stableValue(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(stableValue);
  if (value && typeof value === "object") {
    return Object.keys(value as Record<string, unknown>)
      .sort()
      .reduce<Record<string, unknown>>((result, key) => {
        result[key] = stableValue((value as Record<string, unknown>)[key]);
        return result;
      }, {});
  }
  return value;
}

export function stableParkingMapStringify(value: unknown): string {
  return JSON.stringify(stableValue(value));
}

export function parkingMapFingerprint(value: unknown): string {
  const input = stableParkingMapStringify(value);
  let hash = 2166136261;
  for (let index = 0; index < input.length; index += 1) {
    hash ^= input.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return `fnv1a-${(hash >>> 0).toString(16).padStart(8, "0")}`;
}

export function sortParkingMapElements(
  elements: readonly ParkingMapElement[],
): ParkingMapElement[] {
  return [...elements].sort(
    (left, right) => left.zIndex - right.zIndex || left.id.localeCompare(right.id),
  );
}
