import type { RepositoryScope } from "@/domain/assets/types";
import { ParkingMapDomainError } from "@/domain/parking-map/errors";
import {
  cloneParkingMapDocument,
  createEmptyParkingMapDocument,
  parkingMapFingerprint,
} from "@/domain/parking-map/schema";
import type {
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
} from "@/domain/parking-map/types";
import {
  assertValidParkingMapDocument,
  validateParkingMapDocument,
} from "@/domain/parking-map/validation";
import type { StorageDriver } from "@/repositories/assets/storage";
import { UniStorageDriver } from "@/repositories/assets/storage";

import type { ParkingMapRepository } from "./contracts";
import {
  createEmptyParkingMapState,
  createParkingMapEnvelope,
  parseParkingMapState,
  PARKING_MAP_STORAGE_SCHEMA_VERSION,
  type LocalParkingMapRecordV1,
  type LocalParkingMapStateV1,
} from "./migrations";

const STORAGE_NAMESPACE = "property-parking-maps-demo";

export interface LocalParkingMapRepositoryOptions {
  storage?: StorageDriver;
  now?: () => string;
  createId?: (prefix: string) => string;
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function defaultCreateId(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

export class LocalParkingMapRepository implements ParkingMapRepository {
  private readonly storage: StorageDriver;
  private readonly now: () => string;
  private readonly createId: (prefix: string) => string;
  private readonly storageKey: string;

  constructor(
    private readonly scope: RepositoryScope,
    options: LocalParkingMapRepositoryOptions = {},
  ) {
    this.storage = options.storage ?? new UniStorageDriver();
    this.now = options.now ?? (() => new Date().toISOString());
    this.createId = options.createId ?? defaultCreateId;
    this.storageKey = `${STORAGE_NAMESPACE}:v${PARKING_MAP_STORAGE_SCHEMA_VERSION}:${scope.tenantId}:${scope.communityId}`;
  }

  async findMap(input: FindParkingMapInput): Promise<ParkingMapSummary | null> {
    const record = this.readState().maps.find(
      (item) =>
        item.summary.ledgerId === input.ledgerId &&
        (!input.floorNo || item.summary.floorNo === input.floorNo) &&
        (!input.zoneCode || item.summary.zoneCode === input.zoneCode),
    );
    return record ? clone(record.summary) : null;
  }

  async createMap(input: CreateParkingMapInput): Promise<ParkingMapSummary> {
    if (!input.idempotencyKey.trim()) {
      throw new ParkingMapDomainError(
        "IDEMPOTENCY_CONFLICT",
        "创建地图必须提供幂等键",
      );
    }
    const state = this.readState();
    const recordKey = `create:${input.idempotencyKey}`;
    const fingerprint = parkingMapFingerprint({
      ledgerId: input.ledgerId,
      floorNo: input.floorNo,
      zoneCode: input.zoneCode,
      bounds: input.bounds,
      accuracy: input.accuracy ?? "visual",
    });
    const replay = this.resolveIdempotencyRecord(state, recordKey, fingerprint);
    if (replay) {
      return clone(this.findRecord(state, replay.resultId).summary);
    }

    const timestamp = this.now();
    const mapId = this.createId("parking-map");
    const document = createEmptyParkingMapDocument(
      mapId,
      {
        ledgerId: input.ledgerId,
        floorNo: input.floorNo,
        bounds: input.bounds,
        ...(input.zoneCode ? { zoneCode: input.zoneCode } : {}),
        ...(input.accuracy ? { accuracy: input.accuracy } : {}),
      },
      timestamp,
    );
    assertValidParkingMapDocument(document);
    const draft: ParkingMapDraft = {
      id: this.createId("parking-map-draft"),
      mapId,
      version: 1,
      document,
      documentHash: parkingMapFingerprint(document),
      updatedAt: timestamp,
    };
    const summary: ParkingMapSummary = {
      id: mapId,
      tenantId: this.scope.tenantId,
      communityId: this.scope.communityId,
      ledgerId: input.ledgerId,
      floorNo: document.floorNo,
      ...(document.zoneCode ? { zoneCode: document.zoneCode } : {}),
      accuracy: document.accuracy,
      draftVersion: draft.version,
      createdAt: timestamp,
      updatedAt: timestamp,
    };
    state.maps.push({ summary, draft, versions: [] });
    state.idempotencyRecords[recordKey] = {
      fingerprint,
      resultId: mapId,
    };
    this.writeState(state);
    return clone(summary);
  }

  async getMap(mapId: string): Promise<ParkingMapSummary> {
    return clone(this.findRecord(this.readState(), mapId).summary);
  }

  async getDraft(mapId: string): Promise<ParkingMapDraft> {
    return clone(this.findRecord(this.readState(), mapId).draft);
  }

  async saveDraft(input: SaveParkingMapDraftInput): Promise<ParkingMapDraft> {
    const state = this.readState();
    const record = this.findRecord(state, input.mapId);
    this.assertVersion(record.draft.version, input.expectedVersion);
    this.assertDocumentIdentity(record, input.document);
    assertValidParkingMapDocument(input.document);

    const timestamp = this.now();
    const document = cloneParkingMapDocument({
      ...input.document,
      updatedAt: timestamp,
    });
    record.draft = {
      ...record.draft,
      version: record.draft.version + 1,
      document,
      documentHash: parkingMapFingerprint(document),
      updatedAt: timestamp,
    };
    record.summary = {
      ...record.summary,
      accuracy: document.accuracy,
      draftVersion: record.draft.version,
      updatedAt: timestamp,
    };
    this.writeState(state);
    return clone(record.draft);
  }

  async createDraftFromVersion(
    input: CreateDraftFromVersionInput,
  ): Promise<ParkingMapDraft> {
    const state = this.readState();
    const record = this.findRecord(state, input.mapId);
    this.assertVersion(record.draft.version, input.expectedDraftVersion);
    const version = record.versions.find((item) => item.id === input.versionId);
    if (!version) {
      throw new ParkingMapDomainError("NOT_FOUND", "未找到该地图历史版本");
    }
    const timestamp = this.now();
    const document = cloneParkingMapDocument({
      ...version.document,
      updatedAt: timestamp,
    });
    record.draft = {
      id: this.createId("parking-map-draft"),
      mapId: record.summary.id,
      basePublishedVersionId: version.id,
      version: record.draft.version + 1,
      document,
      documentHash: parkingMapFingerprint(document),
      updatedAt: timestamp,
    };
    record.summary = {
      ...record.summary,
      draftVersion: record.draft.version,
      updatedAt: timestamp,
    };
    this.writeState(state);
    return clone(record.draft);
  }

  async publishDraft(
    input: PublishParkingMapInput,
  ): Promise<ParkingMapVersion> {
    if (!input.idempotencyKey.trim()) {
      throw new ParkingMapDomainError(
        "IDEMPOTENCY_CONFLICT",
        "发布地图必须提供幂等键",
      );
    }
    const state = this.readState();
    const record = this.findRecord(state, input.mapId);
    const recordKey = `publish:${input.mapId}:${input.idempotencyKey}`;
    const fingerprint = parkingMapFingerprint({
      mapId: input.mapId,
      expectedDraftVersion: input.expectedDraftVersion,
      documentHash: record.draft.documentHash,
    });
    const replay = this.resolveIdempotencyRecord(state, recordKey, fingerprint);
    if (replay) {
      const replayed = record.versions.find((item) => item.id === replay.resultId);
      if (replayed) return clone(replayed);
    }

    this.assertVersion(record.draft.version, input.expectedDraftVersion);
    this.assertPublishable(record.draft.document);
    const timestamp = this.now();
    const version: ParkingMapVersion = {
      id: this.createId("parking-map-version"),
      mapId: input.mapId,
      versionNo: record.versions.length + 1,
      documentHash: record.draft.documentHash,
      document: cloneParkingMapDocument(record.draft.document),
      publishedAt: timestamp,
    };
    record.versions.push(version);
    record.summary = {
      ...record.summary,
      currentPublishedVersionId: version.id,
      updatedAt: timestamp,
    };
    state.idempotencyRecords[recordKey] = {
      fingerprint,
      resultId: version.id,
    };
    this.writeState(state);
    return clone(version);
  }

  async listVersions(mapId: string): Promise<ParkingMapVersionSummary[]> {
    const record = this.findRecord(this.readState(), mapId);
    return clone(
      [...record.versions]
        .sort((left, right) => right.versionNo - left.versionNo)
        .map(({ document: _document, ...summary }) => summary),
    );
  }

  async getPublishedDocument(mapId: string): Promise<ParkingMapDocument> {
    const record = this.findRecord(this.readState(), mapId);
    const versionId = record.summary.currentPublishedVersionId;
    if (!versionId) {
      throw new ParkingMapDomainError("NOT_FOUND", "该地图尚未发布");
    }
    const version = record.versions.find((item) => item.id === versionId);
    if (!version) {
      throw new ParkingMapDomainError("NOT_FOUND", "地图发布版本已损坏");
    }
    return cloneParkingMapDocument(version.document);
  }

  private readState(): LocalParkingMapStateV1 {
    const parsed = parseParkingMapState(this.storage.getItem(this.storageKey));
    return clone(parsed ?? createEmptyParkingMapState());
  }

  private writeState(state: LocalParkingMapStateV1): void {
    this.storage.setItem(
      this.storageKey,
      JSON.stringify(createParkingMapEnvelope(clone(state))),
    );
  }

  private findRecord(
    state: LocalParkingMapStateV1,
    mapId: string,
  ): LocalParkingMapRecordV1 {
    const record = state.maps.find((item) => item.summary.id === mapId);
    if (!record) {
      throw new ParkingMapDomainError("NOT_FOUND", "未找到该车库地图");
    }
    return record;
  }

  private assertVersion(current: number, incoming: number): void {
    if (current !== incoming) {
      throw new ParkingMapDomainError(
        "VERSION_CONFLICT",
        "地图草稿已被其他操作修改，请重新加载后处理冲突",
        { currentVersion: current, expectedVersion: incoming },
      );
    }
  }

  private assertDocumentIdentity(
    record: LocalParkingMapRecordV1,
    document: ParkingMapDocument,
  ): void {
    if (
      document.mapId !== record.summary.id ||
      document.ledgerId !== record.summary.ledgerId ||
      document.floorNo !== record.summary.floorNo ||
      document.zoneCode !== record.summary.zoneCode
    ) {
      throw new ParkingMapDomainError(
        "INVALID_DOCUMENT",
        "地图文档与当前车库、楼层或分区不匹配",
      );
    }
  }

  private assertPublishable(document: ParkingMapDocument): void {
    assertValidParkingMapDocument(document);
    const blockers = document.elements.filter(
      (element) =>
        element.type === "parking-space" &&
        (!element.parkingSpaceId ||
          (element.recognition?.source === "vision" &&
            !element.recognition.confirmed)),
    );
    if (blockers.length > 0) {
      throw new ParkingMapDomainError(
        "PUBLISH_BLOCKED",
        "地图存在未绑定业务车位或未确认的识别候选",
        { elementIds: blockers.map((element) => element.id) },
      );
    }
    const errors = validateParkingMapDocument(document).filter(
      (issue) => issue.severity === "error",
    );
    if (errors.length > 0) {
      throw new ParkingMapDomainError(
        "PUBLISH_BLOCKED",
        errors[0]!.message,
        { issues: errors },
      );
    }
  }

  private resolveIdempotencyRecord(
    state: LocalParkingMapStateV1,
    key: string,
    fingerprint: string,
  ) {
    const previous = state.idempotencyRecords[key];
    if (!previous) return undefined;
    if (previous.fingerprint !== fingerprint) {
      throw new ParkingMapDomainError(
        "IDEMPOTENCY_CONFLICT",
        "同一幂等键对应了不同的地图请求",
      );
    }
    return previous;
  }
}
