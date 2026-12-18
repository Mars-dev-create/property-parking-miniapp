<script setup lang="ts">
import {
  computed,
  getCurrentInstance,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  watch,
} from "vue";

import type { ParkingSpace } from "@/domain/assets/types";
import {
  panViewport,
  screenDistanceToMap,
  screenToMap,
  zoomViewportAtPoint,
} from "@/domain/parking-map/transforms";
import type {
  MapPoint,
  ParkingMapDocument,
  ViewportTransform,
} from "@/domain/parking-map/types";
import {
  renderParkingMapScene,
  type CanvasDrawingContext,
} from "@/renderers/parking-map/Canvas2DMapRenderer";
import {
  createSameLayerCanvasDrawingContext,
  type SameLayerCanvasNode,
} from "@/renderers/parking-map/SameLayerCanvasContext";
import { hitTestParkingMapScene } from "@/renderers/parking-map/hit-test";
import { createParkingMapScene } from "@/renderers/parking-map/scene";
import {
  PARKING_MAP_MAX_ZOOM_SCALE,
  PARKING_MAP_MIN_SCALE,
  fitParkingMapSceneViewport,
} from "@/renderers/parking-map/viewport";

const props = defineProps<{
  spaces: readonly ParkingSpace[];
  document?: ParkingMapDocument | undefined;
  selectedId?: string | undefined;
}>();
const emit = defineEmits<{ select: [space: ParkingSpace] }>();

const CANVAS_ID = "parking-map-canvas";
const TAP_MOVE_THRESHOLD_PX = 6;
const HIT_TOLERANCE_PX = 8;
const SYNTHETIC_CLICK_GUARD_MS = 500;

const instance = getCurrentInstance();
const viewportWidth = ref(340);
const viewportHeight = ref(300);
const canvasLeft = ref(0);
const canvasTop = ref(0);
const transform = ref<ViewportTransform>({
  scale: 0.72,
  offsetX: 0,
  offsetY: 0,
});
let lastPoint: { x: number; y: number } | null = null;
let startPoint: { x: number; y: number } | null = null;
let pinchDistance = 0;
let lastTouchEndAt = 0;
let gestureMode: "idle" | "tap-candidate" | "panning" | "pinching" = "idle";

interface TouchPointLike {
  clientX: number;
  clientY: number;
  x?: number;
  y?: number;
}

interface TouchCollectionLike {
  length: number;
  item?: (index: number) => TouchPointLike | null;
  [index: number]: TouchPointLike | undefined;
}

interface TapEventLike extends Event {
  changedTouches?: TouchCollectionLike;
  detail?: { x?: number; y?: number };
}

interface CanvasEventTargetLike {
  getBoundingClientRect?: () => {
    left: number;
    top: number;
  };
}

interface CanvasNodeQueryResult {
  node?: SameLayerCanvasNode;
  width?: number;
  height?: number;
  left?: number;
  top?: number;
}

const scene = computed(() => createParkingMapScene(props.spaces, props.document));
let sameLayerContext: CanvasDrawingContext | undefined;

function draw() {
  const context =
    sameLayerContext ??
    uni.createCanvasContext(CANVAS_ID, instance?.proxy ?? undefined);
  renderParkingMapScene(context, scene.value, {
    viewportWidth: viewportWidth.value,
    viewportHeight: viewportHeight.value,
    transform: transform.value,
    ...(props.selectedId ? { selectedId: props.selectedId } : {}),
  });
}

function measure() {
  uni
    .createSelectorQuery()
    .in(instance?.proxy ?? undefined)
    .select(".parking-canvas")
    .fields({ node: true, size: true, rect: true }, (result) => {
      const rect = result as CanvasNodeQueryResult | null;
      if (
        rect &&
        typeof rect.width === "number" &&
        typeof rect.height === "number"
      ) {
        viewportWidth.value = rect.width;
        viewportHeight.value = rect.height;
        canvasLeft.value = typeof rect.left === "number" ? rect.left : 0;
        canvasTop.value = typeof rect.top === "number" ? rect.top : 0;
        if (rect.node?.getContext) {
          const pixelRatio = Math.max(1, uni.getSystemInfoSync().pixelRatio ?? 1);
          rect.node.width = Math.round(rect.width * pixelRatio);
          rect.node.height = Math.round(rect.height * pixelRatio);
          const nativeContext = rect.node.getContext("2d");
          nativeContext.scale(pixelRatio, pixelRatio);
          sameLayerContext = createSameLayerCanvasDrawingContext(nativeContext);
        } else {
          sameLayerContext = undefined;
        }
        transform.value = fitParkingMapSceneViewport(
          scene.value,
          viewportWidth.value,
          viewportHeight.value,
        );
      }
      draw();
    })
    .exec();
}

function reset() {
  transform.value = fitParkingMapSceneViewport(
    scene.value,
    viewportWidth.value,
    viewportHeight.value,
  );
  draw();
}

function touchAt(
  touches: TouchCollectionLike,
  index: number,
): TouchPointLike | undefined {
  return touches.item?.(index) ?? touches[index];
}

function syncCanvasRectFromEvent(event: Event): void {
  const target = event.currentTarget as CanvasEventTargetLike | null;
  const rect = target?.getBoundingClientRect?.();
  if (!rect) return;
  canvasLeft.value = rect.left;
  canvasTop.value = rect.top;
}

function localPoint(point: TouchPointLike): MapPoint {
  if (Number.isFinite(point.x) && Number.isFinite(point.y)) {
    return { x: point.x!, y: point.y! };
  }
  return {
    x: point.clientX - canvasLeft.value,
    y: point.clientY - canvasTop.value,
  };
}

function distance(touches: TouchCollectionLike): number {
  const first = touchAt(touches, 0);
  const second = touchAt(touches, 1);
  if (!first || !second) return 0;
  return Math.hypot(second.clientX - first.clientX, second.clientY - first.clientY);
}

function eventTouches(event: Event): TouchCollectionLike {
  return (event as TouchEvent).touches as TouchCollectionLike;
}

function pinchAnchor(touches: TouchCollectionLike): MapPoint | undefined {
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

function onTouchStart(event: Event) {
  syncCanvasRectFromEvent(event);
  const touches = eventTouches(event);
  if (touches.length >= 2) {
    pinchDistance = distance(touches);
    gestureMode = "pinching";
    startPoint = null;
    lastPoint = null;
    return;
  }
  const touch = touchAt(touches, 0);
  if (!touch) return;
  const point = localPoint(touch);
  gestureMode = "tap-candidate";
  startPoint = point;
  lastPoint = point;
}

function onTouchMove(event: Event) {
  const touches = eventTouches(event);
  if (touches.length >= 2) {
    const nextDistance = distance(touches);
    if (pinchDistance > 0) {
      const anchor = pinchAnchor(touches);
      if (anchor) {
        transform.value = zoomViewportAtPoint(
          transform.value,
          anchor,
          transform.value.scale * (nextDistance / pinchDistance),
          PARKING_MAP_MIN_SCALE,
          PARKING_MAP_MAX_ZOOM_SCALE,
        );
      }
      pinchDistance = nextDistance;
      gestureMode = "pinching";
      draw();
    }
    return;
  }
  const touch = touchAt(touches, 0);
  if (touch && lastPoint) {
    const point = localPoint(touch);
    if (
      gestureMode === "tap-candidate" &&
      startPoint &&
      Math.hypot(point.x - startPoint.x, point.y - startPoint.y) <
        TAP_MOVE_THRESHOLD_PX
    ) {
      return;
    }
    transform.value = panViewport(
      transform.value,
      point.x - lastPoint.x,
      point.y - lastPoint.y,
    );
    lastPoint = point;
    gestureMode = "panning";
    draw();
  }
}

function onTouchEnd(event: Event) {
  const changedTouches = (event as TouchEvent)
    .changedTouches as TouchCollectionLike;
  const touch = touchAt(changedTouches, 0);
  const shouldSelect = gestureMode === "tap-candidate";
  lastTouchEndAt = Date.now();
  gestureMode = "idle";
  startPoint = null;
  lastPoint = null;
  pinchDistance = 0;
  if (!touch || !shouldSelect) return;
  selectAtScreenPoint(localPoint(touch));
}

function onTouchCancel(): void {
  lastTouchEndAt = Date.now();
  gestureMode = "idle";
  startPoint = null;
  lastPoint = null;
  pinchDistance = 0;
}

function selectAtScreenPoint(point: MapPoint): boolean {
  const mapPoint = screenToMap(point, transform.value);
  const tolerance = screenDistanceToMap(HIT_TOLERANCE_PX, transform.value);
  const match = hitTestParkingMapScene(scene.value, mapPoint, tolerance);
  if (!match) return false;
  emit("select", match.space);
  return true;
}

function tapScreenPoint(event: Event): MapPoint | undefined {
  const tapEvent = event as TapEventLike;
  const changedTouch = tapEvent.changedTouches
    ? touchAt(tapEvent.changedTouches, 0)
    : undefined;
  if (changedTouch) return localPoint(changedTouch);
  const mouseEvent = event as MouseEvent;
  if (
    Number.isFinite(mouseEvent.offsetX) &&
    Number.isFinite(mouseEvent.offsetY)
  ) {
    return { x: mouseEvent.offsetX, y: mouseEvent.offsetY };
  }
  if (
    Number.isFinite(tapEvent.detail?.x) &&
    Number.isFinite(tapEvent.detail?.y)
  ) {
    return { x: tapEvent.detail!.x!, y: tapEvent.detail!.y! };
  }
  if (Number.isFinite(mouseEvent.clientX) && Number.isFinite(mouseEvent.clientY)) {
    return {
      x: mouseEvent.clientX - canvasLeft.value,
      y: mouseEvent.clientY - canvasTop.value,
    };
  }
  return undefined;
}

function onTap(event: Event): void {
  if (Date.now() - lastTouchEndAt < SYNTHETIC_CLICK_GUARD_MS) return;
  syncCanvasRectFromEvent(event);
  const point = tapScreenPoint(event);
  if (point) selectAtScreenPoint(point);
}

function handleWindowResize(): void {
  void nextTick(measure);
}

watch(() => [props.spaces, props.document], () => nextTick(measure), { deep: true });
watch(() => props.selectedId, () => nextTick(draw));
onMounted(() => {
  void nextTick(measure);
  uni.onWindowResize?.(handleWindowResize);
});
onBeforeUnmount(() => uni.offWindowResize?.(handleWindowResize));

defineExpose({ reset });
</script>

<template>
  <view class="map-shell">
    <view class="map-head">
      <text>布局地图 · {{ spaces.length }} 个车位</text>
      <button class="map-reset" aria-label="复位地图" @click="reset">复位</button>
    </view>
    <canvas
      type="2d"
      :canvas-id="CANVAS_ID"
      :id="CANVAS_ID"
      class="parking-canvas"
      disable-scroll
      @touchstart="onTouchStart"
      @touchmove="onTouchMove"
      @touchend="onTouchEnd"
      @touchcancel="onTouchCancel"
      @click="onTap"
    />
    <view class="map-hint">双指缩放 · 拖动浏览 · 点按选择</view>
    <view class="map-legend">
      <text><i class="dot dot--vacant" />空位</text>
      <text><i class="dot dot--registered" />已登记</text>
      <text><i class="dot dot--reserved" />已预留</text>
      <text><i class="dot dot--overdue" />欠费</text>
      <text><i class="dot dot--inactive" />已停用</text>
    </view>
  </view>
</template>

<style scoped lang="scss">
.map-shell { position: relative; overflow: hidden; background: #142329; border: 1rpx solid #26363e; border-radius: 16rpx; box-shadow: 0 14rpx 36rpx rgba(16, 24, 40, 0.12); }
.map-head { display: flex; align-items: center; justify-content: space-between; min-height: 104rpx; padding: 8rpx 12rpx 8rpx 20rpx; color: #d9e7e9; font-size: 21rpx; background: #1c2c33; }
.map-reset { min-width: 112rpx; min-height: 88rpx; margin: 0; padding: 0 16rpx; color: #d9e7e9; font-size: 20rpx; line-height: 88rpx; background: #263942; border: 1rpx solid #3a5158; border-radius: 9rpx; }
.parking-canvas { display: block; width: 100%; height: 840rpx; max-height: 520px; background: #142329; touch-action: none; }
.map-hint { position: absolute; bottom: 72rpx; left: 16rpx; padding: 7rpx 10rpx; color: #9aafb4; font-size: 17rpx; background: rgba(9, 16, 20, 0.78); border-radius: 7rpx; }
.map-legend { display: flex; flex-wrap: wrap; gap: 12rpx 18rpx; padding: 16rpx 20rpx; color: #c6d5d7; font-size: 19rpx; background: #1c2c33; }
.map-legend text { display: flex; align-items: center; gap: 6rpx; }
.dot { display: inline-block; width: 12rpx; height: 12rpx; border-radius: 50%; }
.dot--vacant { background: #25cdb8; }
.dot--registered { background: #4c86ff; }
.dot--reserved { background: #f2b84b; }
.dot--overdue { background: #ef6064; }
.dot--inactive { background: #89969a; }
@media (min-width: 750px) { .parking-canvas { height: clamp(520px, 68vh, 640px); max-height: none; } }
</style>
