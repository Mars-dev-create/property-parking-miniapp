import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const source = readFileSync(
  resolve(root, "src/pages/building-extra/room/index.vue"),
  "utf8",
);

describe("户号详情返回刷新", () => {
  it("再次显示时刷新户号和各分区，避免子页新增后仍显示旧列表", () => {
    expect(source).toContain("onShow");
    expect(source).toContain("sectionRefreshKey.value += 1");
    expect(source).toContain("void loadRoom()");
    for (const section of ["subjects", "vehicles", "billing", "utilities"]) {
      expect(source).toContain(`:key="\`${section}-\${sectionRefreshKey}\`"`);
    }
  });
});
