import { expect, test, type Locator, type Page } from "@playwright/test";

async function selectPickerOption(page: Page, picker: Locator, optionLabel: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: new RegExp(`^${optionLabel}$`) })
    .click();
  await page.setViewportSize(originalViewport);
}

async function loginAs(page: Page, persona: string, community: string) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  if (persona !== "负责人（专业版）") {
    await selectPickerOption(page, page.locator(".development-login uni-picker"), persona);
  }
  await page.locator("uni-checkbox .uni-checkbox-input").click();
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: community }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
}

async function openExports(page: Page) {
  const catalog = page.waitForResponse(
    (response) =>
      response.url().includes("/exports/catalog") && response.request().method() === "GET",
  );
  const jobs = page.waitForResponse(
    (response) =>
      response.url().includes("/exports?page_size=") && response.request().method() === "GET",
  );
  await page.goto("/#/pages/statistics/index");
  expect((await catalog).status()).toBe(200);
  expect((await jobs).status()).toBe(200);
  await expect(page.getByTestId("export-center")).toBeVisible();
}

test("专业版负责人创建异步导出并由 worker 生成可下载文件", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openExports(page);
  await page.getByTestId("create-export-toggle").click();
  await expect(page.getByTestId("export-create-panel")).toContainText("业主名册");
  await expect(page.getByTestId("export-create-panel")).toContainText("Excel（推荐）");

  const created = page.waitForResponse(
    (response) => response.url().endsWith("/exports") && response.request().method() === "POST",
  );
  await page.getByTestId("submit-export").click();
  const createdResponse = await created;
  expect(createdResponse.status()).toBe(202);
  expect(createdResponse.request().postDataJSON()).toMatchObject({
    export_type: "owners",
    output_format: "xlsx",
  });
  await expect(page.getByTestId("export-job-list")).toContainText("业主名册");
  await expect(page.getByTestId("export-job-list")).toContainText("Excel");
  await expect(page.getByTestId("export-job-list")).toContainText(/排队中|生成中|可下载/);
  await expect(page.getByTestId("export-job-list")).toContainText("可下载", {
    timeout: 15_000,
  });
  await expect(page.getByRole("button", { name: "下载 Excel" })).toBeVisible();
  await expect(page.getByTestId("export-job-list")).not.toContainText("完整字段");
});

test("会计目录声明敏感字段脱敏，基础版创建由服务端拒绝", async ({
  browser,
  page,
}) => {
  await loginAs(page, "会计", "锦云府（演示）");
  await openExports(page);
  await page.getByTestId("create-export-toggle").click();
  await expect(page.getByTestId("export-create-panel")).toContainText("敏感字段脱敏");

  const nextRequest = page.waitForRequest(
    (request) =>
      request.url().startsWith("http://127.0.0.1:8000/api/v1/") &&
      Boolean(request.headers()["authorization"]),
  );
  await page.reload();
  const accountantRequest = await nextRequest;
  expect(accountantRequest.headers()["authorization"]).toBeTruthy();

  const basicContext = await browser.newContext();
  const basicPage = await basicContext.newPage();
  try {
    await loginAs(basicPage, "负责人（基础版）", "安和家园（基础版演示）");
    const basicRequestPromise = basicPage.waitForRequest(
      (request) =>
        request.url().startsWith("http://127.0.0.1:8000/api/v1/") &&
        Boolean(request.headers()["authorization"]),
    );
    await basicPage.reload();
    const basicRequest = await basicRequestPromise;
    const basicHeaders = basicRequest.headers();
    const denied = await basicPage.request.post(
      "http://127.0.0.1:8000/api/v1/exports",
      {
        headers: {
          Authorization: basicHeaders["authorization"] ?? "",
          "X-Tenant-ID": basicHeaders["x-tenant-id"] ?? "",
          "X-Community-ID": basicHeaders["x-community-id"] ?? "",
          "Idempotency-Key": crypto.randomUUID(),
        },
        data: { export_type: "owners", output_format: "xlsx" },
      },
    );
    expect(denied.status()).toBe(403);
    expect((await denied.json()).error.code).toBe("ENTITLEMENT_REQUIRED");
  } finally {
    await basicContext.close();
  }
});

test("导出中心四档视口无页面级横向溢出", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openExports(page);
  await page.getByTestId("create-export-toggle").click();
  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
    );
    expect(overflow).toBe(false);
  }
});
