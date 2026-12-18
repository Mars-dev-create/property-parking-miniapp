import {
  convexPolygonsOverlap,
  elementBounds,
  rotatedRectangleCorners,
} from "./geometry";
import { adaptParkingMapV2ToV1 } from "./schema-migrations/v1-v2";
import type {
  MapBounds,
  ParkingMapEditorDocument,
  ParkingMapEditorParkingSpaceElement,
  ParkingMapSemanticLayer,
} from "./types";
import {
  validateParkingMapDocument,
  type ParkingMapValidationIssue,
} from "./validation";

export type ParkingMapValidationPhase = "edit" | "publish";

function insideBounds(inner: MapBounds, outer: MapBounds): boolean {
  return inner.minX >= outer.minX && inner.minY >= outer.minY &&
    inner.maxX <= outer.maxX && inner.maxY <= outer.maxY;
}

function publishIssue(
  code: string,
  path: string,
  message: string,
  severity: "error" | "warning",
): ParkingMapValidationIssue {
  return { code, path, message, severity };
}

export function validateParkingMapEditorDocument(
  document: ParkingMapEditorDocument,
  phase: ParkingMapValidationPhase = "edit",
): ParkingMapValidationIssue[] {
  const issues = validateParkingMapDocument(
    adaptParkingMapV2ToV1(document),
  );
  if (document.schemaVersion !== 2) {
    issues.push(publishIssue(
      "EDITOR_SCHEMA_VERSION_UNSUPPORTED",
      "schemaVersion",
      "专业编辑器只支持 V2 编辑文档",
      "error",
    ));
  }
  const expectedLayers: ParkingMapSemanticLayer[] = [
    "building",
    "traffic",
    "parking",
    "facility",
    "annotation",
  ];
  const layerIds = document.layers.map((layer) => layer.id);
  if (expectedLayers.some((layer) => !layerIds.includes(layer)) || new Set(layerIds).size !== 5) {
    issues.push(publishIssue(
      "EDITOR_LAYERS_INVALID",
      "layers",
      "地图必须包含建筑、交通、车位、设施和标注五个固定图层",
      "error",
    ));
  }
  if (!Number.isFinite(document.grid.spacing) || document.grid.spacing <= 0) {
    issues.push(publishIssue(
      "EDITOR_GRID_INVALID",
      "grid.spacing",
      "网格间距必须大于 0 米",
      "error",
    ));
  }
  if (document.elements.length > 500) {
    issues.push(publishIssue(
      "EDITOR_ELEMENT_LIMIT_EXCEEDED",
      "elements",
      "单张地图最多允许 500 个图元",
      "error",
    ));
  }
  if (phase === "edit") return issues;

  const parkingSpaces = document.elements.filter(
    (element): element is ParkingMapEditorParkingSpaceElement =>
      element.type === "parking-space",
  );
  parkingSpaces.forEach((element, index) => {
    if (!element.parkingSpaceId || element.bindingStatus !== "bound") {
      issues.push(publishIssue(
        "PARKING_SPACE_BINDING_REQUIRED",
        `elements[${index}].parkingSpaceId`,
        `车位 ${element.spaceNo ?? element.id} 尚未完成有效业务绑定`,
        "error",
      ));
    }
  });
  const outOfBounds = document.elements.filter(
    (element) => !insideBounds(elementBounds(element), document.bounds),
  );
  if (outOfBounds.length) {
    const examples = outOfBounds.slice(0, 3).map((element) =>
      element.type === "parking-space" ? (element.spaceNo ?? element.id) : element.id,
    );
    issues.push(publishIssue(
      "ELEMENT_OUT_OF_BOUNDS",
      "elements",
      `${outOfBounds.length} 个图元超出地图范围（${examples.join("、")}${outOfBounds.length > examples.length ? "等" : ""}）`,
      "error",
    ));
  }
  for (let leftIndex = 0; leftIndex < parkingSpaces.length; leftIndex += 1) {
    const left = parkingSpaces[leftIndex]!;
    for (let rightIndex = leftIndex + 1; rightIndex < parkingSpaces.length; rightIndex += 1) {
      const right = parkingSpaces[rightIndex]!;
      const leftCorners = rotatedRectangleCorners(
        left.center,
        left.width,
        left.length,
        left.rotation,
      );
      const rightCorners = rotatedRectangleCorners(
        right.center,
        right.width,
        right.length,
        right.rotation,
      );
      if (convexPolygonsOverlap(leftCorners, rightCorners, 0.05)) {
        issues.push(publishIssue(
          "PARKING_SPACES_OVERLAP",
          "elements",
          `车位 ${left.spaceNo ?? left.id} 与 ${right.spaceNo ?? right.id} 存在明显重叠`,
          "error",
        ));
      }
    }
  }
  const missingTraffic = [
    !document.elements.some((element) => element.type === "entrance") ? "入口" : "",
    !document.elements.some((element) => element.type === "exit") ? "出口" : "",
    !document.elements.some((element) => element.type === "road") ? "主要道路" : "",
  ].filter(Boolean);
  if (missingTraffic.length) {
    issues.push(publishIssue(
      "TRAFFIC_FACILITIES_MISSING",
      "elements",
      `地图缺少${missingTraffic.join("、")}`,
      document.editor.sceneType === "underground" ? "error" : "warning",
    ));
  }
  if (!document.editor.calibrated) {
    issues.push(publishIssue(
      "MAP_NOT_CALIBRATED",
      "editor.calibrated",
      "当前地图尚未完成真实距离校准，将按示意图发布",
      "warning",
    ));
  }
  return issues;
}
