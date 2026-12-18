import { elementBounds } from "../geometry";
import type {
  MapBounds,
  ParkingMapEditorElement,
} from "../types";

export interface ParkingMapSpatialIndex {
  readonly cellSize: number;
  readonly elementCount: number;
  readonly cellCount: number;
  query(bounds: MapBounds): ParkingMapEditorElement[];
}

function intersects(left: MapBounds, right: MapBounds): boolean {
  return !(
    left.maxX < right.minX ||
    left.minX > right.maxX ||
    left.maxY < right.minY ||
    left.minY > right.maxY
  );
}

function cellRange(bounds: MapBounds, cellSize: number): MapBounds {
  return {
    minX: Math.floor(bounds.minX / cellSize),
    minY: Math.floor(bounds.minY / cellSize),
    maxX: Math.floor(bounds.maxX / cellSize),
    maxY: Math.floor(bounds.maxY / cellSize),
  };
}

function cellKey(x: number, y: number): string {
  return `${x}:${y}`;
}

/** 单图最多 500 个图元，固定网格可提供稳定且跨端一致的候选集。 */
export function createParkingMapSpatialIndex(
  elements: readonly ParkingMapEditorElement[],
  requestedCellSize = 8,
): ParkingMapSpatialIndex {
  const cellSize = Math.max(0.5, requestedCellSize);
  const elementsById = new Map(elements.map((element) => [element.id, element]));
  const boundsById = new Map<string, MapBounds>();
  const cells = new Map<string, string[]>();

  for (const element of elements) {
    const bounds = elementBounds(element);
    boundsById.set(element.id, bounds);
    const range = cellRange(bounds, cellSize);
    for (let x = range.minX; x <= range.maxX; x += 1) {
      for (let y = range.minY; y <= range.maxY; y += 1) {
        const key = cellKey(x, y);
        const ids = cells.get(key);
        if (ids) ids.push(element.id);
        else cells.set(key, [element.id]);
      }
    }
  }

  return {
    cellSize,
    elementCount: elements.length,
    cellCount: cells.size,
    query(bounds) {
      const range = cellRange(bounds, cellSize);
      const ids = new Set<string>();
      for (let x = range.minX; x <= range.maxX; x += 1) {
        for (let y = range.minY; y <= range.maxY; y += 1) {
          for (const id of cells.get(cellKey(x, y)) ?? []) ids.add(id);
        }
      }
      return [...ids].flatMap((id) => {
        const element = elementsById.get(id);
        const elementBox = boundsById.get(id);
        return element && elementBox && intersects(elementBox, bounds)
          ? [element]
          : [];
      });
    },
  };
}
