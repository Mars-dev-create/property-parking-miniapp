import {
  computed,
  onBeforeUnmount,
  ref,
  toValue,
  type MaybeRefOrGetter,
} from "vue";

import { createIdempotencyKey } from "@/api/request";
import type { ParkingSpace } from "@/domain/assets/types";
import {
  executeParkingMapCommand,
  type ParkingMapCommand,
} from "@/domain/parking-map/commands";
import type { AddableParkingMapElementType } from "@/domain/parking-map/editor";
import { ParkingMapDomainError } from "@/domain/parking-map/errors";
import {
  commitParkingMapHistory,
  createParkingMapHistory,
  redoParkingMapHistory,
  undoParkingMapHistory,
  type ParkingMapHistory,
} from "@/domain/parking-map/history";
import {
  adaptParkingMapV2ToV1,
  cloneParkingMapEditorDocument,
  migrateParkingMapV1ToV2,
} from "@/domain/parking-map/schema-migrations/v1-v2";
import { validateParkingMapEditorDocument } from "@/domain/parking-map/validation-v2";
import type {
  ParkingMapDocument,
  ParkingMapEditorDocument,
  ParkingMapServerValidation,
  ParkingMapSummary,
  ParkingMapVersionSummary,
} from "@/domain/parking-map/types";
import type { ParkingMapRepository as ParkingMapRepositoryContract } from "@/repositories/parking-map/contracts";
import { useParkingMapEditorStore } from "@/stores/parking-map-editor";

const SNAPSHOT_PREFIX = "property-parking-map-editor:";

interface LocalSnapshot {
  mapId: string;
  document: ParkingMapEditorDocument;
  savedAt: string;
}

export interface ParkingMapEditorOptions {
  ledgerId: MaybeRefOrGetter<string>;
  floorNo: MaybeRefOrGetter<string>;
  zoneCode?: MaybeRefOrGetter<string | undefined>;
  spaces: MaybeRefOrGetter<readonly ParkingSpace[]>;
  sceneType?: MaybeRefOrGetter<"underground" | "ground">;
}

function snapshotKey(mapId: string): string {
  return `${SNAPSHOT_PREFIX}${mapId}`;
}

function parseSnapshot(value: unknown): LocalSnapshot | undefined {
  try {
    const candidate = typeof value === "string" ? JSON.parse(value) : value;
    if (!candidate || typeof candidate !== "object") return undefined;
    const snapshot = candidate as Partial<LocalSnapshot>;
    if (
      typeof snapshot.mapId !== "string" ||
      typeof snapshot.savedAt !== "string" ||
      !snapshot.document ||
      typeof snapshot.document !== "object"
    ) {
      return undefined;
    }
    const document = snapshot.document as ParkingMapDocument | ParkingMapEditorDocument;
    if (document.schemaVersion !== 1 && document.schemaVersion !== 2) return undefined;
    return {
      mapId: snapshot.mapId,
      savedAt: snapshot.savedAt,
      document: document.schemaVersion === 1
        ? migrateParkingMapV1ToV2(document)
        : cloneParkingMapEditorDocument(document),
    };
  } catch {
    return undefined;
  }
}

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ParkingMapDomainError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

export function useParkingMapEditor(
  repository: MaybeRefOrGetter<ParkingMapRepositoryContract>,
  options: ParkingMapEditorOptions,
) {
  const editorStore = useParkingMapEditorStore();
  const summary = ref<ParkingMapSummary>();
  const document = ref<ParkingMapEditorDocument>();
  const history = ref<ParkingMapHistory<ParkingMapEditorDocument>>();
  const loading = ref(false);
  const publishing = ref(false);
  const recoverySnapshot = ref<LocalSnapshot>();
  const lastPublishedVersionId = ref<string>();
  const versions = ref<ParkingMapVersionSummary[]>([]);
  const serverValidation = ref<ParkingMapServerValidation>();
  let saveTimer: ReturnType<typeof setTimeout> | undefined;
  let saveInFlight: Promise<boolean> | undefined;
  let revision = 0;
  let autoSaveSuspended = false;

  // 页面初始化时认证/作用域可能尚未恢复；每次操作都读取最新仓储，
  // 避免编辑器永久捕获 demo tenant/community 的旧实例。
  const activeRepository = () => toValue(repository);

  const selectedCount = computed(() => document.value?.elements.length ?? 0);
  const availableSpaces = computed(() => toValue(options.spaces));
  const canUndo = computed(() => (history.value?.past.length ?? 0) > 0);
  const canRedo = computed(() => (history.value?.future.length ?? 0) > 0);
  const validationIssues = computed(() =>
    document.value ? validateParkingMapEditorDocument(document.value, "edit") : [],
  );
  const publishIssues = computed(() => document.value
    ? validateParkingMapEditorDocument(document.value, "publish")
    : []);
  const publishErrors = computed(() => document.value
    ? [...new Set(
        [...publishIssues.value, ...(serverValidation.value?.errors ?? [])]
          .filter((issue) => issue.severity === "error")
          .map((issue) => issue.message),
      )]
    : ["地图还没有加载完成"]);
  const publishWarnings = computed(() => [...new Set(
    [...publishIssues.value, ...(serverValidation.value?.warnings ?? [])]
      .filter((issue) => issue.severity === "warning")
      .map((issue) => issue.message),
  )]);

  function nextId(prefix: string): string {
    return `${prefix}-${Date.now().toString(36)}-${Math.random()
      .toString(36)
      .slice(2, 8)}`;
  }

  function writeLocalSnapshot(): void {
    if (!summary.value || !document.value) return;
    const snapshot: LocalSnapshot = {
      mapId: summary.value.id,
      document: cloneParkingMapEditorDocument(document.value),
      savedAt: new Date().toISOString(),
    };
    uni.setStorageSync(snapshotKey(summary.value.id), snapshot);
    recoverySnapshot.value = snapshot;
    editorStore.setRecoveryAvailable(true);
  }

  function clearLocalSnapshot(): void {
    if (!summary.value) return;
    uni.removeStorageSync(snapshotKey(summary.value.id));
    recoverySnapshot.value = undefined;
    editorStore.setRecoveryAvailable(false);
  }

  function commitDocument(nextDocument: ParkingMapEditorDocument): void {
    if (!history.value) {
      history.value = createParkingMapHistory(nextDocument);
    } else {
      history.value = commitParkingMapHistory(history.value, nextDocument);
    }
    document.value = cloneParkingMapEditorDocument(nextDocument);
    serverValidation.value = undefined;
    revision += 1;
    editorStore.markDirty();
    writeLocalSnapshot();
    scheduleSave();
  }

  function scheduleSave(): void {
    if (autoSaveSuspended) return;
    if (saveTimer) clearTimeout(saveTimer);
    saveTimer = setTimeout(() => void saveNow(), 800);
  }

  async function performSave(): Promise<boolean> {
    if (!summary.value || !document.value || editorStore.draftVersion === undefined) {
      return false;
    }
    const snapshotRevision = revision;
    const snapshot = cloneParkingMapEditorDocument(document.value);
    editorStore.markSaving();
    try {
      const saved = await activeRepository().saveDraft({
        mapId: summary.value.id,
        expectedVersion: editorStore.draftVersion,
        document: adaptParkingMapV2ToV1(snapshot),
      });
      if (revision === snapshotRevision) {
        editorStore.markSaved(saved.version, saved.updatedAt);
        clearLocalSnapshot();
      } else {
        editorStore.markSaveQueued(saved.version, saved.updatedAt);
        writeLocalSnapshot();
        scheduleSave();
      }
      return true;
    } catch (error) {
      if (error instanceof ParkingMapDomainError && error.code === "VERSION_CONFLICT") {
        autoSaveSuspended = true;
        editorStore.markConflict("服务器草稿已被其他人更新，请选择重新载入");
      } else {
        editorStore.markFailed(errorMessage(error, "草稿保存失败，请重试"));
      }
      return false;
    }
  }

  async function saveNow(): Promise<boolean> {
    if (saveTimer) {
      clearTimeout(saveTimer);
      saveTimer = undefined;
    }
    if (editorStore.syncStatus === "conflict") return false;
    if (saveInFlight) {
      const previousResult = await saveInFlight;
      if (!previousResult) return false;
      return editorStore.syncStatus === "dirty" ? saveNow() : true;
    }
    if (editorStore.syncStatus !== "dirty" && editorStore.syncStatus !== "failed") {
      return true;
    }
    saveInFlight = performSave();
    try {
      return await saveInFlight;
    } finally {
      saveInFlight = undefined;
    }
  }

  async function load(): Promise<void> {
    loading.value = true;
    editorStore.reset();
    revision = 0;
    autoSaveSuspended = false;
    try {
      // 后端 floor_no 最少 1 个字符，空楼层继续请求只会得到 400 VALIDATION_ERROR
      const requestedFloorNo = toValue(options.floorNo)?.trim() ?? "";
      if (!requestedFloorNo) {
        throw new ParkingMapDomainError(
          "INVALID_DOCUMENT",
          "车库没有可用楼层，无法载入或创建地图",
        );
      }
      const resolvedZoneCode = toValue(options.zoneCode);
      let nextSummary = await activeRepository().findMap({
        ledgerId: toValue(options.ledgerId),
        floorNo: toValue(options.floorNo),
        ...(resolvedZoneCode
          ? { zoneCode: resolvedZoneCode }
          : {}),
      });
      if (!nextSummary) {
        nextSummary = await activeRepository().createMap({
          ledgerId: toValue(options.ledgerId),
          floorNo: toValue(options.floorNo),
          ...(resolvedZoneCode
            ? { zoneCode: resolvedZoneCode }
            : {}),
          bounds: { minX: 0, minY: 0, maxX: 60, maxY: 40 },
          accuracy: "visual",
          idempotencyKey: createIdempotencyKey(),
        });
      }
      summary.value = nextSummary;
      const draft = await activeRepository().getDraft(nextSummary.id);
      const editorDocument = migrateParkingMapV1ToV2(draft.document, {
        sceneType: toValue(options.sceneType) ?? "underground",
      });
      document.value = editorDocument;
      serverValidation.value = undefined;
      history.value = createParkingMapHistory(editorDocument);
      lastPublishedVersionId.value = nextSummary.currentPublishedVersionId;
      versions.value = await activeRepository().listVersions(nextSummary.id);

      const local = parseSnapshot(uni.getStorageSync(snapshotKey(nextSummary.id)));
      if (local && Date.parse(local.savedAt) > Date.parse(draft.updatedAt)) {
        recoverySnapshot.value = local;
        editorStore.setRecoveryAvailable(true);
      }
      editorStore.begin(nextSummary.id, draft.version, Boolean(recoverySnapshot.value));
    } catch (error) {
      editorStore.markFailed(errorMessage(error, "地图草稿加载失败，请重试"));
      throw error;
    } finally {
      loading.value = false;
    }
  }

  function recoverLocal(): void {
    if (!recoverySnapshot.value) return;
    history.value = createParkingMapHistory(recoverySnapshot.value.document);
    document.value = cloneParkingMapEditorDocument(recoverySnapshot.value.document);
    serverValidation.value = undefined;
    revision += 1;
    editorStore.markDirty();
    scheduleSave();
  }

  function discardLocal(): void {
    clearLocalSnapshot();
  }

  function undo(): void {
    if (!history.value) return;
    const next = undoParkingMapHistory(history.value);
    if (next === history.value) return;
    history.value = next;
    document.value = cloneParkingMapEditorDocument(next.present);
    serverValidation.value = undefined;
    revision += 1;
    editorStore.markDirty();
    writeLocalSnapshot();
    scheduleSave();
  }

  function redo(): void {
    if (!history.value) return;
    const next = redoParkingMapHistory(history.value);
    if (next === history.value) return;
    history.value = next;
    document.value = cloneParkingMapEditorDocument(next.present);
    serverValidation.value = undefined;
    revision += 1;
    editorStore.markDirty();
    writeLocalSnapshot();
    scheduleSave();
  }

  async function reloadRemote(): Promise<void> {
    if (!summary.value) return;
    const draft = await activeRepository().getDraft(summary.value.id);
    const editorDocument = migrateParkingMapV1ToV2(draft.document, {
      sceneType: toValue(options.sceneType) ?? "underground",
    });
    document.value = editorDocument;
    serverValidation.value = undefined;
    history.value = createParkingMapHistory(editorDocument);
    revision = 0;
    autoSaveSuspended = false;
    editorStore.begin(summary.value.id, draft.version);
    clearLocalSnapshot();
  }

  async function createDraftFromVersion(versionId: string): Promise<boolean> {
    if (!summary.value || editorStore.draftVersion === undefined) return false;
    try {
      const draft = await activeRepository().createDraftFromVersion({
        mapId: summary.value.id,
        versionId,
        expectedDraftVersion: editorStore.draftVersion,
      });
      const editorDocument = migrateParkingMapV1ToV2(draft.document, {
        sceneType: toValue(options.sceneType) ?? "underground",
      });
      document.value = editorDocument;
      serverValidation.value = undefined;
      history.value = createParkingMapHistory(editorDocument);
      revision = 0;
      editorStore.begin(summary.value.id, draft.version);
      return true;
    } catch (error) {
      if (error instanceof ParkingMapDomainError && error.code === "VERSION_CONFLICT") {
        editorStore.markConflict("草稿版本已变化，请重新载入后再创建");
      } else {
        editorStore.markFailed(errorMessage(error, "历史版本载入失败，请重试"));
      }
      return false;
    }
  }

  async function validateForPublish(): Promise<boolean> {
    if (!summary.value || !document.value) return false;
    if (publishIssues.value.some((issue) => issue.severity === "error")) return false;
    if (!(await saveNow())) return false;
    const currentRepository = activeRepository();
    if (!currentRepository.validateDraft) {
      serverValidation.value = undefined;
      return true;
    }
    try {
      serverValidation.value = await currentRepository.validateDraft({
        mapId: summary.value.id,
        document: adaptParkingMapV2ToV1(document.value),
        phase: "publish",
      });
      return serverValidation.value.canPublish;
    } catch (error) {
      editorStore.markFailed(errorMessage(error, "服务端地图校验失败，请重试"));
      return false;
    }
  }

  async function publish(confirmWarnings = false): Promise<boolean> {
    if (!summary.value || !document.value || publishing.value) return false;
    publishing.value = true;
    try {
      if (!(await validateForPublish())) return false;
      const version = await activeRepository().publishDraft({
        mapId: summary.value.id,
        document: adaptParkingMapV2ToV1(document.value),
        expectedDraftVersion: editorStore.draftVersion ?? 0,
        idempotencyKey: createIdempotencyKey(),
        confirmWarnings,
      });
      lastPublishedVersionId.value = version.id;
      versions.value = await activeRepository().listVersions(summary.value.id);
      editorStore.markSaved(editorStore.draftVersion ?? 0, version.publishedAt);
      return true;
    } catch (error) {
      if (error instanceof ParkingMapDomainError && error.code === "VERSION_CONFLICT") {
        editorStore.markConflict("发布前草稿版本已变化，请重新载入后再发布");
      } else {
        editorStore.markFailed(errorMessage(error, "地图发布失败，请重试"));
      }
      return false;
    } finally {
      publishing.value = false;
    }
  }

  onBeforeUnmount(() => {
    if (saveTimer) clearTimeout(saveTimer);
    void saveNow();
  });

  function executeCommand(command: ParkingMapCommand): void {
    if (!document.value) return;
    commitDocument(executeParkingMapCommand(document.value, command).after);
  }

  return {
    summary,
    document,
    loading,
    publishing,
    selectedCount,
    availableSpaces,
    canUndo,
    canRedo,
    validationIssues,
    publishErrors,
    publishWarnings,
    serverValidation,
    lastPublishedVersionId,
    versions,
    syncStatus: computed(() => editorStore.syncStatus),
    recoveryAvailable: computed(() => editorStore.recoveryAvailable),
    errorMessage: computed(() => editorStore.errorMessage),
    draftVersion: computed(() => editorStore.draftVersion),
    commitDocument,
    executeCommand,
    load,
    saveNow,
    recoverLocal,
    discardLocal,
    reloadRemote,
    createDraftFromVersion,
    undo,
    redo,
    publish,
    validateForPublish,
    nextId,
  };
}
