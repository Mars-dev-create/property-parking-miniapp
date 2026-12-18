import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
import { fileURLToPath } from "node:url";
const page = readFileSync(resolve(root, "src/pages/parking-extra/ledger-form/index.vue"), "utf8");

describe("新增车位表单层级可读性", () => {
  it("楼层号/区域代号/车位数都有固定标签，不再只靠占位符", () => {
    expect(page).toMatch(/楼层号/);
    expect(page).toMatch(/区域代号/);
    expect(page).toMatch(/车位数/);
    expect(page).toMatch(/class="field-label">楼层号/);
    expect(page).toMatch(/class="field-label">区域代号/);
    expect(page).toMatch(/class="field-label">车位数/);
  });

  it("楼层卡带「楼层 N」标号且区域块有缩进左竖线", () => {
    expect(page).toMatch(/class="floor-card__badge">楼层 \{\{ floorIndex \+ 1 \}\}/);
    expect(page).toMatch(/\.zone-list \{[\s\S]*border-left: 2rpx solid \$color-border-subtle/);
  });

  it("删除统一为 × 图标并分层级（楼层卡头/区域行尾，带 aria-label）", () => {
    expect(page).toMatch(/aria-label="`删除楼层 \$\{floor\.floorNo\}`"/);
    expect(page).toMatch(/aria-label="`删除区域 \$\{zone\.zoneCode\}`"/);
    expect(page).not.toMatch(/>删除<\/button>/);
    expect(page).not.toMatch(/>移除<\/button>/);
    // 输入框改成原生 input 后不再有清除按钮，行尾只留一个 × 删除图标
    expect(page).toMatch(/<input v-model="zone\.zoneCode" class="asset-input"/);
    expect(page).not.toMatch(/uni-easyinput/);
  });

  it("预计生成区补编号示例（按真实编号规则 createParkingSpaceNo 推导）并展示编号规则", () => {
    expect(page).toMatch(/createParkingSpaceNo/);
    expect(page).toMatch(/编号示例　\{\{ exampleRange\.first \}\} ~ \{\{ exampleRange\.last \}\}/);
    expect(page).toMatch(/编号规则：楼层-区域-序号/);
    expect(page).toMatch(/序号按区域独立编号/);
  });

  it("顶部三行说明收成可展开提示条", () => {
    expect(page).toMatch(/按 楼层 → 区域 → 车位数 填写/);
    expect(page).toMatch(/data-testid="ledger-form-tip"/);
    expect(page).toMatch(/data-testid="ledger-form-tip-detail"/);
    expect(page).toMatch(/tipOpen = !tipOpen/);
    expect(page).not.toMatch(/按楼层填写每层车位数量，再补充分区；车位编号按楼层和分区自动生成。/);
  });

  it("小屏 440px 降级规则保留：车位数行标签换行", () => {
    expect(page).toMatch(/@media \(max-width: 440px\)/);
    expect(page).toMatch(/\.zone-row--count \.field-label \{ flex-basis: 100%; \}/);
  });
});