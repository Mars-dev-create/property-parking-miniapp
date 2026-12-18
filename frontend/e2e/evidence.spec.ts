import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/PHASE-1G-A/ui",
);

function evidencePath(fileName: string): string {
  return path.join(evidenceDirectory, fileName);
}

async function openRoute(page: Page, route: string, expectedText: string) {
  await page.goto(`/#/${route}`);
  await expect(
    page.locator("uni-page-body").getByText(expectedText, { exact: true }).first(),
  ).toBeVisible();
}

async function switchRoute(page: Page, route: string, expectedText: string) {
  await page.evaluate((nextRoute) => {
    window.location.hash = `#/${nextRoute}`;
  }, route);
  await expect(
    page.locator("uni-page-body").getByText(expectedText, { exact: true }).first(),
  ).toBeVisible();
}

async function saveEvidence(page: Page, fileName: string) {
  await page.screenshot({
    path: evidencePath(fileName),
    fullPage: true,
    animations: "disabled",
  });
}

test.describe("桌面端 UI 验收凭证", () => {
  test.use({ viewport: { width: 1440, height: 1000 } });

  test("小程序启动先进入楼栋，匿名用户看到未登录空状态", async ({ page }) => {
    await page.goto("/#/");
    await expect(page.getByTestId("building-guest")).toBeVisible();
    await expect(page.getByText("暂无楼栋数据", { exact: true })).toBeVisible();
    await page.getByText("微信一键登录", { exact: true }).click();
    await expect(page.getByText("确认登录", { exact: true })).toBeVisible();
  });

  test("未登录时“我的”保留登录入口并进入协议确认", async ({ page }) => {
    await openRoute(page, "pages/profile/index", "登录后管理你的小区");
    await expect(page.getByTestId("profile-guest-login")).toBeVisible();
    await page.getByText("微信一键登录", { exact: true }).click();
    await expect(page.getByText("确认登录", { exact: true })).toBeVisible();
    await expect(page.getByText("通过微信登录", { exact: true })).toBeVisible();
  });

  test("登录页和工程预览页可见且可交互", async ({ page }) => {
    await openRoute(page, "pages/auth/login/index", "物业管理助手");
    await expect(page.getByText("通过微信登录", { exact: true })).toBeVisible();
    await expect(
      page.getByText("进入功能预览", { exact: true }),
    ).toBeVisible();
    await saveEvidence(page, "01-login-desktop.png");

    await page.getByText("进入功能预览", { exact: true }).click();
    await expect(page.getByTestId("community-workbench")).toBeVisible();
    for (const tabLabel of ["楼栋", "商铺", "车位", "统计", "我的"]) {
      await expect(page.getByText(tabLabel, { exact: true }).first()).toBeVisible();
    }
    await saveEvidence(page, "02-building-preview-desktop.png");

    await switchRoute(page, "pages/profile/index", "账户管理");
    await expect(page.getByText("VIP会员", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("权限说明", { exact: true })).toBeVisible();
    await saveEvidence(page, "03-profile-desktop.png");
  });
});

test.describe("移动端 UI 验收凭证", () => {
  test.use({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 1,
    isMobile: true,
    hasTouch: true,
  });

  test("登录、初始化和作用域异常状态均可读", async ({ page }) => {
    await openRoute(page, "pages/auth/login/index", "物业管理助手");
    await saveEvidence(page, "04-login-mobile.png");

    await page.getByText("进入功能预览", { exact: true }).click();
    await expect(page.getByTestId("community-workbench")).toBeVisible();

    await switchRoute(page, "pages/onboarding/index", "建立你的物业工作空间");
    await expect(page.getByText("创建物业组织", { exact: true })).toBeVisible();
    await saveEvidence(page, "05-onboarding-create-mobile.png");

    await page.getByText("加入物业", { exact: true }).click();
    await expect(page.getByText("加入已有物业", { exact: true })).toBeVisible();
    await expect(page.getByText("6 位邀请码", { exact: true })).toBeVisible();
    await saveEvidence(page, "06-onboarding-join-mobile.png");

    await switchRoute(page, "pages/onboarding/scopes/index", "选择小区");
    await expect(
      page.getByText("工程预览没有真实会话，无法加载服务端小区列表", {
        exact: true,
      }),
    ).toBeVisible();
    await saveEvidence(page, "07-scope-controlled-error-mobile.png");
  });
});
