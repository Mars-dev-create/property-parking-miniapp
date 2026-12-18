import { normalizeRotation } from "../geometry";
import { cloneParkingMapEditorDocument } from "../schema-migrations/v1-v2";
import type {
  MapPoint,
  ParkingMapEditorDocument,
  ParkingMapEditorElement,
} from "../types";
import type { ExecutedParkingMapCommand, ParkingMapCommand } from "./types";

export type { ExecutedParkingMapCommand, ParkingMapCommand } from "./types";

function nowDocument(
  document: ParkingMapEditorDocument,
  elements: ParkingMapEditorElement[],
): ParkingMapEditorDocument {
  return {
    ...cloneParkingMapEditorDocument(document),
    elements,
    updatedAt: new Date().toISOString(),
  };
}

function pointAround(point: MapPoint, pivot: MapPoint, degrees: number): MapPoint {
  const radians = (degrees * Math.PI) / 180;
  const cosine = Math.cos(radians);
  const sine = Math.sin(radians);
  const x = point.x - pivot.x;
  const y = point.y - pivot.y;
  return {
    x: pivot.x + x * cosine - y * sine,
    y: pivot.y + x * sine + y * cosine,
  };
}

export function translateParkingMapElement(
  element: ParkingMapEditorElement,
  delta: MapPoint,
): ParkingMapEditorElement {
  if (element.locked) return element;
  if (element.type === "parking-space") {
    return {
      ...element,
      center: { x: element.center.x + delta.x, y: element.center.y + delta.y },
    };
  }
  if (element.type === "road") {
    return {
      ...element,
      centerLine: element.centerLine.map((point) => ({
        x: point.x + delta.x,
        y: point.y + delta.y,
      })),
    };
  }
  if (element.type === "column") {
    if (element.geometry.shape === "polygon") {
      return {
        ...element,
        geometry: {
          ...element.geometry,
          points: element.geometry.points.map((point) => ({
            x: point.x + delta.x,
            y: point.y + delta.y,
          })),
        },
      };
    }
    return {
      ...element,
      geometry: {
        ...element.geometry,
        center: {
          x: element.geometry.center.x + delta.x,
          y: element.geometry.center.y + delta.y,
        },
      },
    };
  }
  return {
    ...element,
    position: {
      x: element.position.x + delta.x,
      y: element.position.y + delta.y,
    },
  };
}

export function rotateParkingMapElement(
  element: ParkingMapEditorElement,
  pivot: MapPoint,
  degrees: number,
): ParkingMapEditorElement {
  if (element.locked) return element;
  if (element.type === "parking-space") {
    return {
      ...element,
      center: pointAround(element.center, pivot, degrees),
      rotation: normalizeRotation(element.rotation + degrees),
    };
  }
  if (element.type === "road") {
    return {
      ...element,
      centerLine: element.centerLine.map((point) => pointAround(point, pivot, degrees)),
    };
  }
  if (element.type === "column") {
    if (element.geometry.shape === "polygon") {
      return {
        ...element,
        geometry: {
          ...element.geometry,
          points: element.geometry.points.map((point) => pointAround(point, pivot, degrees)),
        },
      };
    }
    return {
      ...element,
      geometry: {
        ...element.geometry,
        center: pointAround(element.geometry.center, pivot, degrees),
        ...(element.geometry.shape === "rectangle"
          ? { rotation: normalizeRotation(element.geometry.rotation + degrees) }
          : {}),
      },
    } as ParkingMapEditorElement;
  }
  return {
    ...element,
    position: pointAround(element.position, pivot, degrees),
    rotation: normalizeRotation(element.rotation + degrees),
  };
}

export function resizeParkingMapElement(
  element: ParkingMapEditorElement,
  scaleX: number,
  scaleY: number,
): ParkingMapEditorElement {
  if (element.locked) return element;
  const safeX = Math.max(0.05, Math.abs(scaleX));
  const safeY = Math.max(0.05, Math.abs(scaleY));
  if (element.type === "parking-space") {
    return { ...element, width: element.width * safeX, length: element.length * safeY };
  }
  if (element.type === "road") {
    return { ...element, width: element.width * (safeX + safeY) / 2 };
  }
  if (element.type === "column") {
    if (element.geometry.shape === "circle") {
      return {
        ...element,
        geometry: { ...element.geometry, radius: element.geometry.radius * (safeX + safeY) / 2 },
      };
    }
    if (element.geometry.shape === "rectangle") {
      return {
        ...element,
        geometry: {
          ...element.geometry,
          width: element.geometry.width * safeX,
          height: element.geometry.height * safeY,
        },
      };
    }
    return element;
  }
  const size = element.size ?? { width: 2, height: 2 };
  return {
    ...element,
    size: { width: size.width * safeX, height: size.height * safeY },
  };
}

export function createReplaceElementsCommand(
  id: string,
  label: string,
  replacements: readonly ParkingMapEditorElement[],
): ParkingMapCommand {
  const byId = new Map(replacements.map((element) => [element.id, element]));
  return {
    id,
    label,
    apply: (document) => nowDocument(
      document,
      document.elements.map((element) => byId.get(element.id) ?? element),
    ),
  };
}

export function createAddElementsCommand(
  id: string,
  elements: readonly ParkingMapEditorElement[],
  label = "新增图元",
): ParkingMapCommand {
  return {
    id,
    label,
    apply: (document) => nowDocument(document, [
      ...document.elements,
      ...elements.map((element) => ({ ...element })),
    ]),
  };
}

export function createDeleteElementsCommand(
  id: string,
  elementIds: readonly string[],
  label = "删除图元",
): ParkingMapCommand {
  const ids = new Set(elementIds);
  return {
    id,
    label,
    apply: (document) => nowDocument(
      document,
      document.elements.filter((element) => !ids.has(element.id)),
    ),
  };
}

export function createMoveElementsCommand(
  id: string,
  elementIds: readonly string[],
  delta: MapPoint,
): ParkingMapCommand {
  const ids = new Set(elementIds);
  return {
    id,
    label: "移动图元",
    apply: (document) => nowDocument(
      document,
      document.elements.map((element) =>
        ids.has(element.id) ? translateParkingMapElement(element, delta) : element,
      ),
    ),
  };
}

export function createRotateElementsCommand(
  id: string,
  elementIds: readonly string[],
  pivot: MapPoint,
  degrees: number,
): ParkingMapCommand {
  const ids = new Set(elementIds);
  return {
    id,
    label: "旋转图元",
    apply: (document) => nowDocument(
      document,
      document.elements.map((element) =>
        ids.has(element.id) ? rotateParkingMapElement(element, pivot, degrees) : element,
      ),
    ),
  };
}

export function createResizeElementsCommand(
  id: string,
  elementIds: readonly string[],
  scaleX: number,
  scaleY: number,
): ParkingMapCommand {
  const ids = new Set(elementIds);
  return {
    id,
    label: "缩放图元",
    apply: (document) => nowDocument(
      document,
      document.elements.map((element) =>
        ids.has(element.id) ? resizeParkingMapElement(element, scaleX, scaleY) : element,
      ),
    ),
  };
}

export function createCompositeCommand(
  id: string,
  label: string,
  commands: readonly ParkingMapCommand[],
): ParkingMapCommand {
  return {
    id,
    label,
    apply: (document) => commands.reduce(
      (current, command) => command.apply(current),
      document,
    ),
  };
}

export function createUpdateDocumentCommand(
  id: string,
  label: string,
  nextDocument: ParkingMapEditorDocument,
): ParkingMapCommand {
  const snapshot = cloneParkingMapEditorDocument(nextDocument);
  return {
    id,
    label,
    apply: () => cloneParkingMapEditorDocument(snapshot),
  };
}

export function executeParkingMapCommand(
  document: ParkingMapEditorDocument,
  command: ParkingMapCommand,
): ExecutedParkingMapCommand {
  const before = cloneParkingMapEditorDocument(document);
  return {
    command,
    before,
    after: cloneParkingMapEditorDocument(command.apply(before)),
  };
}

export function undoParkingMapCommand(
  executed: ExecutedParkingMapCommand,
): ParkingMapEditorDocument {
  return cloneParkingMapEditorDocument(executed.before);
}
