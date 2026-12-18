import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const page = readFileSync(resolve(root, "src/pages/parking/layout/index.vue"), "utf8");
const summaryStrip = readFileSync(
  resolve(root, "src/components/assets/SummaryStrip.vue"),
  "utf8",
);
const filterChips = readFileSync(
  resolve(root, "src/components/assets/FilterChips.vue"),
  "utf8",
);

describe("车位页操作按钮可读性", () => {
  it("车库行右侧有带文字的新增车库按钮", () => {
    expect(page).toMatch(/class="ledger-selector__create"/);
    expect(page).toMatch(/新增车库/);
    expect(page).toMatch(/data-testid="create-parking-ledger"/);
    expect(page).toMatch(/@click="createLedger"/);
  });

  it("搜索行不再有无文字的图标按钮，热力着色已移除，布局图开关有文字", () => {
    expect(page).not.toMatch(/name="heat"/);
    expect(page).not.toMatch(/label="新增车库"/);
    expect(page).not.toMatch(/heat-toggle/);
    expect(page).not.toContain("热力着色");
    expect(page).toMatch(/class="view-switch"/);
    expect(page).toMatch(/布局图/);
  });

  it("布局图筛选栏与地图分离，筛选保持可见", () => {
    expect(page).toContain('class="filter-bar"');
    expect(page).toContain("filter-bar--map");
    expect(page).toContain(".filter-bar--map");
    expect(page).toContain(".filter-bar { position: relative; z-index: 5;");
  });

  it("切换车库不再展示说明小字", () => {
    expect(page).not.toContain("level-pick__tip-toggle");
    expect(page).not.toContain("level-pick__tip");
    expect(page).not.toContain("选车库或楼层后可继续细选");
  });

  it("地图/列表切换按钮保留", () => {
    expect(page).toMatch(/class="view-switch"/);
    expect(page).toMatch(/toggleViewMode/);
    expect(page).toContain("white-space: nowrap");
    expect(page).toContain("min-width: 144rpx");
  });

  it("车位统计只展示总数、已登记、空位，总数不显示进度条", () => {
    expect(page).toMatch(/label: "总数"[\s\S]{0,80}display: "count"/);
    expect(page).toMatch(/label: "已登记"[\s\S]{0,120}rateLabel: "登记率"/);
    expect(page).toMatch(/label: "空位"[\s\S]{0,120}rateLabel: "空置率"/);
    expect(page).not.toContain('rateLabel: "欠费率"');
    expect(page).toContain('occupancyStatus === "occupied"');
    expect(page).toContain('occupancyStatus === "vacant"');
    expect(page).not.toContain("percent: total ? 100 : 0");
    expect(summaryStrip).toContain("summary-item--count");
    expect(summaryStrip).toContain("item.display !== 'count'");
    expect(summaryStrip).toContain("summary-track");
    expect(summaryStrip).toContain("summary-track__fill");
  });

  it("已占用车位只保留查看详情，空位保留登记使用", () => {
    expect(page).toContain("selectedSpaceIsVacant");
    expect(page).toMatch(/v-if="selectedSpaceIsVacant"[\s\S]{0,300}登记使用/);
    expect(page).not.toContain("处理车位");
  });

  it("全部筛选用 null 哨兵，避免小程序 undefined 属性不更新选中态", () => {
    expect(page).toContain('{ label: "全部", value: null }');
    expect(page).toContain("parkingDisplayStatus = value ?? undefined");
    expect(page).toContain("parkingDisplayStatus ?? null");
    expect(filterChips).toContain("value: TValue | null");
    expect(filterChips).toContain("modelValue: T | null");
  });
});
