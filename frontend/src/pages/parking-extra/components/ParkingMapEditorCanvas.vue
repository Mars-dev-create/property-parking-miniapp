<script setup lang="ts">
import {
  getCurrentInstance,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  watch,
} from "vue";

import AppIcon from "@/components/base/AppIcon.vue";
import {
  createMoveElementsCommand,
  createResizeElementsCommand,
  createRotateElementsCommand,
  type ParkingMapCommand,
} from "@/domain/parking-map/commands";
import {
  beginParkingMapGesture,
  createIdleParkingMapGesture,
  parkingMapGestureMapDelta,
  parkingMapGestureScreenDistance,
  shouldEnterParkingMapMultiSelect,
  updateParkingMapGesture,
  type ParkingMapGestureState,
  type ParkingMapTransformHandle,
} from "@/domain/parking-map/gestures";
import {
  pointHitsElement,
  rotatedRectangleCorners,
} from "@/domain/parking-map/geometry";
import { cloneParkingMapEditorDocument } from "@/domain/parking-map/schema-migrations/v1-v2";
import { parkingMapSelectionBounds } from "@/domain/parking-map/selection";
import {
  createParkingMapSpatialIndex,
  type ParkingMapSpatialIndex,
} from "@/domain/parking-map/spatial-index";
import {
  snapParkingMapRotation,
  snapParkingMapTranslation,
  type ParkingMapSnapGuide,
} from "@/domain/parking-map/snapping";
import {
  fitBoundsToViewport,
  panViewport,
  screenDistanceToMap,
  screenToMap,
  zoomViewportAtPoint,
} from "@/domain/parking-map/transforms";
import type {
  MapBounds,
  MapPoint,
  ParkingMapEditorDocument,
  ParkingMapEditorElement,
  ViewportTransform,
} from "@/domain/parking-map/types";
import type { CanvasDrawingContext } from "@/renderers/parking-map/Canvas2DMapRenderer";
import {
  createSameLayerCanvasDrawingContext,
  type SameLayerCanvasNode,
} from "@/renderers/parking-map/SameLayerCanvasContext";

const props = withDefaults(defineProps<{
  document?: ParkingMapEditorDocument;
  selectedIds?: string[];
  selectionMode?: "single" | "multiple";
}>(), {
  selectedIds: () => [],
  selectionMode: "single",
});

const emit = defineEmits<{
  selection: [elementId: string, action: "replace" | "toggle" | "multi-start"];
  emptyTap: [point: MapPoint];
  command: [command: ParkingMapCommand];
}>();

const STATIC_CANVAS_ID = "parking-map-editor-static-canvas";
const DYNAMIC_CANVAS_ID = "parking-map-editor-dynamic-canvas";
const MIN_SCALE = 0.15;
const MAX_SCALE = 20;
const MOVE_THRESHOLD_PX = 3;
const HANDLE_HIT_RADIUS_PX = 22;
const HANDLE_VISUAL_RADIUS_PX = 6;
const ROTATE_HANDLE_OFFSET_PX = 34;
const instance = getCurrentInstance();
const width = ref(340);
const height = ref(420);
const left = ref(0);
const top = ref(0);
const transform = ref<ViewportTransform>({ scale: 1, offsetX: 0, offsetY: 0 });

let staticContext: CanvasDrawingContext | undefined;
let dynamicContext: CanvasDrawingContext | undefined;
let animationNode: SameLayerCanvasNode | undefined;
let spatialIndex: ParkingMapSpatialIndex = createParkingMapSpatialIndex([]);
let gesture: ParkingMapGestureState = createIdleParkingMapGesture();
let gestureDocument: ParkingMapEditorDocument | undefined;
let previewDocument: ParkingMapEditorDocument | undefined;
let pendingCommand: ParkingMapCommand | undefined;
let snapGuides: ParkingMapSnapGuide[] = [];
let gestureSelectionBounds: MapBounds | undefined;
let pinchDistance = 0;
let lastTouchEndAt = 0;
let mouseActive = false;
let longPressTriggered = false;
let longPressTimer: ReturnType<typeof setTimeout> | undefined;
let drawFrame:
  | { kind: "node" | "window"; handle: number }
  | { kind: "timer"; handle: ReturnType<typeof setTimeout> }
  | undefined;
let staticLayerDirty = true;
let dynamicLayerDirty = true;

interface TouchLike {
  clientX: number;
  clientY: number;
  x?: number;
  y?: number;
}

interface TouchesLike {
  length: number;
  item?: (index: number) => TouchLike | null;
  [index: number]: TouchLike | undefined;
}

interface CanvasNodeResult {
  node?: SameLayerCanvasNode;
  width?: number;
  height?: number;
  left?: number;
  top?: number;
}

function touchAt(
  touches: TouchesLike | undefined,
  index: number,
): TouchLike | undefined {
  if (!touches) return undefined;
  return touches.item?.(index) ?? touches[index];
}

function eventTouches(event: Event): TouchesLike {
  return (event as TouchEvent).touches as TouchesLike;
}

function localPoint(touch: TouchLike): MapPoint {
  if (Number.isFinite(touch.clientX) && Number.isFinite(touch.clientY)) {
    return {
      x: touch.clientX - left.value,
      y: touch.clientY - top.value,
    };
  }
  if (Number.isFinite(touch.x) && Number.isFinite(touch.y)) {
    return { x: touch.x!, y: touch.y! };
  }
  return { x: 0, y: 0 };
}

function mousePoint(event: MouseEvent): MapPoint {
  if (Number.isFinite(event.offsetX) && Number.isFinite(event.offsetY)) {
    return { x: event.offsetX, y: event.offsetY };
  }
  return { x: event.clientX - left.value, y: event.clientY - top.value };
}

function distance(touches: TouchesLike): number {
  const first = touchAt(touches, 0);
  const second = touchAt(touches, 1);
  return first && second
    ? Math.hypot(second.clientX - first.clientX, second.clientY - first.clientY)
    : 0;
}

function anchor(touches: TouchesLike): MapPoint | undefined {
  const first = touchAt(touches, 0);
  const second = touchAt(touches, 1);
  if (!first || !second) return undefined;
  const firstPoint = localPoint(first);
  const secondPoint = localPoint(second);
  return {
    x: (firstPoint.x + secondPoint.x) / 2,
    y: (firstPoint.y + secondPoint.y) / 2,
  };
}

function mapToCanvas(point: MapPoint): MapPoint {
  return {
    x: point.x * transform.value.scale + transform.value.offsetX,
    y: point.y * transform.value.scale + transform.value.offsetY,
  };
}

function screenBounds(bounds: MapBounds): MapBounds {
  const minimum = mapToCanvas({ x: bounds.minX, y: bounds.minY });
  const maximum = mapToCanvas({ x: bounds.maxX, y: bounds.maxY });
  return {
    minX: minimum.x,
    minY: minimum.y,
    maxX: maximum.x,
    maxY: maximum.y,
  };
}

function drawPolygon(
  canvas: CanvasDrawingContext,
  points: readonly MapPoint[],
): void {
  const first = points[0];
  if (!first) return;
  canvas.beginPath();
  canvas.moveTo(first.x, first.y);
  for (const point of points.slice(1)) canvas.lineTo(point.x, point.y);
  canvas.lineTo(first.x, first.y);
  canvas.fill();
  canvas.stroke();
}

function drawGrid(
  canvas: CanvasDrawingContext,
  document: ParkingMapEditorDocument,
): void {
  if (!document.grid.visible) return;
  const spacing = Math.max(0.1, document.grid.spacing);
  const startX = Math.ceil(document.bounds.minX / spacing) * spacing;
  const startY = Math.ceil(document.bounds.minY / spacing) * spacing;
  canvas.setStrokeStyle("#263b43");
  canvas.setLineWidth(1);
  canvas.setGlobalAlpha(0.72);
  canvas.beginPath();
  for (let x = startX; x <= document.bounds.maxX; x += spacing) {
    const topPoint = mapToCanvas({ x, y: document.bounds.minY });
    const bottomPoint = mapToCanvas({ x, y: document.bounds.maxY });
    if (topPoint.x < -1 || topPoint.x > width.value + 1) continue;
    canvas.moveTo(topPoint.x, topPoint.y);
    canvas.lineTo(bottomPoint.x, bottomPoint.y);
  }
  for (let y = startY; y <= document.bounds.maxY; y += spacing) {
    const leftPoint = mapToCanvas({ x: document.bounds.minX, y });
    const rightPoint = mapToCanvas({ x: document.bounds.maxX, y });
    if (leftPoint.y < -1 || leftPoint.y > height.value + 1) continue;
    canvas.moveTo(leftPoint.x, leftPoint.y);
    canvas.lineTo(rightPoint.x, rightPoint.y);
  }
  canvas.stroke();
  canvas.setGlobalAlpha(1);
}

function drawElement(
  canvas: CanvasDrawingContext,
  element: ParkingMapEditorElement,
  selected: boolean,
): void {
  if (element.hidden) return;
  const layerColors = {
    building: { fill: "#52616b", stroke: "#aebbc3" },
    traffic: { fill: "#8a6427", stroke: "#f0bf62" },
    parking: { fill: "#2f6bff", stroke: "#83a8ff" },
    facility: { fill: "#207a72", stroke: "#6ed2c6" },
    annotation: { fill: "#7a465f", stroke: "#e7a8c4" },
  } as const;
  const colors = layerColors[element.layer];
  canvas.setFillStyle(colors.fill);
  canvas.setStrokeStyle(
    selected ? "#ffffff" : colors.stroke,
  );
  canvas.setLineWidth(selected ? 2.5 : 1.5);
  if (element.type === "parking-space") {
    const points = rotatedRectangleCorners(
      element.center,
      element.width,
      element.length,
      element.rotation,
    ).map(mapToCanvas);
    drawPolygon(canvas, points);
    canvas.setFillStyle("#ffffff");
    canvas.setFontSize(10);
    canvas.setTextAlign("center");
    const center = mapToCanvas(element.center);
    canvas.fillText(element.spaceNo ?? "未绑定", center.x, center.y + 3);
    return;
  }
  if (element.type === "road") {
    const first = element.centerLine[0];
    if (!first) return;
    canvas.setLineWidth(Math.max(4, element.width * transform.value.scale));
    canvas.beginPath();
    const start = mapToCanvas(first);
    canvas.moveTo(start.x, start.y);
    for (const point of element.centerLine.slice(1)) {
      const next = mapToCanvas(point);
      canvas.lineTo(next.x, next.y);
    }
    canvas.stroke();
    return;
  }
  if (element.type === "column") {
    const geometry = element.geometry;
    canvas.setFillStyle("#51686f");
    if (geometry.shape === "circle") {
      const center = mapToCanvas(geometry.center);
      canvas.beginPath();
      canvas.arc(
        center.x,
        center.y,
        geometry.radius * transform.value.scale,
        0,
        Math.PI * 2,
      );
      canvas.fill();
      canvas.stroke();
    } else if (geometry.shape === "rectangle") {
      drawPolygon(
        canvas,
        rotatedRectangleCorners(
          geometry.center,
          geometry.width,
          geometry.height,
          geometry.rotation,
        ).map(mapToCanvas),
      );
    } else {
      drawPolygon(canvas, geometry.points.map(mapToCanvas));
    }
    return;
  }
  if (element.size) {
    drawPolygon(
      canvas,
      rotatedRectangleCorners(
        element.position,
        element.size.width,
        element.size.height,
        element.rotation,
      ).map(mapToCanvas),
    );
  }
  const position = mapToCanvas(element.position);
  canvas.setFillStyle("#ffffff");
  canvas.setFontSize(element.type === "text" ? 14 : 11);
  canvas.setTextAlign("center");
  canvas.fillText(element.label, position.x, position.y + 4);
}

function currentSelectionBounds(
  document: ParkingMapEditorDocument,
): MapBounds | undefined {
  const selected = new Set(props.selectedIds);
  return parkingMapSelectionBounds(
    document.elements.filter((element) => selected.has(element.id)),
  );
}

function transformHandles(bounds: MapBounds): Record<ParkingMapTransformHandle, MapPoint> {
  const box = screenBounds(bounds);
  const centerX = (box.minX + box.maxX) / 2;
  const centerY = (box.minY + box.maxY) / 2;
  return {
    body: { x: centerX, y: centerY },
    rotate: { x: centerX, y: box.minY - ROTATE_HANDLE_OFFSET_PX },
    "resize-nw": { x: box.minX, y: box.minY },
    "resize-ne": { x: box.maxX, y: box.minY },
    "resize-se": { x: box.maxX, y: box.maxY },
    "resize-sw": { x: box.minX, y: box.maxY },
  };
}

function drawSelectionOverlay(
  canvas: CanvasDrawingContext,
  document: ParkingMapEditorDocument,
): void {
  const bounds = currentSelectionBounds(document);
  if (!bounds) return;
  const box = screenBounds(bounds);
  const handles = transformHandles(bounds);
  canvas.setStrokeStyle("#ffffff");
  canvas.setLineWidth(1.5);
  canvas.setLineDash([5, 4], 0);
  canvas.strokeRect(box.minX, box.minY, box.maxX - box.minX, box.maxY - box.minY);
  canvas.setLineDash([], 0);
  canvas.beginPath();
  canvas.moveTo((box.minX + box.maxX) / 2, box.minY);
  canvas.lineTo(handles.rotate.x, handles.rotate.y);
  canvas.stroke();
  canvas.setFillStyle("#ffffff");
  canvas.setStrokeStyle("#2f6bff");
  canvas.setLineWidth(2);
  for (const handle of [
    handles["resize-nw"],
    handles["resize-ne"],
    handles["resize-se"],
    handles["resize-sw"],
    handles.rotate,
  ]) {
    canvas.beginPath();
    canvas.arc(handle.x, handle.y, HANDLE_VISUAL_RADIUS_PX, 0, Math.PI * 2);
    canvas.fill();
    canvas.stroke();
  }
}

function drawSnapGuides(
  canvas: CanvasDrawingContext,
  document: ParkingMapEditorDocument,
): void {
  if (!snapGuides.length) return;
  canvas.setStrokeStyle("#43d7ff");
  canvas.setLineWidth(1.5);
  canvas.setLineDash([6, 4], 0);
  for (const guide of snapGuides) {
    const start = guide.axis === "x"
      ? mapToCanvas({ x: guide.value, y: document.bounds.minY })
      : mapToCanvas({ x: document.bounds.minX, y: guide.value });
    const end = guide.axis === "x"
      ? mapToCanvas({ x: guide.value, y: document.bounds.maxY })
      : mapToCanvas({ x: document.bounds.maxX, y: guide.value });
    canvas.beginPath();
    canvas.moveTo(start.x, start.y);
    canvas.lineTo(end.x, end.y);
    canvas.stroke();
  }
  canvas.setLineDash([], 0);
}

function viewportMapBounds(): MapBounds {
  const first = screenToMap({ x: 0, y: 0 }, transform.value);
  const second = screenToMap({ x: width.value, y: height.value }, transform.value);
  return {
    minX: Math.min(first.x, second.x),
    minY: Math.min(first.y, second.y),
    maxX: Math.max(first.x, second.x),
    maxY: Math.max(first.y, second.y),
  };
}

function visibleElements(
  document: ParkingMapEditorDocument,
): ParkingMapEditorElement[] {
  const candidates = spatialIndex.query(viewportMapBounds());
  const byId = new Map(document.elements.map((element) => [element.id, element]));
  const visible = new Map<string, ParkingMapEditorElement>();
  for (const candidate of candidates) {
    const current = byId.get(candidate.id);
    if (current) visible.set(current.id, current);
  }
  // 拖动中的图元可能已经离开原索引单元，动态层始终保留当前选中项。
  for (const id of props.selectedIds) {
    const selected = byId.get(id);
    if (selected) visible.set(id, selected);
  }
  return [...visible.values()];
}

function drawStaticLayer(): void {
  const document = props.document;
  if (!staticContext || !document) return;
  staticContext.setFillStyle("#142329");
  staticContext.fillRect(0, 0, width.value, height.value);
  drawGrid(staticContext, document);
  staticContext.setStrokeStyle("#49646b");
  staticContext.setLineWidth(2);
  const bounds = screenBounds(document.bounds);
  staticContext.strokeRect(
    bounds.minX,
    bounds.minY,
    bounds.maxX - bounds.minX,
    bounds.maxY - bounds.minY,
  );
  const selected = new Set(props.selectedIds);
  const layerState = new Map(document.layers.map((layer) => [layer.id, layer]));
  const elements = visibleElements(document)
    .filter((element) =>
      !selected.has(element.id) &&
      layerState.get(element.layer)?.visible !== false,
    )
    .sort((leftElement, rightElement) => leftElement.zIndex - rightElement.zIndex);
  for (const element of elements) {
    drawElement(staticContext, element, false);
  }
  staticContext.draw();
}

function drawDynamicLayer(): void {
  const document = previewDocument ?? props.document;
  if (!dynamicContext || !document) return;
  dynamicContext.clearRect?.(0, 0, width.value, height.value);
  const selected = new Set(props.selectedIds);
  const layerState = new Map(document.layers.map((layer) => [layer.id, layer]));
  const elements = visibleElements(document)
    .filter((element) =>
      selected.has(element.id) &&
      layerState.get(element.layer)?.visible !== false,
    )
    .sort((leftElement, rightElement) => leftElement.zIndex - rightElement.zIndex);
  for (const element of elements) drawElement(dynamicContext, element, true);
  drawSnapGuides(dynamicContext, document);
  drawSelectionOverlay(dynamicContext, document);
  dynamicContext.draw();
}

function scheduleFrame(callback: () => void): void {
  if (animationNode?.requestAnimationFrame) {
    drawFrame = {
      kind: "node",
      handle: animationNode.requestAnimationFrame(callback),
    };
    return;
  }
  if (typeof globalThis.requestAnimationFrame === "function") {
    drawFrame = {
      kind: "window",
      handle: globalThis.requestAnimationFrame(callback),
    };
    return;
  }
  drawFrame = { kind: "timer", handle: setTimeout(callback, 16) };
}

function cancelScheduledFrame(): void {
  if (!drawFrame) return;
  if (drawFrame.kind === "node") {
    animationNode?.cancelAnimationFrame?.(drawFrame.handle);
  } else if (drawFrame.kind === "window") {
    globalThis.cancelAnimationFrame?.(drawFrame.handle);
  } else {
    clearTimeout(drawFrame.handle);
  }
  drawFrame = undefined;
}

function requestDraw(dynamicOnly = false): void {
  if (!dynamicOnly) staticLayerDirty = true;
  dynamicLayerDirty = true;
  if (drawFrame) return;
  scheduleFrame(() => {
    drawFrame = undefined;
    const drawStatic = staticLayerDirty;
    const drawDynamic = dynamicLayerDirty;
    staticLayerDirty = false;
    dynamicLayerDirty = false;
    if (drawStatic) drawStaticLayer();
    if (drawDynamic) drawDynamicLayer();
  });
}

function rebuildSpatialIndex(): void {
  spatialIndex = createParkingMapSpatialIndex(props.document?.elements ?? []);
}

function measure(): void {
  uni.createSelectorQuery()
    .in(instance?.proxy ?? undefined)
    .selectAll(".map-editor-canvas-layer")
    .fields({ node: true, size: true, rect: true }, (result) => {
      // 微信端对 type=2d canvas 的 selectAll 查询可能返回空数组或只返回一个节点。
      // 尺寸/节点缺失时仍使用默认视口与 createCanvasContext，避免页面静默空白。
      const rects = Array.isArray(result)
        ? result as unknown as CanvasNodeResult[]
        : [];
      const staticRect = rects[0] ?? {};
      const dynamicRect = rects[1] ?? {};
      const measuredWidth =
        typeof dynamicRect.width === "number" && dynamicRect.width > 0
          ? dynamicRect.width
          : typeof staticRect.width === "number" && staticRect.width > 0
            ? staticRect.width
            : width.value;
      const measuredHeight =
        typeof dynamicRect.height === "number" && dynamicRect.height > 0
          ? dynamicRect.height
          : typeof staticRect.height === "number" && staticRect.height > 0
            ? staticRect.height
            : height.value;
      width.value = measuredWidth;
      height.value = measuredHeight;
      left.value = dynamicRect.left ?? staticRect.left ?? 0;
      top.value = dynamicRect.top ?? staticRect.top ?? 0;
      const pixelRatio = Math.max(1, uni.getSystemInfoSync().pixelRatio ?? 1);
      const prepareContext = (
        rect: CanvasNodeResult,
        canvasId: string,
      ): CanvasDrawingContext => {
        if (rect.node?.getContext && typeof rect.width === "number" && typeof rect.height === "number") {
          rect.node.width = Math.round(rect.width * pixelRatio);
          rect.node.height = Math.round(rect.height * pixelRatio);
          const nativeContext = rect.node.getContext("2d");
          nativeContext.scale(pixelRatio, pixelRatio);
          return createSameLayerCanvasDrawingContext(nativeContext);
        }
        return createSameLayerCanvasDrawingContext(
          uni.createCanvasContext(canvasId, instance?.proxy ?? undefined) as never,
        );
      };
      staticContext = prepareContext(staticRect, STATIC_CANVAS_ID);
      dynamicContext = prepareContext(dynamicRect, DYNAMIC_CANVAS_ID);
      animationNode = dynamicRect.node;
      rebuildSpatialIndex();
      if (props.document) {
        transform.value = fitBoundsToViewport(
          props.document.bounds,
          width.value,
          height.value,
          { padding: 28 },
        );
      }
      requestDraw();
    })
    .exec();
}

function reset(): void {
  if (props.document) {
    transform.value = fitBoundsToViewport(
      props.document.bounds,
      width.value,
      height.value,
      { padding: 28 },
    );
  }
  requestDraw();
}

function hitTest(point: MapPoint): ParkingMapEditorElement | undefined {
  const document = props.document;
  if (!document) return undefined;
  const mapPoint = screenToMap(point, transform.value);
  const tolerance = screenDistanceToMap(12, transform.value);
  const layers = new Map(document.layers.map((layer) => [layer.id, layer]));
  const candidates = spatialIndex.query({
    minX: mapPoint.x - tolerance,
    minY: mapPoint.y - tolerance,
    maxX: mapPoint.x + tolerance,
    maxY: mapPoint.y + tolerance,
  });
  return candidates
    .sort((leftElement, rightElement) => rightElement.zIndex - leftElement.zIndex)
    .find((element) => {
      const layer = layers.get(element.layer);
      return layer?.visible !== false && !layer?.locked &&
        pointHitsElement(mapPoint, element, tolerance);
    });
}

function hitTransformHandle(point: MapPoint): ParkingMapTransformHandle | undefined {
  if (!props.document || !props.selectedIds.length) return undefined;
  const bounds = currentSelectionBounds(props.document);
  if (!bounds) return undefined;
  const handles = transformHandles(bounds);
  const order: ParkingMapTransformHandle[] = [
    "rotate",
    "resize-nw",
    "resize-ne",
    "resize-se",
    "resize-sw",
  ];
  return order.find((handle) =>
    Math.hypot(point.x - handles[handle].x, point.y - handles[handle].y) <=
      HANDLE_HIT_RADIUS_PX,
  );
}

function clearLongPress(): void {
  if (longPressTimer) clearTimeout(longPressTimer);
  longPressTimer = undefined;
}

function beginAt(screenPoint: MapPoint, touchCount = 1): void {
  const document = props.document;
  if (!document) return;
  clearLongPress();
  longPressTriggered = false;
  pendingCommand = undefined;
  previewDocument = undefined;
  snapGuides = [];
  const handle = touchCount >= 2 ? undefined : hitTransformHandle(screenPoint);
  const hit = handle
    ? document.elements.find((element) => element.id === props.selectedIds[0])
    : hitTest(screenPoint);
  const selectedIds = hit && props.selectedIds.includes(hit.id)
    ? [...props.selectedIds]
    : hit
      ? [hit.id]
      : [];
  if (hit && !props.selectedIds.includes(hit.id)) {
    emit("selection", hit.id, "replace");
  }
  const mapPoint = screenToMap(screenPoint, transform.value);
  gesture = beginParkingMapGesture({
    screenPoint,
    mapPoint,
    ...(hit ? { hitElementId: hit.id, locked: hit.locked } : {}),
    selectedIds,
    ...(handle ? { handle } : {}),
    touchCount,
  });
  gestureDocument = cloneParkingMapEditorDocument(document);
  gestureSelectionBounds = parkingMapSelectionBounds(
    document.elements.filter((element) => selectedIds.includes(element.id)),
  );
  if (gesture.kind === "active" && gesture.owner === "element-drag" && hit) {
    longPressTimer = setTimeout(() => {
      if (!shouldEnterParkingMapMultiSelect(gesture)) return;
      longPressTriggered = true;
      emit("selection", hit.id, "multi-start");
      gesture = createIdleParkingMapGesture();
      previewDocument = undefined;
      pendingCommand = undefined;
      requestDraw();
    }, 480);
  }
}

function updateElementPreview(screenPoint: MapPoint): void {
  if (
    gesture.kind !== "active" ||
    !gestureDocument ||
    !gestureSelectionBounds ||
    !gesture.selectedIds.length
  ) return;
  const mapPoint = screenToMap(screenPoint, transform.value);
  gesture = updateParkingMapGesture(gesture, screenPoint, mapPoint);
  if (parkingMapGestureScreenDistance(gesture) > 8) clearLongPress();

  if (gesture.owner === "element-drag") {
    const selected = new Set(gesture.selectedIds);
    const snapped = snapParkingMapTranslation({
      selectionBounds: gestureSelectionBounds,
      delta: parkingMapGestureMapDelta(gesture),
      otherElements: gestureDocument.elements.filter((element) => !selected.has(element.id)),
      grid: gestureDocument.grid,
      transform: transform.value,
    });
    snapGuides = snapped.guides;
    pendingCommand = createMoveElementsCommand(
      `gesture-${gesture.startedAt}`,
      gesture.selectedIds,
      snapped.delta,
    );
  } else if (gesture.owner === "element-rotate") {
    const center = {
      x: (gestureSelectionBounds.minX + gestureSelectionBounds.maxX) / 2,
      y: (gestureSelectionBounds.minY + gestureSelectionBounds.maxY) / 2,
    };
    const startAngle = Math.atan2(
      gesture.startMap.y - center.y,
      gesture.startMap.x - center.x,
    ) * 180 / Math.PI;
    const currentAngle = Math.atan2(mapPoint.y - center.y, mapPoint.x - center.x) * 180 / Math.PI;
    const degrees = snapParkingMapRotation(currentAngle - startAngle);
    pendingCommand = createRotateElementsCommand(
      `gesture-${gesture.startedAt}`,
      gesture.selectedIds,
      center,
      degrees,
    );
  } else if (gesture.owner === "element-resize") {
    const center = {
      x: (gestureSelectionBounds.minX + gestureSelectionBounds.maxX) / 2,
      y: (gestureSelectionBounds.minY + gestureSelectionBounds.maxY) / 2,
    };
    const startX = Math.max(0.01, Math.abs(gesture.startMap.x - center.x));
    const startY = Math.max(0.01, Math.abs(gesture.startMap.y - center.y));
    pendingCommand = createResizeElementsCommand(
      `gesture-${gesture.startedAt}`,
      gesture.selectedIds,
      Math.abs(mapPoint.x - center.x) / startX,
      Math.abs(mapPoint.y - center.y) / startY,
    );
  }
  if (pendingCommand) previewDocument = pendingCommand.apply(gestureDocument);
  requestDraw(true);
}

function moveAt(screenPoint: MapPoint): void {
  if (gesture.kind !== "active") return;
  const previousScreen = gesture.currentScreen;
  if (gesture.owner === "canvas-pan") {
    gesture = updateParkingMapGesture(
      gesture,
      screenPoint,
      screenToMap(screenPoint, transform.value),
    );
    if (parkingMapGestureScreenDistance(gesture) > MOVE_THRESHOLD_PX) clearLongPress();
    transform.value = panViewport(
      transform.value,
      screenPoint.x - previousScreen.x,
      screenPoint.y - previousScreen.y,
    );
    requestDraw();
    return;
  }
  if (gesture.owner !== "viewport-pinch") updateElementPreview(screenPoint);
}

function endAt(screenPoint: MapPoint, fromTouch: boolean): void {
  clearLongPress();
  if (fromTouch) lastTouchEndAt = Date.now();
  if (longPressTriggered) {
    longPressTriggered = false;
    gesture = createIdleParkingMapGesture();
    return;
  }
  if (gesture.kind === "active") {
    const endingGesture = updateParkingMapGesture(
      gesture,
      screenPoint,
      screenToMap(screenPoint, transform.value),
    );
    const moved = parkingMapGestureScreenDistance(endingGesture) > MOVE_THRESHOLD_PX;
    if (pendingCommand && moved) {
      emit("command", pendingCommand);
    } else if (!moved && endingGesture.owner !== "viewport-pinch") {
      const hit = hitTest(screenPoint);
      if (hit) {
        emit(
          "selection",
          hit.id,
          props.selectionMode === "multiple" ? "toggle" : "replace",
        );
      } else {
        emit("emptyTap", screenToMap(screenPoint, transform.value));
      }
    }
  }
  gesture = createIdleParkingMapGesture();
  gestureDocument = undefined;
  gestureSelectionBounds = undefined;
  previewDocument = undefined;
  pendingCommand = undefined;
  snapGuides = [];
  requestDraw();
}

function onTouchStart(event: Event): void {
  const touches = eventTouches(event);
  if (touches.length >= 2) {
    pinchDistance = distance(touches);
    const point = anchor(touches);
    if (point) beginAt(point, touches.length);
    return;
  }
  const first = touchAt(touches, 0);
  if (first) beginAt(localPoint(first));
}

function onTouchMove(event: Event): void {
  const touches = eventTouches(event);
  if (touches.length >= 2) {
    const nextDistance = distance(touches);
    const point = anchor(touches);
    if (point && pinchDistance > 0) {
      transform.value = zoomViewportAtPoint(
        transform.value,
        point,
        transform.value.scale * nextDistance / pinchDistance,
        MIN_SCALE,
        MAX_SCALE,
      );
    }
    pinchDistance = nextDistance;
    requestDraw();
    return;
  }
  const first = touchAt(touches, 0);
  if (first) moveAt(localPoint(first));
}

function onTouchEnd(event: Event): void {
  const changed = touchAt((event as TouchEvent).changedTouches as TouchesLike, 0);
  const point = changed
    ? localPoint(changed)
    : gesture.kind === "active"
      ? gesture.currentScreen
      : { x: 0, y: 0 };
  endAt(point, true);
  pinchDistance = 0;
}

function onMouseDown(event: MouseEvent): void {
  if (Date.now() - lastTouchEndAt < 500) return;
  mouseActive = true;
  beginAt(mousePoint(event));
}

function onMouseMove(event: MouseEvent): void {
  if (!mouseActive) return;
  moveAt(mousePoint(event));
}

function onMouseUp(event: MouseEvent): void {
  if (!mouseActive) return;
  mouseActive = false;
  endAt(mousePoint(event), false);
}

function handleResize(): void {
  void nextTick(measure);
}

watch(
  () => [
    props.document?.mapId,
    props.document?.bounds.minX,
    props.document?.bounds.minY,
    props.document?.bounds.maxX,
    props.document?.bounds.maxY,
  ],
  () => nextTick(() => {
    if (props.document) {
      transform.value = fitBoundsToViewport(
        props.document.bounds,
        width.value,
        height.value,
        { padding: 28 },
      );
    }
    requestDraw();
  }),
);
watch(() => props.document?.elements, () => {
  rebuildSpatialIndex();
  requestDraw();
}, { deep: true });
watch(() => props.document?.grid, () => requestDraw(), { deep: true });
watch(() => props.document?.layers, () => requestDraw(), { deep: true });
watch(() => props.selectedIds, () => requestDraw(), { deep: true });

onMounted(() => {
  void nextTick(measure);
  uni.onWindowResize?.(handleResize);
});

onBeforeUnmount(() => {
  clearLongPress();
  cancelScheduledFrame();
  uni.offWindowResize?.(handleResize);
});

defineExpose({ reset });
</script>

<template>
  <view class="map-editor-shell">
    <view class="map-editor-head">
      <view>
        <text>专业编辑画布</text>
        <text class="map-editor-count">{{ document?.elements.length ?? 0 }} 个图元 · {{ document?.grid.spacing ?? 1 }}m 网格</text>
      </view>
      <button class="reset-button" aria-label="复位地图" @click="reset">
        <AppIcon name="reset" size="sm" tone="inverse" />
        <text>复位</text>
      </button>
    </view>
    <view class="map-editor-stage map-editor-canvas">
      <canvas
        type="2d"
        :canvas-id="STATIC_CANVAS_ID"
        :id="STATIC_CANVAS_ID"
        class="map-editor-canvas-layer map-editor-canvas--static"
      />
      <canvas
      type="2d"
      :canvas-id="DYNAMIC_CANVAS_ID"
      :id="DYNAMIC_CANVAS_ID"
      class="map-editor-canvas-layer map-editor-canvas--dynamic"
      disable-scroll
      @touchstart="onTouchStart"
      @touchmove="onTouchMove"
      @touchend="onTouchEnd"
      @touchcancel="onTouchEnd"
      @mousedown="onMouseDown"
      @mousemove="onMouseMove"
      @mouseup="onMouseUp"
      @mouseleave="onMouseUp"
      />
    </view>
    <view class="map-editor-hint">
      <text>拖动图元移动 · 拖动空白平移 · 双指缩放 · 长按多选</text>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.map-editor-shell {
  overflow: hidden;
  background: #142329;
  border: 1rpx solid #26363e;
  border-radius: $radius-card;
  box-shadow: $shadow-card;
}

.map-editor-head {
  display: flex;
  min-height: 88rpx;
  padding: 0 18rpx;
  align-items: center;
  justify-content: space-between;
  color: #d9e7e9;
  font-size: 22rpx;
  background: #1c2c33;
}

.map-editor-count {
  display: block;
  margin-top: 4rpx;
  color: #9aafb4;
  font-size: 18rpx;
}

.reset-button {
  display: flex;
  min-height: $control-hit-min;
  margin: 0;
  padding: 0 14rpx;
  align-items: center;
  gap: 6rpx;
  color: #d9e7e9;
  font-size: 20rpx;
  line-height: $control-hit-min;
  background: #263942;
  border: 1rpx solid #3a5158;
  border-radius: $radius-control;
}

.map-editor-stage {
  position: relative;
  width: 100%;
  height: 820rpx;
  max-height: 600px;
  background: #142329;
}

.map-editor-canvas-layer {
  position: absolute;
  inset: 0;
  display: block;
  width: 100%;
  height: 100%;
}

.map-editor-canvas--static { pointer-events: none; }
.map-editor-canvas--dynamic {
  cursor: crosshair;
  touch-action: none;
}

.map-editor-hint {
  padding: 14rpx 18rpx;
  color: #9aafb4;
  font-size: 18rpx;
  background: #1c2c33;
}
</style>
