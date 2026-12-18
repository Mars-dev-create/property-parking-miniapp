import { onBackPress, onLoad } from "@dcloudio/uni-app";
import { storeToRefs } from "pinia";
import { computed, ref, watch } from "vue";
import { ApiClientError } from "@/api/response";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { normalizeBuildingName, validateBuildingDraft } from "@/pages/building/model";
import { createBuilding, getBuilding, previewBuilding, updateBuilding, type BuildingDetail, type BuildingPlanInput, type BuildingPreviewData } from "@/services/buildings";
import { useBuildingGenerationStore } from "@/stores/building-generation";
import { useScopeStore } from "@/stores/scope";

export type BuildingWizardOptions = {
  embedded?: boolean;
};

export function useBuildingWizard(options: BuildingWizardOptions = {}) {
  const embedded = options.embedded === true;
  const ready = embedded ? Promise.resolve(true) : useProtectedPage().ready;
  const scopeStore = useScopeStore();
  const generationStore = useBuildingGenerationStore();
  const { draft } = storeToRefs(generationStore);
  const buildingId = ref("");
  const building = ref<BuildingDetail | null>(null);
  const editName = ref("");
  const initializing = ref(true);
  const initializationError = ref("");
  const submitting = ref(false);
  const submitError = ref("");
  const permissionDenied = ref(false);
  const preview = ref<BuildingPreviewData | null>(null);
  const preparedPlan = ref<BuildingPlanInput | null>(null);
  const previewOpen = ref(false);
  const saved = ref(false);
  const leaving = ref(false);
  const leavePromptOpen = ref(false);
  const initialDraft = ref("");
  const originalScope = ref("");
  let onDismiss: (() => void) | undefined;
  const editing = computed(() => Boolean(buildingId.value));
  const scopeKey = computed(() => `${scopeStore.tenantId}:${scopeStore.communityId}`);
  const canWrite = computed(() => scopeStore.hasPermission("building.write") && scopeKey.value === originalScope.value && !permissionDenied.value);
  const pageState = computed(() => initializing.value ? "loading" : initializationError.value ? "error" : !canWrite.value ? "no-permission" : null);
  const dirty = computed(() => editing.value ? editName.value !== building.value?.name : JSON.stringify(draft.value) !== initialDraft.value);
  const nameModel = computed({
    get: () => editing.value ? editName.value : draft.value.name,
    set: (value: string) => { if (editing.value) editName.value = value; else draft.value.name = value; },
  });
  const refugeFloorsModel = computed({ get: () => draft.value.refugeFloors ?? "", set: (value: string) => { draft.value.refugeFloors = value; } });
  const skippedFloorsModel = computed({ get: () => draft.value.skippedFloors, set: (value: string) => { draft.value.skippedFloors = value; } });
  const excludedRoomsModel = computed({ get: () => draft.value.excludedRoomNumbers ?? "", set: (value: string) => { draft.value.excludedRoomNumbers = value; } });
  const fieldError = (field: string) => submitError.value.startsWith(`${field}:`) ? submitError.value.slice(field.length + 1) : "";

  function showError(error: unknown) {
    permissionDenied.value = error instanceof ApiClientError && error.statusCode === 403;
    submitError.value = error instanceof Error ? error.message : "操作未完成，请稍后重试。输入已保留。";
  }

  async function submit() {
    if (submitting.value || saved.value || !canWrite.value) return;
    submitting.value = true;
    submitError.value = "";
    try {
      let savedId: string;
      if (editing.value && building.value) {
        const name = normalizeBuildingName(editName.value);
        if (!name) {
          submitError.value = "name:楼栋名称应为 1-50 个字符";
          return;
        }
        await updateBuilding(buildingId.value, { name, version: building.value.version });
        savedId = buildingId.value;
      } else {
        const currentPlan = validateBuildingDraft(draft.value);
        if (!currentPlan.ok) {
          submitError.value = `${currentPlan.field}:${currentPlan.message}`;
          return;
        }
        if (!previewOpen.value) {
          const prepared = preview.value && JSON.stringify(currentPlan.value) === JSON.stringify(preparedPlan.value)
            ? preview.value
            : await previewBuilding(currentPlan.value);
          if (!canWrite.value) return;
          preview.value = prepared;
          preparedPlan.value = currentPlan.value;
          previewOpen.value = true;
          return;
        }
        if (!preview.value || !preparedPlan.value || JSON.stringify(currentPlan.value) !== JSON.stringify(preparedPlan.value)) {
          previewOpen.value = false;
          return;
        }
        const created = await createBuilding({
          ...currentPlan.value,
          preview_fingerprint: preview.value.preview_fingerprint,
        });
        savedId = created.building_id;
      }
      saved.value = true;
      generationStore.savedBuilding = { buildingId: savedId, scopeKey: originalScope.value };
      if (!editing.value) generationStore.clearDraft();
      uni.showToast({ title: "楼栋已保存", icon: "success" });
      if (embedded) closeEmbedded();
    } catch (error) {
      showError(error);
      previewOpen.value = false;
    } finally {
      submitting.value = false;
    }
  }

  function returnToList() {
    if (embedded) {
      closeEmbedded();
      return;
    }
    leaving.value = true;
    if (editing.value) {
      // 编辑名称从楼栋详情进入：返回上一个子页面，而不是主页面
      uni.navigateBack();
    } else {
      uni.switchTab({ url: "/pages/building/index" });
    }
  }

  function closeEmbedded() {
    leaving.value = true;
    onDismiss?.();
  }

  function setOnDismiss(handler: () => void) {
    onDismiss = handler;
  }

  function dismissPreview() {
    if (submitting.value) return;
    previewOpen.value = false;
  }

  async function cancel() {
    if (submitting.value || leavePromptOpen.value) return;
    if (dirty.value && !saved.value) {
      leavePromptOpen.value = true;
      try {
        const result = await uni.showModal({ title: "放弃未保存的修改？", content: "本次修改尚未保存，离开后将丢弃。", confirmText: "放弃修改", cancelText: "继续填写" });
        if (!result.confirm) return;
      } finally {
        leavePromptOpen.value = false;
      }
    }
    if (!editing.value) generationStore.clearDraft();
    returnToList();
  }

  async function initialize() {
    initializing.value = true;
    initializationError.value = "";
    permissionDenied.value = false;
    try {
      if (!(await ready)) return;
      if (!originalScope.value) originalScope.value = scopeKey.value;
      if (editing.value) {
        building.value = await getBuilding(buildingId.value);
        editName.value = building.value.name;
      } else {
        generationStore.initializeNew();
        draft.value.unitCount = "1";
        initialDraft.value = JSON.stringify(draft.value);
      }
    } catch (error) {
      if (error instanceof ApiClientError && error.statusCode === 403) permissionDenied.value = true;
      else initializationError.value = error instanceof Error ? error.message : "楼栋配置加载失败";
    } finally {
      initializing.value = false;
    }
  }

  watch(draft, () => {
    if (!initializing.value && !editing.value && !submitting.value && !saved.value) {
      generationStore.save();
      preview.value = null;
      preparedPlan.value = null;
      previewOpen.value = false;
    }
  }, { deep: true });
  if (!embedded) {
    onLoad((query) => {
      buildingId.value = typeof query?.building_id === "string" ? query.building_id : "";
      void initialize();
    });
    onBackPress(() => {
      if (leaving.value) return false;
      void cancel();
      return true;
    });
  } else {
    void initialize();
  }

  return { scopeStore, draft, building, initializing, initializationError, submitting, submitError, saved, editing, pageState, nameModel, refugeFloorsModel, skippedFloorsModel, excludedRoomsModel, fieldError, preview, previewOpen, submit, dismissPreview, returnToList, cancel, initialize, setOnDismiss };
}
