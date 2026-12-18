import { expect, test, type Page } from "@playwright/test";

const BASE = "http://localhost:5173";

async function agreeToPolicies(page: Page) {
  await page.locator("uni-checkbox .uni-checkbox-input").click();
}

async function loginAs(page: Page, community: string) {
  await page.goto(`${BASE}/#/pages/auth/login/index`);
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible({ timeout: 15000 });
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
  await page.waitForTimeout(1500);
  const gate = page.getByText("选择当前工作小区", { exact: true });
  if (await gate.isVisible().catch(() => false)) {
    await page.locator(".scope-row", { hasText: community }).click();
  }
  await page.waitForTimeout(1500);
  const chip = page.locator(".community-chip", { hasText: community }).first();
  const active = page.locator(".community-chip--active").first();
  if (await chip.isVisible().catch(() => false)) {
    const t = await active.innerText().catch(() => "");
    if (!t.includes(community)) {
      await chip.click();
      await page.waitForTimeout(1500);
    }
  }
}

async function openShopDetail(page: Page): Promise<boolean> {
  await page.goto(`${BASE}/#/pages/shop/index`);
  await page.waitForTimeout(2000);
  const card = page.locator(".shop-card").first();
  if (!(await card.isVisible().catch(() => false))) return false;
  await card.click();
  await page.waitForTimeout(1500);
  return true;
}

async function openRow(page: Page, rowTestId: string): Promise<void> {
  const row = page.locator(`[data-testid="${rowTestId}"]`).first();
  await row.click();
  await page.waitForTimeout(2500);
}

// 按指令验收：商铺「水电」从弹层跳独立页，带期间切换与汇总条。
test("商铺水电独立页：跳转 + 切换器 + 汇总条", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await loginAs(page, "锦云府（演示）");
  expect(await openShopDetail(page)).toBeTruthy();
  await openRow(page, "shop-card-toggle-utility");
  expect(page.url()).toContain("/pages/shop-extra/utility/index");
  await expect(page.locator("[data-testid=period-picker]").first()).toBeVisible();
  await expect(page.locator("[data-testid=utility-summary]").first()).toBeVisible();
});

// 按指令验收：商铺「商铺费」从弹层跳独立页，带期间切换与汇总条。
test("商铺费独立页：跳转 + 切换器 + 汇总条", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await loginAs(page, "锦云府（演示）");
  expect(await openShopDetail(page)).toBeTruthy();
  await openRow(page, "shop-card-toggle-fee");
  expect(page.url()).toContain("/pages/shop-extra/fee/index");
  await expect(page.locator("[data-testid=period-picker]").first()).toBeVisible();
  await expect(page.locator("[data-testid=fee-summary]").first()).toBeVisible();
});