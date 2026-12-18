import {
  createParkingMapGeometry,
  type ParkingMapGeometry,
  type ParkingMapSlotRect,
} from "@/components/assets/parking-map-layout";
import { getParkingDisplayStatus } from "@/domain/assets/rules";
import type {
  ParkingDisplayStatus,
  ParkingSpace,
} from "@/domain/assets/types";
import type { MapBounds } from "@/domain/parking-map/types";
import { elementBounds } from "@/domain/parking-map/geometry";
import type { ParkingMapDocument } from "@/domain/parking-map/types";

import { GridSpatialIndex } from "./SpatialIndex";
import {
  createLegacyGridParkingMapDocument,
  legacyGridMetersToRenderUnits,
} from "./legacy-grid-adapter";

export interface ParkingMapSceneSlot extends ParkingMapSlotRect {
  space: ParkingSpace;
  status: ParkingDisplayStatus;
}

export interface ParkingMapScene {
  document: ParkingMapDocument;
  usesAuthoredDocument: boolean;
  bounds: MapBounds;
  geometry: ParkingMapGeometry;
  slots: ParkingMapSceneSlot[];
  slotIndex: GridSpatialIndex<ParkingMapSceneSlot>;
}

export function createParkingMapScene(
  spaces: readonly ParkingSpace[],
  authoredDocument?: ParkingMapDocument,
): ParkingMapScene {
  const document = authoredDocument ?? createLegacyGridParkingMapDocument(spaces);
  const maxPosition = spaces.reduce(
    (maximum, space) => Math.max(maximum, space.positionOrder),
    1,
  );
  const geometry = createParkingMapGeometry(maxPosition);
  const slotIndex = new GridSpatialIndex<ParkingMapSceneSlot>(120);
  const spacesById = new Map(spaces.map((space) => [space.id, space]));
  const slots = document.elements.flatMap((element) => {
    if (element.type !== "parking-space" || !element.parkingSpaceId) return [];
    const space = spacesById.get(element.parkingSpaceId);
    if (!space) return [];
    const bounds = elementBounds(element);
    const rect = authoredDocument
      ? {
          x: legacyGridMetersToRenderUnits(element.center.x - element.width / 2),
          y: legacyGridMetersToRenderUnits(element.center.y - element.length / 2),
          width: legacyGridMetersToRenderUnits(element.width),
          height: legacyGridMetersToRenderUnits(element.length),
        }
      : {
          x: legacyGridMetersToRenderUnits(bounds.minX),
          y: legacyGridMetersToRenderUnits(bounds.minY),
          width: legacyGridMetersToRenderUnits(bounds.maxX - bounds.minX),
          height: legacyGridMetersToRenderUnits(bounds.maxY - bounds.minY),
        };
    const slot: ParkingMapSceneSlot = {
      space,
      status: getParkingDisplayStatus(space),
      ...rect,
    };
    slotIndex.add(slot, {
      minX: rect.x,
      minY: rect.y,
      maxX: rect.x + rect.width,
      maxY: rect.y + rect.height,
    });
    return [slot];
  });
  return {
    document,
    usesAuthoredDocument: authoredDocument !== undefined,
    bounds: {
      minX: legacyGridMetersToRenderUnits(document.bounds.minX),
      minY: legacyGridMetersToRenderUnits(document.bounds.minY),
      maxX: legacyGridMetersToRenderUnits(document.bounds.maxX),
      maxY: legacyGridMetersToRenderUnits(document.bounds.maxY),
    },
    geometry,
    slots,
    slotIndex,
  };
}
