import { expect, test, type Locator, type Page } from "@playwright/test";

async function selectPickerOption(
  page: Page,
  picker: Locator,
  optionLabel: string,
) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({
    width: 844,
    height: Math.max(originalViewport.height, 600),
  });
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
    await selectPickerOption(
      page,
      page.locator(".development-login uni-picker"),
      persona,
    );
  }
  await page.locator("uni-checkbox .uni-checkbox-input").click();
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: community }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
}

async function openStatistics(page: Page) {
  const response = page.waitForResponse(
    (candidate) =>
      candidate.url().includes("/statistics/dashboard") &&
      candidate.request().method() === "GET",
  );
  await page.goto("/#/pages/statistics/index");
  expect((await response).status()).toBe(200);
  await expect(page.getByTestId("statistics-overview")).toBeVisible();
}

test("专业版负责人查看统计概览、筛选并完成三类下钻", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openStatistics(page);

  const overview = page.getByTestId("statistics-overview");
  for (const code of [
    "total_rooms",
    "room_usage",
    "collection_rate",
    "overdue_outstanding",
  ]) {
    await expect(overview.getByTestId(`statistics-overview-${code}`)).toBeVisible();
  }
  for (const removedSection of [
    "statistics-attention",
    "statistics-summary",
    "statistics-occupancy",
    "statistics-asset-trends",
    "statistics-arrears",
  ]) {
    await expect(page.getByTestId(removedSection)).toHaveCount(0);
  }
  const paymentSection = page.getByTestId("statistics-payment-status");
  await expect(paymentSection).toBeVisible();
  await expect(page.getByTestId("statistics-payment-chart")).toBeVisible();
  await expect(paymentSection.locator(".payment-bar")).toHaveCount(0);
  await expect(paymentSection.locator(".dense-row")).toHaveCount(0);
  await expect(page.getByText(/^更新于 /)).toHaveCount(0);
  await expect(page.getByTestId("statistics-trends")).toContainText("费用趋势");
  await expect(page.getByTestId("statistics-trends")).toContainText("1月");
  await expect(page.getByTestId("statistics-trends")).toContainText("12月");
  await expect(page.getByTestId("statistics-trends")).toContainText("应收");
  await expect(page.getByTestId("statistics-trends")).toContainText("实收");
  await expect(page.getByTestId("statistics-trends")).toContainText("待收");

  await page.getByTestId("statistics-open-filters").click();
  const filters = page.locator(".filter-drawer");
  await selectPickerOption(
    page,
    filters.locator(".app-select", { hasText: "楼栋范围" }).locator("uni-picker"),
    "1号楼",
  );
  const filteredResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/statistics/dashboard") &&
      response.url().includes("building_id=") &&
      response.request().method() === "GET",
  );
  await page.getByTestId("statistics-apply-filters").click();
  expect((await filteredResponse).status()).toBe(200);
  await expect(page.getByTestId("statistics-overview-room_usage")).toBeVisible();

  await page.getByTestId("statistics-overview-total_rooms").click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
  await expect(page.locator(".building-row", { hasText: "1号楼" })).toBeVisible();
  await expect(page.locator(".building-row", { hasText: "2号楼" })).toHaveCount(0);

  await page.goto("/#/pages/statistics/index");
  await expect(page.getByTestId("statistics-overview")).toBeVisible();
  await page.getByTestId("statistics-overview-room_usage").click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();

  await page.goto("/#/pages/statistics/index");
  await expect(page.getByTestId("statistics-overview")).toBeVisible();
  await page.getByTestId("statistics-open-filters").click();
  await page.getByText("恢复默认", { exact: true }).click();
  await expect(page.getByTestId("statistics-overview-overdue_outstanding")).not.toContainText(
    "统计投影已更新",
  );
  await page.getByTestId("statistics-overview-overdue_outstanding").click();
  await expect(page.getByText("物业费逾期户号", { exact: true })).toBeVisible();
});

test("基础版统计页隐藏已移除统计区块并保留概览", async ({ page }) => {
  await loginAs(page, "负责人（基础版）", "安和家园（基础版演示）");
  await openStatistics(page);
  await expect(page.getByTestId("statistics-overview")).toBeVisible();
  await expect(page.getByTestId("statistics-overview-collection_rate")).toBeVisible();
  for (const removedSection of [
    "statistics-attention",
    "statistics-summary",
    "statistics-occupancy",
    "statistics-asset-trends",
    "statistics-arrears",
  ]) {
    await expect(page.getByTestId(removedSection)).toHaveCount(0);
  }
});

test("统计页冷重载会先恢复会话再读取 Dashboard", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openStatistics(page);

  const refreshResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/auth/refresh") &&
      response.request().method() === "POST",
  );
  const dashboardResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/statistics/dashboard") &&
      response.request().method() === "GET",
  );
  await page.reload();

  expect((await refreshResponse).status()).toBe(200);
  expect((await dashboardResponse).status()).toBe(200);
  await expect(page.getByTestId("statistics-loading")).toHaveCount(0);
  await expect(page.getByTestId("statistics-overview")).toBeVisible();
});

test("快速连续应用筛选会取消前一个 Dashboard 请求", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openStatistics(page);

  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Network.enable");
  const dashboardRequestIds = new Set<string>();
  cdp.on("Network.requestWillBeSent", (event) => {
    if (event.request.url.includes("/statistics/dashboard")) {
      dashboardRequestIds.add(event.requestId);
    }
  });
  let markDashboardCancelled: () => void = () => undefined;
  const dashboardCancelled = new Promise<void>((resolve) => {
    markDashboardCancelled = resolve;
  });
  cdp.on("Network.loadingFailed", (event) => {
    if (
      dashboardRequestIds.has(event.requestId) &&
      (event.canceled || event.errorText.includes("ERR_ABORTED"))
    ) {
      markDashboardCancelled();
    }
  });

  let requestCount = 0;
  let releaseFirst: () => void = () => undefined;
  let markFirstPaused: () => void = () => undefined;
  const firstPaused = new Promise<void>((resolve) => {
    markFirstPaused = resolve;
  });
  const firstRelease = new Promise<void>((resolve) => {
    releaseFirst = resolve;
  });
  await page.route("**/api/v1/statistics/dashboard?**", async (route) => {
    requestCount += 1;
    if (requestCount === 1) {
      markFirstPaused();
      await firstRelease;
      try {
        await route.continue();
      } catch {}
      return;
    }
    releaseFirst();
    await route.continue();
  });

  await page.getByTestId("statistics-open-filters").click();
  let filters = page.locator(".filter-drawer");
  await selectPickerOption(
    page,
    filters.locator(".app-select", { hasText: "楼栋范围" }).locator("uni-picker"),
    "1号楼",
  );
  await page.getByTestId("statistics-apply-filters").click();
  await firstPaused;

  await page.getByTestId("statistics-open-filters").click();
  filters = page.locator(".filter-drawer");
  await selectPickerOption(
    page,
    filters.locator(".app-select", { hasText: "楼栋范围" }).locator("uni-picker"),
    "2号楼",
  );
  const secondResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/statistics/dashboard") &&
      response.url().includes("building_id=") &&
      response.request().method() === "GET",
  );
  await page.getByTestId("statistics-apply-filters").click();

  expect((await secondResponse).status()).toBe(200);
  await expect(page.getByText(/\d{4} 年 \/ 2号楼 \/ 全部业务/)).toBeVisible();
  await expect.poll(() => requestCount).toBe(2);
  await dashboardCancelled;
  await cdp.detach();
});

test("统计页五档视口无页面级横向溢出", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openStatistics(page);
  for (const viewport of [
    { width: 320, height: 740 },
    { width: 375, height: 812 },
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
