<script setup lang="ts">
import { computed, ref } from "vue";
import { onLoad } from "@dcloudio/uni-app";

import { createIdempotencyKey } from "@/api/request";
import ParkingMapBatchPanel, {
  type ParkingMapArrayForm,
  type ParkingMapDoubleRowForm,
  type ParkingMapPathForm,
  type ParkingMapRowForm,
} from "@/pages/parking-extra/components/ParkingMapBatchPanel.vue";
import ParkingMapEditorCanvas from "@/pages/parking-extra/components/ParkingMapEditorCanvas.vue";
import ParkingMapCrossFloorPanel, {
  type CrossFloorPreviewSummary,
} from "@/pages/parking-extra/components/ParkingMapCrossFloorPanel.vue";
import ParkingMapLayerPanel from "@/pages/parking-extra/components/ParkingMapLayerPanel.vue";
import ParkingMapPublishPanel, {
  type ParkingMapPublishPreviewSummary,
} from "@/pages/parking-extra/components/ParkingMapPublishPanel.vue";
import ParkingMapSettingsPanel from "@/pages/parking-extra/components/ParkingMapSettingsPanel.vue";
import ParkingMapEditorToolbar, { type ParkingMapEditorTool } from "@/pages/parking-extra/components/ParkingMapEditorToolbar.vue";
import PageState from "@/components/assets/PageState.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppIconButton from "@/components/base/AppIconButton.vue";
import { useAssetRepository } from "@/composables/useAssetRepository";
import { useParkingMapEditor } from "@/composables/useParkingMapEditor";
import { useParkingMapRepository } from "@/composables/useParkingMapRepository";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { useVipAccess } from "@/composables/useVipAccess";
import { getAssetErrorMessage } from "@/domain/assets/errors";
import type { ParkingLedgerSummary, ParkingSpace } from "@/domain/assets/types";
import { ParkingMapDomainError } from "@/domain/parking-map/errors";
import { parkingMapBatchStartLabel, resolveParkingMapPoint } from "./batch-start";
import { deriveFloorsFromSpaces } from "./map-floors";
import {
  appendParkingSpacesToRow,
  createDoubleParkingRow,
  createMirroredParkingMapElements,
  createParkingMapArray,
  createParkingSpacesAlongPath,
  splitParkingSpaceRow,
} from "@/domain/parking-map/batch-layout";
import {
  applyParkingMapBindingPreview,
  createParkingMapBindingPreview,
  type ParkingMapBindingPreview,
} from "@/domain/parking-map/binding";
import {
  createAddElementsCommand,
  createCompositeCommand,
  createDeleteElementsCommand,
  createReplaceElementsCommand,
  createUpdateDocumentCommand,
} from "@/domain/parking-map/commands";
import {
  createEditorParkingSpaceRow,
  createParkingMapEditorElement,
  nextParkingMapEditorZIndex,
  unboundEditorParkingSpaces,
} from "@/domain/parking-map/editor-v2";
import {
  type AddableParkingMapElementType,
} from "@/domain/parking-map/editor";
import {
  beginParkingMapMultiSelection,
  clearParkingMapSelection,
  createParkingMapSelection,
  selectParkingMapElement,
  parkingMapSelectionBounds,
  type ParkingMapSelection,
} from "@/domain/parking-map/selection";
import type {
  MapPoint,
  CrossFloorCopyPreviewResult,
  ParkingMapEditorElement,
  ParkingMapEditorLandmarkElement,
  ParkingMapEditorParkingSpaceElement,
  ParkingMapEditorDocument,
  ParkingMapLayerState,
} from "@/domain/parking-map/types";
import { useParkingMapEditorStore } from "@/stores/parking-map-editor";

const protectedPage = useProtectedPage();
const vip = useVipAccess();
const { repository: assetRepository } = useAssetRepository();
const { repository: mapRepository } = useParkingMapRepository();
const editorStore = useParkingMapEditorStore();

const ledgerId = ref("");
const floorNo = ref("");
const zoneCode = ref<string>();
const spaces = ref<ParkingSpace[]>([]);
const ledger = ref<ParkingLedgerSummary>();
const loadingContext = ref(false);
const errorMessage = ref("");
const selection = ref<ParkingMapSelection>(createParkingMapSelection());
const activeTool = ref<ParkingMapEditorTool>("select");
const batchStart = ref<MapPoint>();
const bindingPreview = ref<ParkingMapBindingPreview>();
const bindingAssignments = ref<Record<string, string>>({});
const crossFloorPreview = ref<CrossFloorCopyPreviewResult>();
const crossFloorTarget = ref<{ floorNo: string; zoneCode?: string }>();
const crossFloorBusy = ref(false);
const showVersions = ref(false);
const showPublishPreview = ref(false);
const sceneType = computed<"underground" | "ground">(() =>
  ledger.value?.locationType === "ground" ? "ground" : "underground",
);

const editor = useParkingMapEditor(mapRepository, {
  ledgerId,
  floorNo,
  zoneCode,
  spaces,
  sceneType,
});

const selectedElement = computed(() =>
  editor.document.value?.elements.find(
    (element) => element.id === selection.value.ids[0],
  ),
);
const batchStartLabel = computed(() => parkingMapBatchStartLabel(batchStart.value));
const selectedIds = computed(() => selection.value.ids);
const selectedElements = computed(() => {
  const ids = new Set(selection.value.ids);
  return editor.document.value?.elements.filter((element) => ids.has(element.id)) ?? [];
});
const selectedParkingCount = computed(() =>
  selectedElements.value.filter((element) => element.type === "parking-space").length,
);
const selectedParkingElements = computed<ParkingMapEditorParkingSpaceElement[]>(() =>
  selectedElements.value.filter(
    (element): element is ParkingMapEditorParkingSpaceElement =>
      element.type === "parking-space",
  ),
);
const selectedRowElements = computed<ParkingMapEditorParkingSpaceElement[]>(() => {
  const first = selectedParkingElements.value[0];
  const document = editor.document.value;
  if (!first || !document) return [];
  if (!first.groupId) return selectedParkingElements.value;
  return document.elements.filter(
    (element): element is ParkingMapEditorParkingSpaceElement =>
      element.type === "parking-space" && element.groupId === first.groupId,
  );
});
const unboundSpaces = computed(() =>
  editor.document.value
    ? unboundEditorParkingSpaces(editor.document.value, spaces.value)
    : spaces.value,
);
const bindingSpaceCandidates = computed(() =>
  spaces.value
    .filter((space) =>
      space.floorNo === floorNo.value &&
      (!zoneCode.value || space.zoneCode === zoneCode.value),
    )
    .sort((left, right) => left.positionOrder - right.positionOrder),
);
const crossFloorPreviewSummary = computed<CrossFloorPreviewSummary | undefined>(() => {
  const preview = crossFloorPreview.value;
  const target = crossFloorTarget.value;
  if (!preview || !target) return undefined;
  return {
    elementCount: preview.copiedElementCount,
    parkingCount: preview.copiedParkingCount,
    boundCount: preview.binding.boundCount,
    issueCount: preview.errors.length,
    targetFloorNo: target.floorNo,
    ...(target.zoneCode ? { targetZoneCode: target.zoneCode } : {}),
    warnings: preview.warnings.map((issue) => issue.message),
  };
});
const syncLabel = computed(() => {
  if (editor.syncStatus.value === "saving") return "保存中";
  if (editor.syncStatus.value === "dirty") return "有未保存修改";
  if (editor.syncStatus.value === "conflict") return "版本冲突";
  if (editor.syncStatus.value === "failed") return "同步失败";
  return editor.syncStatus.value === "saved" ? "已同步" : "等待加载";
});
const publishPreviewSummary = computed<ParkingMapPublishPreviewSummary>(() => {
  const document = editor.document.value;
  const parkingElements = document?.elements.filter(
    (element) => element.type === "parking-space",
  ) ?? [];
  const currentVersion = editor.versions.value.reduce(
    (maximum, version) => Math.max(maximum, version.versionNo),
    0,
  );
  return {
    elementCount: document?.elements.length ?? 0,
    parkingCount: parkingElements.length,
    boundCount: parkingElements.filter((element) => element.parkingSpaceId).length,
    sceneLabel: document?.editor.sceneType === "ground" ? "地面停车区" : "地下车库",
    calibrated: document?.editor.calibrated ?? false,
    currentVersion,
    nextVersion: currentVersion + 1,
    errors: [...editor.publishErrors.value],
    warnings: [...editor.publishWarnings.value],
  };
});

async function loadContext(): Promise<void> {
  if (!ledgerId.value) {
    errorMessage.value = "缺少车库参数，请从车位布局进入地图编辑";
    return;
  }
  loadingContext.value = true;
  errorMessage.value = "";
  try {
    ledger.value = await assetRepository.value.getParkingLedger(ledgerId.value);
    spaces.value = await assetRepository.value.listParkingSpaces({ ledgerId: ledgerId.value });
    if (!ledger.value.floors.length) {
      ledger.value = {
        ...ledger.value,
        floors: deriveFloorsFromSpaces(spaces.value),
      };
    }
    const requestedFloor = floorNo.value || ledger.value.floors[0]?.floorNo;
    floorNo.value = requestedFloor ?? "";
    const floor = ledger.value.floors.find((item) => item.floorNo === floorNo.value);
    zoneCode.value = zoneCode.value || floor?.zones[0]?.zoneCode;
    await editor.load();
  } catch (error) {
    errorMessage.value = error instanceof ParkingMapDomainError
      ? error.message
      : getAssetErrorMessage(error);
  } finally {
    loadingContext.value = false;
  }
}

function commitSelected(
  mutator: (element: ParkingMapEditorElement) => ParkingMapEditorElement,
): void {
  const current = selectedElement.value;
  if (!current) return;
  editor.executeCommand(createReplaceElementsCommand(
    editor.nextId("command"),
    "修改图元属性",
    [mutator(current)],
  ));
}

function numberValue(event: unknown): number {
  const value = typeof event === "number" ? event : Number((event as { detail?: { value?: unknown }; target?: { value?: unknown } })?.detail?.value ?? (event as { target?: { value?: unknown } })?.target?.value);
  return Number.isFinite(value) ? value : 0;
}

type SelectedNumberField =
  | "width"
  | "length"
  | "rotation"
  | "roadWidth"
  | "markerWidth"
  | "markerHeight"
  | "columnWidth"
  | "columnHeight"
  | "columnRadius"
  | "x"
  | "y";

function isLandmarkElement(
  element: ParkingMapEditorElement,
): element is ParkingMapEditorLandmarkElement {
  return "position" in element && "label" in element;
}

function updateSelectedNumber(field: SelectedNumberField, event: unknown): void {
  const parsed = numberValue(event);
  const value = field === "rotation" || field === "x" || field === "y"
    ? parsed
    : Math.max(0.1, parsed);
  commitSelected((element) => {
    if (element.type === "parking-space" && field in element) {
      return { ...element, [field]: value } as ParkingMapEditorParkingSpaceElement;
    }
    if (element.type === "road" && field === "roadWidth") return { ...element, width: value };
    if (element.type === "parking-space" && (field === "x" || field === "y")) {
      return { ...element, center: { ...element.center, [field]: value } };
    }
    if (isLandmarkElement(element)) {
      if (field === "rotation") return { ...element, rotation: value };
      if (field === "x" || field === "y") return { ...element, position: { ...element.position, [field]: value } };
      if (field === "markerWidth" || field === "markerHeight") {
        const size = element.size ?? { width: 2, height: 2 };
        return {
          ...element,
          size: {
            ...size,
            [field === "markerWidth" ? "width" : "height"]: value,
          },
        };
      }
    }
    if (element.type === "column") {
      if ((field === "x" || field === "y") && element.geometry.shape !== "polygon") {
        return { ...element, geometry: { ...element.geometry, center: { ...element.geometry.center, [field]: value } } };
      }
      if (element.geometry.shape === "rectangle") {
        if (field === "columnWidth") return { ...element, geometry: { ...element.geometry, width: value } };
        if (field === "columnHeight") return { ...element, geometry: { ...element.geometry, height: value } };
        if (field === "rotation") return { ...element, geometry: { ...element.geometry, rotation: value } };
      }
      if (element.geometry.shape === "circle" && field === "columnRadius") {
        return { ...element, geometry: { ...element.geometry, radius: value } };
      }
    }
    return element;
  });
}

function toggleSelectedLock(): void {
  commitSelected((element) => ({ ...element, locked: !element.locked }));
}

function updateSelectedLabel(event: unknown): void {
  const value = String((event as { detail?: { value?: unknown }; target?: { value?: unknown } })?.detail?.value ?? (event as { target?: { value?: unknown } })?.target?.value ?? "");
  commitSelected((element) => {
    if (isLandmarkElement(element)) return { ...element, label: value };
    return element;
  });
}

function updateSelectedParkingBatch(
  field: "width" | "length" | "rotation",
  event: unknown,
): void {
  const value = field === "rotation"
    ? numberValue(event)
    : Math.max(0.1, numberValue(event));
  const replacements = selectedParkingElements.value.map((element) => ({
    ...element,
    [field]: value,
  }));
  if (!replacements.length) return;
  editor.executeCommand(createReplaceElementsCommand(
    editor.nextId("command"),
    "批量修改车位属性",
    replacements,
  ));
}

function addElementAt(input: unknown): void {
  const point = resolveParkingMapPoint(input);
  if (activeTool.value === "select") {
    batchStart.value = undefined;
    return;
  }
  if (activeTool.value === "batch") {
    batchStart.value = point;
    return;
  }
  if (!point) return;
  const document = editor.document.value;
  if (!document) return;
  const type = activeTool.value as AddableParkingMapElementType;
  let element = createParkingMapEditorElement(
    type,
    editor.nextId(type),
    point,
    nextParkingMapEditorZIndex(document),
  );
  if (element.type === "parking-space") {
    const space = unboundSpaces.value[0];
    if (!space) {
      uni.showToast({ title: "当前区域没有可绑定的业务车位", icon: "none" });
      return;
    }
    element = {
      ...element,
      parkingSpaceId: space.id,
      spaceNo: space.spaceNo,
      positionOrder: space.positionOrder,
      bindingStatus: "bound",
    };
  }
  editor.executeCommand(createAddElementsCommand(
    editor.nextId("command"),
    [element],
  ));
  selection.value = selectParkingMapElement(
    createParkingMapSelection(),
    element.id,
  );
  activeTool.value = "select";
}

function selectGenerated(elements: readonly ParkingMapEditorElement[]): void {
  selection.value = {
    ids: elements.map((element) => element.id),
    mode: elements.length > 1 ? "multiple" : "single",
  };
}

function createBatchRow(form: ParkingMapRowForm): void {
  const document = editor.document.value;
  const start = batchStart.value;
  if (!document || !start) return;
  const batchId = editor.nextId("batch");
  const generated = createEditorParkingSpaceRow({
    spaces: unboundSpaces.value,
    start,
    count: form.count,
    width: form.width,
    length: form.length,
    gap: form.gap,
    rotation: form.rotation,
    reverse: false,
    idFactory: () => editor.nextId("parking-space"),
    batchId,
    groupId: batchId,
  });
  if (generated.length === 0) {
    uni.showToast({ title: "请先选择可绑定车位并填写有效数量", icon: "none" });
    return;
  }
  const baseZIndex = nextParkingMapEditorZIndex(document);
  const placed = generated.map((element, index) => ({
    ...element,
    zIndex: baseZIndex + index,
  }));
  editor.executeCommand(createAddElementsCommand(
    editor.nextId("command"),
    placed,
    "批量生成车位",
  ));
  selectGenerated(placed);
  batchStart.value = undefined;
  activeTool.value = "select";
  uni.showToast({ title: "车位排已生成", icon: "success" });
}

function createBatchDoubleRow(form: ParkingMapDoubleRowForm): void {
  const document = editor.document.value;
  const start = batchStart.value;
  if (!document || !start) return;
  const batchId = editor.nextId("batch");
  const firstRow = createEditorParkingSpaceRow({
    spaces: unboundSpaces.value,
    start,
    count: form.count,
    width: form.width,
    length: form.length,
    gap: form.gap,
    rotation: form.rotation,
    reverse: false,
    idFactory: () => editor.nextId("parking-space"),
    batchId,
    groupId: `${batchId}-first`,
  });
  const secondRow = createDoubleParkingRow({
    elements: firstRow,
    aisleWidth: form.aisleWidth,
    facing: form.facing,
    side: "right",
    idFactory: () => editor.nextId("parking-space"),
    batchId,
  });
  const generated = [...firstRow, ...secondRow];
  if (!generated.length) {
    uni.showToast({ title: "没有足够的业务车位生成双排", icon: "none" });
    return;
  }
  const zIndex = nextParkingMapEditorZIndex(document);
  const placed = generated.map((element, index) => ({
    ...element,
    zIndex: zIndex + index,
  }));
  editor.executeCommand(createAddElementsCommand(
    editor.nextId("command"),
    placed,
    "生成双排车位",
  ));
  selectGenerated(placed);
  batchStart.value = undefined;
  uni.showToast({ title: "双排车位已生成，可继续绑定", icon: "success" });
}

function createSelectionArray(form: ParkingMapArrayForm): void {
  const document = editor.document.value;
  if (!document || !selectedElements.value.length) return;
  const generated = createParkingMapArray({
    elements: selectedElements.value,
    ...form,
    idFactory: () => editor.nextId("element"),
    batchId: editor.nextId("batch"),
  });
  if (!generated.length) return;
  const zIndex = nextParkingMapEditorZIndex(document);
  const placed = generated.map((element, index) => ({
    ...element,
    zIndex: zIndex + index,
  }));
  editor.executeCommand(createAddElementsCommand(
    editor.nextId("command"),
    placed,
    "阵列复制图元",
  ));
  selectGenerated(placed);
}

function mirrorSelection(axis: "horizontal" | "vertical"): void {
  const document = editor.document.value;
  const bounds = parkingMapSelectionBounds(selectedElements.value);
  if (!document || !bounds) return;
  const coordinate = axis === "vertical" ? bounds.maxX + 1 : bounds.maxY + 1;
  const generated = createMirroredParkingMapElements({
    elements: selectedElements.value,
    axis,
    coordinate,
    idFactory: () => editor.nextId("element"),
    batchId: editor.nextId("batch"),
  });
  const zIndex = nextParkingMapEditorZIndex(document);
  const placed = generated.map((element, index) => ({
    ...element,
    zIndex: zIndex + index,
  }));
  editor.executeCommand(createAddElementsCommand(
    editor.nextId("command"),
    placed,
    axis === "vertical" ? "左右镜像" : "上下镜像",
  ));
  selectGenerated(placed);
}

function createAlongSelectedRoad(form: ParkingMapPathForm): void {
  const document = editor.document.value;
  const road = selectedElements.value.find((element) => element.type === "road");
  if (!document || !road || road.type !== "road") return;
  const batchId = editor.nextId("batch");
  const generated = createParkingSpacesAlongPath({
    spaces: unboundSpaces.value,
    path: road.centerLine,
    ...form,
    startOffset: form.width / 2,
    idFactory: () => editor.nextId("parking-space"),
    batchId,
    groupId: road.id,
    zIndexStart: nextParkingMapEditorZIndex(document),
  });
  if (!generated.length) {
    uni.showToast({ title: "道路长度或可绑定车位不足", icon: "none" });
    return;
  }
  editor.executeCommand(createAddElementsCommand(
    editor.nextId("command"),
    generated,
    "沿道路生成车位",
  ));
  selectGenerated(generated);
}

function appendSelectedParkingRow(form: { count: number; gap: number }): void {
  const document = editor.document.value;
  const row = selectedRowElements.value;
  const first = row[0];
  if (!document || !first) return;
  const groupId = first.groupId ?? editor.nextId("group");
  const batchId = first.batchId ?? editor.nextId("batch");
  const normalizedRow = row.map((element) => ({ ...element, groupId, batchId }));
  const generated = appendParkingSpacesToRow({
    row: normalizedRow,
    spaces: unboundSpaces.value,
    count: form.count,
    gap: form.gap,
    groupId,
    batchId,
    zIndexStart: nextParkingMapEditorZIndex(document),
    idFactory: () => editor.nextId("parking-space"),
  });
  if (!generated.length) {
    uni.showToast({ title: "没有可追加的业务车位或参数无效", icon: "none" });
    return;
  }
  const commands = [];
  if (row.some((element) => element.groupId !== groupId || element.batchId !== batchId)) {
    commands.push(createReplaceElementsCommand(
      editor.nextId("command"),
      "补齐车位排批次",
      normalizedRow,
    ));
  }
  commands.push(createAddElementsCommand(
    editor.nextId("command"),
    generated,
    "追加车位排",
  ));
  editor.executeCommand(createCompositeCommand(
    editor.nextId("command"),
    "追加车位排",
    commands,
  ));
  selectGenerated(generated);
  uni.showToast({ title: `已追加 ${generated.length} 个车位`, icon: "success" });
}

function splitSelectedParkingRow(splitAt: number): void {
  const row = selectedRowElements.value;
  const first = row[0];
  if (!first) return;
  const replacements = splitParkingSpaceRow({
    row,
    splitAt,
    firstGroupId: first.groupId ?? editor.nextId("group"),
    secondGroupId: editor.nextId("group"),
    fallbackBatchId: first.batchId ?? editor.nextId("batch"),
  });
  if (!replacements.length) {
    uni.showToast({ title: "拆分位置必须位于车位排中间", icon: "none" });
    return;
  }
  editor.executeCommand(createReplaceElementsCommand(
    editor.nextId("command"),
    "拆分车位排",
    replacements,
  ));
  selection.value = {
    ids: replacements.slice(Math.floor(splitAt)).map((element) => element.id),
    mode: "multiple",
  };
  uni.showToast({ title: "车位排已拆分", icon: "success" });
}

function previewSelectedBindings(): void {
  const document = editor.document.value;
  const parkingIds = selectedElements.value
    .filter((element) => element.type === "parking-space")
    .map((element) => element.id);
  if (!document || !parkingIds.length) return;
  bindingAssignments.value = {};
  bindingPreview.value = createParkingMapBindingPreview(
    document.elements,
    parkingIds,
    bindingSpaceCandidates.value,
  );
}

function adjustBindingPreview(elementId: string, event: unknown): void {
  const document = editor.document.value;
  const preview = bindingPreview.value;
  if (!document || !preview) return;
  const index = Number((event as { detail?: { value?: unknown } })?.detail?.value);
  const space = Number.isInteger(index) ? bindingSpaceCandidates.value[index] : undefined;
  if (!space) return;
  bindingAssignments.value = {
    ...Object.fromEntries(
      preview.items.flatMap((item) =>
        item.proposedParkingSpaceId
          ? [[item.elementId, item.proposedParkingSpaceId] as const]
          : [],
      ),
    ),
    [elementId]: space.id,
  };
  bindingPreview.value = createParkingMapBindingPreview(
    document.elements,
    preview.items.map((item) => item.elementId),
    bindingSpaceCandidates.value,
    bindingAssignments.value,
  );
}

function applyBindingPreview(): void {
  const document = editor.document.value;
  const preview = bindingPreview.value;
  if (!document || !preview?.canApply) return;
  const targetIds = new Set(preview.items.map((item) => item.elementId));
  const replacements = applyParkingMapBindingPreview(
    document.elements,
    preview,
  ).filter((element) => targetIds.has(element.id));
  editor.executeCommand(createReplaceElementsCommand(
    editor.nextId("command"),
    "确认业务车位绑定",
    replacements,
  ));
  bindingPreview.value = undefined;
  bindingAssignments.value = {};
  uni.showToast({ title: "业务车位绑定已更新", icon: "success" });
}

async function prepareCrossFloorCopy(
  targetFloorNo: string,
  targetZoneCode?: string,
): Promise<void> {
  const summary = editor.summary.value;
  const draftVersion = editor.draftVersion.value;
  const previewCopy = mapRepository.value.previewCrossFloorCopy;
  if (!summary || draftVersion === undefined || !previewCopy) {
    uni.showToast({ title: "当前数据源不支持服务端事务复制", icon: "none" });
    return;
  }
  crossFloorBusy.value = true;
  try {
    if (!(await editor.saveNow())) return;
    crossFloorTarget.value = {
      floorNo: targetFloorNo,
      ...(targetZoneCode ? { zoneCode: targetZoneCode } : {}),
    };
    crossFloorPreview.value = await previewCopy.call(mapRepository.value, {
      mapId: summary.id,
      targetFloorNo,
      ...(targetZoneCode ? { targetZoneCode } : {}),
      expectedSourceDraftVersion: editor.draftVersion.value ?? draftVersion,
    });
  } catch (error) {
    uni.showToast({
      title: error instanceof Error ? error.message : "跨楼层预览失败，请重试",
      icon: "none",
    });
  } finally {
    crossFloorBusy.value = false;
  }
}

function clearCrossFloorPreview(): void {
  crossFloorPreview.value = undefined;
  crossFloorTarget.value = undefined;
}

async function confirmCrossFloorCopy(): Promise<void> {
  const summary = editor.summary.value;
  const target = crossFloorTarget.value;
  const preview = crossFloorPreview.value;
  const confirmCopy = mapRepository.value.confirmCrossFloorCopy;
  if (!summary || !target || !preview?.canConfirm || !confirmCopy || crossFloorBusy.value) {
    return;
  }
  const confirmed = await new Promise<boolean>((resolve) => {
    uni.showModal({
      title: "写入目标楼层草稿",
      content: preview.targetMapId
        ? "服务端将在一个事务中替换目标草稿并重新绑定车位，是否继续？"
        : "服务端将在一个事务中创建目标地图、草稿并重新绑定车位，是否继续？",
      success: (result) => resolve(result.confirm),
      fail: () => resolve(false),
    });
  });
  if (!confirmed) return;
  crossFloorBusy.value = true;
  try {
    await confirmCopy.call(mapRepository.value, {
      mapId: summary.id,
      targetFloorNo: target.floorNo,
      ...(target.zoneCode ? { targetZoneCode: target.zoneCode } : {}),
      expectedSourceDraftVersion: preview.sourceDraftVersion,
      ...(preview.targetDraftVersion !== undefined
        ? { expectedTargetDraftVersion: preview.targetDraftVersion }
        : {}),
      previewHash: preview.previewHash,
      idempotencyKey: createIdempotencyKey(),
    });
    clearCrossFloorPreview();
    uni.showToast({ title: "目标楼层草稿已更新", icon: "success" });
  } catch (error) {
    uni.showToast({
      title: error instanceof Error ? error.message : "跨楼层复制失败，请重试",
      icon: "none",
    });
  } finally {
    crossFloorBusy.value = false;
  }
}

function deleteSelected(): void {
  const document = editor.document.value;
  if (!document || selection.value.ids.length === 0) return;
  editor.executeCommand(createDeleteElementsCommand(
    editor.nextId("command"),
    selection.value.ids,
  ));
  selection.value = clearParkingMapSelection();
}

function handleCanvasSelection(
  elementId: string,
  action: "replace" | "toggle" | "multi-start",
): void {
  if (action === "multi-start") {
    selection.value = beginParkingMapMultiSelection(selection.value, elementId);
    return;
  }
  if (action === "toggle") {
    selection.value = selectParkingMapElement(selection.value, elementId, true);
    return;
  }
  selection.value = selectParkingMapElement(
    createParkingMapSelection(),
    elementId,
  );
}

function updateEditorDocument(nextDocument: ParkingMapEditorDocument): void {
  editor.executeCommand(createUpdateDocumentCommand(
    editor.nextId("command"),
    "修改画布设置",
    nextDocument,
  ));
}

function updateLayers(layers: ParkingMapLayerState[]): void {
  const document = editor.document.value;
  if (!document) return;
  updateEditorDocument({
    ...document,
    layers,
    updatedAt: new Date().toISOString(),
  });
}

async function save(): Promise<void> {
  await editor.saveNow();
  if (editor.syncStatus.value === "saved") uni.showToast({ title: "草稿已保存", icon: "success" });
}

async function preparePublishPreview(): Promise<void> {
  await editor.validateForPublish();
  showPublishPreview.value = true;
}

async function publish(): Promise<void> {
  if (editor.publishErrors.value.length) return;
  const warnings = editor.publishWarnings.value;
  const success = await editor.publish(warnings.length > 0);
  if (success) {
    showPublishPreview.value = false;
    uni.showToast({ title: "地图已发布", icon: "success" });
  }
  else if (editor.publishErrors.value.length) uni.showToast({ title: editor.publishErrors.value[0] ?? "请修正地图后发布", icon: "none" });
}

async function recover(): Promise<void> {
  editor.recoverLocal();
  await save();
}

async function loadVersion(versionId: string): Promise<void> {
  if (await editor.createDraftFromVersion(versionId)) {
    showVersions.value = false;
    uni.showToast({ title: "已从历史版本创建草稿", icon: "success" });
  }
}

function backToLayout(): void {
  uni.redirectTo({ url: `/pages/parking/layout/index?id=${encodeURIComponent(ledgerId.value)}` });
}

onLoad(async (query) => {
  const id = typeof query?.id === "string" ? query.id : "";
  const redirect = `/pages/parking-extra/map-editor/index?id=${encodeURIComponent(id)}`;
  ledgerId.value = id;
  floorNo.value = typeof query?.floorNo === "string" ? query.floorNo : "";
  zoneCode.value = typeof query?.zoneCode === "string" ? query.zoneCode : undefined;
  try {
    // onLoad 早于 useProtectedPage 的 onShow；先等待认证和作用域恢复，
    // 再执行套餐守卫与地图接口，避免首屏请求携带 demo 作用域。
    if (!(await protectedPage.ready)) return;
    if (!(await vip.guardScene("parking", redirect))) return;
    await loadContext();
  } catch (error) {
    errorMessage.value = error instanceof ParkingMapDomainError
      ? error.message
      : error instanceof Error && error.message
        ? error.message
        : getAssetErrorMessage(error);
  }
});
</script>

<template>
  <view class="asset-page map-editor-page">
    <view class="page-header">
      <view>
        <text class="page-title">车库地图编辑</text>
        <text class="page-subtitle">{{ ledger?.ledgerName || '加载中' }} · {{ floorNo }} · {{ zoneCode || '全部分区' }}</text>
      </view>
      <AppIconButton label="返回车位布局" name="close" size="sm" variant="neutral" @click="backToLayout" />
    </view>

    <PageState v-if="errorMessage" icon="status" tone="red" title="地图编辑加载失败" :description="errorMessage" action-label="重新加载" @action="loadContext" />
    <template v-else-if="loadingContext || editor.loading.value">
      <view class="asset-card loading-card">正在加载地图…</view>
    </template>
    <template v-else-if="editor.document.value">
      <view class="sync-bar">
        <view class="sync-state" :class="`sync-state--${editor.syncStatus.value}`"><AppIcon name="sync" size="sm" /><text>{{ syncLabel }} · 草稿 v{{ editor.draftVersion.value ?? '-' }}</text></view>
        <text v-if="editor.errorMessage.value" class="sync-error">{{ editor.errorMessage.value }}</text>
      </view>

      <ParkingMapEditorToolbar
        v-model:active-tool="activeTool"
        :can-undo="editor.canUndo.value"
        :can-redo="editor.canRedo.value"
        :saving="editor.syncStatus.value === 'saving'"
        :publishing="editor.publishing.value"
        :can-publish="true"
        @undo="editor.undo"
        @redo="editor.redo"
        @publish="preparePublishPreview"
      />

      <view v-if="editor.recoveryAvailable.value" class="recovery-banner">
        <AppIcon name="info" size="md" tone="primary" />
        <text>发现本机未同步草稿，是否恢复？</text>
        <button class="text-button" @click="recover">恢复</button>
        <button class="text-button text-button--muted" @click="editor.discardLocal">丢弃</button>
      </view>
      <view v-if="editor.syncStatus.value === 'conflict'" class="conflict-banner">
        <text>服务器已有其他人的新版本，当前修改没有覆盖服务器。</text>
        <button class="text-button" @click="editor.reloadRemote">重新载入</button>
      </view>

      <ParkingMapEditorCanvas
        :document="editor.document.value"
        :selected-ids="selectedIds"
        :selection-mode="selection.mode"
        @selection="handleCanvasSelection"
        @command="editor.executeCommand"
        @empty-tap="addElementAt"
      />

      <ParkingMapSettingsPanel
        :document="editor.document.value"
        @update="updateEditorDocument"
      />
      <ParkingMapLayerPanel
        :layers="editor.document.value.layers"
        @update="updateLayers"
      />
      <ParkingMapCrossFloorPanel
        :floors="ledger?.floors ?? []"
        :current-floor-no="floorNo"
        :preview="crossFloorPreviewSummary"
        :busy="crossFloorBusy"
        @preview="prepareCrossFloorCopy"
        @confirm="confirmCrossFloorCopy"
        @cancel="clearCrossFloorPreview"
      />

      <ParkingMapPublishPanel
        v-if="showPublishPreview"
        :summary="publishPreviewSummary"
        :publishing="editor.publishing.value"
        @cancel="showPublishPreview = false"
        @confirm="publish"
      />

      <ParkingMapBatchPanel
        v-if="activeTool === 'batch' || selection.ids.length > 0"
        :has-start="Boolean(batchStart)"
        :start-label="batchStartLabel"
        :unbound-count="unboundSpaces.length"
        :selected-count="selection.ids.length"
        :selected-parking-count="selectedParkingCount"
        :selected-row-count="selectedRowElements.length"
        :road-selected="selectedElements.some((element) => element.type === 'road')"
        @row="createBatchRow"
        @double-row="createBatchDoubleRow"
        @array="createSelectionArray"
        @mirror="mirrorSelection"
        @along-road="createAlongSelectedRoad"
        @preview-binding="previewSelectedBindings"
        @append-row="appendSelectedParkingRow"
        @split-row="splitSelectedParkingRow"
      />

      <view v-if="bindingPreview" class="binding-panel">
        <view class="panel-title">
          <view>
            <text>业务车位绑定预览</text>
            <text class="panel-hint">成功 {{ bindingPreview.boundCount }} · 未匹配 {{ bindingPreview.unmatchedCount }} · 冲突 {{ bindingPreview.conflictCount }} · 失效 {{ bindingPreview.invalidCount }}</text>
          </view>
          <button class="text-button text-button--muted" @click="bindingPreview = undefined; bindingAssignments = {}">取消</button>
        </view>
        <view v-for="item in bindingPreview.items" :key="item.elementId" :class="['binding-row', `binding-row--${item.status}`]">
          <text>{{ item.elementId }}</text>
          <picker mode="selector" :range="bindingSpaceCandidates" range-key="spaceNo" @change="adjustBindingPreview(item.elementId, $event)">
            <view class="binding-picker">
              <text>{{ item.proposedSpaceNo || '选择业务车位' }}</text>
              <AppIcon name="chevron-down" size="xs" tone="primary" />
            </view>
          </picker>
          <text v-if="item.status !== 'bound'" class="binding-message">{{ item.message }}</text>
        </view>
        <button class="primary-action" :disabled="!bindingPreview.canApply" @click="applyBindingPreview">确认全部绑定</button>
      </view>

      <view v-if="selectedElement" class="property-panel">
        <view class="panel-title"><view><text>{{ selection.ids.length > 1 ? `已选择 ${selection.ids.length} 个图元` : '图元属性' }}</text><text class="panel-hint">{{ selectedElement.type }}</text></view><view class="panel-head-actions"><AppIconButton :label="selectedElement.locked ? '解锁图元' : '锁定图元'" :name="selectedElement.locked ? 'lock' : 'edit'" size="sm" variant="neutral" @click="toggleSelectedLock" /><AppIconButton label="删除图元" name="delete" size="sm" variant="danger" @click="deleteSelected" /></view></view>
        <view v-if="selection.ids.length > 1 && selectedParkingCount > 0" class="property-grid">
          <view><text>统一宽度(m)</text><input :value="selectedParkingElements[0]?.width" type="number" @input="updateSelectedParkingBatch('width', $event)" /></view>
          <view><text>统一长度(m)</text><input :value="selectedParkingElements[0]?.length" type="number" @input="updateSelectedParkingBatch('length', $event)" /></view>
          <view><text>统一旋转角</text><input :value="selectedParkingElements[0]?.rotation" type="number" @input="updateSelectedParkingBatch('rotation', $event)" /></view>
          <view class="bound-field"><text>批量修改</text><text>{{ selectedParkingCount }} 个车位</text></view>
        </view>
        <template v-else>
        <view class="position-grid">
          <view v-if="selectedElement.type === 'parking-space'"><text>X(m)</text><input :value="selectedElement.center.x" type="number" @input="updateSelectedNumber('x', $event)" /></view>
          <view v-else-if="isLandmarkElement(selectedElement)"><text>X(m)</text><input :value="selectedElement.position.x" type="number" @input="updateSelectedNumber('x', $event)" /></view>
          <view v-else-if="selectedElement.type === 'column' && selectedElement.geometry.shape !== 'polygon'"><text>X(m)</text><input :value="selectedElement.geometry.center.x" type="number" @input="updateSelectedNumber('x', $event)" /></view>
          <view v-if="selectedElement.type === 'parking-space'"><text>Y(m)</text><input :value="selectedElement.center.y" type="number" @input="updateSelectedNumber('y', $event)" /></view>
          <view v-else-if="isLandmarkElement(selectedElement)"><text>Y(m)</text><input :value="selectedElement.position.y" type="number" @input="updateSelectedNumber('y', $event)" /></view>
          <view v-else-if="selectedElement.type === 'column' && selectedElement.geometry.shape !== 'polygon'"><text>Y(m)</text><input :value="selectedElement.geometry.center.y" type="number" @input="updateSelectedNumber('y', $event)" /></view>
        </view>
        <view v-if="selectedElement.type === 'parking-space'" class="property-grid">
          <view><text>宽度(m)</text><input :value="selectedElement.width" type="number" @input="updateSelectedNumber('width', $event)" /></view>
          <view><text>长度(m)</text><input :value="selectedElement.length" type="number" @input="updateSelectedNumber('length', $event)" /></view>
          <view><text>旋转角</text><input :value="selectedElement.rotation" type="number" @input="updateSelectedNumber('rotation', $event)" /></view>
          <view class="bound-field"><text>业务车位</text><text>{{ selectedElement.spaceNo || '未绑定' }}</text></view>
        </view>
        <view v-else-if="selectedElement.type === 'road'" class="property-grid"><view><text>道路宽度(m)</text><input :value="selectedElement.width" type="number" @input="updateSelectedNumber('roadWidth', $event)" /></view></view>
        <view v-else-if="isLandmarkElement(selectedElement)" class="property-grid">
          <view><text>显示名称</text><input :value="selectedElement.label" @input="updateSelectedLabel($event)" /></view>
          <view><text>旋转角</text><input :value="selectedElement.rotation" type="number" @input="updateSelectedNumber('rotation', $event)" /></view>
          <view><text>宽度(m)</text><input :value="selectedElement.size?.width ?? 2" type="number" @input="updateSelectedNumber('markerWidth', $event)" /></view>
          <view><text>高度(m)</text><input :value="selectedElement.size?.height ?? 2" type="number" @input="updateSelectedNumber('markerHeight', $event)" /></view>
        </view>
        <view v-else-if="selectedElement.type === 'column' && selectedElement.geometry.shape === 'rectangle'" class="property-grid">
          <view><text>宽度(m)</text><input :value="selectedElement.geometry.width" type="number" @input="updateSelectedNumber('columnWidth', $event)" /></view>
          <view><text>高度(m)</text><input :value="selectedElement.geometry.height" type="number" @input="updateSelectedNumber('columnHeight', $event)" /></view>
          <view><text>旋转角</text><input :value="selectedElement.geometry.rotation" type="number" @input="updateSelectedNumber('rotation', $event)" /></view>
        </view>
        <view v-else-if="selectedElement.type === 'column' && selectedElement.geometry.shape === 'circle'" class="property-grid"><view><text>半径(m)</text><input :value="selectedElement.geometry.radius" type="number" @input="updateSelectedNumber('columnRadius', $event)" /></view></view>
        <text v-else class="panel-hint">多边形柱体尺寸请使用画布控制柄调整。</text>
        </template>
      </view>

      <view class="footer-actions">
        <button class="secondary-action" @click="showVersions = !showVersions"><AppIcon name="trend" size="sm" />历史版本 ({{ editor.versions.value.length }})</button>
        <button class="secondary-action" @click="backToLayout"><AppIcon name="map" size="sm" />返回布局</button>
      </view>
      <view v-if="showVersions" class="versions-panel">
        <view v-for="version in editor.versions.value" :key="version.id" class="version-row"><view><text class="version-name">v{{ version.versionNo }}</text><text class="version-date">{{ version.publishedAt }}</text></view><button class="text-button" @click="loadVersion(version.id)">创建草稿</button></view>
        <text v-if="!editor.versions.value.length" class="panel-hint">还没有已发布版本。</text>
      </view>
      <view v-if="editor.publishErrors.value.length" class="validation-panel"><text class="validation-title">发布前需要处理</text><text v-for="issue in editor.publishErrors.value" :key="issue" class="validation-item">· {{ issue }}</text></view>
      <view v-if="editor.publishWarnings.value.length" class="warning-panel"><text class="warning-title">发布警告</text><text v-for="issue in editor.publishWarnings.value" :key="issue" class="validation-item">· {{ issue }}</text></view>
    </template>
    <PageState
      v-else
      icon="status"
      tone="gray"
      title="无法打开地图编辑"
      description="请从车位布局选择有效的车库和楼层后重新进入"
      action-label="返回车位布局"
      @action="backToLayout"
    />
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.map-editor-page { padding-bottom: 80rpx; }
.page-header { display: flex; align-items: center; justify-content: space-between; gap: 20rpx; margin-bottom: 18rpx; }
.page-title { display: block; font-size: 34rpx; font-weight: 780; }
.page-subtitle { display: block; margin-top: 6rpx; color: $color-text-tertiary; font-size: 21rpx; }
.loading-card { padding: 50rpx 0; }
.sync-bar { display: flex; min-height: 58rpx; padding: 0 14rpx; align-items: center; justify-content: space-between; gap: 14rpx; color: $color-text-tertiary; font-size: 20rpx; }
.sync-state { display: inline-flex; align-items: center; gap: 6rpx; color: $color-text-secondary; }
.sync-state--dirty, .sync-state--conflict, .sync-state--failed { color: $color-danger; }
.sync-error { flex: 1; color: $color-danger; text-align: right; }
.recovery-banner, .conflict-banner { display: flex; margin: 12rpx 0; padding: 14rpx; align-items: center; gap: 8rpx; color: $color-text-secondary; font-size: 20rpx; background: $color-primary-soft; border: 1rpx solid $color-primary-border; border-radius: $radius-control; }
.conflict-banner { background: $color-danger-soft; border-color: #f5b7b9; }
.text-button { min-height: $control-hit-min; margin: 0 0 0 auto; padding: 0 12rpx; color: $color-primary; font-size: 20rpx; font-weight: 700; line-height: $control-hit-min; background: transparent; }
.text-button--muted { margin-left: 0; color: $color-text-tertiary; }
.batch-panel, .property-panel, .binding-panel, .versions-panel, .validation-panel, .warning-panel { margin-top: 14rpx; padding: 18rpx; background: $color-surface; border: 1rpx solid $color-border; border-radius: $radius-card; }
.panel-title { display: flex; align-items: center; justify-content: space-between; margin-bottom: 14rpx; font-size: 25rpx; font-weight: 750; }
.panel-hint { margin-left: 10rpx; color: $color-text-tertiary; font-size: 19rpx; font-weight: 400; }
.batch-grid, .property-grid, .position-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12rpx; }
.batch-grid view, .property-grid view, .position-grid view { display: flex; min-height: 78rpx; padding: 8rpx 12rpx; align-items: center; justify-content: space-between; gap: 8rpx; color: $color-text-secondary; font-size: 20rpx; background: $color-surface-muted; border-radius: $radius-control; }
.batch-grid input, .property-grid input, .position-grid input { width: 120rpx; min-height: 52rpx; padding: 0 8rpx; color: $color-text-primary; text-align: right; background: $color-surface; border: 1rpx solid $color-border; border-radius: 8rpx; }
.position-grid { margin-bottom: 12rpx; }
.panel-head-actions { display: flex; gap: 8rpx; }
.bound-field text:last-child { color: $color-primary; font-weight: 700; }
.binding-row { display: flex; min-height: 70rpx; padding: 0 12rpx; align-items: center; justify-content: space-between; gap: 12rpx; color: $color-text-secondary; font-size: 19rpx; border-top: 1rpx solid $color-border; }
.binding-row text:last-child { color: $color-primary; font-weight: 700; text-align: right; }
.binding-picker { display: inline-flex; min-height: $control-hit-min; padding: 0 10rpx; align-items: center; gap: 6rpx; color: $color-primary; font-weight: 700; }
.binding-message { flex: 1 0 100%; color: $color-danger; text-align: right; }
.binding-row--unmatched text:last-child, .binding-row--conflict text:last-child, .binding-row--invalid text:last-child { color: $color-danger; }
.binding-panel .primary-action { margin-top: 14rpx; }
.batch-start { display: block; margin: 14rpx 0; color: $color-text-tertiary; font-size: 20rpx; }
.primary-action, .secondary-action { display: inline-flex; min-height: $control-hit-min; margin: 0; padding: 0 18rpx; align-items: center; justify-content: center; gap: 6rpx; font-size: 22rpx; font-weight: 700; line-height: $control-hit-min; border-radius: $radius-control; }
.primary-action { width: 100%; color: #ffffff; background: $color-primary; }
.primary-action[disabled] { opacity: .45; }
.footer-actions { display: flex; gap: 12rpx; margin-top: 16rpx; }
.secondary-action { flex: 1; color: $color-primary-text; background: $color-surface; border: 1rpx solid $color-primary-border; }
.version-row { display: flex; min-height: 82rpx; align-items: center; justify-content: space-between; border-bottom: 1rpx solid $color-border; }
.version-row:last-child { border-bottom: 0; }
.version-name { margin-right: 12rpx; font-size: 23rpx; font-weight: 700; }
.version-date { color: $color-text-tertiary; font-size: 19rpx; }
.validation-panel { background: $color-danger-soft; border-color: #f5b7b9; }
.validation-title { display: block; margin-bottom: 8rpx; color: $color-danger; font-size: 22rpx; font-weight: 700; }
.warning-panel { background: #fff8e8; border-color: #f0d699; }
.warning-title { display: block; margin-bottom: 8rpx; color: #9a6410; font-size: 22rpx; font-weight: 700; }
.validation-item { display: block; color: $color-text-secondary; font-size: 20rpx; line-height: 1.6; }
@media (min-width: 750px) { .map-editor-page { max-width: 750px; margin: 0 auto; } }
</style>
