import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

const OUT = path.resolve("../harness/evidence/runs/20260920-落地自查");

async function enterDevelopmentPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

async function openHashRoute(page: Page, route: string) {
  await page.evaluate((nextRoute) => {
    window.location.hash = `#/${nextRoute}`;
  }, route);
}

test("P0 统计首页落地证据：概览/明细 双视口（功能预览）", async ({ page }) => {
  await enterDevelopmentPreview(page);

  for (const vp of [
    { width: 390, height: 844, tag: "m390" },
    { width: 1280, height: 900, tag: "d1280" },
  ]) {
    await page.setViewportSize(vp);
    await openHashRoute(page, "pages/statistics/index");
    await expect(page.getByText("统计范围", { exact: true })).toBeVisible();
    await expect(page.getByText("收缴率", { exact: true })).toBeVisible();
    // P0 结构断言：分段切换 / 模块常显 / 快捷胶囊 / 堆叠条
    await expect(page.getByTestId("statistics-view-switch")).toBeVisible();
    await expect(page.locator(".statistics-modules .module-entry")).toHaveCount(4);
    await expect(page.getByTestId("statistics-residence-stack")).toBeVisible();
    await expect(page.getByTestId("statistics-quick-features")).toHaveText("居住特征");
    await expect(page.locator(".quick-actions .pill-action")).toHaveCount(4);
    await page.waitForTimeout(400);
    await page.screenshot({ path: path.join(OUT, `p0-stats-overview-${vp.tag}.png`), fullPage: true, animations: "disabled" });
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await openHashRoute(page, "pages/statistics/index");
  await expect(page.getByText("统计范围", { exact: true })).toBeVisible();
  await page.getByText("明细", { exact: true }).click();
  await expect(page.getByTestId("statistics-detail-rooms").getByText("欠费明细", { exact: true })).toBeVisible();
  await expect(page.getByText("居住备注搜索", { exact: true })).toBeVisible();
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(OUT, "p0-stats-detail-m390.png"), fullPage: true, animations: "disabled" });
});