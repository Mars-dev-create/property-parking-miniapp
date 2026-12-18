import { beforeEach, describe, expect, it, vi } from "vitest";
import { createPinia, setActivePinia } from "pinia";

import { useBuildingGenerationStore } from "@/stores/building-generation";

describe("building generation draft store", () => {
  const storage = new Map<string, unknown>();

  beforeEach(() => {
    storage.clear();
    vi.stubGlobal("uni", {
      getStorageSync: (key: string) => storage.get(key),
      setStorageSync: (key: string, value: unknown) => storage.set(key, value),
      removeStorageSync: (key: string) => storage.delete(key),
    });
    setActivePinia(createPinia());
  });

  it("restores an unexpired compact draft", () => {
    const first = useBuildingGenerationStore();
    first.initializeNew();
    first.draft.name = "恢复楼栋";
    first.draft.unitCount = "2";
    first.draft.refugeFloors = "6,12";
    first.save();

    setActivePinia(createPinia());
    const restored = useBuildingGenerationStore();
    restored.initializeNew();

    expect(restored.draft.name).toBe("恢复楼栋");
    expect(restored.draft.unitCount).toBe("2");
    expect(restored.draft.refugeFloors).toBe("6,12");
  });
});
