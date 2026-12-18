import { expect, test, type Page } from "@playwright/test";
import path from "node:path";
import fs from "node:fs";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/shop-parking-light-theme/ui",
);
fs.mkdirSync(evidenceDirectory, { recursive: true });

async function saveEvidence(page: Page, fileName: string) {
  await page.screenshot({
    path: path.join(evidenceDirectory, fileName),
    fullPage: true,
    animations: "disabled",
  });
}

async function enterPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("进入功能预览", { exact: true })).toBeVisible();
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

// Open the shop page via the preview tab bar, then capture the light-theme list.
test("商铺首页使用楼栋浅灰蓝配色", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enterPreview(page);
  await page.evaluate(() => {
    window.location.hash = "#/pages/shop/index";
  });
  await page.waitForTimeout(800);
  await expect(page.getByText("商铺", { exact: true }).first()).toBeVisible();
  await saveEvidence(page, "01-shop-index-light-390.png");
});

// The parking layout needs a ledger + spaces; in preview it uses demo ledgers.
test("车位首页保留深色地图drawing并换浅灰蓝chrome", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enterPreview(page);
  await page.evaluate(() => {
    window.location.hash = "#/pages/parking/index";
  });
  await page.waitForTimeout(1000);
  await expect(page.getByText("车位", { exact: true }).first()).toBeVisible();
  await saveEvidence(page, "02-parking-index-light-390.png");
});
