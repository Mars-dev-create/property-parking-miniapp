const PARKING_LEDGER_CREATE_PATH = "/pages/parking-extra/ledger-form/index";
const PARKING_SUBJECTS_PATH = "/pages/parking-extra/subjects/index";

export type ParkingSubjectPageRelation = "owner" | "tenant" | "user" | "contact";

export function buildParkingSubjectRegistrationUrl(spaceId: string): string {
  return `${PARKING_SUBJECTS_PATH}?id=${encodeURIComponent(spaceId)}`;
}

export function buildParkingLedgerCreateUrl(): string {
  return PARKING_LEDGER_CREATE_PATH;
}

export function buildParkingSubjectsUrl(
  spaceId: string,
  relation?: ParkingSubjectPageRelation,
): string {
  const base = buildParkingSubjectRegistrationUrl(spaceId);
  return relation ? `${base}&relation=${encodeURIComponent(relation)}` : base;
}
