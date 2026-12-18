import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const page = readFileSync(`${ROOT}src/pages/building-extra/room-fee/index.vue`, "utf8");

describe("面积计费必须能填建筑面积", () => {
  it("表单里有建筑面积输入框", () => {
    expect(page).toContain('test-id="room-fee-area-sqm"');
    expect(page).toContain('label="建筑面积（㎡）"');
    expect(page).toContain("v-model=\"createDraft.areaSqm\"");
  });

  it("面积输入框只在按面积计费时出现", () => {
    const idx = page.indexOf('test-id="room-fee-area-sqm"');
    const before = page.slice(Math.max(0, idx - 400), idx);
    expect(before).toContain("createDraft.pricingMethod === 'area'");
  });

  it("面积随弹层打开预填档案值", () => {
    const start = page.indexOf("function openCreate(");
    const body = page.slice(start, page.indexOf("function openCreateWholeYear", start));
    expect(body).toContain("createDraft.areaSqm = room.value?.area_sqm ?? \"\"");
  });

  it("不再要求档案预先有面积才允许按面积计费", () => {
    // 旧逻辑：档案没面积直接拦死，用户无处填写
    expect(page).not.toContain("当前户号未登记建筑面积，不能按面积计费");
  });

  it("提交前校验面积是大于 0 的数字", () => {
    const start = page.indexOf("async function submitCreate");
    const body = page.slice(start, page.indexOf("} else if (createDraft.pricingMethod === \"custom\")", start));
    expect(body).toContain("请填写建筑面积（㎡）");
    expect(body).toContain("建筑面积应为大于 0 的数字");
  });

  it("面积改动会同步写回户号档案", () => {
    const start = page.indexOf("async function submitCreate");
    const body = page.slice(start, start + 5000);
    expect(body).toContain("updateRoom(current.room_id");
    expect(body).toContain("area_sqm: areaText");
    // 必须先同步面积再生成账单，否则账单快照用的是旧面积
    expect(body.indexOf("updateRoom(current.room_id")).toBeLessThan(
      body.indexOf("generatePropertyBills(input)"),
    );
  });

  it("全年合计对面积计费同样生效", () => {
    expect(page).not.toContain('createWholeYear && createDraft.pricingMethod !== \'area\'');
    const start = page.indexOf("const createMonthlyPreview");
    const body = page.slice(start, page.indexOf("const areaMonthlyPreview", start));
    expect(body).toContain('createDraft.pricingMethod === "area"');
    expect(body).toContain("× 12 个月 = 合计");
  });

  it("面积计费按 half_up 取整到分，与后端一致", () => {
    const start = page.indexOf("const createMonthlyPreview");
    const body = page.slice(start, page.indexOf("/** 面积单价下方", start));
    expect(body).toContain("Math.round(area * Number(createDraft.unitPrice) * 100)");
  });
});
