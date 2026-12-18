import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

function read(relativePath: string): string {
  return readFileSync(resolve(root, relativePath), "utf8");
}

const shop = read("src/pages/shop/index.vue");
const audit = read("src/pages/profile/audit/index.vue");
const trend = read("src/pages/statistics/trend/index.vue");
const statusBar = read("src/components/base/AppFilterStatusBar.vue");

describe("筛选为空时保留筛选控件", () => {
  it("商铺筛选无结果时不再走整页空态", () => {
    expect(shop).toContain('import AppFilterStatusBar from "@/components/base/AppFilterStatusBar.vue"');
    expect(shop).toMatch(
      /shopsStore\.status === "empty" && hasActiveFilters\.value\) return null/,
    );
    expect(shop).toContain("<AppFilterStatusBar");
    expect(shop).toContain("没有符合当前筛选条件的商铺");
  });

  it("操作记录筛选无结果时保留工具栏和筛选入口", () => {
    expect(audit).toContain('import AppFilterStatusBar from "@/components/base/AppFilterStatusBar.vue"');
    expect(audit).toContain("(status === 'empty' && hasActiveFilters) ? null : status");
    expect(audit).toContain("<AppFilterStatusBar");
    expect(audit).toContain("没有符合当前筛选条件的记录");
  });

  it("趋势分析按楼栋/车库筛选为空时保留筛选面板", () => {
    expect(trend).toContain('import AppFilterStatusBar from "@/components/base/AppFilterStatusBar.vue"');
    expect(trend).toContain("(status === 'empty' && hasActiveScopeFilters) ? null : status");
    expect(trend).toContain("<StatisticsFilterPanel");
    expect(trend).toContain("@clear=\"clearScopeFilters\"");
    expect(trend).toContain("当前筛选范围暂无趋势数据");
  });

  it("共享状态条提供摘要和无障碍清除按钮", () => {
    expect(statusBar).toContain("筛选已生效");
    expect(statusBar).toContain("filter-status__label");
    expect(statusBar).toContain(':aria-label="`${clearLabel}筛选`"');
    expect(statusBar).toContain("emit('clear')");
    expect(statusBar).toContain("text-overflow: ellipsis");
    expect(statusBar).toContain("min-height: $touch-min");
  });
});
