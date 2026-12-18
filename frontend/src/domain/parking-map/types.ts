export type ParkingMapId = string;
export type ParkingMapElementId = string;

export interface MapPoint {
  x: number;
  y: number;
}

export interface MapSize {
  width: number;
  height: number;
}

export interface MapBounds {
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
}

export interface ViewportTransform {
  scale: number;
  offsetX: number;
  offsetY: number;
}

export type ParkingMapAccuracy = "visual" | "calibrated" | "cad";
export type ParkingMapLayer =
  | "structure"
  | "traffic"
  | "parking"
  | "landmark";

export interface SourceCoordinateTransform {
  sourceUnit: "pixel" | "millimeter" | "centimeter" | "meter" | "unknown";
  sourceBounds: MapBounds;
  scaleX: number;
  scaleY: number;
  translateX: number;
  translateY: number;
  rotation: number;
  flipY: boolean;
}

export interface ParkingMapBackground {
  sourceFileId?: string;
  localFilePath?: string;
  previewUrl?: string;
  tileManifestUrl?: string;
  pixelWidth: number;
  pixelHeight: number;
  opacity: number;
  rotation: 0 | 90 | 180 | 270;
  crop: MapBounds;
  perspectiveQuad?: [MapPoint, MapPoint, MapPoint, MapPoint];
  brightness: number;
  contrast: number;
  grayscale: boolean;
}

export interface DistanceCalibration {
  firstPoint: MapPoint;
  secondPoint: MapPoint;
  knownDistanceMeters: number;
  metersPerSourcePixel: number;
  calibratedAt: string;
}

export interface BaseMapElement {
  id: ParkingMapElementId;
  type: string;
  layer: ParkingMapLayer;
  locked: boolean;
  hidden: boolean;
  zIndex: number;
}

export interface ParkingSpaceRecognition {
  source: "manual" | "batch" | "cad" | "vision" | "legacy-grid";
  confidence?: number;
  confirmed: boolean;
}

export interface ParkingSpaceElement extends BaseMapElement {
  type: "parking-space";
  center: MapPoint;
  width: number;
  length: number;
  rotation: number;
  parkingSpaceId?: string;
  spaceNo?: string;
  recognition?: ParkingSpaceRecognition;
}

export interface RoadElement extends BaseMapElement {
  type: "road";
  centerLine: MapPoint[];
  width: number;
  direction: "one-way" | "two-way";
}

export interface RectangleColumnShape {
  shape: "rectangle";
  center: MapPoint;
  width: number;
  height: number;
  rotation: number;
}

export interface CircleColumnShape {
  shape: "circle";
  center: MapPoint;
  radius: number;
}

export interface PolygonColumnShape {
  shape: "polygon";
  points: MapPoint[];
}

export interface ColumnElement extends BaseMapElement {
  type: "column";
  geometry: RectangleColumnShape | CircleColumnShape | PolygonColumnShape;
}

export type LandmarkType =
  | "wall"
  | "door"
  | "fence"
  | "building-boundary"
  | "lane-arrow"
  | "ramp"
  | "entrance"
  | "exit"
  | "elevator"
  | "fire-facility"
  | "equipment-room"
  | "guard-booth"
  | "toll-gate"
  | "fire-lane"
  | "no-parking-zone"
  | "pedestrian-zone"
  | "text"
  | "legend"
  | "custom-marker";

export interface LandmarkElement extends BaseMapElement {
  type: LandmarkType;
  position: MapPoint;
  rotation: number;
  label: string;
  size?: MapSize;
}

export type ParkingMapElement =
  | ParkingSpaceElement
  | RoadElement
  | ColumnElement
  | LandmarkElement;

export interface ParkingMapDocument {
  schemaVersion: 1;
  mapId: ParkingMapId;
  ledgerId: string;
  floorNo: string;
  zoneCode?: string;
  coordinateUnit: "meter";
  accuracy: ParkingMapAccuracy;
  bounds: MapBounds;
  background?: ParkingMapBackground;
  calibration?: DistanceCalibration;
  elements: ParkingMapElement[];
  sourceTransform?: SourceCoordinateTransform;
  editorV2?: ParkingMapV2CompatibilityExtension;
  updatedAt: string;
}

export type ParkingMapSemanticLayer =
  | "building"
  | "traffic"
  | "parking"
  | "facility"
  | "annotation";

export type ParkingMapParkingType =
  | "standard"
  | "charging"
  | "accessible"
  | "mechanical";

export type ParkingMapBindingStatus =
  | "bound"
  | "unmatched"
  | "conflict"
  | "invalid";

export interface ParkingMapGridConfig {
  spacing: number;
  visible: boolean;
  snapping: boolean;
}

export interface ParkingMapLayerState {
  id: ParkingMapSemanticLayer;
  name: string;
  visible: boolean;
  locked: boolean;
  order: number;
}

export interface ParkingMapEditorMetadata {
  name: string;
  sceneType: "underground" | "ground";
  calibrated: boolean;
  migratedFromVersion?: 1;
}

export interface ParkingMapV2ElementMetadata {
  groupId?: string;
  batchId?: string;
  positionOrder?: number;
  parkingType?: ParkingMapParkingType;
  bindingStatus?: ParkingMapBindingStatus;
}

/** V1 服务端契约中的前端命名空间扩展，服务端可安全忽略。 */
export interface ParkingMapV2CompatibilityExtension {
  schemaVersion: 2;
  grid: ParkingMapGridConfig;
  layers: ParkingMapLayerState[];
  editor: ParkingMapEditorMetadata;
  elementMetadata: Record<string, ParkingMapV2ElementMetadata>;
}

export type ParkingMapEditorParkingSpaceElement = Omit<
  ParkingSpaceElement,
  "layer"
> & {
  layer: "parking";
  groupId?: string;
  batchId?: string;
  positionOrder?: number;
  parkingType: ParkingMapParkingType;
  bindingStatus: ParkingMapBindingStatus;
};

export type ParkingMapEditorRoadElement = Omit<RoadElement, "layer"> & {
  layer: "traffic";
};

export type ParkingMapEditorColumnElement = Omit<ColumnElement, "layer"> & {
  layer: "building";
};

export type ParkingMapEditorLandmarkElement = Omit<LandmarkElement, "layer"> & {
  layer: "building" | "traffic" | "facility" | "annotation";
};

export type ParkingMapEditorElement =
  | ParkingMapEditorParkingSpaceElement
  | ParkingMapEditorRoadElement
  | ParkingMapEditorColumnElement
  | ParkingMapEditorLandmarkElement;

/**
 * V2 只用于前端专业编辑态。保存到现有 FastAPI 前会通过适配器降级为 V1。
 */
export interface ParkingMapEditorDocument
  extends Omit<ParkingMapDocument, "schemaVersion" | "elements"> {
  schemaVersion: 2;
  grid: ParkingMapGridConfig;
  layers: ParkingMapLayerState[];
  editor: ParkingMapEditorMetadata;
  elements: ParkingMapEditorElement[];
}

export type ParkingMapReadableDocument =
  | ParkingMapDocument
  | ParkingMapEditorDocument;

export interface ParkingMapSummary {
  id: ParkingMapId;
  tenantId: string;
  communityId: string;
  ledgerId: string;
  floorNo: string;
  zoneCode?: string;
  accuracy: ParkingMapAccuracy;
  draftVersion: number;
  currentPublishedVersionId?: string;
  createdAt: string;
  updatedAt: string;
}

export interface ParkingMapDraft {
  id: string;
  mapId: ParkingMapId;
  basePublishedVersionId?: string;
  version: number;
  document: ParkingMapDocument;
  documentHash: string;
  updatedAt: string;
}

export interface ParkingMapVersionSummary {
  id: string;
  mapId: ParkingMapId;
  versionNo: number;
  documentHash: string;
  publishedAt: string;
}

export interface ParkingMapVersion extends ParkingMapVersionSummary {
  document: ParkingMapDocument;
}

export interface CreateParkingMapInput {
  ledgerId: string;
  floorNo: string;
  zoneCode?: string;
  bounds: MapBounds;
  accuracy?: ParkingMapAccuracy;
  idempotencyKey: string;
}

export interface FindParkingMapInput {
  ledgerId: string;
  floorNo?: string;
  zoneCode?: string;
}

export interface SaveParkingMapDraftInput {
  mapId: ParkingMapId;
  expectedVersion: number;
  document: ParkingMapDocument;
}

export interface PublishParkingMapInput {
  mapId: ParkingMapId;
  /** 当前编辑器里的文档；发布就是把它写成新版本。 */
  document: ParkingMapDocument;
  expectedDraftVersion: number;
  idempotencyKey: string;
  confirmWarnings?: boolean;
}

export interface CreateDraftFromVersionInput {
  mapId: ParkingMapId;
  versionId: string;
  expectedDraftVersion: number;
}

export interface ParkingMapValidationIssue {
  code: string;
  path: string;
  message: string;
  severity: "error" | "warning";
  elementIds: string[];
}

export interface ParkingMapBindingValidationItem {
  elementId: string;
  parkingSpaceId?: string;
  spaceNo?: string;
  positionOrder?: number;
  status: ParkingMapBindingStatus;
  message: string;
}

export interface ParkingMapBindingValidation {
  items: ParkingMapBindingValidationItem[];
  boundCount: number;
  unmatchedCount: number;
  conflictCount: number;
  invalidCount: number;
  valid: boolean;
}

export interface ParkingMapServerValidation {
  errors: ParkingMapValidationIssue[];
  warnings: ParkingMapValidationIssue[];
  binding: ParkingMapBindingValidation;
  canSave: boolean;
  canPublish: boolean;
}

export interface ValidateParkingMapDraftInput {
  mapId: ParkingMapId;
  document: ParkingMapDocument;
  phase: "edit" | "publish";
}

export interface CrossFloorCopyPreviewInput {
  mapId: ParkingMapId;
  targetFloorNo: string;
  targetZoneCode?: string;
  expectedSourceDraftVersion: number;
}

export interface CrossFloorCopyPreviewResult {
  sourceMapId: ParkingMapId;
  sourceDraftVersion: number;
  targetMapId?: ParkingMapId;
  targetDraftVersion?: number;
  targetFloorNo: string;
  targetZoneCode?: string;
  document: ParkingMapDocument;
  previewHash: string;
  copiedElementCount: number;
  copiedParkingCount: number;
  binding: ParkingMapBindingValidation;
  errors: ParkingMapValidationIssue[];
  warnings: ParkingMapValidationIssue[];
  canConfirm: boolean;
}

export interface ConfirmCrossFloorCopyInput extends CrossFloorCopyPreviewInput {
  expectedTargetDraftVersion?: number;
  previewHash: string;
  idempotencyKey: string;
}

export interface CrossFloorCopyResult {
  map: ParkingMapSummary;
  draft: ParkingMapDraft;
}
