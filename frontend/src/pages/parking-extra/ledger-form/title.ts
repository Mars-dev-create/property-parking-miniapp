import type { ParkingLedgerFormMode } from "./validate";

export function parkingLedgerFormTitle(mode: ParkingLedgerFormMode): string {
  return mode === "edit" ? "编辑车库" : "新增车库";
}
