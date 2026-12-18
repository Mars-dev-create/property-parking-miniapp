import type { ParkingSpace } from "@/domain/assets/types";

import {
  createParkingMapElement,
  createParkingSpaceRow,
  PARKING_MAP_LANDMARK_DEFINITIONS,
  type AddableParkingMapElementType,
  type BatchParkingSpacesInput,
} from "./editor";
import type {
  MapPoint,
  ParkingMapEditorDocument,
  ParkingMapEditorElement,
  ParkingMapEditorParkingSpaceElement,
} from "./types";

export function createParkingMapEditorElement(
  type: AddableParkingMapElementType,
  id: string,
  position: MapPoint,
  zIndex: number,
): ParkingMapEditorElement {
  const element = createParkingMapElement(type, id, position, zIndex);
  if (element.type === "parking-space") {
    return {
      ...element,
      layer: "parking",
      parkingType: "standard",
      bindingStatus: "unmatched",
    };
  }
  if (element.type === "road") return { ...element, layer: "traffic" };
  if (element.type === "column") return { ...element, layer: "building" };
  return {
    ...element,
    layer: PARKING_MAP_LANDMARK_DEFINITIONS[element.type].layer,
  };
}

export function nextParkingMapEditorZIndex(
  document: ParkingMapEditorDocument,
): number {
  return document.elements.reduce(
    (maximum, element) => Math.max(maximum, element.zIndex),
    0,
  ) + 1;
}

export function unboundEditorParkingSpaces(
  document: ParkingMapEditorDocument,
  spaces: readonly ParkingSpace[],
): ParkingSpace[] {
  const boundIds = new Set(
    document.elements.flatMap((element) =>
      element.type === "parking-space" && element.parkingSpaceId
        ? [element.parkingSpaceId]
        : [],
    ),
  );
  return spaces
    .filter((space) => !boundIds.has(space.id))
    .sort((left, right) => left.positionOrder - right.positionOrder);
}

export interface EditorParkingSpaceRowInput
  extends Omit<BatchParkingSpacesInput, "spaces"> {
  spaces: readonly ParkingSpace[];
  batchId: string;
  groupId: string;
}

export function createEditorParkingSpaceRow(
  input: EditorParkingSpaceRowInput,
): ParkingMapEditorParkingSpaceElement[] {
  const spaces = [...input.spaces].sort(
    (left, right) => left.positionOrder - right.positionOrder,
  );
  return createParkingSpaceRow({ ...input, spaces }).map((element, index) => ({
    ...element,
    layer: "parking",
    groupId: input.groupId,
    batchId: input.batchId,
    ...(spaces[index]
      ? { positionOrder: spaces[index]!.positionOrder }
      : {}),
    parkingType: "standard",
    bindingStatus: element.parkingSpaceId ? "bound" : "unmatched",
  }));
}
