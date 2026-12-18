import { reactive, ref } from "vue";
import { defineStore } from "pinia";

import {
  createDefaultBuildingDraft,
  type BuildingDraft,
} from "@/pages/building/model";

const DRAFT_STORAGE_KEY = "building-generation-draft";
const DRAFT_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;

type StoredBuildingGenerationDraft = {
  draft: BuildingDraft;
  savedAt: number;
};

export const useBuildingGenerationStore = defineStore("building-generation", () => {
  const draft = reactive<BuildingDraft>(createDefaultBuildingDraft());
  const ready = ref(false);
  const savedBuilding = ref<{ buildingId: string; scopeKey: string } | null>(null);

  function resetState() {
    Object.assign(draft, createDefaultBuildingDraft());
  }

  function readStored(): void {
    const stored = uni.getStorageSync(DRAFT_STORAGE_KEY) as
      | StoredBuildingGenerationDraft
      | undefined;
    if (
      !stored?.draft
      || typeof stored.savedAt !== "number"
      || Date.now() - stored.savedAt > DRAFT_MAX_AGE_MS
    ) {
      if (stored) uni.removeStorageSync(DRAFT_STORAGE_KEY);
      return;
    }
    Object.assign(draft, stored.draft);
  }

  function initializeNew() {
    resetState();
    readStored();
    ready.value = true;
  }

  function save() {
    if (!ready.value) return;
    uni.setStorageSync(DRAFT_STORAGE_KEY, {
      draft: { ...draft },
      savedAt: Date.now(),
    } satisfies StoredBuildingGenerationDraft);
  }

  function clearDraft() {
    uni.removeStorageSync(DRAFT_STORAGE_KEY);
    resetState();
    ready.value = false;
  }

  function resetMemory() {
    resetState();
    ready.value = false;
  }

  return {
    draft,
    savedBuilding,
    ready,
    initializeNew,
    save,
    clearDraft,
    resetMemory,
  };
});
