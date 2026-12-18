import { request } from "@/api/request";
import { withQuery } from "@/api/query";
import { ApiClientError } from "@/api/response";
import type { ApiRequester } from "@/api/transport";
import type { RepositoryScope } from "@/domain/assets/types";
import { ParkingMapDomainError } from "@/domain/parking-map/errors";
import type {
  ConfirmCrossFloorCopyInput,
  CrossFloorCopyPreviewInput,
  CrossFloorCopyPreviewResult,
  CrossFloorCopyResult,
  CreateDraftFromVersionInput,
  CreateParkingMapInput,
  FindParkingMapInput,
  ParkingMapAccuracy,
  ParkingMapDocument,
  ParkingMapDraft,
  ParkingMapBindingValidation,
  ParkingMapBindingValidationItem,
  ParkingMapServerValidation,
  ParkingMapSummary,
  ParkingMapVersion,
  ParkingMapVersionSummary,
  PublishParkingMapInput,
  SaveParkingMapDraftInput,
  ValidateParkingMapDraftInput,
} from "@/domain/parking-map/types";

import type { ParkingMapRepository } from "./contracts";

interface ParkingMapSummaryDto {
  id: string;
  tenant_id: string;
  community_id: string;
  ledger_id: string;
  floor_no: string;
  zone_code: string | null;
  accuracy: ParkingMapAccuracy;
  version: number;
  current_published_version_id: string | null;
  created_at: string;
  updated_at: string;
}

interface ParkingMapDraftDto {
  id: string;
  map_id: string;
  base_published_version_id: string | null;
  version: number;
  document: ParkingMapDocument;
  document_hash: string;
  updated_at: string;
}

interface ParkingMapVersionSummaryDto {
  id: string;
  map_id: string;
  version_no: number;
  document_hash: string;
  published_at: string;
}

interface ParkingMapVersionDto extends ParkingMapVersionSummaryDto {
  document: ParkingMapDocument;
}

interface ParkingMapValidationIssueDto {
  code: string;
  path: string;
  message: string;
  severity: "error" | "warning";
  element_ids: string[];
}

interface ParkingMapBindingValidationItemDto {
  element_id: string;
  parking_space_id: string | null;
  space_no: string | null;
  position_order: number | null;
  status: ParkingMapBindingValidationItem["status"];
  message: string;
}

interface ParkingMapBindingValidationDto {
  items: ParkingMapBindingValidationItemDto[];
  bound_count: number;
  unmatched_count: number;
  conflict_count: number;
  invalid_count: number;
  valid: boolean;
}

interface ParkingMapServerValidationDto {
  errors: ParkingMapValidationIssueDto[];
  warnings: ParkingMapValidationIssueDto[];
  binding: ParkingMapBindingValidationDto;
  can_save: boolean;
  can_publish: boolean;
}

interface CrossFloorCopyPreviewDto {
  source_map_id: string;
  source_version: number;
  target_map_id: string | null;
  target_version: number | null;
  target_floor_no: string;
  target_zone_code: string | null;
  document: ParkingMapDocument;
  preview_hash: string;
  copied_element_count: number;
  copied_parking_count: number;
  binding: ParkingMapBindingValidationDto;
  errors: ParkingMapValidationIssueDto[];
  warnings: ParkingMapValidationIssueDto[];
  can_confirm: boolean;
}

interface CrossFloorCopyResultDto {
  map: ParkingMapSummaryDto;
  version: ParkingMapVersionDto;
}

function toSummary(dto: ParkingMapSummaryDto, scope: RepositoryScope): ParkingMapSummary {
  if (dto.tenant_id !== scope.tenantId || dto.community_id !== scope.communityId) {
    throw new ParkingMapDomainError(
      "INVALID_DOCUMENT",
      "服务端返回了不属于当前小区的地图",
    );
  }
  return {
    id: dto.id,
    tenantId: dto.tenant_id,
    communityId: dto.community_id,
    ledgerId: dto.ledger_id,
    floorNo: dto.floor_no,
    ...(dto.zone_code ? { zoneCode: dto.zone_code } : {}),
    accuracy: dto.accuracy,
    draftVersion: dto.version,
    ...(dto.current_published_version_id
      ? { currentPublishedVersionId: dto.current_published_version_id }
      : {}),
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
  };
}

function toDraft(dto: ParkingMapDraftDto): ParkingMapDraft {
  return {
    id: dto.id,
    mapId: dto.map_id,
    ...(dto.base_published_version_id
      ? { basePublishedVersionId: dto.base_published_version_id }
      : {}),
    version: dto.version,
    document: dto.document,
    documentHash: dto.document_hash,
    updatedAt: dto.updated_at,
  };
}

function toVersionSummary(dto: ParkingMapVersionSummaryDto): ParkingMapVersionSummary {
  return {
    id: dto.id,
    mapId: dto.map_id,
    versionNo: dto.version_no,
    documentHash: dto.document_hash,
    publishedAt: dto.published_at,
  };
}

function toVersion(dto: ParkingMapVersionDto): ParkingMapVersion {
  return { ...toVersionSummary(dto), document: dto.document };
}

function toValidationIssue(dto: ParkingMapValidationIssueDto) {
  return {
    code: dto.code,
    path: dto.path,
    message: dto.message,
    severity: dto.severity,
    elementIds: dto.element_ids,
  };
}

function toBindingValidation(
  dto: ParkingMapBindingValidationDto,
): ParkingMapBindingValidation {
  return {
    items: dto.items.map((item) => ({
      elementId: item.element_id,
      ...(item.parking_space_id ? { parkingSpaceId: item.parking_space_id } : {}),
      ...(item.space_no ? { spaceNo: item.space_no } : {}),
      ...(item.position_order !== null ? { positionOrder: item.position_order } : {}),
      status: item.status,
      message: item.message,
    })),
    boundCount: dto.bound_count,
    unmatchedCount: dto.unmatched_count,
    conflictCount: dto.conflict_count,
    invalidCount: dto.invalid_count,
    valid: dto.valid,
  };
}

function toServerValidation(
  dto: ParkingMapServerValidationDto,
): ParkingMapServerValidation {
  return {
    errors: dto.errors.map(toValidationIssue),
    warnings: dto.warnings.map(toValidationIssue),
    binding: toBindingValidation(dto.binding),
    canSave: dto.can_save,
    canPublish: dto.can_save,
  };
}

function toCrossFloorPreview(
  dto: CrossFloorCopyPreviewDto,
): CrossFloorCopyPreviewResult {
  return {
    sourceMapId: dto.source_map_id,
    sourceDraftVersion: dto.source_version,
    ...(dto.target_map_id ? { targetMapId: dto.target_map_id } : {}),
    ...(dto.target_version !== null
      ? { targetDraftVersion: dto.target_version }
      : {}),
    targetFloorNo: dto.target_floor_no,
    ...(dto.target_zone_code ? { targetZoneCode: dto.target_zone_code } : {}),
    document: dto.document,
    previewHash: dto.preview_hash,
    copiedElementCount: dto.copied_element_count,
    copiedParkingCount: dto.copied_parking_count,
    binding: toBindingValidation(dto.binding),
    errors: dto.errors.map(toValidationIssue),
    warnings: dto.warnings.map(toValidationIssue),
    canConfirm: dto.can_confirm,
  };
}

function mapParkingMapError(error: unknown): never {
  if (!(error instanceof ApiClientError)) throw error;
  const code = {
    RESOURCE_NOT_FOUND: "NOT_FOUND",
    VERSION_CONFLICT: "VERSION_CONFLICT",
    STATE_CONFLICT: "PUBLISH_BLOCKED",
    BUSINESS_RULE_VIOLATION: "INVALID_DOCUMENT",
    VALIDATION_ERROR: "INVALID_DOCUMENT",
  }[error.code] as
    | "NOT_FOUND"
    | "VERSION_CONFLICT"
    | "PUBLISH_BLOCKED"
    | "INVALID_DOCUMENT"
    | undefined;
  throw new ParkingMapDomainError(code ?? "INVALID_DOCUMENT", error.message, {
    requestId: error.requestId,
  });
}

async function apiCall<T>(operation: () => Promise<T>): Promise<T> {
  try {
    return await operation();
  } catch (error) {
    return mapParkingMapError(error);
  }
}

export class ApiParkingMapRepository implements ParkingMapRepository {
  constructor(
    private readonly scope: RepositoryScope,
    private readonly send: ApiRequester = request,
  ) {}

  findMap(input: FindParkingMapInput): Promise<ParkingMapSummary | null> {
    return apiCall(async () => {
      const response = await this.send<ParkingMapSummaryDto[]>({
        path: withQuery("/parking-maps", {
          ledger_id: input.ledgerId,
          floor_no: input.floorNo,
          zone_code: input.zoneCode,
        }),
      });
      const first = response.data[0];
      return first ? toSummary(first, this.scope) : null;
    });
  }

  createMap(input: CreateParkingMapInput): Promise<ParkingMapSummary> {
    return apiCall(async () => {
      const response = await this.send<ParkingMapSummaryDto>({
        path: "/parking-maps",
        method: "POST",
        idempotencyKey: input.idempotencyKey,
        data: {
          ledger_id: input.ledgerId,
          floor_no: input.floorNo,
          zone_code: input.zoneCode ?? null,
          bounds: {
            min_x: input.bounds.minX,
            min_y: input.bounds.minY,
            max_x: input.bounds.maxX,
            max_y: input.bounds.maxY,
          },
          accuracy: input.accuracy ?? "visual",
        },
      });
      return toSummary(response.data, this.scope);
    });
  }

  getMap(mapId: string): Promise<ParkingMapSummary> {
    return apiCall(async () => {
      const response = await this.send<ParkingMapSummaryDto>({
        path: `/parking-maps/${encodeURIComponent(mapId)}`,
      });
      return toSummary(response.data, this.scope);
    });
  }

  getDraft(mapId: string): Promise<ParkingMapDraft> {
    return apiCall(async () => {
      const response = await this.send<ParkingMapVersionDto>({
        path: `/parking-maps/${encodeURIComponent(mapId)}/published`,
      });
      return {
        id: response.data.id,
        mapId: response.data.map_id,
        version: response.data.version_no,
        document: response.data.document,
        documentHash: response.data.document_hash,
        updatedAt: response.data.published_at,
      };
    });
  }

  saveDraft(input: SaveParkingMapDraftInput): Promise<ParkingMapDraft> {
    return apiCall(async () => {
      const response = await this.send<ParkingMapVersionDto>({
        path: `/parking-maps/${encodeURIComponent(input.mapId)}/document`,
        method: "PUT",
        data: {
          expected_version: input.expectedVersion,
          document: input.document,
        },
      });
      return {
        id: response.data.id,
        mapId: response.data.map_id,
        version: response.data.version_no,
        document: response.data.document,
        documentHash: response.data.document_hash,
        updatedAt: response.data.published_at,
      };
    });
  }

  createDraftFromVersion(_input: CreateDraftFromVersionInput): Promise<ParkingMapDraft> {
    return apiCall(async () => {
      // 后端只有「读最新已发布版本」，没有按版本号取文档的接口；
      // 这里以前会静默载入最新版并提示“已从历史版本创建草稿”，会把编辑器内容换成别的版本。
      throw new ParkingMapDomainError(
        "NOT_SUPPORTED",
        "当前后台暂不支持回滚到历史版本，请从地图编辑器重新调整。",
      );
    });
  }

  /** 后端没有单独的发布端点：写入文档即产生并生效一个新版本。 */
  publishDraft(input: PublishParkingMapInput): Promise<ParkingMapVersion> {
    return apiCall(async () => {
      const response = await this.send<ParkingMapVersionDto>({
        path: `/parking-maps/${encodeURIComponent(input.mapId)}/document`,
        method: "PUT",
        data: {
          expected_version: input.expectedDraftVersion,
          document: input.document,
        },
      });
      return toVersion(response.data);
    });
  }

  listVersions(mapId: string): Promise<ParkingMapVersionSummary[]> {
    return apiCall(async () => {
      const response = await this.send<ParkingMapVersionSummaryDto[]>({
        path: `/parking-maps/${encodeURIComponent(mapId)}/versions`,
      });
      return response.data.map(toVersionSummary);
    });
  }

  getPublishedDocument(mapId: string): Promise<ParkingMapDocument> {
    return apiCall(async () => {
      const response = await this.send<ParkingMapVersionDto>({
        path: `/parking-maps/${encodeURIComponent(mapId)}/published`,
      });
      return response.data.document;
    });
  }

  validateDraft(input: ValidateParkingMapDraftInput): Promise<ParkingMapServerValidation> {
    return apiCall(async () => {
      const response = await this.send<ParkingMapServerValidationDto>({
        path: `/parking-maps/${encodeURIComponent(input.mapId)}/validate`,
        method: "POST",
        data: { document: input.document, phase: input.phase },
      });
      return toServerValidation(response.data);
    });
  }

  validateBindings(
    input: Omit<ValidateParkingMapDraftInput, "phase">,
  ): Promise<ParkingMapBindingValidation> {
    return apiCall(async () => {
      const response = await this.send<ParkingMapBindingValidationDto>({
        path: `/parking-maps/${encodeURIComponent(input.mapId)}/bindings/validate`,
        method: "POST",
        data: { document: input.document },
      });
      return toBindingValidation(response.data);
    });
  }

  previewCrossFloorCopy(
    input: CrossFloorCopyPreviewInput,
  ): Promise<CrossFloorCopyPreviewResult> {
    return apiCall(async () => {
      const response = await this.send<CrossFloorCopyPreviewDto>({
        path: `/parking-maps/${encodeURIComponent(input.mapId)}/cross-floor-copy/preview`,
        method: "POST",
        data: {
          target_floor_no: input.targetFloorNo,
          target_zone_code: input.targetZoneCode ?? null,
          expected_source_version: input.expectedSourceDraftVersion,
        },
      });
      return toCrossFloorPreview(response.data);
    });
  }

  confirmCrossFloorCopy(
    input: ConfirmCrossFloorCopyInput,
  ): Promise<CrossFloorCopyResult> {
    return apiCall(async () => {
      const response = await this.send<CrossFloorCopyResultDto>({
        path: `/parking-maps/${encodeURIComponent(input.mapId)}/cross-floor-copy/confirm`,
        method: "POST",
        idempotencyKey: input.idempotencyKey,
        data: {
          target_floor_no: input.targetFloorNo,
          target_zone_code: input.targetZoneCode ?? null,
          expected_source_version: input.expectedSourceDraftVersion,
          expected_target_version: input.expectedTargetDraftVersion ?? null,
          preview_hash: input.previewHash,
        },
      });
      return {
        map: toSummary(response.data.map, this.scope),
        draft: {
          id: response.data.version.id,
          mapId: response.data.version.map_id,
          version: response.data.version.version_no,
          document: response.data.version.document,
          documentHash: response.data.version.document_hash,
          updatedAt: response.data.version.published_at,
        },
      };
    });
  }
}
