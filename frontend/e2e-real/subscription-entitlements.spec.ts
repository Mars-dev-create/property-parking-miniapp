import { expect, test, type Locator, type Page } from "@playwright/test";

async function agreeToPolicies(page: Page) {
  await page.locator("uni-checkbox .uni-checkbox-input").click();
}

async function selectPickerOption(page: Page, picker: Locator, optionLabel: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: optionLabel })
    .click();
  await page.setViewportSize(originalViewport);
}

async function loginAs(page: Page, persona: string, community: string) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  if (persona !== "负责人（专业版）") {
    await selectPickerOption(page, page.locator(".development-login uni-picker"), persona);
  }
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: community }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
}

async function openSubscriptionPage(page: Page) {
  await page.goto("/#/pages/profile/index");
  await page.getByTestId("profile-action-vip").click();
  await expect(page.getByText("VIP会员", { exact: true }).first()).toBeVisible();
}

test("专业版负责人读取真实订阅快照、权益和服务端套餐目录", async ({ page }) => {
  const responses: string[] = [];
  page.on("response", (response) => {
    if (response.status() === 200) responses.push(response.url());
  });

  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openSubscriptionPage(page);

  await expect(page.locator(".vip-hero")).toContainText("专业版");
  await expect(page.locator(".vip-hero")).toContainText("服务中");
  await expect(page.locator(".vip-hero")).toContainText("可正常使用");
  for (const name of ["商铺管理", "车位管理", "数据导出", "自定义角色权限"]) {
    await expect(page.locator(".vip-row", { hasText: name })).toContainText("可使用");
  }

  const professionalPlan = page.locator(".plan-row--current");
  await expect(professionalPlan).toContainText("当前套餐");
  await expect(professionalPlan).toContainText("¥2990/年");
  await expect(page.locator(".plan-row", { hasText: "基础版" })).toContainText("¥990/年");

  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await expect(page.locator(".vip-hero")).toContainText("专业版");
  await page.screenshot({
    path: "../harness/evidence/runs/NIGHT-10/ui/01-professional-subscription-mobile-390.png",
    fullPage: true,
  });

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }

  expect(responses.some((url) => url.endsWith("/api/v1/plans"))).toBe(true);
  expect(responses.some((url) => url.endsWith("/api/v1/subscription/current"))).toBe(true);
  expect(responses.some((url) => url.endsWith("/api/v1/entitlements/current"))).toBe(true);
});

test("基础版负责人看到专业能力未包含且升级不伪造支付成功", async ({ page }) => {
  await loginAs(page, "负责人（基础版）", "安和家园（基础版演示）");
  await openSubscriptionPage(page);

  await expect(page.locator(".vip-hero")).toContainText("基础版");
  for (const name of ["商铺管理", "车位管理", "数据导出", "自定义角色权限"]) {
    await expect(page.locator(".vip-row", { hasText: name })).toContainText("未包含");
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await expect(page.locator(".vip-hero")).toContainText("基础版");
  await page.screenshot({
    path: "../harness/evidence/runs/NIGHT-10/ui/02-basic-subscription-mobile-390.png",
    fullPage: true,
  });

  const professionalPlan = page.locator(".plan-row").filter({
    has: page.getByText("专业版", { exact: true }),
  });
  await professionalPlan.click();
  await expect(page.getByText("当前版本尚未接入在线支付", { exact: false })).toBeVisible();
  await expect(page.getByText("购买成功", { exact: true })).toHaveCount(0);
});
