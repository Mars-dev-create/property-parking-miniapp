import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const buildingPage = readFileSync(resolve(root, "src/pages/building/index.vue"), "utf8");
const createSheet = readFileSync(
  resolve(root, "src/pages/building/components/BuildingCreateSheet.vue"),
  "utf8",
);

describe("楼栋页统一管理入口与楼栋/单元切换", () => {
  it("楼栋和单元都使用下拉切换", () => {
    expect(buildingPage).toContain('data-testid="open-building-menu"');
    expect(buildingPage).toContain('data-testid="open-unit-menu"');
    expect(buildingPage).toContain("unitOptions");
    expect(buildingPage).not.toContain('data-testid="open-building-actions"');
  });

  it("保留齿轮并合并楼栋与小区操作，不再渲染文字管理按钮", () => {
    expect(buildingPage).toContain('data-testid="open-community-menu"');
    expect(buildingPage).toContain('data-testid="open-building-detail"');
    expect(buildingPage).toContain('data-testid="delete-selected-building"');
    expect(buildingPage).not.toContain(">管理</button>");
  });

  it("新建楼栋表单提供单元数输入", () => {
    expect(createSheet).toContain('v-model="draft.unitCount"');
    expect(createSheet).toContain('label="单元数"');
  });
});
