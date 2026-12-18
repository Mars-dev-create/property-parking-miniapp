import { expect, test, type Page } from "@playwright/test";

import manifestData from "../../backend/.data/h5-demo-manifest.json";

type H5DemoManifest = {
  buildings: {
    "jinyun-b2": { id: string };
  };
};

const fixtureDir = "../backend/.data/h5-e2e-fixtures";
const manifest = manifestData as H5DemoManifest;

async function agreeToPolicies(page: Page) {
  await page.locator("uni-checkbox .uni-checkbox-input").click();
}

async function loginOwner(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: "锦云府（演示）" }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
}

async function uploadWorkbook(page: Page, relativePath: string) {
  const chooser = page.waitForEvent("filechooser");
  await page.getByText(/选择文件|重新选择/, { exact: true }).click();
  await (await chooser).setFiles(`${fixtureDir}/${relativePath}`);
  await page.getByText("上传并预检", { exact: true }).click();
}

test("规则模板、逐户模板和错误报告通过真实导入接口", async ({ page }) => {
  await loginOwner(page);
  await page.goto("/#/pages/profile/import/index");

  await uploadWorkbook(page, "invalid-duplicate-owner.xlsx");
  await expect(page.getByText("发现需要修正的问题", { exact: true })).toBeVisible();
  await expect(page.getByText(/同一户号只能有一位主业主/)).toBeVisible();
  const errorDownload = page.waitForResponse(
    (response) => response.url().includes("/errors") && response.request().method() === "GET",
  );
  await page.getByText("下载错误报告", { exact: true }).click();
  expect((await errorDownload).status()).toBe(200);

  await uploadWorkbook(page, "rules-valid.xlsx");
  await expect(page.locator(".import-result__title")).toHaveText("预检通过");
  const confirmResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/actions/confirm") && response.request().method() === "POST",
  );
  await page.getByText("确认导入当前小区", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  expect((await confirmResponse).status()).toBe(200);
  await expect(page.locator(".import-complete__title")).toHaveText("基础数据已导入");

  await page.getByText("继续导入", { exact: true }).click();
  await uploadWorkbook(page, "explicit-valid.xlsx");
  await expect(page.locator(".import-result__title")).toHaveText("预检通过");
  const explicitConfirmResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/actions/confirm") && response.request().method() === "POST",
  );
  await page.getByText("确认导入当前小区", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  expect((await explicitConfirmResponse).status()).toBe(200);
  await expect(page.locator(".import-complete__title")).toHaveText("基础数据已导入");
});

test("楼栋和导入页面在 320px 与横屏无横向溢出", async ({ page }) => {
  await loginOwner(page);
  for (const route of [
    "/#/pages/building-extra/create/index",
    `/#/pages/building-extra/detail/index?building_id=${manifest.buildings["jinyun-b2"].id}`,
    "/#/pages/profile/import/index",
  ]) {
    for (const viewport of [
      { width: 320, height: 740 },
      { width: 844, height: 390 },
    ]) {
      await page.setViewportSize(viewport);
      await page.goto(route);
      await page.waitForTimeout(200);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow).toBeLessThanOrEqual(1);
    }
  }
});
