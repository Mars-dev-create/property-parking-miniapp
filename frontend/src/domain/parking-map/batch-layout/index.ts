import type { ParkingSpace } from "@/domain/assets/types";

import { normalizeRotation } from "../geometry";
import { translateParkingMapElement } from "../commands";
import type {
  MapPoint,
  ParkingMapEditorElement,
  ParkingMapEditorParkingSpaceElement,
} from "../types";

export interface ParkingMapArrayInput {
  elements: readonly ParkingMapEditorElement[];
  rows: number;
  columns: number;
  columnStep: number;
  rowStep: number;
  idFactory: () => string;
  batchId: string;
}

export interface ParkingMapMirrorInput {
  elements: readonly ParkingMapEditorElement[];
  axis: "horizontal" | "vertical";
  coordinate: number;
  idFactory: () => string;
  batchId: string;
}

export interface ParkingMapDoubleRowInput {
  elements: readonly ParkingMapEditorParkingSpaceElement[];
  aisleWidth: number;
  facing: "same" | "opposite";
  side: "left" | "right";
  idFactory: () => string;
  batchId: string;
}

export interface ParkingMapAlongPathInput {
  spaces: readonly ParkingSpace[];
  path: readonly MapPoint[];
  count: number;
  width: number;
  length: number;
  gap: number;
  startOffset: number;
  lateralOffset: number;
  idFactory: () => string;
  batchId: string;
  groupId: string;
  zIndexStart: number;
}

export interface ParkingMapAppendRowInput {
  row: readonly ParkingMapEditorParkingSpaceElement[];
  spaces: readonly ParkingSpace[];
  count: number;
  gap: number;
  groupId: string;
  batchId: string;
  zIndexStart: number;
  idFactory: () => string;
}

export interface ParkingMapSplitRowInput {
  row: readonly ParkingMapEditorParkingSpaceElement[];
  splitAt: number;
  firstGroupId: string;
  secondGroupId: string;
  fallbackBatchId: string;
}

interface PathSample {
  point: MapPoint;
  tangent: MapPoint;
  rotation: number;
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function sortParkingRow(
  row: readonly ParkingMapEditorParkingSpaceElement[],
): ParkingMapEditorParkingSpaceElement[] {
  const rotation = row[0]?.rotation ?? 0;
  const radians = rotation * Math.PI / 180;
  const axis = { x: Math.cos(radians), y: Math.sin(radians) };
  return [...row].sort((left, right) =>
    left.center.x * axis.x + left.center.y * axis.y -
      (right.center.x * axis.x + right.center.y * axis.y) ||
    (left.positionOrder ?? Number.MAX_SAFE_INTEGER) -
      (right.positionOrder ?? Number.MAX_SAFE_INTEGER) ||
    left.id.localeCompare(right.id),
  );
}

export function appendParkingSpacesToRow(
  input: ParkingMapAppendRowInput,
): ParkingMapEditorParkingSpaceElement[] {
  const row = sortParkingRow(input.row);
  const reference = row[row.length - 1];
  if (!reference || input.gap < 0) return [];
  const spaces = [...input.spaces]
    .sort((left, right) => left.positionOrder - right.positionOrder)
    .slice(0, Math.max(0, Math.floor(input.count)));
  const radians = reference.rotation * Math.PI / 180;
  const axis = { x: Math.cos(radians), y: Math.sin(radians) };
  const step = reference.width + input.gap;
  return spaces.map((space, index) => ({
    id: input.idFactory(),
    type: "parking-space",
    layer: "parking",
    locked: false,
    hidden: false,
    zIndex: input.zIndexStart + index,
    center: {
      x: reference.center.x + axis.x * step * (index + 1),
      y: reference.center.y + axis.y * step * (index + 1),
    },
    width: reference.width,
    length: reference.length,
    rotation: reference.rotation,
    parkingSpaceId: space.id,
    spaceNo: space.spaceNo,
    positionOrder: space.positionOrder,
    groupId: input.groupId,
    batchId: input.batchId,
    parkingType: reference.parkingType,
    bindingStatus: "bound",
    recognition: { source: "batch", confirmed: true },
  }));
}

export function splitParkingSpaceRow(
  input: ParkingMapSplitRowInput,
): ParkingMapEditorParkingSpaceElement[] {
  const row = sortParkingRow(input.row);
  const splitAt = Math.floor(input.splitAt);
  if (row.length < 2 || splitAt < 1 || splitAt >= row.length) return [];
  const batchId = row[0]?.batchId ?? input.fallbackBatchId;
  return row.map((element, index) => ({
    ...element,
    batchId,
    groupId: index < splitAt ? input.firstGroupId : input.secondGroupId,
  }));
}

function detachedClone(
  element: ParkingMapEditorElement,
  id: string,
  batchId: string,
): ParkingMapEditorElement {
  const duplicated = { ...clone(element), id, locked: false };
  if (duplicated.type !== "parking-space") return duplicated;
  const {
    parkingSpaceId: _parkingSpaceId,
    spaceNo: _spaceNo,
    positionOrder: _positionOrder,
    ...geometry
  } = duplicated;
  return {
    ...geometry,
    batchId,
    groupId: duplicated.groupId ?? batchId,
    bindingStatus: "unmatched",
    recognition: { source: "batch", confirmed: true },
  };
}

export function createParkingMapArray(
  input: ParkingMapArrayInput,
): ParkingMapEditorElement[] {
  const rows = Math.max(1, Math.floor(input.rows));
  const columns = Math.max(1, Math.floor(input.columns));
  const result: ParkingMapEditorElement[] = [];
  for (let row = 0; row < rows; row += 1) {
    for (let column = 0; column < columns; column += 1) {
      if (row === 0 && column === 0) continue;
      const delta = {
        x: column * input.columnStep,
        y: row * input.rowStep,
      };
      for (const element of input.elements) {
        result.push(translateParkingMapElement(
          detachedClone(element, input.idFactory(), input.batchId),
          delta,
        ));
      }
    }
  }
  return result;
}

function mirrorPoint(
  point: MapPoint,
  axis: "horizontal" | "vertical",
  coordinate: number,
): MapPoint {
  return axis === "vertical"
    ? { x: coordinate * 2 - point.x, y: point.y }
    : { x: point.x, y: coordinate * 2 - point.y };
}

function mirrorElement(
  source: ParkingMapEditorElement,
  input: ParkingMapMirrorInput,
): ParkingMapEditorElement {
  const element = detachedClone(source, input.idFactory(), input.batchId);
  if (element.type === "parking-space") {
    return {
      ...element,
      center: mirrorPoint(element.center, input.axis, input.coordinate),
      rotation: normalizeRotation(
        input.axis === "vertical" ? 180 - element.rotation : -element.rotation,
      ),
    };
  }
  if (element.type === "road") {
    return {
      ...element,
      centerLine: element.centerLine.map((point) =>
        mirrorPoint(point, input.axis, input.coordinate),
      ),
    };
  }
  if (element.type === "column") {
    if (element.geometry.shape === "polygon") {
      return {
        ...element,
        geometry: {
          ...element.geometry,
          points: element.geometry.points.map((point) =>
            mirrorPoint(point, input.axis, input.coordinate),
          ),
        },
      };
    }
    return {
      ...element,
      geometry: {
        ...element.geometry,
        center: mirrorPoint(element.geometry.center, input.axis, input.coordinate),
        ...(element.geometry.shape === "rectangle"
          ? {
              rotation: normalizeRotation(
                input.axis === "vertical"
                  ? 180 - element.geometry.rotation
                  : -element.geometry.rotation,
              ),
            }
          : {}),
      },
    } as ParkingMapEditorElement;
  }
  return {
    ...element,
    position: mirrorPoint(element.position, input.axis, input.coordinate),
    rotation: normalizeRotation(
      input.axis === "vertical" ? 180 - element.rotation : -element.rotation,
    ),
  };
}

export function createMirroredParkingMapElements(
  input: ParkingMapMirrorInput,
): ParkingMapEditorElement[] {
  return input.elements.map((element) => mirrorElement(element, input));
}

export function createDoubleParkingRow(
  input: ParkingMapDoubleRowInput,
): ParkingMapEditorParkingSpaceElement[] {
  if (!input.elements.length) return [];
  const reference = input.elements[0]!;
  const radians = reference.rotation * Math.PI / 180;
  const direction = input.side === "left" ? -1 : 1;
  const distance = reference.length + Math.max(0, input.aisleWidth);
  const delta = {
    x: -Math.sin(radians) * distance * direction,
    y: Math.cos(radians) * distance * direction,
  };
  return input.elements.map((source) => {
    const element = detachedClone(
      source,
      input.idFactory(),
      input.batchId,
    ) as ParkingMapEditorParkingSpaceElement;
    const translated = translateParkingMapElement(element, delta) as ParkingMapEditorParkingSpaceElement;
    return {
      ...translated,
      rotation: input.facing === "opposite"
        ? normalizeRotation(translated.rotation + 180)
        : translated.rotation,
    };
  });
}

export function parkingMapPolylineLength(path: readonly MapPoint[]): number {
  return path.slice(1).reduce((length, point, index) => {
    const previous = path[index]!;
    return length + Math.hypot(point.x - previous.x, point.y - previous.y);
  }, 0);
}

export function sampleParkingMapPolyline(
  path: readonly MapPoint[],
  distance: number,
): PathSample | undefined {
  if (path.length < 2) return undefined;
  let remaining = Math.max(0, distance);
  for (let index = 1; index < path.length; index += 1) {
    const start = path[index - 1]!;
    const end = path[index]!;
    const segmentLength = Math.hypot(end.x - start.x, end.y - start.y);
    if (segmentLength === 0) continue;
    if (remaining <= segmentLength || index === path.length - 1) {
      const ratio = Math.min(1, remaining / segmentLength);
      const tangent = {
        x: (end.x - start.x) / segmentLength,
        y: (end.y - start.y) / segmentLength,
      };
      return {
        point: {
          x: start.x + (end.x - start.x) * ratio,
          y: start.y + (end.y - start.y) * ratio,
        },
        tangent,
        rotation: normalizeRotation(Math.atan2(tangent.y, tangent.x) * 180 / Math.PI),
      };
    }
    remaining -= segmentLength;
  }
  return undefined;
}

export function createParkingSpacesAlongPath(
  input: ParkingMapAlongPathInput,
): ParkingMapEditorParkingSpaceElement[] {
  if (input.path.length < 2 || input.width <= 0 || input.length <= 0) return [];
  const spaces = [...input.spaces].sort(
    (left, right) => left.positionOrder - right.positionOrder,
  );
  const count = Math.min(
    Math.max(0, Math.floor(input.count)),
    spaces.length,
  );
  const pathLength = parkingMapPolylineLength(input.path);
  const step = input.width + Math.max(0, input.gap);
  const generated: ParkingMapEditorParkingSpaceElement[] = [];
  for (let index = 0; index < count; index += 1) {
    const pathDistance = input.startOffset + index * step;
    if (pathDistance > pathLength) break;
    const sample = sampleParkingMapPolyline(input.path, pathDistance);
    const space = spaces[index];
    if (!sample || !space) break;
    const normal = { x: -sample.tangent.y, y: sample.tangent.x };
    generated.push({
      id: input.idFactory(),
      type: "parking-space",
      layer: "parking",
      locked: false,
      hidden: false,
      zIndex: input.zIndexStart + index,
      center: {
        x: sample.point.x + normal.x * input.lateralOffset,
        y: sample.point.y + normal.y * input.lateralOffset,
      },
      width: input.width,
      length: input.length,
      rotation: sample.rotation,
      parkingSpaceId: space.id,
      spaceNo: space.spaceNo,
      groupId: input.groupId,
      batchId: input.batchId,
      positionOrder: space.positionOrder,
      parkingType: "standard",
      bindingStatus: "bound",
      recognition: { source: "batch", confirmed: true },
    });
  }
  return generated;
}
