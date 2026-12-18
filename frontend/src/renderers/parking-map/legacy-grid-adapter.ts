import {
  MAP_LOGICAL_WIDTH,
  createParkingMapGeometry,
  createParkingMapSlotRect,
} from "@/components/assets/parking-map-layout";
import type { ParkingSpace } from "@/domain/assets/types";
import type {
  LandmarkElement,
  MapPoint,
  ParkingMapDocument,
  ParkingMapElement,
  ParkingSpaceElement,
  RoadElement,
} from "@/domain/parking-map/types";

export const LEGACY_GRID_METERS_PER_UNIT = 0.05;

function toMeters(value: number): number {
  return value * LEGACY_GRID_METERS_PER_UNIT;
}

function pointToMeters(point: MapPoint): MapPoint {
  return { x: toMeters(point.x), y: toMeters(point.y) };
}

function createLandmark(
  id: string,
  type: LandmarkElement["type"],
  label: string,
  point: MapPoint,
  zIndex: number,
): LandmarkElement {
  return {
    id,
    type,
    layer: "landmark",
    locked: true,
    hidden: false,
    zIndex,
    position: pointToMeters(point),
    rotation: 0,
    label,
    size: { width: 1.2, height: 0.8 },
  };
}

export function createLegacyGridParkingMapDocument(
  spaces: readonly ParkingSpace[],
  now = new Date().toISOString(),
): ParkingMapDocument {
  const firstSpace = spaces[0];
  const maxPosition = spaces.reduce(
    (maximum, space) => Math.max(maximum, space.positionOrder),
    1,
  );
  const geometry = createParkingMapGeometry(maxPosition);
  const parkingElements: ParkingSpaceElement[] = spaces.map((space) => {
    const rect = createParkingMapSlotRect(space.positionOrder, geometry);
    return {
      id: `legacy-grid:${space.id}`,
      type: "parking-space",
      layer: "parking",
      locked: false,
      hidden: false,
      zIndex: 10 + space.positionOrder,
      center: {
        x: toMeters(rect.x + rect.width / 2),
        y: toMeters(rect.y + rect.height / 2),
      },
      // 车位长边沿横向排列，因此使用 90 度旋转保持真实长宽语义。
      width: toMeters(rect.height),
      length: toMeters(rect.width),
      rotation: 90,
      parkingSpaceId: space.id,
      spaceNo: space.spaceNo,
      recognition: {
        source: "legacy-grid",
        confirmed: true,
      },
    };
  });
  const road: RoadElement = {
    id: "legacy-grid:central-road",
    type: "road",
    layer: "traffic",
    locked: true,
    hidden: false,
    zIndex: 2,
    centerLine: [
      pointToMeters({ x: geometry.floor.x + 16, y: geometry.roadY }),
      pointToMeters({
        x: geometry.floor.x + geometry.floor.width - 16,
        y: geometry.roadY,
      }),
    ],
    width: toMeters(42),
    direction: "two-way",
  };
  const landmarks: LandmarkElement[] = [
    createLandmark(
      "legacy-grid:entrance",
      "entrance",
      "入口",
      { x: geometry.floor.x + 18, y: geometry.floor.y + 18 },
      3,
    ),
    createLandmark(
      "legacy-grid:exit",
      "exit",
      "出口",
      {
        x: geometry.floor.x + geometry.floor.width - 18,
        y: geometry.floor.y + geometry.floor.height - 18,
      },
      3,
    ),
    createLandmark(
      "legacy-grid:elevator",
      "elevator",
      "电梯",
      { x: MAP_LOGICAL_WIDTH / 2, y: geometry.roadY },
      3,
    ),
  ];
  const elements: ParkingMapElement[] = [road, ...landmarks, ...parkingElements];

  return {
    schemaVersion: 1,
    mapId: `legacy-grid:${firstSpace?.ledgerId ?? "empty"}`,
    ledgerId: firstSpace?.ledgerId ?? "legacy-grid",
    floorNo: firstSpace?.floorNo ?? "UNKNOWN",
    ...(firstSpace?.zoneCode ? { zoneCode: firstSpace.zoneCode } : {}),
    coordinateUnit: "meter",
    accuracy: "visual",
    bounds: {
      minX: 0,
      minY: 0,
      maxX: toMeters(MAP_LOGICAL_WIDTH),
      maxY: toMeters(geometry.logicalHeight),
    },
    elements,
    updatedAt: now,
  };
}

export function legacyGridMetersToRenderUnits(value: number): number {
  return value / LEGACY_GRID_METERS_PER_UNIT;
}
