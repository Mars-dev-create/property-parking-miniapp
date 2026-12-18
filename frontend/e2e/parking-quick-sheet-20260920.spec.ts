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
    const subscription = {
      tenantId,
      status: "active",
      planCode: "monthly",
      startsAt: now,
      expiresAt: new Date(Date.now() + 86_400_000).toISOString(),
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

test("车位快捷弹窗：面板内切换二级内容且不跳页", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enterPreview(page);
  await grantPreviewParkingEntitlement(page);
  await page.getByText("车位", { exact: true }).last().click();
  await page.waitForTimeout(1200);
  await expect(page.locator(".parking-slot").first()).toBeVisible();
  await page.locator(".parking-slot").first().click();
  await page.getByText("查看详情", { exact: true }).click();
  await expect(page.locator(".asset-hero-no")).toBeVisible();

  const hashBefore = await page.evaluate(() => window.location.hash);

  await page.getByText("车位操作", { exact: true }).click();
  const sheet = page.getByTestId("parking-quick-sheet");
  await expect(sheet).toBeVisible();
  await expect(sheet.getByText("车位使用情况", { exact: true })).toBeVisible();
  await expect(sheet.getByTestId("parking-quick-usage-owner")).toHaveText("业主自用");
  await expect(sheet.getByTestId("parking-quick-usage-tenant")).toHaveText("出租给租户");
  await expect(sheet.getByTestId("parking-quick-usage-self")).toHaveText("物业自租");
  await expect(sheet.getByTestId("parking-quick-row-owner")).toBeVisible();
  await expect(sheet.getByTestId("parking-quick-row-tenant")).toBeVisible();
  await expect(sheet.getByTestId("parking-quick-row-vehicle")).toBeVisible();
  await expect(sheet.getByTestId("parking-quick-fee")).toContainText("车位管理费");

  // 使用情况切换后费用名称变「租金」，路由无变化（保存链路在用例尾部单独断言）
  await sheet.getByTestId("parking-quick-usage-tenant").dispatchEvent("click");
  await expect(sheet.getByTestId("parking-quick-fee")).toContainText("租金");
  await expect(sheet.getByTestId("parking-quick-fee")).not.toContainText("车位管理费");
  expect(await page.evaluate(() => window.location.hash)).toBe(hashBefore);

  // 二级内容：新增租户同面板切换，不跳页
  await sheet.getByTestId("parking-quick-row-tenant").dispatchEvent("click");
  await expect(sheet.getByText("新增租户", { exact: true }).first()).toBeVisible();
  await expect(sheet.getByTestId("parking-quick-subject-save")).toBeVisible();
  expect(await page.evaluate(() => window.location.hash)).toBe(hashBefore);

  // 返回主面板，再进新增车辆
  await sheet.getByTestId("parking-quick-back").dispatchEvent("click");
  await expect(sheet.getByText("车位使用情况", { exact: true })).toBeVisible();
  await sheet.getByTestId("parking-quick-row-vehicle").dispatchEvent("click");
  await expect(sheet.getByText("新增车辆", { exact: true }).first()).toBeVisible();
  await expect(sheet.getByTestId("parking-quick-vehicle-save")).toBeVisible();
  expect(await page.evaluate(() => window.location.hash)).toBe(hashBefore);

  // 关闭弹窗，回到详情页
  await sheet.getByTestId("parking-quick-close").dispatchEvent("click");
  await expect(sheet).toHaveCount(0);
  expect(await page.evaluate(() => window.location.hash)).toBe(hashBefore);

  // 使用情况保存链路：切「物业自租」→ 保存 → 面板关闭不跳页
  await page.route("http://127.0.0.1:8000/api/v1/parking-ledgers/**/spaces/**", async (route) => {
    console.log("[route]", route.request().method(), route.request().url());
    if (route.request().method() === "PATCH" || route.request().method() === "POST") {
      const body = route.request().postDataJSON();
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            space_id: "demo-space",
            space_type: "normal",
            charging_enabled: false,
            mechanical_level: null,
            usage_type: body?.usage_type ?? null,
            status: "active",
            version: (body?.version ?? 1) + 1,
            idempotency_replayed: false,
          },
          meta: { request_id: "parking-quick-sheet" },
        }),
      });
    } else {
      await route.continue();
    }
  });
  await page.getByText("车位操作", { exact: true }).click();
  await expect(page.getByTestId("parking-quick-sheet")).toBeVisible();
  await page.getByTestId("parking-quick-usage-self").dispatchEvent("click");
  await page.getByTestId("parking-quick-save").click();
  await expect(page.getByTestId("parking-quick-sheet")).toHaveCount(0);
  expect(await page.evaluate(() => window.location.hash)).toBe(hashBefore);
});