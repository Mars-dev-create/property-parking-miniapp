import { expect, test, type Page } from "@playwright/test";

async function loginAs(page: Page): Promise<string> {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  await page.locator("uni-checkbox .uni-checkbox-input").click();
  const loginResponse = page.waitForResponse(
    (response) =>
      response.url().endsWith("/auth/wechat/login") &&
      response.request().method() === "POST",
  );
  await page.getByText("以该身份登录", { exact: true }).click();
  const refreshToken = (await (await loginResponse).json()).data.refresh_token as string;
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: "锦云府（演示）" }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
  return refreshToken;
}

test("专业版负责人维护资料、设置并在清缓存后保持真实会话", async ({ page }) => {
  await loginAs(page);
  await page.goto("/#/pages/profile/account/index");
  await expect(page.getByText("个人资料", { exact: true }).first()).toBeVisible();

  const chooser = page.waitForEvent("filechooser");
  await page.getByTestId("choose-profile-avatar").click();
  await (await chooser).setFiles("../backend/.data/h5-e2e-fixtures/payment-proof-valid.png");
  await expect(page.getByText("payment-proof-valid.png", { exact: true })).toBeVisible();
  const uploadedAvatar = page.waitForResponse(
    (response) =>
      response.url().endsWith("/profile/avatar") &&
      response.request().method() === "POST",
  );
  await page.getByTestId("upload-profile-avatar").click();
  expect((await uploadedAvatar).status()).toBe(201);
  await expect(page.getByText("新 Logo 已生效", { exact: false })).toBeVisible();
  await expect(page.locator(".account-avatar__image")).toBeVisible();

  const nickname = page.locator(".account-form input").first();
  await nickname.fill("锦云运营负责人");
  const savedProfile = page.waitForResponse(
    (response) =>
      response.url().endsWith("/profile") &&
      response.request().method() === "POST" &&
      response.request().headers()["x-http-method-override"] === "PATCH",
  );
  await page.getByTestId("save-profile").click();
  expect((await savedProfile).status()).toBe(200);
  await expect(page.getByText("个人资料已保存", { exact: false })).toBeVisible();

  const downloadedAvatar = page.waitForResponse(
    (response) =>
      response.url().endsWith("/profile/avatar/content") &&
      response.request().method() === "GET",
  );
  await page.goto("/#/pages/profile/index");
  expect((await downloadedAvatar).status()).toBe(200);
  await expect(page.locator(".profile-avatar__image")).toBeVisible();
  const accountAvatar = page.waitForResponse(
    (response) =>
      response.url().endsWith("/profile/avatar/content") &&
      response.request().method() === "GET",
  );
  await page.goto("/#/pages/profile/account/index");
  expect((await accountAvatar).status()).toBe(200);
  await expect(page.locator(".account-avatar__image")).toBeVisible();
  await page.goto("/#/pages/profile/index");
  await expect(page.getByText("锦云运营负责人", { exact: true })).toBeVisible();
  await expect(page.getByTestId("profile-edit-entry")).toContainText("负责人");
  await expect(page.getByTestId("profile-scope-selector")).toContainText("锦云府（演示）");
  await expect(page.getByTestId("profile-vip-card")).toContainText("专业版");
  await expect(page.getByTestId("profile-menu-account")).toBeVisible();
  await expect(page.getByTestId("profile-menu-business")).toHaveCount(0);
  await expect(page.getByTestId("profile-menu-system")).toBeVisible();
  await page.getByTestId("profile-action-settings").click();
  await expect(page.getByText("系统设置", { exact: true }).first()).toBeVisible();
  await page.getByTestId("wechat-notifications").click();
  await page.getByTestId("compact-mode").click();
  const savedSettings = page.waitForResponse(
    (response) =>
      response.url().endsWith("/settings") && response.request().method() === "PUT",
  );
  await page.getByTestId("save-settings").click();
  expect((await savedSettings).status()).toBe(200);
  await expect(page.getByTestId("settings-success")).toContainText("已保存");

  await page.getByTestId("clear-local-cache").click();
  await page.getByText("清理缓存", { exact: true }).click();
  await expect(page.getByTestId("settings-success")).toContainText("登录状态保持有效");
  const request = page.waitForRequest(
    (candidate) =>
      candidate.url().startsWith("http://127.0.0.1:8000/api/v1/") &&
      Boolean(candidate.headers()["authorization"]),
  );
  await page.reload();
  expect((await request).headers()["authorization"]).toBeTruthy();
  await expect(page.getByText("系统设置", { exact: true }).first()).toBeVisible();
});

test("恶意昵称作为文本持久化且不会执行脚本", async ({ page }) => {
  await loginAs(page);
  await page.goto("/#/pages/profile/account/index");
  const hostile = "<img src=x onerror=window.__propertyXss=1> ' OR 1=1 --";
  await page.locator(".account-form input").first().fill(hostile);
  const savedProfile = page.waitForResponse(
    (response) =>
      response.url().endsWith("/profile") &&
      response.request().headers()["x-http-method-override"] === "PATCH",
  );
  await page.getByTestId("save-profile").click();
  expect((await savedProfile).status()).toBe(200);
  await page.goto("/#/pages/profile/index");
  await expect(page.getByText(hostile, { exact: true })).toBeVisible();
  await expect(
    page.locator('.profile-person img[src="x"], .profile-person img[onerror]'),
  ).toHaveCount(0);
  expect(
    await page.evaluate(
      () => (window as Window & { __propertyXss?: number }).__propertyXss,
    ),
  ).toBeUndefined();
});

test("安全退出撤销服务端会话并清除 refresh token", async ({ page }) => {
  const refreshToken = await loginAs(page);
  const authenticatedRequest = page.waitForRequest(
    (request) =>
      request.url().startsWith("http://127.0.0.1:8000/api/v1/") &&
      Boolean(request.headers()["authorization"]),
  );
  await page.goto("/#/pages/profile/index");
  const request = await authenticatedRequest;
  const authorization = request.headers()["authorization"] ?? "";

  const logoutResponse = page.waitForResponse(
    (response) =>
      response.url().endsWith("/auth/logout") && response.request().method() === "POST",
  );
  await page.getByTestId("profile-logout").click();
  await page.getByText("退出登录", { exact: true }).last().click();
  expect((await logoutResponse).status()).toBe(200);
  await expect(page.getByText("物业管理助手", { exact: true })).toBeVisible();

  const oldAccess = await page.request.get("http://127.0.0.1:8000/api/v1/profile", {
    headers: { Authorization: authorization },
  });
  expect(oldAccess.status()).toBe(401);
  const oldRefresh = await page.request.post(
    "http://127.0.0.1:8000/api/v1/auth/refresh",
    { data: { refresh_token: refreshToken } },
  );
  expect(oldRefresh.status()).toBe(401);
});

test("个人资料与设置四档视口无页面级横向溢出且可见交互不小于 44px", async ({
  page,
}) => {
  await loginAs(page);
  for (const route of ["account", "settings"]) {
    await page.goto(`/#/pages/profile/${route}/index`);
    for (const viewport of [
      { width: 320, height: 740 },
      { width: 390, height: 844 },
      { width: 844, height: 390 },
      { width: 1440, height: 900 },
    ]) {
      await page.setViewportSize(viewport);
      const audit = await page.evaluate(() => {
        const overflow =
          document.documentElement.scrollWidth > document.documentElement.clientWidth + 1;
        const small = [...document.querySelectorAll<HTMLElement>("button, input, uni-switch")]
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
            tag: element.tagName,
            testid: element.dataset.testid ?? "",
            text: element.innerText.slice(0, 30),
            width: element.getBoundingClientRect().width,
            height: element.getBoundingClientRect().height,
          }));
        return { overflow, small };
      });
      expect(audit.overflow).toBe(false);
      expect(audit.small).toEqual([]);
    }
  }
});
