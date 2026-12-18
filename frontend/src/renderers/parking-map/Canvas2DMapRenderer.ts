import type { ParkingDisplayStatus } from "@/domain/assets/types";
import type { ViewportTransform } from "@/domain/parking-map/types";

import type { ParkingMapScene, ParkingMapSceneSlot } from "./scene";
import { legacyGridMetersToRenderUnits } from "./legacy-grid-adapter";
import { visibleMapBounds } from "./viewport";

export interface CanvasDrawingContext {
  setFillStyle(color: string): void;
  setStrokeStyle(color: string): void;
  setLineWidth(width: number): void;
  setLineDash(pattern: number[], offset: number): void;
  setGlobalAlpha(alpha: number): void;
  setFontSize(size: number): void;
  setTextAlign(align: "left" | "center" | "right"): void;
  fillRect(x: number, y: number, width: number, height: number): void;
  clearRect?(x: number, y: number, width: number, height: number): void;
  strokeRect(x: number, y: number, width: number, height: number): void;
  beginPath(): void;
  moveTo(x: number, y: number): void;
  lineTo(x: number, y: number): void;
  rect(x: number, y: number, width: number, height: number): void;
  arc(
    x: number,
    y: number,
    radius: number,
    startAngle: number,
    endAngle: number,
  ): void;
  fill(): void;
  stroke(): void;
  fillText(text: string, x: number, y: number): void;
  save(): void;
  restore(): void;
  translate(x: number, y: number): void;
  scale(x: number, y: number): void;
  draw(): void;
}

export interface RenderParkingMapOptions {
  viewportWidth: number;
  viewportHeight: number;
  transform: ViewportTransform;
  selectedId?: string;
}

const STATUS_COLORS: Record<ParkingDisplayStatus, string> = {
  vacant: "#25cdb8",
  registered: "#4c86ff",
  reserved: "#f2b84b",
  overdue: "#ef6064",
  inactive: "#89969a",
};

const STATUS_SYMBOLS: Record<ParkingDisplayStatus, string> = {
  vacant: "O",
  registered: "P",
  reserved: "R",
  overdue: "!",
  inactive: "X",
};

function drawFloor(
  context: CanvasDrawingContext,
  scene: ParkingMapScene,
): void {
  const geometry = scene.geometry;
  context.setStrokeStyle("#406068");
  context.setLineWidth(7);
  context.strokeRect(
    geometry.floor.x,
    geometry.floor.y,
    geometry.floor.width,
    geometry.floor.height,
  );
  context.setStrokeStyle("#28424a");
  context.setLineWidth(42);
  context.beginPath();
  context.moveTo(geometry.floor.x + 16, geometry.roadY);
  context.lineTo(geometry.floor.x + geometry.floor.width - 16, geometry.roadY);
  context.stroke();
  context.setStrokeStyle("#718a91");
  context.setLineWidth(1);
  context.setLineDash([8, 8], 0);
  context.beginPath();
  context.moveTo(geometry.floor.x + 16, geometry.roadY);
  context.lineTo(geometry.floor.x + geometry.floor.width - 16, geometry.roadY);
  context.stroke();
  context.setLineDash([], 0);
  context.setFillStyle("#789096");
  context.setFontSize(15);
  context.setTextAlign("left");
  context.fillText("入口", geometry.floor.x + 8, geometry.floor.y + 24);
  context.fillText(
    "出口",
    geometry.floor.x + geometry.floor.width - 52,
    geometry.floor.y + geometry.floor.height - 12,
  );
  context.setTextAlign("center");
  context.fillText(
    "中央通道 · 电梯",
    (scene.bounds.maxX - scene.bounds.minX) / 2,
    geometry.roadY - 7,
  );
}

function mapUnit(value: number): number {
  return legacyGridMetersToRenderUnits(value);
}

function drawAuthoredMap(
  context: CanvasDrawingContext,
  scene: ParkingMapScene,
): void {
  context.setStrokeStyle("#406068");
  context.setLineWidth(4);
  context.strokeRect(
    scene.bounds.minX,
    scene.bounds.minY,
    scene.bounds.maxX - scene.bounds.minX,
    scene.bounds.maxY - scene.bounds.minY,
  );

  const elements = [...scene.document.elements].sort(
    (left, right) => left.zIndex - right.zIndex,
  );
  for (const element of elements) {
    if (element.hidden || element.type === "parking-space") continue;
    if (element.type === "road") {
      const first = element.centerLine[0];
      if (!first) continue;
      context.setStrokeStyle("#324b53");
      context.setLineWidth(Math.max(4, mapUnit(element.width)));
      context.beginPath();
      context.moveTo(mapUnit(first.x), mapUnit(first.y));
      for (const point of element.centerLine.slice(1)) {
        context.lineTo(mapUnit(point.x), mapUnit(point.y));
      }
      context.stroke();
      continue;
    }
    if (element.type === "column") {
      context.setFillStyle("#51686f");
      context.setStrokeStyle("#8ba0a5");
      context.setLineWidth(2);
      context.beginPath();
      const geometry = element.geometry;
      if (geometry.shape === "circle") {
        context.arc(
          mapUnit(geometry.center.x),
          mapUnit(geometry.center.y),
          mapUnit(geometry.radius),
          0,
          Math.PI * 2,
        );
      } else if (geometry.shape === "rectangle") {
        context.rect(
          mapUnit(geometry.center.x - geometry.width / 2),
          mapUnit(geometry.center.y - geometry.height / 2),
          mapUnit(geometry.width),
          mapUnit(geometry.height),
        );
      } else {
        const first = geometry.points[0];
        if (!first) continue;
        context.moveTo(mapUnit(first.x), mapUnit(first.y));
        for (const point of geometry.points.slice(1)) {
          context.lineTo(mapUnit(point.x), mapUnit(point.y));
        }
        context.lineTo(mapUnit(first.x), mapUnit(first.y));
      }
      context.fill();
      context.stroke();
      continue;
    }
    context.setFillStyle("#d9e7e9");
    context.setTextAlign("center");
    context.setFontSize(14);
    context.fillText(
      element.label,
      mapUnit(element.position.x),
      mapUnit(element.position.y),
    );
  }
}

function drawSlot(
  context: CanvasDrawingContext,
  slot: ParkingMapSceneSlot,
  options: RenderParkingMapOptions,
): void {
  const color = STATUS_COLORS[slot.status];
  const selected = slot.space.id === options.selectedId;
  context.setFillStyle(slot.status === "registered" ? color : "#1a2a30");
  context.setStrokeStyle(selected ? "#ffffff" : color);
  context.setLineWidth(selected ? 5 : 3);
  context.beginPath();
  context.rect(slot.x, slot.y, slot.width, slot.height);
  context.fill();
  context.stroke();
  context.setFillStyle("#ffffff");
  context.setTextAlign("center");
  context.setFontSize(11);
  context.fillText(
    slot.space.spaceNo,
    slot.x + slot.width / 2,
    slot.y + 18,
  );
  context.setFontSize(16);
  context.fillText(
    STATUS_SYMBOLS[slot.status],
    slot.x + slot.width / 2,
    slot.y + 39,
  );
}

export function renderParkingMapScene(
  context: CanvasDrawingContext,
  scene: ParkingMapScene,
  options: RenderParkingMapOptions,
): number {
  context.setFillStyle("#142329");
  context.fillRect(0, 0, options.viewportWidth, options.viewportHeight);
  context.save();
  context.translate(options.transform.offsetX, options.transform.offsetY);
  context.scale(options.transform.scale, options.transform.scale);
  if (scene.usesAuthoredDocument) drawAuthoredMap(context, scene);
  else drawFloor(context, scene);

  const visibleBounds = visibleMapBounds(
    options.transform,
    options.viewportWidth,
    options.viewportHeight,
    80,
  );
  const visibleSlots = scene.slotIndex.queryBounds(visibleBounds);
  for (const slot of visibleSlots) drawSlot(context, slot, options);
  context.restore();
  context.draw();
  return visibleSlots.length;
}
