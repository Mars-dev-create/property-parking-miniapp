import { expect, test, type Locator, type Page, type Response } from "@playwright/test";

import manifestData from "../../backend/.data/h5-demo-manifest.json";

const apiBaseUrl = "http://127.0.0.1:8000/api/v1";
const manifest = manifestData as {
  rooms: Record<string, string>;
  shops: Record<string, { id: string; shop_no: string }>;
  parking: { resident_space_id: string; resident_space_no: string };
};

async function selectPickerOption(page: Page, picker: Locator, optionLabel: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: new RegExp(`^${optionLabel}$`) })
    .click();
  await page.locator(".uni-picker-container:visible").waitFor({ state: "hidden" });
  await page.setViewportSize(originalViewport);
}

async function loginResident(page: Page): Promise<Response> {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  await selectPickerOption(
    page,
    page.locator(".development-login uni-picker"),
    "101 室业主",
  );
  await page.locator("uni-checkbox .uni-checkbox-input").click();
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  const dashboardResponse = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/resident/dashboard") &&
      response.request().method() === "GET",
  );
  await page.locator(".scope-row", { hasText: "锦云府（演示）" }).click();
  const response = await dashboardResponse;
  expect(response.status()).toBe(200);
  await expect(page.getByText("我的房屋", { exact: true }).first()).toBeVisible();
  return response;
}

async function runtimeApiHeaders(response: Response): Promise<Record<string, string>> {
  const headers = await response.request().allHeaders();
  expect(headers.authorization).toBeTruthy();
  return { Authorization: headers.authorization ?? "" };
}

function formatMoney(cents: number): string {
  return `¥${(cents / 100).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

test("业主本人房屋、商铺、具体车位、车辆、账单、水电和消息形成真实只读工作台", async ({
  page,
}) => {
  const response = await loginResident(page);
  const dashboard = (await response.json()).data as {
    outstanding_cents: number;
    message_preview: { title: string }[];
  };
  expect(dashboard.message_preview.map((item) => item.title)).toContain("业主资料已完成核验");
  await expect(page.getByTestId("resident-house-summary")).toContainText("已核验房屋");
  await expect(page.getByTestId("resident-house-list")).toContainText("1号楼 1单元 1-101");

  const pageText = await page.locator("body").innerText();
  expect(pageText).not.toContain("A102");
  expect(pageText).not.toContain("B1-A-102");
  expect(pageText).not.toContain("新建楼栋");
  expect(pageText).not.toContain("批量导入");
  expect(pageText).not.toContain("成员权限");
  expect(pageText).not.toContain("商铺管理");
  expect(pageText).not.toContain("车位管理");
  expect(pageText).not.toContain("13800001001");

  await page.locator("uni-tabbar").getByText("商铺", { exact: true }).click();
  await expect(page.getByTestId("resident-shop-tab")).toContainText("A101");

  await page.locator("uni-tabbar").getByText("车位", { exact: true }).click();
  await expect(page.getByTestId("resident-parking-tab")).toContainText("B1-A-101");
  await expect(page.getByTestId("resident-parking-tab")).toContainText("京AD01001");

  await page.locator("uni-tabbar").getByText("统计", { exact: true }).click();
  await expect(page.getByTestId("resident-fees-summary")).toContainText(
    formatMoney(dashboard.outstanding_cents),
  );
  await expect(page.getByTestId("resident-fees-bills")).toContainText("房屋 · 1-101");
  await expect(page.getByTestId("resident-fees-bills")).toContainText("商铺 · 商铺 A101");
  await expect(page.getByTestId("resident-fees-bills")).toContainText("车位 · 车位 B1-A-101");
  await expect(page.getByTestId("resident-fees-utilities")).toContainText("水费 · 1-101");
  await expect(page.getByTestId("resident-fees-utilities")).toContainText("电费 · 商铺 A101");
  await expect(page.getByTestId("resident-fees-utilities")).toContainText("电费 · 车位 B1-A-101");

  const headers = await runtimeApiHeaders(response);
  const ownRoomId = manifest.rooms["jinyun-b1-u1-f1-101"];
  const otherRoomId = manifest.rooms["jinyun-b1-u1-f1-102"];
  const otherRoom = await page.request.get(`${apiBaseUrl}/rooms/${otherRoomId}`, { headers });
  expect(otherRoom.status()).toBe(404);
  const otherShop = await page.request.get(
    `${apiBaseUrl}/shops/${manifest.shops["jinyun-leased"].id}`,
    { headers },
  );
  expect(otherShop.status()).toBe(404);

  const ownRoom = await page.request.get(`${apiBaseUrl}/rooms/${ownRoomId}`, { headers });
  expect(ownRoom.status()).toBe(200);
  const writeDenied = await page.request.patch(`${apiBaseUrl}/rooms/${ownRoomId}`, {
    headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
    data: {
      version: (await ownRoom.json()).data.version,
      living_status: "long_stay",
    },
  });
  expect(writeDenied.status()).toBe(403);
  expect((await writeDenied.json()).error.code).toBe("PERMISSION_DENIED");
});

test("业主五个底部入口保持客户展示命名且进入本人只读页面", async ({ page }) => {
  await loginResident(page);
  const tabBar = page.locator("uni-tabbar");

  await expect(tabBar.getByText("楼栋", { exact: true })).toBeVisible();
  await expect(tabBar.getByText("商铺", { exact: true })).toBeVisible();
  await expect(tabBar.getByText("车位", { exact: true })).toBeVisible();
  await expect(tabBar.getByText("统计", { exact: true })).toBeVisible();
  await expect(tabBar.getByText("我的", { exact: true })).toBeVisible();

  await expect(page.getByTestId("resident-house-list")).toContainText("1号楼 1单元 1-101");
  await expect(page.getByText("新建楼栋", { exact: true })).toHaveCount(0);
  await expect(page.getByPlaceholder("搜索楼栋")).toHaveCount(0);

  const shopResponse = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/resident/dashboard") &&
      response.request().method() === "GET",
  );
  await tabBar.getByText("商铺", { exact: true }).click();
  expect((await shopResponse).status()).toBe(200);
  await expect(page.getByText("我的商铺", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("A101", { exact: true })).toBeVisible();
  await expect(page.getByTestId("resident-shop-tab")).toContainText("产权人");
  await expect(page.getByTestId("resident-shop-tab")).not.toContainText("A102");
  await expect(page.getByText("新建商铺", { exact: true })).toHaveCount(0);

  const parkingResponse = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/resident/dashboard") &&
      response.request().method() === "GET",
  );
  await tabBar.getByText("车位", { exact: true }).click();
  expect((await parkingResponse).status()).toBe(200);
  await expect(page.getByText("我的车位", { exact: true }).first()).toBeVisible();
  await expect(page.getByTestId("resident-parking-tab")).toContainText("B1-A-101");
  await expect(page.getByTestId("resident-parking-tab")).not.toContainText("B1-A-102");
  await expect(page.getByTestId("open-parking-batch-create")).toHaveCount(0);
  await expect(page.getByTestId("export-center")).toHaveCount(0);
  await expect(page.getByTestId("statistics-summary")).toHaveCount(0);

  await tabBar.getByText("我的", { exact: true }).click();
  await expect(page.getByTestId("profile-edit-entry")).toContainText("业主");
  await expect(page.getByTestId("profile-menu-account")).toBeVisible();
  await expect(page.getByTestId("profile-menu-business")).toHaveCount(0);
  await expect(page.getByTestId("profile-menu-system")).toBeVisible();
  await expect(page.getByTestId("profile-action-account")).toBeVisible();
  await expect(page.getByTestId("profile-action-notifications")).toBeVisible();
  await expect(page.getByTestId("profile-action-vip")).toBeVisible();
  await expect(page.getByTestId("profile-action-groups")).toBeVisible();
  await expect(page.getByTestId("profile-action-permissions")).toBeVisible();

  await tabBar.getByText("统计", { exact: true }).click();
  await expect(page.getByText("我的费用", { exact: true }).first()).toBeVisible();
});

test("业主五个底部页面在四档视口无横向溢出且可见交互不小于 44px", async ({ page }) => {
  await loginResident(page);
  const tabBar = page.locator("uni-tabbar");
  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    for (const label of ["楼栋", "商铺", "车位", "统计", "我的"]) {
      await tabBar.getByText(label, { exact: true }).click();
      const audit = await page.evaluate(() => {
        const overflow =
          document.documentElement.scrollWidth > document.documentElement.clientWidth + 1;
        const small = [...document.querySelectorAll<HTMLElement>("button")]
          .filter((element) => {
            const rect = element.getBoundingClientRect();
            const style = getComputedStyle(element);
            return style.display !== "none" && rect.width > 0 && rect.height > 0;
          })
          .filter((element) => {
            const rect = element.getBoundingClientRect();
            return rect.width < 44 || rect.height < 44;
          })
          .map((element) => ({
            text: element.innerText.slice(0, 30),
            width: element.getBoundingClientRect().width,
            height: element.getBoundingClientRect().height,
          }));
        return { overflow, small };
      });
      expect(audit.overflow, `${viewport.width}px ${label} 出现横向溢出`).toBe(false);
      expect(audit.small, `${viewport.width}px ${label} 存在小触控目标`).toEqual([]);
    }
  }
});
