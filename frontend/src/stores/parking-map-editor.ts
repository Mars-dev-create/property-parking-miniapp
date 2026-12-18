import { ref } from "vue";
import { defineStore } from "pinia";

export type ParkingMapEditorSyncStatus =
  | "idle"
  | "dirty"
  | "saving"
  | "saved"
  | "conflict"
  | "failed";

export const useParkingMapEditorStore = defineStore("parking-map-editor", () => {
  const mapId = ref<string>();
  const draftVersion = ref<number>();
  const syncStatus = ref<ParkingMapEditorSyncStatus>("idle");
  const recoveryAvailable = ref(false);
  const lastSavedAt = ref<string>();
  const errorMessage = ref<string>();

  function begin(
    nextMapId: string,
    nextDraftVersion: number,
    hasRecovery = false,
  ): void {
    mapId.value = nextMapId;
    draftVersion.value = nextDraftVersion;
    syncStatus.value = "saved";
    recoveryAvailable.value = hasRecovery;
    errorMessage.value = undefined;
  }

  function markDirty(): void {
    syncStatus.value = "dirty";
    errorMessage.value = undefined;
  }

  function markSaving(): void {
    syncStatus.value = "saving";
    errorMessage.value = undefined;
  }

  function markSaved(nextVersion: number, savedAt: string): void {
    draftVersion.value = nextVersion;
    syncStatus.value = "saved";
    lastSavedAt.value = savedAt;
    recoveryAvailable.value = false;
    errorMessage.value = undefined;
  }

  function markSaveQueued(nextVersion: number, savedAt: string): void {
    draftVersion.value = nextVersion;
    syncStatus.value = "dirty";
    lastSavedAt.value = savedAt;
    recoveryAvailable.value = true;
    errorMessage.value = undefined;
  }

  function markConflict(message: string): void {
    syncStatus.value = "conflict";
    errorMessage.value = message;
  }

  function markFailed(message: string): void {
    syncStatus.value = "failed";
    errorMessage.value = message;
  }

  function setRecoveryAvailable(value: boolean): void {
    recoveryAvailable.value = value;
  }

  function reset(): void {
    mapId.value = undefined;
    draftVersion.value = undefined;
    syncStatus.value = "idle";
    recoveryAvailable.value = false;
    lastSavedAt.value = undefined;
    errorMessage.value = undefined;
  }

  return {
    mapId,
    draftVersion,
    syncStatus,
    recoveryAvailable,
    lastSavedAt,
    errorMessage,
    begin,
    markDirty,
    markSaving,
    markSaved,
    markSaveQueued,
    markConflict,
    markFailed,
    setRecoveryAvailable,
    reset,
  };
});
