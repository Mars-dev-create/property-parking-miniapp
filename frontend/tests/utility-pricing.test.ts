import { describe, expect, it } from "vitest";

import roomUtilities from "@/components/utilities/RoomUtilitiesSection.vue?raw";
import roomFeeEditor from "@/pages/building/components/RoomUtilityFeeEditor.vue?raw";
import buildingWorkbench from "@/pages/building-extra/detail/BuildingUtilityWorkbench.vue?raw";
import { DEFAULT_UTILITY_UNIT_PRICES, defaultUtilityUnitPrice } from "@/config/utility-pricing";

describe("录水电默认单价", () => {
  it("水和电各只有一套默认值", () => {
    expect(DEFAULT_UTILITY_UNIT_PRICES).toEqual({ water: "3.5000", electricity: "0.5500" });
    expect(defaultUtilityUnitPrice("water")).toBe("3.5000");
    expect(defaultUtilityUnitPrice("electricity")).toBe("0.5500");
  });

  it("户号单录、户号费用编辑和单元批量抄表共用同一来源", () => {
    for (const source of [roomUtilities, roomFeeEditor, buildingWorkbench]) {
      expect(source).toContain("defaultUtilityUnitPrice");
    }
    // 旧的单元批量默认电价 0.8000 会让同一批住户录出不同金额，必须彻底移除
    expect(buildingWorkbench).not.toContain("0.8000");
  });
});
