import { elementBounds } from "../geometry";
import type {
  MapBounds,
  ParkingMapEditorElement,
} from "../types";

export interface ParkingMapSelection {
  ids: string[];
  mode: "single" | "multiple";
}

export function createParkingMapSelection(): ParkingMapSelection {
  return { ids: [], mode: "single" };
}

export function selectParkingMapElement(
  selection: ParkingMapSelection,
  elementId: string,
  additive = false,
): ParkingMapSelection {
  if (!additive && selection.mode === "single") {
    return { ids: [elementId], mode: "single" };
  }
  const selected = new Set(selection.ids);
  if (selected.has(elementId)) selected.delete(elementId);
  else selected.add(elementId);
  return { ids: [...selected], mode: "multiple" };
}

export function beginParkingMapMultiSelection(
  selection: ParkingMapSelection,
  elementId: string,
): ParkingMapSelection {
  const selected = new Set(selection.ids);
  selected.add(elementId);
  return { ids: [...selected], mode: "multiple" };
}

export function clearParkingMapSelection(): ParkingMapSelection {
  return createParkingMapSelection();
}

export function selectedParkingMapElements(
  selection: ParkingMapSelection,
  elements: readonly ParkingMapEditorElement[],
): ParkingMapEditorElement[] {
  const ids = new Set(selection.ids);
  return elements.filter((element) => ids.has(element.id));
}

export function parkingMapSelectionBounds(
  elements: readonly ParkingMapEditorElement[],
): MapBounds | undefined {
  const first = elements[0];
  if (!first) return undefined;
  return elements.slice(1).reduce<MapBounds>((bounds, element) => {
    const next = elementBounds(element);
    return {
      minX: Math.min(bounds.minX, next.minX),
      minY: Math.min(bounds.minY, next.minY),
      maxX: Math.max(bounds.maxX, next.maxX),
      maxY: Math.max(bounds.maxY, next.maxY),
    };
  }, elementBounds(first));
}
