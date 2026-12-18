import { expect, test, type Locator, type Page } from "@playwright/test";

import manifestData from "../../backend/.data/h5-demo-manifest.json";

type H5DemoManifest = {
  rooms: Record<string, string>;
};

const manifest = manifestData as H5DemoManifest;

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

async function loginAs(page: Page, label: string) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  if (label !== "负责人（专业版）") {
    await selectPickerOption(page, page.locator(".development-login uni-picker"), label);
  }
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: "锦云府（演示）" }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
}

async function expandProfileGroup(page: Page, group: "team") {
  const container = page.getByTestId(`profile-group-${group}`);
  const heading = container.locator(".profile-section__heading");
  if ((await heading.getAttribute("aria-expanded")) !== "true") await heading.click();
}

async function createRoomUpdateAudit(page: Page) {
  const roomId = manifest.rooms["jinyun-b1-u1-f1-101"];
  await page.goto(`/#/pages/building-extra/room/index?room_id=${encodeURIComponent(roomId)}`);
  const areaField = page.locator(".room-form .app-field", { hasText: "建筑面积" }).locator("input");
  await expect(areaField).toBeVisible();
  const currentValue = await areaField.inputValue();
  const nextValue = currentValue === "88.88" ? "89.88" : "88.88";
  await areaField.fill(nextValue);
  const updateResponse = page.waitForResponse(
    (response) =>
      response.url().endsWith(`/rooms/${roomId}`) &&
      response.request().method() === "POST" &&
      response.request().headers()["x-http-method-override"] === "PATCH",
  );
  await page.getByText("保存户号资料", { exact: true }).click();
  expect((await updateResponse).status()).toBe(200);
  await expect(areaField).toHaveValue(nextValue);
  return { currentValue, nextValue };
}

test("负责人可查询、展开和筛选真实操作记录", async ({ page }) => {
  test.setTimeout(120_000);
  await loginAs(page, "负责人（专业版）");
  const { currentValue, nextValue } = await createRoomUpdateAudit(page);

  await page.goto("/#/pages/profile/index");
  await expandProfileGroup(page, "team");
  const auditNavigation = page.locator("uni-button.profile-row", { hasText: "操作记录" });
  await expect(auditNavigation).toContainText("审计查询");
  await auditNavigation.click();
  await expect(page.getByText("操作记录", { exact: true }).first()).toBeVisible();

  const entry = page.locator(".audit-entry", { hasText: "编辑户号资料" }).first();
  await expect(entry).toContainText("成功");
  await expect(entry).toContainText("负责人（专业版）");
  await expect(entry).toContainText("户号");
  await entry.locator("uni-button.audit-entry__button").click();

  const detail = entry.locator(".audit-detail");
  await expect(detail).toContainText("修改户号业务属性");
  await expect(detail).toContainText("请求编号");
  await expect(detail).toContainText("version");
  await expect(detail).toContainText(nextValue);
  if (currentValue) await expect(detail).toContainText(currentValue);

  await page.locator("uni-button.app-button", { hasText: /^筛选$/ }).click();
  const filters = page.locator(".audit-filters");
  await selectPickerOption(
    page,
    filters.locator(".app-select", { hasText: "操作动作" }).locator("uni-picker"),
    "编辑户号资料",
  );
  const filteredResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/audit-logs?") &&
      response.url().includes("action=room.update") &&
      response.request().method() === "GET",
  );
  await filters.locator("uni-button.app-button", { hasText: "应用筛选" }).click();
  expect((await filteredResponse).status()).toBe(200);
  await expect(page.locator(".audit-entry")).toHaveCount(1);
  await expect(page.locator(".audit-entry").first()).toContainText("编辑户号资料");

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
  ]) {
    await page.setViewportSize(viewport);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }
});

test("楼栋文员直接访问操作记录时由服务端拒绝", async ({ page }) => {
  await loginAs(page, "楼栋文员");
  const auditResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/audit-logs") && response.request().method() === "GET",
  );
  await page.goto("/#/pages/profile/audit/index");
  expect((await auditResponse).status()).toBe(403);
  await expect(page.getByText("无权查看操作记录", { exact: true })).toBeVisible();
  await expect(page.getByText("当前角色没有操作记录查看权限", { exact: true })).toBeVisible();
});
