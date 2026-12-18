import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import {
  MAX_IMPORT_FILE_BYTES,
  formatFileSize,
  importSummaryItems,
  validateImportWorkbook,
} from "@/pages/profile/import/model";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const pageSource = readFileSync(
  resolve(root, "src/pages/profile/import/index.vue"),
  "utf8",
);

describe("import page layout", () => {
  it("removes the duplicate page intro and bottom security notice", () => {
    expect(pageSource).not.toContain('title="批量导入"');
    expect(pageSource).not.toContain('description="使用官方 Excel 模板');
    expect(pageSource).not.toContain("导入安全边界");
    expect(pageSource).not.toContain("import-security");
  });

  it("keeps a numbered three-step progress indicator", () => {
    expect(pageSource).toContain("grid-template-columns: repeat(3, minmax(0, 1fr))");
    expect(pageSource).toContain("const stepProgressLabel = computed");
    expect(pageSource).toContain('"已完成"');
    expect(pageSource).toContain("import-flow__item--complete");
    expect(pageSource).toContain("stepIsComplete(index)");
  });

  it("renders both templates as actionable options with tap-to-explain help", () => {
    expect(pageSource).toContain("template-option");
    expect(pageSource).toContain("规则模板");
    expect(pageSource).toContain("逐户模板");
    expect(pageSource).toContain("showTemplateHelp");
    expect(pageSource).toContain("template-help__dot");
    expect(pageSource).not.toContain("template-option__description");
    expect(pageSource).not.toContain("pill-action");
  });
});

describe("import page model", () => {
  it("accepts only readable XLSX files within the 5MB boundary", () => {
    expect(
      validateImportWorkbook({
        filePath: "/tmp/data.xlsx",
        fileName: "data.xlsx",
        sizeBytes: MAX_IMPORT_FILE_BYTES,
      }),
    ).toEqual({ ok: true });
    expect(
      validateImportWorkbook({
        filePath: "/tmp/data.xls",
        fileName: "data.xls",
        sizeBytes: 100,
      }),
    ).toEqual({ ok: false, message: "请选择官方模板填写后的 .xlsx 文件" });
    expect(
      validateImportWorkbook({
        filePath: "/tmp/data.xlsx",
        fileName: "data.xlsx",
        sizeBytes: MAX_IMPORT_FILE_BYTES + 1,
      }),
    ).toEqual({ ok: false, message: "Excel 文件不能超过 5MB" });
  });

  it("formats file sizes and exposes all six business counts", () => {
    expect(formatFileSize(512)).toBe("512 B");
    expect(formatFileSize(2048)).toBe("2.0 KB");
    expect(formatFileSize(2 * 1024 * 1024)).toBe("2.0 MB");
    expect(
      importSummaryItems({
        building_count: 1,
        room_count: 8,
        person_count: 2,
        person_binding_count: 3,
        vehicle_count: 1,
        vehicle_binding_count: 1,
        error_count: 0,
      }).map((item) => [item.label, item.value]),
    ).toEqual([
      ["楼栋", 1],
      ["户号", 8],
      ["人员", 2],
      ["人员关系", 3],
      ["车辆", 1],
      ["车辆关系", 1],
    ]);
  });
});
