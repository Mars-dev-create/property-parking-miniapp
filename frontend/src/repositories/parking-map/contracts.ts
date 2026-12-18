import type {
  ConfirmCrossFloorCopyInput,
  CrossFloorCopyPreviewInput,
  CrossFloorCopyPreviewResult,
  CrossFloorCopyResult,
  CreateDraftFromVersionInput,
  CreateParkingMapInput,
  FindParkingMapInput,
  ParkingMapDocument,
  ParkingMapDraft,
  ParkingMapSummary,
  ParkingMapVersion,
  ParkingMapVersionSummary,
  PublishParkingMapInput,
  SaveParkingMapDraftInput,
  ValidateParkingMapDraftInput,
  ParkingMapServerValidation,
  ParkingMapBindingValidation,
} from "@/domain/parking-map/types";

export interface ParkingMapRepository {
  findMap(input: FindParkingMapInput): Promise<ParkingMapSummary | null>;
  createMap(input: CreateParkingMapInput): Promise<ParkingMapSummary>;
  getMap(mapId: string): Promise<ParkingMapSummary>;
  getDraft(mapId: string): Promise<ParkingMapDraft>;
  saveDraft(input: SaveParkingMapDraftInput): Promise<ParkingMapDraft>;
  createDraftFromVersion(
    input: CreateDraftFromVersionInput,
  ): Promise<ParkingMapDraft>;
  publishDraft(input: PublishParkingMapInput): Promise<ParkingMapVersion>;
  listVersions(mapId: string): Promise<ParkingMapVersionSummary[]>;
  getPublishedDocument(mapId: string): Promise<ParkingMapDocument>;
  validateDraft?(input: ValidateParkingMapDraftInput): Promise<ParkingMapServerValidation>;
  validateBindings?(
    input: Omit<ValidateParkingMapDraftInput, "phase">,
  ): Promise<ParkingMapBindingValidation>;
  previewCrossFloorCopy?(
    input: CrossFloorCopyPreviewInput,
  ): Promise<CrossFloorCopyPreviewResult>;
  confirmCrossFloorCopy?(
    input: ConfirmCrossFloorCopyInput,
  ): Promise<CrossFloorCopyResult>;
}
