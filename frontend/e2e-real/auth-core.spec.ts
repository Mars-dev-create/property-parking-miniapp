import { expect, test, type Page } from "@playwright/test";

const apiPrefix = "http://127.0.0.1:8000/api/v1";

async function agreeToPolicies(page: Page) {
  await page.locator("uni-checkbox .uni-checkbox-input").click();
}

async function selectPersona(page: Page, label: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await page.locator(".development-login uni-picker").click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: label })
    .click();
  await page.setViewportSize(originalViewport);
}

async function openLogin(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
}

test("owner_pro 使用真实会话进入锦云府、刷新恢复并安全退出", async ({ page }) => {
  const requests: string[] = [];
  page.on("request", (request) => {
    if (request.url().startsWith(apiPrefix)) requests.push(request.url());
  });

  await openLogin(page);
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();

  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await expect(page.getByText("锦云府（演示）", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: "锦云府（演示）" }).click();

  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("锦云府（演示）", { exact: true }).first()).toBeVisible();
  const summary = page.locator(".building-summary");
  await expect(summary).toContainText("已载入楼栋");
  await expect(summary.locator(".building-summary__value").first()).toHaveText("2");

  await page.reload();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("锦云府（演示）", { exact: true }).first()).toBeVisible();

  await page.goto("/#/pages/profile/index");
  await page.getByTestId("profile-scope-selector").click();
  await page.locator(".scope-row", { hasText: "江畔里（演示）" }).click();
  await expect(page.getByText("江畔里（演示）", { exact: true }).first()).toBeVisible();
  await expect(page.locator(".building-summary").locator(".building-summary__value").first()).toHaveText("1");

  await page.goto("/#/pages/profile/index");
  await expect(page.getByText("退出登录", { exact: true })).toBeVisible();
  await page.getByTestId("profile-logout").click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(page.getByText("进入工作空间", { exact: true })).toBeVisible();

  expect(requests.some((url) => url.endsWith("/auth/wechat/login"))).toBe(true);
  expect(requests.some((url) => url.endsWith("/auth/session/scopes"))).toBe(true);
  expect(requests.some((url) => url.endsWith("/auth/session/scope"))).toBe(true);
  expect(requests.some((url) => url.endsWith("/auth/refresh"))).toBe(true);
  expect(requests.some((url) => url.endsWith("/auth/logout"))).toBe(true);
  expect(requests.some((url) => new URL(url).pathname.endsWith("/buildings"))).toBe(true);
});

for (const scenario of [
  { label: "负责人（基础版）", community: "安和家园（基础版演示）" },
  { label: "101 室业主", community: "锦云府（演示）" },
] as const) {
  test(`${scenario.label} 可获得真实可用作用域`, async ({ page }) => {
    await openLogin(page);
    await selectPersona(page, scenario.label);
    await agreeToPolicies(page);
    await page.getByText("以该身份登录", { exact: true }).click();
    await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
    await expect(page.getByText(scenario.community, { exact: true })).toBeVisible();
  });
}

test("已停用成员由真实登录接口拒绝", async ({ page }) => {
  const loginResponse = page.waitForResponse(
    (response) =>
      response.url() === `${apiPrefix}/auth/wechat/login` && response.request().method() === "POST",
  );
  await openLogin(page);
  await selectPersona(page, "已停用成员");
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
  expect((await loginResponse).status()).toBe(403);
  await expect(page.locator(".capability-notice").getByText("账号当前不可登录", { exact: true })).toBeVisible();
});
