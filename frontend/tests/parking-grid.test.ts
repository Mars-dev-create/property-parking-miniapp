import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const grid = readFileSync(resolve(root, "src/components/assets/ParkingSpaceGrid.vue"), "utf8");

describe("车库格", () => {
  it("只展示车位号、等级和状态", () => {
    expect(grid).toMatch(/parking-no/);
    expect(grid).toMatch(/parkingSpaceGradeLabel\(space\)/);
    expect(grid).toMatch(/parking-status/);
    expect(grid).not.toMatch(/parking-symbol/);
  });
});
