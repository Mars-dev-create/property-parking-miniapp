import type {
  AssetStatus,
  ParkingDisplayStatus,
  ParkingSpace,
} from "./types";

export function getParkingDisplayStatus(
  space: Pick<
    ParkingSpace,
    "assetStatus" | "occupancyStatus" | "parkingFeeStatus"
  >,
): ParkingDisplayStatus {
  if (space.occupancyStatus === "inactive") {
    return "inactive";
  }
  if (
    space.occupancyStatus === "occupied" &&
    space.parkingFeeStatus === "overdue"
  ) {
    return "overdue";
  }
  if (space.occupancyStatus === "occupied") {
    return "registered";
  }
  if (space.occupancyStatus === "reserved") {
    return "reserved";
  }
  return "vacant";
}

export function normalizeAssetNo(value: string): string {
  return value.trim().toUpperCase();
}

export function createParkingSpaceNo(
  floorNo: string,
  zoneCode: string,
  position: number,
  padding: number,
): string {
  return `${floorNo}-${zoneCode}${String(position).padStart(padding, "0")}`;
}
