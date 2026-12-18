import { describe, expect, it } from "vitest";

import { deriveFloorsFromSpaces } from "@/pages/parking-extra/map-editor/map-floors";

describe("deriveFloorsFromSpaces", () => {
  it("groups spaces by floor and zone with counts in first-seen order", () => {
    const floors = deriveFloorsFromSpaces([
      { floorNo: "B1", zoneCode: "A" },
      { floorNo: "B1", zoneCode: "A" },
      { floorNo: "B1", zoneCode: "B" },
      { floorNo: "1", zoneCode: "A" },
    ]);
    expect(floors).toEqual([
      {
        floorNo: "B1",
        zones: [
          { zoneCode: "A", count: 2 },
          { zoneCode: "B", count: 1 },
        ],
      },
      { floorNo: "1", zones: [{ zoneCode: "A", count: 1 }] },
    ]);
  });

  it("keeps floors that only contain unzoned spaces", () => {
    const floors = deriveFloorsFromSpaces([
      { floorNo: "2" },
      { floorNo: " 2 ", zoneCode: null },
    ]);
    expect(floors).toEqual([{ floorNo: "2", zones: [] }]);
  });

  it("ignores spaces without a usable floor label", () => {
    expect(deriveFloorsFromSpaces([{ floorNo: "", zoneCode: "A" }])).toEqual([]);
    expect(deriveFloorsFromSpaces([{ floorNo: "   " }])).toEqual([]);
  });

  it("returns an empty list when no spaces exist", () => {
    expect(deriveFloorsFromSpaces([])).toEqual([]);
  });
});
