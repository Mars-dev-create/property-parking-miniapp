import { ParkingMapDomainError } from "./errors";
import {
  MIN_CALIBRATION_PIXEL_DISTANCE,
  pointDistance,
} from "./calibration";
import { boundsHeight, boundsWidth, isFinitePoint } from "./geometry";
import type {
  DistanceCalibration,
  ParkingMapDocument,
  ParkingMapElement,
} from "./types";

export type ParkingMapValidationSeverity = "error" | "warning";

export interface ParkingMapValidationIssue {
  code: string;
  path: string;
  message: string;
  severity: ParkingMapValidationSeverity;
}

function validateCalibration(
  calibration: DistanceCalibration | undefined,
  issues: ParkingMapValidationIssue[],
): void {
  if (!calibration) {
    issues.push({
      code: "CALIBRATION_REQUIRED",
      path: "calibration",
      message: "米制地图必须提供有效的两点距离校准",
      severity: "error",
    });
    return;
  }
  const pixelDistance = pointDistance(
    calibration.firstPoint,
    calibration.secondPoint,
  );
  const expectedScale = calibration.knownDistanceMeters / pixelDistance;
  if (
    !isFinitePoint(calibration.firstPoint) ||
    !isFinitePoint(calibration.secondPoint) ||
    !Number.isFinite(pixelDistance) ||
    pixelDistance < MIN_CALIBRATION_PIXEL_DISTANCE ||
    !Number.isFinite(calibration.knownDistanceMeters) ||
    calibration.knownDistanceMeters <= 0 ||
    !Number.isFinite(calibration.metersPerSourcePixel) ||
    calibration.metersPerSourcePixel <= 0 ||
    !Number.isFinite(expectedScale) ||
    Math.abs(calibration.metersPerSourcePixel - expectedScale) >
      Math.max(1, Math.abs(expectedScale)) * 1e-9
  ) {
    issues.push({
      code: "CALIBRATION_INVALID",
      path: "calibration",
      message: "校准点、已知距离或比例无效",
      severity: "error",
    });
  }
}

function validBounds(bounds: ParkingMapDocument["bounds"]): boolean {
  return (
    Number.isFinite(bounds.minX) &&
    Number.isFinite(bounds.minY) &&
    Number.isFinite(bounds.maxX) &&
    Number.isFinite(bounds.maxY) &&
    boundsWidth(bounds) > 0 &&
    boundsHeight(bounds) > 0
  );
}

function validateBackground(
  document: ParkingMapDocument,
  issues: ParkingMapValidationIssue[],
): void {
  const background = document.background;
  if (!background) return;
  const perspectiveValid =
    !background.perspectiveQuad ||
    background.perspectiveQuad.every(isFinitePoint);
  if (
    !Number.isFinite(background.pixelWidth) ||
    background.pixelWidth <= 0 ||
    !Number.isFinite(background.pixelHeight) ||
    background.pixelHeight <= 0 ||
    !Number.isFinite(background.opacity) ||
    background.opacity < 0 ||
    background.opacity > 1 ||
    !validBounds(background.crop) ||
    !Number.isFinite(background.brightness) ||
    !Number.isFinite(background.contrast) ||
    !perspectiveValid
  ) {
    issues.push({
      code: "BACKGROUND_INVALID",
      path: "background",
      message: "底图尺寸、裁剪、透明度或图像参数无效",
      severity: "error",
    });
  }
}

function validSourceTransform(document: ParkingMapDocument): boolean {
  const transform = document.sourceTransform;
  return Boolean(
    transform &&
      transform.sourceUnit !== "unknown" &&
      validBounds(transform.sourceBounds) &&
      Number.isFinite(transform.scaleX) &&
      transform.scaleX > 0 &&
      Number.isFinite(transform.scaleY) &&
      transform.scaleY > 0 &&
      Number.isFinite(transform.translateX) &&
      Number.isFinite(transform.translateY) &&
      Number.isFinite(transform.rotation) &&
      typeof transform.flipY === "boolean",
  );
}

function validateElement(
  element: ParkingMapElement,
  index: number,
  issues: ParkingMapValidationIssue[],
): void {
  const path = `elements[${index}]`;
  if (!element.id.trim()) {
    issues.push({
      code: "ELEMENT_ID_REQUIRED",
      path: `${path}.id`,
      message: "地图图元必须包含 ID",
      severity: "error",
    });
  }
  if (!Number.isFinite(element.zIndex)) {
    issues.push({
      code: "ELEMENT_Z_INDEX_INVALID",
      path: `${path}.zIndex`,
      message: "图元层级必须是有限数字",
      severity: "error",
    });
  }
  if (element.type === "parking-space") {
    if (
      !isFinitePoint(element.center) ||
      !Number.isFinite(element.width) ||
      !Number.isFinite(element.length) ||
      element.width <= 0 ||
      element.length <= 0 ||
      !Number.isFinite(element.rotation)
    ) {
      issues.push({
        code: "PARKING_SPACE_GEOMETRY_INVALID",
        path,
        message: "车位中心、尺寸或旋转角无效",
        severity: "error",
      });
    }
    const confidence = element.recognition?.confidence;
    if (confidence !== undefined && (confidence < 0 || confidence > 1)) {
      issues.push({
        code: "RECOGNITION_CONFIDENCE_INVALID",
        path: `${path}.recognition.confidence`,
        message: "识别置信度必须位于 0 到 1",
        severity: "error",
      });
    }
    return;
  }
  if (element.type === "road") {
    if (
      element.centerLine.length < 2 ||
      element.centerLine.some((point) => !isFinitePoint(point)) ||
      !Number.isFinite(element.width) ||
      element.width <= 0
    ) {
      issues.push({
        code: "ROAD_GEOMETRY_INVALID",
        path,
        message: "道路至少需要两个有效点和大于 0 的宽度",
        severity: "error",
      });
    }
    return;
  }
  if (element.type === "column") {
    const geometry = element.geometry;
    const invalid =
      geometry.shape === "circle"
        ? !isFinitePoint(geometry.center) ||
          !Number.isFinite(geometry.radius) ||
          geometry.radius <= 0
        : geometry.shape === "rectangle"
          ? !isFinitePoint(geometry.center) ||
            !Number.isFinite(geometry.width) ||
            geometry.width <= 0 ||
            !Number.isFinite(geometry.height) ||
            geometry.height <= 0 ||
            !Number.isFinite(geometry.rotation)
          : geometry.points.length < 3 ||
            geometry.points.some((point) => !isFinitePoint(point));
    if (invalid) {
      issues.push({
        code: "COLUMN_GEOMETRY_INVALID",
        path,
        message: "柱体几何无效",
        severity: "error",
      });
    }
    return;
  }
  if (
    !isFinitePoint(element.position) ||
    !Number.isFinite(element.rotation) ||
    !element.label.trim() ||
    (element.size !== undefined &&
      (!Number.isFinite(element.size.width) ||
        element.size.width <= 0 ||
        !Number.isFinite(element.size.height) ||
        element.size.height <= 0))
  ) {
    issues.push({
      code: "LANDMARK_GEOMETRY_INVALID",
      path,
      message: "设施点位、方向或名称无效",
      severity: "error",
    });
  }
}

export function validateParkingMapDocument(
  document: ParkingMapDocument,
): ParkingMapValidationIssue[] {
  const issues: ParkingMapValidationIssue[] = [];
  if (document.schemaVersion !== 1) {
    issues.push({
      code: "SCHEMA_VERSION_UNSUPPORTED",
      path: "schemaVersion",
      message: "暂不支持该地图文档版本",
      severity: "error",
    });
  }
  if (!document.mapId.trim() || !document.ledgerId.trim() || !document.floorNo.trim()) {
    issues.push({
      code: "DOCUMENT_IDENTITY_REQUIRED",
      path: "mapId",
      message: "地图、车库和楼层标识不能为空",
      severity: "error",
    });
  }
  if (!validBounds(document.bounds)) {
    issues.push({
      code: "DOCUMENT_BOUNDS_INVALID",
      path: "bounds",
      message: "地图范围必须是有限且大于 0 的矩形",
      severity: "error",
    });
  }
  if (document.accuracy === "calibrated") {
    validateCalibration(document.calibration, issues);
  } else if (document.accuracy === "cad") {
    if (document.calibration) {
      validateCalibration(document.calibration, issues);
    } else if (
      !validSourceTransform(document)
    ) {
      issues.push({
        code: "CAD_SOURCE_TRANSFORM_REQUIRED",
        path: "sourceTransform",
        message: "CAD 地图必须提供有效的源坐标变换或距离校准",
        severity: "error",
      });
    }
  }
  validateBackground(document, issues);

  const ids = new Set<string>();
  const parkingSpaceIds = new Set<string>();
  document.elements.forEach((element, index) => {
    if (ids.has(element.id)) {
      issues.push({
        code: "ELEMENT_ID_DUPLICATE",
        path: `elements[${index}].id`,
        message: `图元 ID ${element.id} 重复`,
        severity: "error",
      });
    }
    ids.add(element.id);
    if (element.type === "parking-space" && element.parkingSpaceId) {
      if (parkingSpaceIds.has(element.parkingSpaceId)) {
        issues.push({
          code: "PARKING_SPACE_BINDING_DUPLICATE",
          path: `elements[${index}].parkingSpaceId`,
          message: `业务车位 ${element.parkingSpaceId} 被重复绑定`,
          severity: "error",
        });
      }
      parkingSpaceIds.add(element.parkingSpaceId);
    }
    validateElement(element, index, issues);
  });
  return issues;
}

export function assertValidParkingMapDocument(
  document: ParkingMapDocument,
): void {
  const errors = validateParkingMapDocument(document).filter(
    (issue) => issue.severity === "error",
  );
  if (errors.length > 0) {
    throw new ParkingMapDomainError(
      "INVALID_DOCUMENT",
      errors[0]!.message,
      { issues: errors },
    );
  }
}
