import { expect, test, type Locator, type Page } from "@playwright/test";

const menuLabels = [
  "个人资料",
  "当前小区",
  "VIP会员",
  "消息通知",
  "我的群组",
  "成员与权限",
  "系统设置",
  "权限说明",
  "隐私协议",
] as const;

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
  await page.goto("/#/pages/profile/index");
  await expect(page.getByTestId("profile-menu-account")).toBeVisible();
}

async function expectMenu(page: Page) {
  for (const label of menuLabels) {
    await expect(page.getByText(label, { exact: true }).first()).toBeVisible();
  }
  await expect(page.getByTestId("profile-logout")).toContainText("退出登录");
}

test("专业版我的首页保留入口并完整连通关联页面", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await expectMenu(page);
  await expect(page.getByTestId("profile-edit-entry")).toContainText("负责人");
  await expect(page.getByTestId("profile-vip-card")).toContainText("专业版");
  await expect(page.getByTestId("profile-menu-business")).toHaveCount(0);

  const destinations = [
    ["account", "个人资料"],
    ["vip", "VIP会员"],
    ["notifications", "消息通知"],
    ["groups", "我的群组"],
    ["members", "成员与权限"],
    ["settings", "系统设置"],
    ["permissions", "权限说明"],
    ["privacy", "隐私协议"],
  ] as const;
  for (const [id, title] of destinations) {
    await page.goto("/#/pages/profile/index");
    await page.getByTestId(`profile-action-${id}`).click();
    await expect(page.getByText(title, { exact: true }).first()).toBeVisible();
  }
});

test("基础版不再在我的首页重复业务入口并仍可从VIP卡查看套餐", async ({ page }) => {
  await loginAs(page, "负责人（基础版）", "安和家园（基础版演示）");
  await expectMenu(page);
  await expect(page.getByTestId("profile-menu-business")).toHaveCount(0);
  await page.getByTestId("profile-vip-card").click();
  await expect(page.getByText("VIP会员", { exact: true }).first()).toBeVisible();
  await expect(page.locator(".vip-hero")).toContainText("基础版");
});

test("角色缺少权限时仍可从权限说明查看未授权项", async ({ page }) => {
  await loginAs(page, "保洁/保安", "锦云府（演示）");
  await expectMenu(page);
  await page.getByTestId("profile-action-permissions").click();
  await expect(page.getByText("权限说明", { exact: true }).first()).toBeVisible();
  await expect(page.getByTestId("permission-statistics.read")).toContainText("角色未授权");
});

test("我的首页五档视口无横向溢出且所有可见按钮满足44px触控", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  for (const viewport of [
    { width: 320, height: 740 },
    { width: 375, height: 812 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    const audit = await page.evaluate(() => {
      const overflow =
        document.documentElement.scrollWidth > document.documentElement.clientWidth + 1;
      const small = [...document.querySelectorAll<HTMLElement>("button")]
        .filter((element) => {
          const style = getComputedStyle(element);
          const rect = element.getBoundingClientRect();
          return style.display !== "none" && rect.width > 0 && rect.height > 0;
        })
        .filter((element) => {
          const rect = element.getBoundingClientRect();
          return rect.width < 44 || rect.height < 44;
        })
        .map((element) => ({
          testid: element.dataset.testid ?? "",
          text: element.innerText.slice(0, 30),
          width: element.getBoundingClientRect().width,
          height: element.getBoundingClientRect().height,
        }));
      return { overflow, small };
    });
    expect(audit.overflow, `${viewport.width}px 出现横向溢出`).toBe(false);
    expect(audit.small, `${viewport.width}px 存在过小触控目标`).toEqual([]);
  }
});
