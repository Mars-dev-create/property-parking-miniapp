import type { ParkingSpace } from "@/domain/assets/types";

import type {
  ParkingMapBindingStatus,
  ParkingMapEditorElement,
  ParkingMapEditorParkingSpaceElement,
} from "../types";

export interface ParkingMapBindingPreviewItem {
  elementId: string;
  currentParkingSpaceId?: string;
  proposedParkingSpaceId?: string;
  proposedSpaceNo?: string;
  positionOrder?: number;
  status: ParkingMapBindingStatus;
  message: string;
}

export interface ParkingMapBindingPreview {
  items: ParkingMapBindingPreviewItem[];
  boundCount: number;
  unmatchedCount: number;
  conflictCount: number;
  invalidCount: number;
  canApply: boolean;
}

function parkingElements(
  elements: readonly ParkingMapEditorElement[],
): ParkingMapEditorParkingSpaceElement[] {
  return elements.filter(
    (element): element is ParkingMapEditorParkingSpaceElement =>
      element.type === "parking-space",
  );
}

export function createParkingMapBindingPreview(
  allElements: readonly ParkingMapEditorElement[],
  targetElementIds: readonly string[],
  spaces: readonly ParkingSpace[],
  manualAssignments: Readonly<Record<string, string>> = {},
): ParkingMapBindingPreview {
  const targets = new Set(targetElementIds);
  const selected = parkingElements(allElements)
    .filter((element) => targets.has(element.id))
    .sort((left, right) =>
      (left.positionOrder ?? Number.MAX_SAFE_INTEGER) -
        (right.positionOrder ?? Number.MAX_SAFE_INTEGER) ||
      left.id.localeCompare(right.id),
    );
  const usedOutside = new Set(
    parkingElements(allElements).flatMap((element) =>
      !targets.has(element.id) && element.parkingSpaceId
        ? [element.parkingSpaceId]
        : [],
    ),
  );
  const knownSpaces = new Map(spaces.map((space) => [space.id, space]));
  const candidates = [...spaces]
    .filter((space) => !usedOutside.has(space.id))
    .sort((left, right) => left.positionOrder - right.positionOrder);
  const proposedIds = new Set<string>();
  const items = selected.map<ParkingMapBindingPreviewItem>((element, index) => {
    const currentInvalid = Boolean(
      element.parkingSpaceId && !knownSpaces.has(element.parkingSpaceId),
    );
    const manualParkingSpaceId = manualAssignments[element.id];
    const candidate = manualParkingSpaceId
      ? knownSpaces.get(manualParkingSpaceId)
      : candidates[index];
    if (!candidate) {
      return {
        elementId: element.id,
        ...(element.parkingSpaceId
          ? { currentParkingSpaceId: element.parkingSpaceId }
          : {}),
        status: currentInvalid || Boolean(manualParkingSpaceId) ? "invalid" : "unmatched",
        message: manualParkingSpaceId
          ? "手动选择的业务车位已失效"
          : currentInvalid
            ? "原绑定已失效，且没有可用业务车位"
            : "业务车位数量不足",
      };
    }
    if (usedOutside.has(candidate.id) || proposedIds.has(candidate.id)) {
      return {
        elementId: element.id,
        ...(element.parkingSpaceId
          ? { currentParkingSpaceId: element.parkingSpaceId }
          : {}),
        proposedParkingSpaceId: candidate.id,
        proposedSpaceNo: candidate.spaceNo,
        positionOrder: candidate.positionOrder,
        status: "conflict",
        message: "该业务车位已被其他地图图元绑定",
      };
    }
    proposedIds.add(candidate.id);
    return {
      elementId: element.id,
      ...(element.parkingSpaceId
        ? { currentParkingSpaceId: element.parkingSpaceId }
        : {}),
      proposedParkingSpaceId: candidate.id,
      proposedSpaceNo: candidate.spaceNo,
      positionOrder: candidate.positionOrder,
      status: "bound",
      message: currentInvalid ? "将替换失效绑定" : "可绑定",
    };
  });
  const count = (status: ParkingMapBindingStatus) =>
    items.filter((item) => item.status === status).length;
  return {
    items,
    boundCount: count("bound"),
    unmatchedCount: count("unmatched"),
    conflictCount: count("conflict"),
    invalidCount: count("invalid"),
    canApply: items.length > 0 && items.every((item) => item.status === "bound"),
  };
}

export function applyParkingMapBindingPreview(
  elements: readonly ParkingMapEditorElement[],
  preview: ParkingMapBindingPreview,
): ParkingMapEditorElement[] {
  if (!preview.canApply) return [...elements];
  const items = new Map(preview.items.map((item) => [item.elementId, item]));
  return elements.map((element) => {
    if (element.type !== "parking-space") return element;
    const item = items.get(element.id);
    if (!item?.proposedParkingSpaceId || !item.proposedSpaceNo) return element;
    return {
      ...element,
      parkingSpaceId: item.proposedParkingSpaceId,
      spaceNo: item.proposedSpaceNo,
      ...(item.positionOrder !== undefined
        ? { positionOrder: item.positionOrder }
        : {}),
      bindingStatus: "bound",
    };
  });
}
