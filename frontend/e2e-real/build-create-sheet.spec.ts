import { expect, test, type Page } from "@playwright/test";

const apiPrefix = "http://127.0.0.1:8000/api/v1";

async function agreeToPolicies(page: Page) {
  await page.locator("uni-checkbox .uni-checkbox-input").click();
}

async function selectPickerOption(page: Page, picker: string, optionLabel: string) {
  await page.locator(picker).click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: optionLabel })
    .click();
}

async function loginAs(page: Page, persona: string, community: string) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  if (persona !== "负责人（专业版）") {
    await selectPickerOption(page, ".development-login uni-picker", persona);
  }
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
  const scopeGate = page.getByText("选择当前工作小区", { exact: true });
  if (await scopeGate.isVisible().catch(() => false)) {
    await page.locator(".scope-row", { hasText: community }).click();
  }
  await expect(page.getByText(community, { exact: true }).first()).toBeVisible();
}

test("新建楼栋弹层内容可滚动、保存按钮可达", async ({ page }) => {
  test.setTimeout(90_000);
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await page.goto("/#/pages/building/index");
  await page.getByTestId("open-building-create").waitFor({ timeout: 15_000 });
  await page.getByTestId("open-building-create").click();

  const scroller = page
    .locator(".building-create-sheet uni-scroll-view .uni-scroll-view")
    .last();
  await expect(scroller).toBeVisible();
  const overflow = await scroller.evaluate((element) => {
    const el = element as HTMLElement;
    return el.scrollHeight - el.clientHeight;
  });
  expect(overflow).toBeGreaterThan(0);
  await scroller.evaluate((element) => {
    (element as HTMLElement).scrollTop = (element as HTMLElement).scrollHeight;
  });
  await page.waitForTimeout(200);
  const scrolled = await scroller.evaluate(
    (element) => (element as HTMLElement).scrollTop,
  );
  expect(scrolled).toBeGreaterThan(0);
  await expect(
    page.locator(".building-create-sheet__footer").getByText("保存", { exact: true }),
  ).toBeVisible();
  await page.locator(".building-create-sheet__close").click();
  await expect(page.getByTestId("open-building-create")).toBeVisible();
});