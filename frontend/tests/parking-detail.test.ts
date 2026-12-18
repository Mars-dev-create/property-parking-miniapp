import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const page = readFileSync(resolve(root, "src/pages/parking-extra/detail/index.vue"), "utf8");
const section = readFileSync(
  resolve(root, "src/pages/parking-extra/components/ParkingSubjectsSection.vue"),
  "utf8",
);
const vehiclesSection = readFileSync(
  resolve(root, "src/pages/parking/components/ParkingVehiclesSection.vue"),
  "utf8",
);

describe("车位详情页", () => {
  it("不再展示 VIP 试用横幅与占位的更多操作按钮", () => {
    expect(page).not.toMatch(/VipStatusBanner/);
    expect(page).not.toMatch(/showMore/);
    expect(page).not.toMatch(/车位创建后即可使用/);
    expect(() => readFileSync(resolve(root, "src/components/vip/VipStatusBanner.vue"))).toThrow();
  });

  it("详情只突出车位号、车位等级与状态，并带上所属车库", () => {
    expect(page).toMatch(/asset-hero-no/);
    // 车位号在同一小区可能跨车库重号：副标题由 heroSubtitle 组装，必须带车库名
    expect(page).toMatch(/heroSubtitle/);
    expect(page).toMatch(/getParkingLedger\(current\.ledgerId\)/);
    expect(page).toMatch(/PARKING_DISPLAY_LABELS\[getParkingDisplayStatus\(space\)\]/);
    expect(page).not.toMatch(/DetailSection/);
    expect(page).not.toMatch(/更多信息/);
    expect(page).not.toMatch(/当前使用关系/);
    expect(page).not.toMatch(/登记车辆/);
  });

  it("产权人和租户入口使用新增并导航到独立主体页", () => {
    expect(page).toMatch(/ParkingSubjectSummary/);
    expect(page).toMatch(/buildParkingSubjectsUrl/);
    expect(page).toMatch(/@add="openSubjectPage"/);
    expect(page).toMatch(/@open="openSubjectDetail"/);
    expect(page).toMatch(/buildParkingSubjectsUrl\(space\.value\.id, relationType\)/);
    expect(page).toMatch(/buildParkingSubjectsUrl\(space\.value\.id\)/);
  });

  it("不再从详情页内嵌主体操作表单", () => {
    expect(page).not.toMatch(/ParkingSubjectsSection/);
    expect(page).not.toMatch(/openCreate/);
    expect(page).not.toMatch(/operation-panel/);
  });
});

describe("使用主体信息行", () => {
  it("独立主体页保留创建与绑定操作，详情只使用摘要组件", () => {
    expect(section).toMatch(/添加业主信息/);
    expect(section).toMatch(/绑定已有主体/);
    expect(section).toMatch(/loadParkingSubjectMarks/);
    expect(section).toMatch(/relation-row__tag--mark/);
  });

  it("主体页使用白卡分区，空态只保留标题", () => {
    expect(section).toContain("车位主体");
    expect(section).toContain("parking-relation__card");
    expect(section).not.toContain("parking-relation__empty-hint");
    expect(section).not.toMatch(/绑定业主或租户后/);
    expect(section).not.toContain("relation-action__hint");
  });

  it("联系电话限制 11 位，主体弹窗不显示主要关系说明", () => {
    expect(section).toMatch(/input-type="number"[\s\S]{0,120}:maxlength="11"/);
    expect(section).not.toContain("主要关系口径");
    expect(section).not.toContain("同一车位同一时段只能有一个主要主体");
  });

  it("补充动作在独立底部弹窗中编辑", () => {
    expect(section).toContain("parking-subject-operation-sheet");
    expect(section).toContain("subject-operation-sheet__footer");
    expect(section).toContain("subject-operation-sheet__close");
    expect(section).toContain(">取消<");
  });

  it("主体摘要行给产权人和租户提供新增跳页入口，并复用彩色标注", () => {
    const summary = readFileSync(
      resolve(root, "src/pages/parking-extra/components/ParkingSubjectSummary.vue"),
      "utf8",
    );
    expect(summary).toMatch(/relationType: "owner"/);
    expect(summary).toMatch(/relationType: "tenant"/);
    // 入口文案按设计稿改成「绑定 / 变更」，但必须仍然接到 add 事件
    expect(summary).toMatch(/emit\('add', relation\.relationType\)/);
    expect(summary).toMatch(/\? "变更" : "绑定"/);
    expect(summary).toMatch(/roomMarkColor/);
    expect(summary).toMatch(/loadParkingSubjectMarks/);
    expect(summary).toMatch(/subject-row__tag--owner/);
    expect(summary).toMatch(/subject-row__tag--tenant/);
    expect(summary).toMatch(/open: \[\]/);
  });

  it("车位主体和车辆解除原因都是选填", () => {
    for (const source of [section, vehiclesSection]) {
      expect(source).toContain("validateOptionalUnbindReason");
      expect(source).toContain("解除原因（选填）");
    }
  });
});
