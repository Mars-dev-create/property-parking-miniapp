import { describe, expect, it } from "vitest";

import pagesJson from "@/pages.json?raw";
import pullDownComposable from "@/composables/usePullDownRefresh.ts?raw";
import buildingPage from "@/pages/building/index.vue?raw";
import shopPage from "@/pages/shop/index.vue?raw";
import parkingPage from "@/pages/parking/index.vue?raw";
import parkingWorkspace from "@/pages/parking/layout/index.vue?raw";
import statisticsPage from "@/pages/statistics/index.vue?raw";
import profilePage from "@/pages/profile/index.vue?raw";
import roomFeePage from "@/pages/building-extra/room-fee/index.vue?raw";
import roomUtilityPage from "@/pages/building-extra/room-utility/index.vue?raw";
import shopFeePage from "@/pages/shop-extra/fee/index.vue?raw";
import shopUtilityPage from "@/pages/shop-extra/utility/index.vue?raw";

/** 页面注册表里，某个 path 的配置块原文（到下一个 path 为止）。 */
function pageBlock(path: string): string {
  const blocks = pagesJson.split('"path":');
  const hit = blocks.find((block) => block.trimStart().startsWith(`"${path}"`));
  return hit ?? "";
}

const pullDownPages = [
  "pages/building/index",
  "pages/shop/index",
  "fee/index",
  "utility/index",
  "pages/parking/index",
  "pages/statistics/index",
  "pages/profile/index",
  "room-fee/index",
  "room-utility/index",
];

describe("下拉刷新", () => {
  it("九处页面在 pages.json 里都开了 enablePullDownRefresh", () => {
    const missing = pullDownPages.filter((path) => !pageBlock(path).includes('"enablePullDownRefresh": true'));
    expect(missing).toEqual([]);
  });

  it("下拉刷新指示器用深色，落在暖色底上看得见", () => {
    const wrong = pullDownPages.filter((path) => !pageBlock(path).includes('"backgroundTextStyle": "dark"'));
    expect(wrong).toEqual([]);
  });

  it("每个页面都挂了 usePullDownRefresh", () => {
    const wired = [buildingPage, shopPage, parkingPage, statisticsPage, profilePage, roomFeePage, roomUtilityPage, shopFeePage, shopUtilityPage];
    const unwired = wired.filter((source) => !source.includes("usePullDownRefresh("));
    expect(unwired).toEqual([]);
  });

  it("刷新结束一定收起指示器，失败的刷新也不会一直转", () => {
    expect(pullDownComposable).toContain("onPullDownRefresh");
    expect(pullDownComposable).toContain("uni.stopPullDownRefresh()");
    expect(pullDownComposable).toMatch(/finally\s*\{[\s\S]*stopPullDownRefresh/);
  });

  it("车位页刷新走真加载，不被 initialize 的已初始化短路吞掉", () => {
    expect(parkingWorkspace).toContain("defineExpose({ refresh })");
    expect(parkingWorkspace).toMatch(/async function refresh\(\)/);
    expect(parkingPage).toMatch(/usePullDownRefresh\(\(\)\s*=>\s*workspace\.value\?\.refresh\(\)\)/);
  });

  it("总览页刷新与 onShow 共用同一条重载路径", () => {
    expect(buildingPage).toMatch(/function reloadBuildingPage\(\)/);
    expect(buildingPage).toMatch(/onShow\(\(\) => \{\s*void reloadBuildingPage\(\);/);
    expect(shopPage).toMatch(/function reloadShopPage\(\)/);
    expect(shopPage).toMatch(/onShow\(\(\) => \{\s*void reloadShopPage\(\);/);
  });
});
