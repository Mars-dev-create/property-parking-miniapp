import { expect, test, type Page } from "@playwright/test";

/**
 * 页面巡检：用应用自带的「功能预览」进入各页面，量真实渲染结果。
 * 只报告，不断言，用来定位需要优化的页面。
 */
const routes = [
  "pages/building/index",
  "pages/shop/index",
  "pages/parking/index",
  "pages/statistics/index",
  "pages/statistics/arrears/index",
  "pages/statistics/rooms/index",
  "pages/statistics/trend/index",
  "pages/statistics/room-features/index",
  "pages/profile/index",
  "pages/profile/account/index",
  "pages/profile/settings/index",
  "pages/profile/notifications/index",
  "pages/profile/groups/index",
  "pages/profile/members/index",
  "pages/profile/subscription/index",
  "pages/profile/permissions/index",
  "pages/profile/roles/index",
  "pages/profile/audit/index",
  "pages/profile/import/index",
  "pages/onboarding/scopes/index",
  "pages/building-extra/room/index",
  "pages/building-extra/room-fee/index",
  "pages/building-extra/room-resident/index",
  "pages/building-extra/room-utility/index",
  "pages/shop-extra/fee/index",
  "pages/parking-extra/detail/index",
  "pages/parking/layout/index",
  "pages/community-extra/profile/index",
];

type Finding = {
  route: string;
  overflow: number;
  smallTargets: string[];
  duplicates: string[];
  overflowNodes: string[];
};

async function audit(page: Page, route: string): Promise<Finding> {
  return page.evaluate((current) => {
    const describe = (node: Element) => {
      const cls = (node.getAttribute("class") ?? "").split(" ").slice(0, 2).join(".");
      const text = (node.textContent ?? "").replace(/\s+/g, " ").trim().slice(0, 18);
      return `${node.tagName.toLowerCase()}${cls ? "." + cls : ""}${text ? ` "${text}"` : ""}`;
    };

    const overflow =
      document.documentElement.scrollWidth - document.documentElement.clientWidth;

    const smallTargets: string[] = [];
    for (const node of Array.from(
      document.querySelectorAll("uni-button, button, [role='button'], uni-input, input"),
    )) {
      const rect = node.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) continue;
      if (rect.height < 44) {
        smallTargets.push(`${describe(node)} ${Math.round(rect.width)}x${Math.round(rect.height)}`);
      }
    }

    const overflowNodes: string[] = [];
    for (const node of Array.from(document.querySelectorAll("uni-view, uni-text"))) {
      if (node.scrollWidth - node.clientWidth <= 2 || node.clientWidth <= 0) continue;
      const style = getComputedStyle(node);
      if (style.overflowX !== "visible" || style.whiteSpace === "nowrap") continue;
      // 通栏头部用负边距贴边（负边距在子元素上）、横向滚动轨道都在 scroll-view 里，都是故意的
      const negativeMargin = (el: Element) => {
        const own = getComputedStyle(el);
        return parseFloat(own.marginLeft) < 0 || parseFloat(own.marginRight) < 0;
      };
      const bleeds = [node, ...Array.from(node.querySelectorAll("*")).slice(0, 40)].some(
        negativeMargin,
      );
      const inScrollView = node.closest("uni-scroll-view, .scroll-view") !== null;
      if (bleeds || inScrollView) continue;
      overflowNodes.push(`${describe(node)} ${node.scrollWidth}>${node.clientWidth}`);
    }

    // 同一张卡片里出现两遍完全相同的可见文案，多半是重复字段
    const duplicates: string[] = [];
    for (const card of Array.from(document.querySelectorAll("uni-view"))) {
      const leaves = Array.from(card.querySelectorAll("uni-text")).filter(
        (node) => node.children.length === 0,
      );
      if (leaves.length < 2 || leaves.length > 12) continue;
      const seen = new Map<string, number>();
      for (const leaf of leaves) {
        const text = (leaf.textContent ?? "").replace(/\s+/g, " ").trim();
        if (text.length < 2) continue;
        seen.set(text, (seen.get(text) ?? 0) + 1);
      }
      for (const [text, count] of seen) {
        if (count > 1) duplicates.push(`${describe(card)} 重复「${text}」x${count}`);
      }
    }

    return {
      route: current,
      overflow,
      smallTargets: [...new Set(smallTargets)].slice(0, 8),
      duplicates: [...new Set(duplicates)].slice(0, 6),
      overflowNodes: [...new Set(overflowNodes)].slice(0, 8),
    };
  }, route);
}

test("页面巡检：触控尺寸、横向溢出与重复文案", async ({ page }) => {
  // 巡检同时捕获运行时报错：页面渲染抛错往往表现为「某些内容没出来」，只看布局看不出来
  const runtimeErrors: string[] = [];
  page.on("pageerror", (error) => runtimeErrors.push(`${error.name}: ${error.message}`));
  page.on("console", (message) => {
    if (message.type() !== "error") return;
    const text = message.text();
    // 环境噪音：本机若有后端在 8000 响应但没开 CORS，会刷屏，那不是我们的 JS 错误
    if (text.includes("Failed to load resource")) return;
    if (text.includes("blocked by CORS policy")) return;
    runtimeErrors.push(text);
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/auth/login/index");
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();

  const findings: Finding[] = [];
  for (const route of routes) {
    await page.evaluate((target) => {
      window.location.hash = `#/${target}`;
    }, route);
    await page.waitForTimeout(900);
    findings.push(await audit(page, route));
  }

  const failures: string[] = [];
  for (const item of findings) {
    if (item.smallTargets.length) failures.push(`${item.route} 触控目标过小：${item.smallTargets.join(" / ")}`);
    if (item.overflow > 1) failures.push(`${item.route} 页面横向溢出 ${item.overflow}px`);
    if (item.overflowNodes.length) failures.push(`${item.route} 内容溢出：${item.overflowNodes.join(" / ")}`);
    if (item.duplicates.length) failures.push(`${item.route} 疑似重复字段：${item.duplicates.join(" / ")}`);
  }

  for (const item of findings) {
    const flags: string[] = [];
    if (item.overflow > 1) flags.push(`溢出${item.overflow}px`);
    if (item.smallTargets.length) flags.push(`小目标${item.smallTargets.length}`);
    if (item.duplicates.length) flags.push(`重复${item.duplicates.length}`);
    if (item.overflowNodes.length) flags.push(`内容溢出${item.overflowNodes.length}`);
    console.log(`AUDIT ${flags.length ? "!" : " "} ${item.route} :: ${flags.join(" ") || "ok"}`);
    for (const line of item.smallTargets) console.log(`    small  ${line}`);
    for (const line of item.duplicates) console.log(`    dup    ${line}`);
    for (const line of item.overflowNodes) console.log(`    oflow  ${line}`);
  }

  expect(failures, failures.join(" | ")).toEqual([]);
  expect(runtimeErrors, runtimeErrors.join(" | ")).toEqual([]);
});
