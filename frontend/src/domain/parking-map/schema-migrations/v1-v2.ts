import type {
  ParkingMapDocument,
  ParkingMapEditorDocument,
  ParkingMapEditorElement,
  ParkingMapElement,
  ParkingMapLayerState,
} from "../types";
import { PARKING_MAP_LANDMARK_DEFINITIONS } from "../editor";

export const PARKING_MAP_EDITOR_SCHEMA_VERSION = 2 as const;

export const DEFAULT_PARKING_MAP_LAYERS: readonly ParkingMapLayerState[] = [
  { id: "building", name: "建筑结构", visible: true, locked: false, order: 0 },
  { id: "traffic", name: "道路交通", visible: true, locked: false, order: 1 },
  { id: "parking", name: "车位", visible: true, locked: false, order: 2 },
  { id: "facility", name: "公共设施", visible: true, locked: false, order: 3 },
  { id: "annotation", name: "标注", visible: true, locked: false, order: 4 },
];

export interface ParkingMapMigrationOptions {
  gridSpacing?: number;
  name?: string;
  sceneType?: "underground" | "ground";
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function migrateElement(element: ParkingMapElement): ParkingMapEditorElement {
  if (element.type === "parking-space") {
    return {
      ...clone(element),
      layer: "parking",
      parkingType: "standard",
      bindingStatus: element.parkingSpaceId ? "bound" : "unmatched",
    };
  }
  if (element.type === "road") {
    return { ...clone(element), layer: "traffic" };
  }
  if (element.type === "column") {
    return { ...clone(element), layer: "building" };
  }
  return {
    ...clone(element),
    layer: PARKING_MAP_LANDMARK_DEFINITIONS[element.type].layer,
  };
}

function applyElementMetadata(
  element: ParkingMapEditorElement,
  document: ParkingMapDocument,
): ParkingMapEditorElement {
  if (element.type !== "parking-space") return element;
  const metadata = document.editorV2?.elementMetadata[element.id];
  if (!metadata) return element;
  return {
    ...element,
    ...(metadata.groupId ? { groupId: metadata.groupId } : {}),
    ...(metadata.batchId ? { batchId: metadata.batchId } : {}),
    ...(metadata.positionOrder !== undefined
      ? { positionOrder: metadata.positionOrder }
      : {}),
    parkingType: metadata.parkingType ?? element.parkingType,
    bindingStatus: metadata.bindingStatus ?? element.bindingStatus,
  };
}

export function migrateParkingMapV1ToV2(
  document: ParkingMapDocument,
  options: ParkingMapMigrationOptions = {},
): ParkingMapEditorDocument {
  const extension = document.editorV2?.schemaVersion === 2
    ? document.editorV2
    : undefined;
  const cloned = clone(document);
  delete cloned.editorV2;
  return {
    ...cloned,
    schemaVersion: PARKING_MAP_EDITOR_SCHEMA_VERSION,
    grid: extension
      ? clone(extension.grid)
      : {
          spacing: Math.max(0.1, options.gridSpacing ?? 1),
          visible: true,
          snapping: true,
        },
    layers: extension
      ? clone(extension.layers)
      : DEFAULT_PARKING_MAP_LAYERS.map((layer) => ({ ...layer })),
    editor: extension
      ? clone(extension.editor)
      : {
          name: options.name?.trim() || `${document.floorNo}${document.zoneCode ? `-${document.zoneCode}` : ""} 车库地图`,
          sceneType: options.sceneType ?? "underground",
          calibrated: document.accuracy !== "visual",
          migratedFromVersion: 1,
        },
    elements: document.elements.map((element) =>
      applyElementMetadata(migrateElement(element), document),
    ),
  };
}

function persistElement(element: ParkingMapEditorElement): ParkingMapElement {
  const common = {
    id: element.id,
    type: element.type,
    locked: element.locked,
    hidden: element.hidden,
    zIndex: element.zIndex,
  } as const;
  if (element.type === "parking-space") {
    return {
      ...common,
      type: "parking-space",
      layer: "parking",
      center: clone(element.center),
      width: element.width,
      length: element.length,
      rotation: element.rotation,
      ...(element.parkingSpaceId ? { parkingSpaceId: element.parkingSpaceId } : {}),
      ...(element.spaceNo ? { spaceNo: element.spaceNo } : {}),
      ...(element.recognition ? { recognition: clone(element.recognition) } : {}),
    };
  }
  if (element.type === "road") {
    return {
      ...common,
      type: "road",
      layer: "traffic",
      centerLine: clone(element.centerLine),
      width: element.width,
      direction: element.direction,
    };
  }
  if (element.type === "column") {
    return {
      ...common,
      type: "column",
      layer: "structure",
      geometry: clone(element.geometry),
    };
  }
  return {
    ...common,
    type: element.type,
    layer: PARKING_MAP_LANDMARK_DEFINITIONS[element.type].legacyLayer,
    position: clone(element.position),
    rotation: element.rotation,
    label: element.label,
    ...(element.size ? { size: clone(element.size) } : {}),
  };
}

export function adaptParkingMapV2ToV1(
  document: ParkingMapEditorDocument,
): ParkingMapDocument {
  return {
    schemaVersion: 1,
    mapId: document.mapId,
    ledgerId: document.ledgerId,
    floorNo: document.floorNo,
    ...(document.zoneCode ? { zoneCode: document.zoneCode } : {}),
    coordinateUnit: "meter",
    accuracy: document.accuracy,
    bounds: clone(document.bounds),
    ...(document.background ? { background: clone(document.background) } : {}),
    ...(document.calibration ? { calibration: clone(document.calibration) } : {}),
    elements: document.elements.map(persistElement),
    ...(document.sourceTransform ? { sourceTransform: clone(document.sourceTransform) } : {}),
    editorV2: {
      schemaVersion: 2,
      grid: clone(document.grid),
      layers: clone(document.layers),
      editor: clone(document.editor),
      elementMetadata: Object.fromEntries(
        document.elements
          .filter((element) => element.type === "parking-space")
          .map((element) => [
            element.id,
            {
              ...(element.groupId ? { groupId: element.groupId } : {}),
              ...(element.batchId ? { batchId: element.batchId } : {}),
              ...(element.positionOrder !== undefined
                ? { positionOrder: element.positionOrder }
                : {}),
              parkingType: element.parkingType,
              bindingStatus: element.bindingStatus,
            },
          ]),
      ),
    },
    updatedAt: document.updatedAt,
  };
}

export function cloneParkingMapEditorDocument(
  document: ParkingMapEditorDocument,
): ParkingMapEditorDocument {
  return clone(document);
}
