import type { ParkingFloorConfig } from "@/domain/assets/types";

export type ParkingLedgerFormMode = "create" | "edit";

export interface ParkingLedgerFormDraft {
  ledgerName: string;
  floors: readonly ParkingFloorConfig[];
}

export function validateParkingLedgerDraft(
  draft: ParkingLedgerFormDraft,
  mode: ParkingLedgerFormMode,
): string | null {
  if (!draft.ledgerName.trim()) {
    return "请填写车库名称";
  }
  if (mode === "edit") {
    return null;
  }
  const floors = draft.floors;
  if (!floors.length || floors.some((floor) => !floor.floorNo.trim())) {
    return "至少保留一个有效楼层";
  }
  if (new Set(floors.map((floor) => floor.floorNo.trim().toUpperCase())).size !== floors.length) {
    return "楼层不能重复";
  }
  for (const floor of floors) {
    if (!floor.zones.length || floor.zones.some((zone) => !zone.zoneCode.trim() || zone.count < 1)) {
      return `${floor.floorNo} 的区域和数量不能为空`;
    }
  }
  return null;
}
