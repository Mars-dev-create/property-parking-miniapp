export type ParkingMapErrorCode =
  | "INVALID_DOCUMENT"
  | "INVALID_CALIBRATION"
  | "NOT_FOUND"
  | "VERSION_CONFLICT"
  | "IDEMPOTENCY_CONFLICT"
  | "PUBLISH_BLOCKED"
  | "NOT_SUPPORTED";

export class ParkingMapDomainError extends Error {
  constructor(
    readonly code: ParkingMapErrorCode,
    message: string,
    readonly details?: Record<string, unknown>,
  ) {
    super(message);
    this.name = "ParkingMapDomainError";
  }
}
