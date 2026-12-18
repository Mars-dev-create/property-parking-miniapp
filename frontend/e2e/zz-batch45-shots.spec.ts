import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

const OUT = path.resolve("../harness/evidence/runs/20260920-ui-batch45");

test("batch45 statistics and parking dual viewport", async ({ page }) => {
  for (const vp of [
    { width: 390, height: 844, tag: "m390" },
    { width: 1280, height: 900, tag: "d1280" },
  ]) {
    await page.setViewportSize(vp);
    await page.goto("/#/pages/auth/login/index");
    await page.getByText("进入功能预览", { exact: true }).click();
    await expect(page.getByTestId("community-workbench")).toBeVisible();
    await page.evaluate(() => { window.location.hash = "#/pages/statistics/index"; });
    await expect(page.getByText("统计范围", { exact: true })).toBeVisible();
    await page.waitForTimeout(500);
    await page.screenshot({ path: path.join(OUT, `statistics-home-${vp.tag}.png`), animations: "disabled" });
  }
});