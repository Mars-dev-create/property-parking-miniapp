import type { MapBounds, MapPoint } from "@/domain/parking-map/types";

interface IndexedItem<T> {
  item: T;
  bounds: MapBounds;
}
function intersects(left: MapBounds, right: MapBounds): boolean {
  return !(
    left.maxX < right.minX ||
    left.minX > right.maxX ||
    left.maxY < right.minY ||
    left.minY > right.maxY
  );
}

export class GridSpatialIndex<T> {
  private readonly cells = new Map<string, Set<IndexedItem<T>>>();
  private readonly entries: IndexedItem<T>[] = [];

  constructor(private readonly cellSize: number) {
    if (!Number.isFinite(cellSize) || cellSize <= 0) {
      throw new Error("Spatial index cell size must be greater than 0");
    }
  }

  add(item: T, bounds: MapBounds): void {
    const entry = { item, bounds: { ...bounds } };
    this.entries.push(entry);
    this.visitCellKeys(bounds, (key) => {
      const cell = this.cells.get(key) ?? new Set<IndexedItem<T>>();
      cell.add(entry);
      this.cells.set(key, cell);
    });
  }

  queryPoint(point: MapPoint, tolerance = 0): T[] {
    return this.queryBounds({
      minX: point.x - tolerance,
      minY: point.y - tolerance,
      maxX: point.x + tolerance,
      maxY: point.y + tolerance,
    });
  }

  queryBounds(bounds: MapBounds): T[] {
    const candidates = new Set<IndexedItem<T>>();
    this.visitCellKeys(bounds, (key) => {
      for (const entry of this.cells.get(key) ?? []) candidates.add(entry);
    });
    return [...candidates]
      .filter((entry) => intersects(entry.bounds, bounds))
      .map((entry) => entry.item);
  }

  get size(): number {
    return this.entries.length;
  }

  private visitCellKeys(bounds: MapBounds, visit: (key: string) => void): void {
    const minColumn = Math.floor(bounds.minX / this.cellSize);
    const maxColumn = Math.floor(bounds.maxX / this.cellSize);
    const minRow = Math.floor(bounds.minY / this.cellSize);
    const maxRow = Math.floor(bounds.maxY / this.cellSize);
    for (let row = minRow; row <= maxRow; row += 1) {
      for (let column = minColumn; column <= maxColumn; column += 1) {
        visit(`${column}:${row}`);
      }
    }
  }
}
