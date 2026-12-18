import { ref } from "vue";
import { defineStore } from "pinia";

import type {
  ParkingFloorConfig,
  ParkingLocationType,
} from "@/domain/assets/types";

export interface ParkingLedgerDraft {
  ledgerId?: string;
  ledgerName: string;
  locationType: ParkingLocationType;
  floors: ParkingFloorConfig[];
  startNo: number;
  padding: number;
  version?: number;
}

function initialDraft(): ParkingLedgerDraft {
  return {
    ledgerName: "",
    locationType: "underground",
    floors: [
      {
        floorNo: "B1",
        zones: [{ zoneCode: "A", count: 50 }],
      },
    ],
    startNo: 1,
    padding: 3,
  };
}

export const useParkingDraftStore = defineStore("parking-draft", () => {
  const draft = ref<ParkingLedgerDraft>(initialDraft());
  const currentStep = ref(0);

  function replaceDraft(next: ParkingLedgerDraft) {
    draft.value = JSON.parse(JSON.stringify(next)) as ParkingLedgerDraft;
    currentStep.value = 0;
  }

  function resetDraft() {
    draft.value = initialDraft();
    currentStep.value = 0;
  }

  // Compatibility with the current settings page: clear in-memory draft only.
  function resetMemory() {
    resetDraft();
  }

  return { draft, currentStep, replaceDraft, resetDraft, resetMemory };
});
