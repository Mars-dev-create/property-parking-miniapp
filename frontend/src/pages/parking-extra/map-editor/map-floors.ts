import type { ParkingFloorConfig } from "@/domain/assets/types";

type FloorSourceSpace = {
  floorNo?: string | null;
  zoneCode?: string | null;
};

// 非草稿车库按服务端状态机禁止读取生成配置（GET /generation 对非“未使用 rules 草稿”一律 409），
// 地图编辑器在该场景下改由实际车位推导楼层与分区，保证 createMap 的 floor_no/zone_code 仍与车库配置一致。
export function deriveFloorsFromSpaces(
  spaces: ReadonlyArray<FloorSourceSpace>,
): ParkingFloorConfig[] {
  const floorZones = new Map<string, Map<string, number>>();
  for (const space of spaces) {
    const floorNo = space.floorNo?.trim();
    if (!floorNo) continue;
    const zoneCounts = floorZones.get(floorNo) ?? new Map<string, number>();
    const zoneCode = space.zoneCode?.trim();
    if (zoneCode) {
      zoneCounts.set(zoneCode, (zoneCounts.get(zoneCode) ?? 0) + 1);
    }
    floorZones.set(floorNo, zoneCounts);
  }
  return [...floorZones.entries()].map(([floorNo, zoneCounts]) => ({
    floorNo,
    zones: [...zoneCounts.entries()].map(([zoneCode, count]) => ({ zoneCode, count })),
  }));
}
