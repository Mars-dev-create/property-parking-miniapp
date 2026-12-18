import type { CanvasDrawingContext } from "./Canvas2DMapRenderer";

export interface SameLayerCanvasContext2D {
  fillStyle: string;
  strokeStyle: string;
  lineWidth: number;
  lineDashOffset: number;
  globalAlpha: number;
  font: string;
  textAlign: "left" | "center" | "right";
  setLineDash(pattern: number[]): void;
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
}

export interface SameLayerCanvasNode {
  width: number;
  height: number;
  getContext(type: "2d"): SameLayerCanvasContext2D;
  requestAnimationFrame?(callback: () => void): number;
  cancelAnimationFrame?(handle: number): void;
}

export function createSameLayerCanvasDrawingContext(
  context: SameLayerCanvasContext2D,
): CanvasDrawingContext {
  return {
    setFillStyle: (color) => {
      context.fillStyle = color;
    },
    setStrokeStyle: (color) => {
      context.strokeStyle = color;
    },
    setLineWidth: (width) => {
      context.lineWidth = width;
    },
    setLineDash: (pattern, offset) => {
      context.setLineDash(pattern);
      context.lineDashOffset = offset;
    },
    setGlobalAlpha: (alpha) => {
      context.globalAlpha = alpha;
    },
    setFontSize: (size) => {
      context.font = `${size}px sans-serif`;
    },
    setTextAlign: (align) => {
      context.textAlign = align;
    },
    fillRect: (...args) => context.fillRect(...args),
    clearRect: (...args) => context.clearRect?.(...args),
    strokeRect: (...args) => context.strokeRect(...args),
    beginPath: () => context.beginPath(),
    moveTo: (...args) => context.moveTo(...args),
    lineTo: (...args) => context.lineTo(...args),
    rect: (...args) => context.rect(...args),
    arc: (...args) => context.arc(...args),
    fill: () => context.fill(),
    stroke: () => context.stroke(),
    fillText: (...args) => context.fillText(...args),
    save: () => context.save(),
    restore: () => context.restore(),
    translate: (...args) => context.translate(...args),
    scale: (...args) => context.scale(...args),
    // Canvas 2D draws immediately; the legacy uni canvas flush call is unnecessary.
    draw: () => undefined,
  };
}
