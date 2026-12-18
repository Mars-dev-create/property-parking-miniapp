import type { MapPoint } from "../types";

export type ParkingMapTransformHandle =
  | "body"
  | "rotate"
  | "resize-nw"
  | "resize-ne"
  | "resize-se"
  | "resize-sw";

export type ParkingMapGestureOwner =
  | "canvas-pan"
  | "element-drag"
  | "element-resize"
  | "element-rotate"
  | "viewport-pinch";

export interface IdleParkingMapGesture {
  kind: "idle";
}

export interface ActiveParkingMapGesture {
  kind: "active";
  owner: ParkingMapGestureOwner;
  startedAt: number;
  startScreen: MapPoint;
  currentScreen: MapPoint;
  startMap: MapPoint;
  currentMap: MapPoint;
  elementId?: string;
  selectedIds: string[];
  handle: ParkingMapTransformHandle;
}

export type ParkingMapGestureState =
  | IdleParkingMapGesture
  | ActiveParkingMapGesture;

export interface BeginParkingMapGestureInput {
  screenPoint: MapPoint;
  mapPoint: MapPoint;
  hitElementId?: string;
  selectedIds: readonly string[];
  handle?: ParkingMapTransformHandle;
  touchCount?: number;
  locked?: boolean;
  now?: number;
}

export function createIdleParkingMapGesture(): IdleParkingMapGesture {
  return { kind: "idle" };
}

export function beginParkingMapGesture(
  input: BeginParkingMapGestureInput,
): ActiveParkingMapGesture {
  const handle = input.handle ?? "body";
  let owner: ParkingMapGestureOwner = "canvas-pan";
  if ((input.touchCount ?? 1) >= 2) owner = "viewport-pinch";
  else if (input.hitElementId && !input.locked) {
    owner = handle === "rotate"
      ? "element-rotate"
      : handle.startsWith("resize-")
        ? "element-resize"
        : "element-drag";
  }
  return {
    kind: "active",
    owner,
    startedAt: input.now ?? Date.now(),
    startScreen: { ...input.screenPoint },
    currentScreen: { ...input.screenPoint },
    startMap: { ...input.mapPoint },
    currentMap: { ...input.mapPoint },
    ...(input.hitElementId ? { elementId: input.hitElementId } : {}),
    selectedIds: [...input.selectedIds],
    handle,
  };
}

export function updateParkingMapGesture(
  gesture: ActiveParkingMapGesture,
  screenPoint: MapPoint,
  mapPoint: MapPoint,
): ActiveParkingMapGesture;
export function updateParkingMapGesture(
  gesture: IdleParkingMapGesture,
  screenPoint: MapPoint,
  mapPoint: MapPoint,
): IdleParkingMapGesture;
export function updateParkingMapGesture(
  gesture: ParkingMapGestureState,
  screenPoint: MapPoint,
  mapPoint: MapPoint,
): ParkingMapGestureState {
  if (gesture.kind === "idle") return gesture;
  return {
    ...gesture,
    currentScreen: { ...screenPoint },
    currentMap: { ...mapPoint },
  };
}

export function parkingMapGestureScreenDistance(
  gesture: ParkingMapGestureState,
): number {
  if (gesture.kind === "idle") return 0;
  return Math.hypot(
    gesture.currentScreen.x - gesture.startScreen.x,
    gesture.currentScreen.y - gesture.startScreen.y,
  );
}

export function parkingMapGestureMapDelta(
  gesture: ParkingMapGestureState,
): MapPoint {
  if (gesture.kind === "idle") return { x: 0, y: 0 };
  return {
    x: gesture.currentMap.x - gesture.startMap.x,
    y: gesture.currentMap.y - gesture.startMap.y,
  };
}

export function shouldEnterParkingMapMultiSelect(
  gesture: ParkingMapGestureState,
  now = Date.now(),
  holdMilliseconds = 450,
  movementTolerance = 8,
): boolean {
  return Boolean(
    gesture.kind === "active" &&
    gesture.elementId &&
    now - gesture.startedAt >= holdMilliseconds &&
    parkingMapGestureScreenDistance(gesture) <= movementTolerance,
  );
}
