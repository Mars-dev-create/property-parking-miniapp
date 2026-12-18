import type {
  ColumnElement,
  LandmarkElement,
  MapBounds,
  MapPoint,
  ParkingMapElement,
  ParkingMapEditorColumnElement,
  ParkingMapEditorElement,
  ParkingMapEditorLandmarkElement,
  ParkingMapEditorParkingSpaceElement,
  ParkingMapEditorRoadElement,
  ParkingSpaceElement,
  RoadElement,
} from "./types";

export function normalizeRotation(rotation: number): number {
  return ((rotation % 360) + 360) % 360;
}

export function boundsWidth(bounds: MapBounds): number {
  return bounds.maxX - bounds.minX;
}

export function boundsHeight(bounds: MapBounds): number {
  return bounds.maxY - bounds.minY;
}

export function isFinitePoint(point: MapPoint): boolean {
  return Number.isFinite(point.x) && Number.isFinite(point.y);
}

export function boundsForPoints(points: readonly MapPoint[]): MapBounds {
  if (points.length === 0) {
    return { minX: 0, minY: 0, maxX: 0, maxY: 0 };
  }
  const firstPoint = points[0]!;
  return points.reduce<MapBounds>(
    (bounds, point) => ({
      minX: Math.min(bounds.minX, point.x),
      minY: Math.min(bounds.minY, point.y),
      maxX: Math.max(bounds.maxX, point.x),
      maxY: Math.max(bounds.maxY, point.y),
    }),
    {
      minX: firstPoint.x,
      minY: firstPoint.y,
      maxX: firstPoint.x,
      maxY: firstPoint.y,
    },
  );
}

export function expandBounds(bounds: MapBounds, amount: number): MapBounds {
  return {
    minX: bounds.minX - amount,
    minY: bounds.minY - amount,
    maxX: bounds.maxX + amount,
    maxY: bounds.maxY + amount,
  };
}

export function pointInBounds(point: MapPoint, bounds: MapBounds): boolean {
  return (
    point.x >= bounds.minX &&
    point.x <= bounds.maxX &&
    point.y >= bounds.minY &&
    point.y <= bounds.maxY
  );
}

export function rotatedRectangleCorners(
  center: MapPoint,
  width: number,
  height: number,
  rotation: number,
): [MapPoint, MapPoint, MapPoint, MapPoint] {
  const radians = (normalizeRotation(rotation) * Math.PI) / 180;
  const cosine = Math.cos(radians);
  const sine = Math.sin(radians);
  const halfWidth = width / 2;
  const halfHeight = height / 2;
  const localPoints: [MapPoint, MapPoint, MapPoint, MapPoint] = [
    { x: -halfWidth, y: -halfHeight },
    { x: halfWidth, y: -halfHeight },
    { x: halfWidth, y: halfHeight },
    { x: -halfWidth, y: halfHeight },
  ];
  return localPoints.map((point) => ({
    x: center.x + point.x * cosine - point.y * sine,
    y: center.y + point.x * sine + point.y * cosine,
  })) as [MapPoint, MapPoint, MapPoint, MapPoint];
}

export function pointInRotatedRectangle(
  point: MapPoint,
  center: MapPoint,
  width: number,
  height: number,
  rotation: number,
): boolean {
  const radians = (-normalizeRotation(rotation) * Math.PI) / 180;
  const cosine = Math.cos(radians);
  const sine = Math.sin(radians);
  const deltaX = point.x - center.x;
  const deltaY = point.y - center.y;
  const localX = deltaX * cosine - deltaY * sine;
  const localY = deltaX * sine + deltaY * cosine;
  return Math.abs(localX) <= width / 2 && Math.abs(localY) <= height / 2;
}

export function pointInPolygon(
  point: MapPoint,
  polygon: readonly MapPoint[],
): boolean {
  if (polygon.length < 3) return false;
  let inside = false;
  for (let current = 0, previous = polygon.length - 1; current < polygon.length; previous = current, current += 1) {
    const currentPoint = polygon[current]!;
    const previousPoint = polygon[previous]!;
    const crosses =
      currentPoint.y > point.y !== previousPoint.y > point.y &&
      point.x <
        ((previousPoint.x - currentPoint.x) * (point.y - currentPoint.y)) /
          (previousPoint.y - currentPoint.y) +
          currentPoint.x;
    if (crosses) inside = !inside;
  }
  return inside;
}

function polygonAxes(points: readonly MapPoint[]): MapPoint[] {
  return points.map((point, index) => {
    const next = points[(index + 1) % points.length]!;
    const edge = { x: next.x - point.x, y: next.y - point.y };
    const length = Math.max(Math.hypot(edge.x, edge.y), Number.EPSILON);
    return { x: -edge.y / length, y: edge.x / length };
  });
}

function projectPolygon(
  points: readonly MapPoint[],
  axis: MapPoint,
): { min: number; max: number } {
  const values = points.map((point) => point.x * axis.x + point.y * axis.y);
  return { min: Math.min(...values), max: Math.max(...values) };
}

/** 使用分离轴定理判断两个凸多边形是否有显著交叠。 */
export function convexPolygonsOverlap(
  left: readonly MapPoint[],
  right: readonly MapPoint[],
  minimumOverlap = 0,
): boolean {
  if (left.length < 3 || right.length < 3) return false;
  return [...polygonAxes(left), ...polygonAxes(right)].every((axis) => {
    const leftProjection = projectPolygon(left, axis);
    const rightProjection = projectPolygon(right, axis);
    const overlap = Math.min(leftProjection.max, rightProjection.max) -
      Math.max(leftProjection.min, rightProjection.min);
    return overlap > minimumOverlap;
  });
}

function distanceToSegment(
  point: MapPoint,
  start: MapPoint,
  end: MapPoint,
): number {
  const lengthSquared = (end.x - start.x) ** 2 + (end.y - start.y) ** 2;
  if (lengthSquared === 0) return Math.hypot(point.x - start.x, point.y - start.y);
  const projection = Math.max(
    0,
    Math.min(
      1,
      ((point.x - start.x) * (end.x - start.x) +
        (point.y - start.y) * (end.y - start.y)) /
        lengthSquared,
    ),
  );
  const projectedPoint = {
    x: start.x + projection * (end.x - start.x),
    y: start.y + projection * (end.y - start.y),
  };
  return Math.hypot(point.x - projectedPoint.x, point.y - projectedPoint.y);
}

function parkingSpaceBounds(
  element: ParkingSpaceElement | ParkingMapEditorParkingSpaceElement,
): MapBounds {
  return boundsForPoints(
    rotatedRectangleCorners(
      element.center,
      element.width,
      element.length,
      element.rotation,
    ),
  );
}

function roadBounds(element: RoadElement | ParkingMapEditorRoadElement): MapBounds {
  return expandBounds(boundsForPoints(element.centerLine), element.width / 2);
}

function columnBounds(
  element: ColumnElement | ParkingMapEditorColumnElement,
): MapBounds {
  const geometry = element.geometry;
  if (geometry.shape === "circle") {
    return {
      minX: geometry.center.x - geometry.radius,
      minY: geometry.center.y - geometry.radius,
      maxX: geometry.center.x + geometry.radius,
      maxY: geometry.center.y + geometry.radius,
    };
  }
  if (geometry.shape === "rectangle") {
    return boundsForPoints(
      rotatedRectangleCorners(
        geometry.center,
        geometry.width,
        geometry.height,
        geometry.rotation,
      ),
    );
  }
  return boundsForPoints(geometry.points);
}

function landmarkBounds(
  element: LandmarkElement | ParkingMapEditorLandmarkElement,
): MapBounds {
  const width = element.size?.width ?? 0.8;
  const height = element.size?.height ?? 0.8;
  return boundsForPoints(
    rotatedRectangleCorners(
      element.position,
      width,
      height,
      element.rotation,
    ),
  );
}

export function elementBounds(
  element: ParkingMapElement | ParkingMapEditorElement,
): MapBounds {
  if (element.type === "parking-space") return parkingSpaceBounds(element);
  if (element.type === "road") return roadBounds(element);
  if (element.type === "column") return columnBounds(element);
  return landmarkBounds(element);
}

export function pointHitsElement(
  point: MapPoint,
  element: ParkingMapElement | ParkingMapEditorElement,
  tolerance = 0,
): boolean {
  if (element.hidden || !pointInBounds(point, expandBounds(elementBounds(element), tolerance))) {
    return false;
  }
  if (element.type === "parking-space") {
    return pointInRotatedRectangle(
      point,
      element.center,
      element.width + tolerance * 2,
      element.length + tolerance * 2,
      element.rotation,
    );
  }
  if (element.type === "road") {
    return element.centerLine.slice(1).some((end, index) =>
      distanceToSegment(point, element.centerLine[index]!, end) <=
      element.width / 2 + tolerance,
    );
  }
  if (element.type === "column") {
    const geometry = element.geometry;
    if (geometry.shape === "circle") {
      return (
        Math.hypot(point.x - geometry.center.x, point.y - geometry.center.y) <=
        geometry.radius + tolerance
      );
    }
    if (geometry.shape === "rectangle") {
      return pointInRotatedRectangle(
        point,
        geometry.center,
        geometry.width + tolerance * 2,
        geometry.height + tolerance * 2,
        geometry.rotation,
      );
    }
    return pointInPolygon(point, geometry.points);
  }
  const size = element.size ?? { width: 0.8, height: 0.8 };
  return pointInRotatedRectangle(
    point,
    element.position,
    size.width + tolerance * 2,
    size.height + tolerance * 2,
    element.rotation,
  );
}
