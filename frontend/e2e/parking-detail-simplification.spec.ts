import { expect, test, type Page } from "@playwright/test";

async function enterPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("进入功能预览", { exact: true })).toBeVisible();
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

async function grantPreviewParkingEntitlement(page: Page) {
  await page.evaluate(() => {
    const tenantId = "00000000-0000-4000-8000-000000000001";
    const now = new Date().toISOString();
    const expiresAt = new Date(Date.now() + 86_400_000).toISOString();
    const subscription = {
      tenantId,
      status: "active",
      planCode: "monthly",
      startsAt: now,
      expiresAt,
      trialGrantedAt: null,
      version: 1,
      updatedAt: now,
      source: "local_demo",
    };
    (globalThis as { uni?: { setStorageSync?: (key: string, value: string) => void } }).uni?.setStorageSync?.(
      "property-parking:subscriptions:v1",
      JSON.stringify({ schemaVersion: 1, data: { subscriptions: { [tenantId]: subscription } } }),
    );
  });
}

test("车位详情收紧且主体新增跳转独立页", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enterPreview(page);
  await grantPreviewParkingEntitlement(page);
  await page.getByText("车位", { exact: true }).last().click();
  await page.waitForTimeout(1200);
  await expect(page.locator(".parking-slot").first()).toBeVisible();

  await page.locator(".parking-slot").first().click();
  await page.getByText("查看详情", { exact: true }).click();

  await expect(page.locator(".asset-hero-no")).toBeVisible();
  // 设计稿的车位卡：副标题仍要能看出车位类型
  await expect(page.locator(".space-hero__meta")).toContainText("车位");
  await expect(page.locator(".parking-relation")).toHaveCount(0);
  await expect(page.locator(".detail-section")).toHaveCount(0);
  // 设计稿（05 空态）：没有住户时只在「住户信息」里说一次，并给一个绑定入口
  await expect(page.locator(".space-empty__title")).toContainText("尚未绑定住户");
  await expect(page.getByTestId("parking-detail-bind-subject")).toBeVisible();

  // 绑定入口跳到车位主体页；带 relation 参数时会直接打开新增业主弹窗
  await page.getByTestId("parking-detail-bind-subject").click();
  await expect(page.locator(".subject-page-hero")).toBeVisible();
  await expect(page.locator(".subject-page-hero__meta")).toContainText("主体信息");
  await expect(page.locator(".parking-relation")).toBeVisible();
  const operationSheet = page.getByTestId("parking-subject-operation-sheet");
  await expect(operationSheet).toBeVisible();
  await expect(operationSheet).toContainText("添加业主信息");
  await operationSheet.locator(".subject-operation-sheet__close").click();
  await expect(operationSheet).toHaveCount(0);

  // 补充动作三行仍可打开同一个底部弹窗
  await page.getByTestId("parking-subject-add-owner").click();
  await expect(operationSheet).toBeVisible();
  await expect(operationSheet).toContainText("添加业主信息");
  await expect(operationSheet.locator(".operation-panel")).toBeVisible();
  await expect(operationSheet).toContainText("主体类型");
  await expect(
    operationSheet.locator(".operation-grid--phone-tag input").first(),
  ).toHaveAttribute("maxlength", "11");
  await expect(operationSheet).not.toContainText("主要关系口径");

  // 返回后回到车位详情（主体的添加动作只在主体页上，不在详情页）
  await page.goBack();
  await expect(page.locator(".asset-hero-no")).toBeVisible();
  await expect(page.getByTestId("parking-subject-add-owner")).toHaveCount(0);
});
