import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

function read(rel: string): string {
  return readFileSync(resolve(root, rel), "utf8");
}

const pages = [
  "src/pages/building/index.vue",
  "src/pages/parking/layout/index.vue",
  "src/pages/shop/index.vue",
];

function dropdownBlock(page: string): string {
  const start = page.indexOf('class="community-dropdown');
  expect(start).toBeGreaterThanOrEqual(0);
  return page.slice(start, start + 1200);
}

describe("小区切换下拉框", () => {
  it("三页都是内联下拉结构，不用自定义组件", () => {
    for (const rel of pages) {
      const page = read(rel);
      expect(page).toMatch(/class="community-dropdown__trigger"/);
      expect(page).toMatch(/class="community-dropdown__panel(?: community-dropdown__panel--\w+)?"/);
      expect(page).not.toMatch(/CommunityScopeDropdown/);
    }
    expect(() => read("src/components/base/CommunityScopeDropdown.vue")).toThrow();
  });

  it("下拉块内只用静态 aria-label，v-for key 用普通属性", () => {
    for (const rel of pages) {
      const block = dropdownBlock(read(rel));
      expect(block).toMatch(/aria-label="切换小区"/);
      expect(block).toMatch(/role="button"/);
      // 微信端动态 :aria-label 与 @click 同元素会错配 bindtap 键位（历史缺陷）。
      expect(block).not.toMatch(/:aria-label/);
      expect(block).toMatch(/:key="scope\.community_id"|:key="option\.key"/);
    }
  });

  it("切换后各页重载自己的数据", () => {
    for (const rel of ["src/pages/building/index.vue", "src/pages/parking/layout/index.vue"]) {
      const page = read(rel);
      expect(page).toMatch(/async function chooseCommunity\(scope/);
      expect(page).toMatch(/await switchCommunity\(scope\)/);
    }
    const shop = read("src/pages/shop/index.vue");
    expect(shop).toMatch(/onCommunitySwitched/);
    expect(shop).toMatch(/loadShopMetrics\(\)/);
  });

  it("切到新建的空小区时有创建引导而不是空白", () => {
    const page = read("src/pages/building/index.vue");
    expect(page).toMatch(/building-empty-hint/);
    expect(page).toMatch(/当前小区还没有楼栋/);
    expect(page).toMatch(/status === 'empty' && scopeStore\.hasPermission\('building\.write'\) && buildings\.length === 0/);
  });
});
