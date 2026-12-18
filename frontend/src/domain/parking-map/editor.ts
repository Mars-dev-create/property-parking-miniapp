import type { ParkingSpace } from "@/domain/assets/types";

import { normalizeRotation } from "./geometry";
import { cloneParkingMapDocument } from "./schema";
import type {
  LandmarkElement,
  LandmarkType,
  MapPoint,
  ParkingMapDocument,
  ParkingMapElement,
  ParkingSpaceElement,
} from "./types";

export type AddableParkingMapElementType =
  | "parking-space"
  | "road"
  | "column"
  | LandmarkType;

export interface ParkingMapLandmarkDefinition {
  label: string;
  layer: "building" | "traffic" | "facility" | "annotation";
  legacyLayer: "structure" | "traffic" | "landmark";
  width: number;
  height: number;
}

export const PARKING_MAP_LANDMARK_DEFINITIONS: Record<
  LandmarkType,
  ParkingMapLandmarkDefinition
> = {
  wall: { label: "墙体", layer: "building", legacyLayer: "structure", width: 6, height: 0.3 },
  door: { label: "门", layer: "building", legacyLayer: "structure", width: 1.2, height: 0.25 },
  fence: { label: "围栏", layer: "building", legacyLayer: "structure", width: 6, height: 0.18 },
  "building-boundary": { label: "建筑边界", layer: "building", legacyLayer: "structure", width: 8, height: 0.2 },
  "lane-arrow": { label: "车道箭头", layer: "traffic", legacyLayer: "traffic", width: 2.4, height: 0.9 },
  ramp: { label: "坡道", layer: "traffic", legacyLayer: "traffic", width: 5, height: 3 },
  entrance: { label: "入口", layer: "traffic", legacyLayer: "landmark", width: 2, height: 2 },
  exit: { label: "出口", layer: "traffic", legacyLayer: "landmark", width: 2, height: 2 },
  elevator: { label: "电梯", layer: "facility", legacyLayer: "landmark", width: 2, height: 2 },
  "fire-facility": { label: "消防设施", layer: "facility", legacyLayer: "landmark", width: 1.4, height: 1.4 },
  "equipment-room": { label: "设备房", layer: "facility", legacyLayer: "landmark", width: 4, height: 3 },
  "guard-booth": { label: "岗亭", layer: "facility", legacyLayer: "landmark", width: 2.4, height: 2.4 },
  "toll-gate": { label: "收费口", layer: "facility", legacyLayer: "landmark", width: 3, height: 1.2 },
  "fire-lane": { label: "消防通道", layer: "annotation", legacyLayer: "landmark", width: 6, height: 2.5 },
  "no-parking-zone": { label: "禁停区", layer: "annotation", legacyLayer: "landmark", width: 5, height: 4 },
  "pedestrian-zone": { label: "人行区", layer: "annotation", legacyLayer: "landmark", width: 5, height: 2 },
  text: { label: "文字", layer: "annotation", legacyLayer: "landmark", width: 4, height: 1.2 },
  legend: { label: "图例", layer: "annotation", legacyLayer: "landmark", width: 5, height: 3 },
  "custom-marker": { label: "自定义标记", layer: "annotation", legacyLayer: "landmark", width: 2, height: 2 },
};

export function isParkingMapLandmarkType(
  type: string,
): type is LandmarkType {
  return type in PARKING_MAP_LANDMARK_DEFINITIONS;
}

export interface BatchParkingSpacesInput {
  spaces: readonly ParkingSpace[];
  start: MapPoint;
  count: number;
  width: number;
  length: number;
  gap: number;
  rotation: number;
  reverse: boolean;
  idFactory: () => string;
}

function withUpdatedDocument(
  document: ParkingMapDocument,
  elements: ParkingMapElement[],
  now: string,
): ParkingMapDocument {
  return {
    ...cloneParkingMapDocument(document),
    elements,
    updatedAt: now,
  };
}

export function createParkingMapElement(
  type: AddableParkingMapElementType,
  id: string,
  position: MapPoint,
  zIndex: number,
): ParkingMapElement {
  const common = {
    id,
    locked: false,
    hidden: false,
    zIndex,
  } as const;
  if (type === "parking-space") {
    return {
      ...common,
      type,
      layer: "parking",
      center: { ...position },
      width: 2.5,
      length: 5,
      rotation: 0,
      recognition: { source: "manual", confirmed: true },
    };
  }
  if (type === "road") {
    return {
      ...common,
      type,
      layer: "traffic",
      centerLine: [
        { x: position.x - 5, y: position.y },
        { x: position.x + 5, y: position.y },
      ],
      width: 4,
      direction: "two-way",
    };
  }
  if (type === "column") {
    return {
      ...common,
      type,
      layer: "structure",
      geometry: {
        shape: "rectangle",
        center: { ...position },
        width: 0.8,
        height: 0.8,
        rotation: 0,
      },
    };
  }
  const definition = PARKING_MAP_LANDMARK_DEFINITIONS[type];
  return {
    ...common,
    type,
    layer: definition.legacyLayer,
    position: { ...position },
    rotation: 0,
    label: definition.label,
    size: { width: definition.width, height: definition.height },
  } satisfies LandmarkElement;
}

export function appendParkingMapElement(
  document: ParkingMapDocument,
  element: ParkingMapElement,
  now = new Date().toISOString(),
): ParkingMapDocument {
  return withUpdatedDocument(
    document,
    [...document.elements.map((item) => ({ ...item })), element],
    now,
  );
}

export function replaceParkingMapElement(
  document: ParkingMapDocument,
  element: ParkingMapElement,
  now = new Date().toISOString(),
): ParkingMapDocument {
  const index = document.elements.findIndex((item) => item.id === element.id);
  if (index < 0) return document;
  const elements = cloneParkingMapDocument(document).elements;
  elements[index] = element;
  return withUpdatedDocument(document, elements, now);
}

export function removeParkingMapElement(
  document: ParkingMapDocument,
  elementId: string,
  now = new Date().toISOString(),
): ParkingMapDocument {
  if (!document.elements.some((item) => item.id === elementId)) return document;
  return withUpdatedDocument(
    document,
    cloneParkingMapDocument(document).elements.filter((item) => item.id !== elementId),
    now,
  );
}

export function nextParkingMapZIndex(document: ParkingMapDocument): number {
  return document.elements.reduce((maximum, item) => Math.max(maximum, item.zIndex), 0) + 1;
}

export function unboundParkingSpaces(
  document: ParkingMapDocument,
  spaces: readonly ParkingSpace[],
): ParkingSpace[] {
  const boundIds = new Set(
    document.elements.flatMap((element) =>
      element.type === "parking-space" && element.parkingSpaceId
        ? [element.parkingSpaceId]
        : [],
    ),
  );
  return spaces.filter((space) => !boundIds.has(space.id));
}

export function createParkingSpaceRow(
  input: BatchParkingSpacesInput,
): ParkingSpaceElement[] {
  const count = Math.min(
    Math.max(0, Math.floor(input.count)),
    input.spaces.length,
  );
  if (
    count === 0 ||
    input.width <= 0 ||
    input.length <= 0 ||
    input.gap < 0
  ) {
    return [];
  }
  const rotation = normalizeRotation(input.rotation);
  const radians = (rotation * Math.PI) / 180;
  const step = input.width + input.gap;
  const spaces = input.reverse
    ? [...input.spaces.slice(0, count)].reverse()
    : input.spaces.slice(0, count);
  return spaces.map((space, index) => ({
    id: input.idFactory(),
    type: "parking-space",
    layer: "parking",
    locked: false,
    hidden: false,
    zIndex: 10 + index,
    center: {
      x: input.start.x + Math.cos(radians) * step * index,
      y: input.start.y + Math.sin(radians) * step * index,
    },
    width: input.width,
    length: input.length,
    rotation,
    parkingSpaceId: space.id,
    spaceNo: space.spaceNo,
    recognition: { source: "batch", confirmed: true },
  }));
}

export function appendParkingSpaceRow(
  document: ParkingMapDocument,
  input: BatchParkingSpacesInput,
  now = new Date().toISOString(),
): ParkingMapDocument {
  const generated = createParkingSpaceRow(input);
  if (generated.length === 0) return document;
  const baseZIndex = nextParkingMapZIndex(document);
  const elements = generated.map((element, index) => ({
    ...element,
    zIndex: baseZIndex + index,
  }));
  return withUpdatedDocument(
    document,
    [...cloneParkingMapDocument(document).elements, ...elements],
    now,
  );
}

export function getParkingMapPublishErrors(
  document: ParkingMapDocument,
): string[] {
  const boundParkingSpaces = document.elements.filter(
    (element) => element.type === "parking-space" && element.parkingSpaceId,
  );
  if (boundParkingSpaces.length === 0) {
    return ["至少需要绑定一个业务车位后才能发布"];
  }
  return [];
}
