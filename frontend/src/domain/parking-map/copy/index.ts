import type { ParkingSpace } from "@/domain/assets/types";

import {
  applyParkingMapBindingPreview,
  createParkingMapBindingPreview,
  type ParkingMapBindingPreview,
} from "../binding";
import { cloneParkingMapEditorDocument } from "../schema-migrations/v1-v2";
import type {
  ParkingMapEditorDocument,
  ParkingMapEditorElement,
} from "../types";

export interface CrossFloorCopyInput {
  source: ParkingMapEditorDocument;
  targetMapId: string;
  targetFloorNo: string;
  targetZoneCode?: string;
  targetSpaces: readonly ParkingSpace[];
  idFactory: (sourceId: string) => string;
  now?: string;
}

export interface CrossFloorCopyPreview {
  document: ParkingMapEditorDocument;
  binding: ParkingMapBindingPreview;
  copiedElementCount: number;
  copiedParkingCount: number;
  warnings: string[];
}

function copyElement(
  element: ParkingMapEditorElement,
  input: CrossFloorCopyInput,
): ParkingMapEditorElement {
  const copied = {
    ...JSON.parse(JSON.stringify(element)) as ParkingMapEditorElement,
    id: input.idFactory(element.id),
  };
  if (copied.type !== "parking-space") return copied;
  const {
    parkingSpaceId: _parkingSpaceId,
    spaceNo: _spaceNo,
    positionOrder: _positionOrder,
    ...geometry
  } = copied;
  return {
    ...geometry,
    groupId: copied.groupId
      ? `copy-${input.targetFloorNo}-${copied.groupId}`
      : `copy-${input.targetFloorNo}`,
    batchId: `copy-${input.targetFloorNo}-${copied.batchId ?? "manual"}`,
    bindingStatus: "unmatched",
  };
}

export function createCrossFloorCopyPreview(
  input: CrossFloorCopyInput,
): CrossFloorCopyPreview {
  const elements = input.source.elements.map((element) => copyElement(element, input));
  const parkingIds = elements.flatMap((element) =>
    element.type === "parking-space" ? [element.id] : [],
  );
  const binding = createParkingMapBindingPreview(
    elements,
    parkingIds,
    input.targetSpaces,
  );
  const boundElements = applyParkingMapBindingPreview(elements, binding);
  const warnings: string[] = [];
  if (!binding.canApply) {
    warnings.push(
      `目标楼层有 ${binding.unmatchedCount + binding.conflictCount + binding.invalidCount} 个车位未完成匹配`,
    );
  }
  const baseDocument = {
    ...input.source,
    mapId: input.targetMapId,
    floorNo: input.targetFloorNo.trim().toUpperCase(),
    editor: {
      ...input.source.editor,
      name: `${input.targetFloorNo.trim().toUpperCase()}${input.targetZoneCode ? `-${input.targetZoneCode.trim().toUpperCase()}` : ""} 车库地图`,
    },
    elements: binding.canApply ? boundElements : elements,
    updatedAt: input.now ?? new Date().toISOString(),
  };
  const document = input.targetZoneCode
    ? cloneParkingMapEditorDocument({
        ...baseDocument,
        zoneCode: input.targetZoneCode.trim().toUpperCase(),
      })
    : (() => {
        const { zoneCode: _zoneCode, ...withoutZone } = baseDocument;
        return cloneParkingMapEditorDocument(withoutZone);
      })();
  return {
    document,
    binding,
    copiedElementCount: elements.length,
    copiedParkingCount: parkingIds.length,
    warnings,
  };
}
