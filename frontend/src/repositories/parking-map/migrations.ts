import type {
  ParkingMapDraft,
  ParkingMapSummary,
  ParkingMapVersion,
} from "@/domain/parking-map/types";

export const PARKING_MAP_STORAGE_SCHEMA_VERSION = 1 as const;

export interface LocalParkingMapRecordV1 {
  summary: ParkingMapSummary;
  draft: ParkingMapDraft;
  versions: ParkingMapVersion[];
}
export interface LocalParkingMapIdempotencyRecordV1 {
  fingerprint: string;
  resultId: string;
}

export interface LocalParkingMapStateV1 {
  maps: LocalParkingMapRecordV1[];
  idempotencyRecords: Record<string, LocalParkingMapIdempotencyRecordV1>;
}

export interface LocalParkingMapEnvelopeV1 {
  schemaVersion: 1;
  state: LocalParkingMapStateV1;
}

export function createEmptyParkingMapState(): LocalParkingMapStateV1 {
  return {
    maps: [],
    idempotencyRecords: {},
  };
}

function isStateV1(value: unknown): value is LocalParkingMapStateV1 {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Partial<LocalParkingMapStateV1>;
  return (
    Array.isArray(candidate.maps) &&
    Boolean(candidate.idempotencyRecords) &&
    typeof candidate.idempotencyRecords === "object"
  );
}

export function parseParkingMapState(
  raw: string | null,
): LocalParkingMapStateV1 | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as
      | LocalParkingMapEnvelopeV1
      | LocalParkingMapStateV1;
    if (
      "schemaVersion" in parsed &&
      parsed.schemaVersion === PARKING_MAP_STORAGE_SCHEMA_VERSION &&
      isStateV1(parsed.state)
    ) {
      return parsed.state;
    }
    // 支持首个原型期间没有 envelope 的快照，便于后续无损升级。
    if (isStateV1(parsed)) return parsed;
  } catch {
    return null;
  }
  return null;
}

export function createParkingMapEnvelope(
  state: LocalParkingMapStateV1,
): LocalParkingMapEnvelopeV1 {
  return {
    schemaVersion: PARKING_MAP_STORAGE_SCHEMA_VERSION,
    state,
  };
}
