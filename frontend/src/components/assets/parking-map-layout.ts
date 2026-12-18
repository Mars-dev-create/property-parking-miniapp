export const MAP_LOGICAL_WIDTH = 620;
export const MAP_SLOT_WIDTH = 82;
export const MAP_SLOT_HEIGHT = 46;
export const MAP_COLUMN_GAP = 18;
export const MAP_ROW_GAP = 24;
export const MAP_START_X = 56;
export const MAP_START_Y = 76;
export const MAP_COLUMNS = 5;

const MAP_AISLE_EXTRA = 58;
const MAP_FLOOR_TOP = 34;
const MAP_FLOOR_SIDE = 30;
const MAP_FLOOR_BOTTOM_GAP = 34;

export interface ParkingMapGeometry {
  rowCount: number;
  splitRow: number;
  logicalHeight: number;
  roadY: number;
  floor: {
    x: number;
    y: number;
    width: number;
    height: number;
  };
}

export interface ParkingMapSlotRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

function normalizedPosition(positionOrder: number): number {
  return Math.max(1, Math.floor(positionOrder));
}

export function createParkingMapGeometry(maxPosition: number): ParkingMapGeometry {
  const rowCount = Math.max(1, Math.ceil(normalizedPosition(maxPosition) / MAP_COLUMNS));
  const splitRow = Math.ceil(rowCount / 2);
  const hasCentralAisle = rowCount > 1;
  const rowPitch = MAP_SLOT_HEIGHT + MAP_ROW_GAP;
  const aisleExtra = hasCentralAisle ? MAP_AISLE_EXTRA : 0;
  const contentBottom = MAP_START_Y + rowCount * rowPitch + aisleExtra;
  const logicalHeight = Math.max(430, contentBottom + 48);
  const roadY = hasCentralAisle
    ? MAP_START_Y + splitRow * rowPitch + (MAP_AISLE_EXTRA - MAP_ROW_GAP) / 2
    : contentBottom + 12;

  return {
    rowCount,
    splitRow,
    logicalHeight,
    roadY,
    floor: {
      x: MAP_FLOOR_SIDE,
      y: MAP_FLOOR_TOP,
      width: MAP_LOGICAL_WIDTH - MAP_FLOOR_SIDE * 2,
      height: logicalHeight - MAP_FLOOR_TOP - MAP_FLOOR_BOTTOM_GAP,
    },
  };
}

export function createParkingMapSlotRect(
  positionOrder: number,
  geometry: ParkingMapGeometry,
): ParkingMapSlotRect {
  const index = normalizedPosition(positionOrder) - 1;
  const rowIndex = Math.floor(index / MAP_COLUMNS);
  const aisleOffset = rowIndex >= geometry.splitRow && geometry.rowCount > 1
    ? MAP_AISLE_EXTRA
    : 0;

  return {
    x: MAP_START_X + (index % MAP_COLUMNS) * (MAP_SLOT_WIDTH + MAP_COLUMN_GAP),
    y: MAP_START_Y + rowIndex * (MAP_SLOT_HEIGHT + MAP_ROW_GAP) + aisleOffset,
    width: MAP_SLOT_WIDTH,
    height: MAP_SLOT_HEIGHT,
  };
}

export function fitParkingMapScale(
  viewportWidth: number,
  viewportHeight: number,
  logicalHeight: number,
): number {
  const viewportPadding = 28;
  return Math.min(
    1.2,
    Math.max(
      0.32,
      Math.min(
        (viewportWidth - viewportPadding) / MAP_LOGICAL_WIDTH,
        (viewportHeight - viewportPadding) / logicalHeight,
      ),
    ),
  );
}
