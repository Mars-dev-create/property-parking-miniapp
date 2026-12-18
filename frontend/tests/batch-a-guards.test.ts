import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const read = (p: string) => readFileSync(`${ROOT}${p}`, "utf8");

const resident = read("src/pages/building-extra/room-resident/index.vue");
const subjects = read("src/pages/building-extra/components/RoomSubjectsSection.vue");
const model = read("src/pages/building/model.ts");

describe("添加住户按钮隔离", () => {
  it("已有住户时添加入口收进标题行，不再贴着输入区", () => {
    expect(resident).toContain('data-testid="resident-add-trigger"');
    // 触发条件必须包含「有数据」
    const idx = resident.indexOf('data-testid="resident-add-trigger"');
    const before = resident.slice(Math.max(0, idx - 320), idx);
    expect(before).toContain("visiblePeople.length");
  });

  it("空状态才在表单区显示大按钮", () => {
    expect(resident).toContain('data-testid="resident-add-empty"');
    const idx = resident.indexOf('data-testid="resident-add-empty"');
    const before = resident.slice(Math.max(0, idx - 260), idx);
    expect(before).toContain("!visiblePeople.length");
  });

  it("新增住户前必须二次确认", () => {
    expect(resident).toContain("function confirmAddPersonByRole");
    const start = resident.indexOf("function confirmAddPersonByRole");
    const body = resident.slice(start, start + 900);
    expect(body).toContain("uni.showModal");
    expect(body).toContain("res.confirm");
    // 确认后才真正加卡片
    expect(body).toContain("addPerson(role)");
  });

  it("默认角色按当前身份类型决定", () => {
    const start = resident.indexOf("function defaultPersonRole");
    const body = resident.slice(start, start + 400);
    expect(body).toContain('identityType.value === "property"');
    expect(body).toContain('"operator"');
    expect(body).toContain('identityType.value === "tenant"');
  });

  it("只读户号不显示任何添加入口", () => {
    // 两处入口都带 editable 条件
    expect(resident).toMatch(/v-if="visiblePeople\.length && editable && !submitting"/);
    expect(resident).toMatch(/v-if="!visiblePeople\.length && editable/);
  });
});

describe("身份证改按钮弹层", () => {
  it("主表单不再常驻身份证输入框", () => {
    expect(subjects).not.toContain('data-testid="subject-id-card-field"');
    expect(subjects).toContain('data-testid="subject-id-card-block"');
    expect(subjects).toContain('data-testid="subject-id-card-entry"');
  });

  it("未录入显示「录入」，已录入显示「修改」", () => {
    expect(subjects).toContain('subjectDraft.idCard.trim() ? "修改" : "录入"');
  });

  it("已录入只显示脱敏值", () => {
    expect(subjects).toContain("const idCardDisplay");
    const start = subjects.indexOf("const idCardDisplay");
    const body = subjects.slice(start, start + 320);
    expect(body).toContain("slice(0, 4)");
    expect(body).toContain("slice(-4)");
  });

  it("弹层包含输入框、错误位与确定按钮", () => {
    expect(subjects).toContain('data-testid="subject-id-card-sheet"');
    expect(subjects).toContain('test-id="subject-id-card-input"');
    expect(subjects).toContain('data-testid="subject-id-card-confirm"');
    expect(subjects).toContain('data-testid="subject-id-card-error"');
  });

  it("确认时走 GB 11643 校验，非法号码不写回草稿", () => {
    const start = subjects.indexOf("function confirmIdCard");
    const body = subjects.slice(start, start + 700);
    expect(body).toContain("normalizeIdCard(raw)");
    expect(body).toContain("if (!normalized)");
    expect(body).toContain("请输入 18 位有效身份证号");
    // 不合法时提前 return，不能落到赋值
    expect(body.indexOf("return")).toBeLessThan(body.indexOf("subjectDraft.idCard = normalized"));
  });

  it("允许清空身份证", () => {
    const start = subjects.indexOf("function confirmIdCard");
    const body = subjects.slice(start, start + 400);
    expect(body).toContain('subjectDraft.idCard = ""');
  });

  it("校验函数已从 model 导出", () => {
    expect(model).toContain("export function normalizeIdCard");
  });
});
