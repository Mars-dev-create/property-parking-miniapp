import { expect, test, type Page } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve("../harness/evidence/runs/my-module-ui-20260905/screenshots");
test.use({ viewport: { width: 390, height: 844 } });
const tenantId = "11111111-1111-4111-8111-111111111111";
const communityId = "22222222-2222-4222-8222-222222222222";
const permissions = ["building.read", "building.write", "shop.read", "parking.read", "statistics.read", "community.manage"];
const session = {
  session_id: "test-profile-session", user_id: "test-profile-user", tenant_id: tenantId,
  community_id: communityId, community_timezone: "Asia/Shanghai", business_date: "2026-09-05",
  business_year: 2026, role_codes: ["OWNER"], permissions, expires_at: "2099-09-05T00:00:00Z",
};
const profile = { user_id: session.user_id, nickname: "演示物业负责人", city_code: "110000", avatar_file_id: null, default_scope: null, version: 1 };
const plan = {
  plan_id: "test-plan", code: "PRO", name: "演示专业版", trial_days: 0,
  price: { currency: "CNY", monthly_cents: 100, annual_cents: null, purchasable: false },
  entitlements: [],
};
const subscription = {
  subscription_id: "test-subscription", tenant_id: tenantId, status: "active", source: "admin",
  starts_at: "2026-09-01T00:00:00Z", ends_at: "2099-09-01T00:00:00Z", grace_ends_at: null,
  access_ends_at: "2099-09-01T00:00:00Z", remaining_days: 30, access_mode: "full", plan,
};

async function mockApi(page: Page) {
  const controls = { failed: new Set<string>(), denied: false, locked: false, reads: new Map<string, number>(), saveDelay: 0, writes: 0 };
  await page.addInitScript(() => {
    localStorage.setItem("property-auth-refresh-v1", JSON.stringify({ type: "object", data: {
      refreshToken: "fake-profile-test-refresh-not-a-real-credential", refreshExpiresAt: Date.now() + 86400000,
    } }));
  });
  await page.route("**/api/v1/**", async (route) => {
    const apiPath = new URL(route.request().url()).pathname.replace("/api/v1", "");
    controls.reads.set(apiPath, (controls.reads.get(apiPath) ?? 0) + 1);
    const success = (data: unknown) => route.fulfill({ json: { data, meta: { request_id: "profile-ui-fixture" } } });
    const failure = () => route.fulfill({ status: 503, json: { error: {
      code: "TEST_UNAVAILABLE", message: "演示服务暂时不可用，请重试", request_id: "profile-ui-fixture", details: {},
    } } });
    if (controls.failed.has(apiPath)) return failure();
    if (apiPath === "/auth/refresh") return success({
      access_token: "fake-profile-test-access", refresh_token: "fake-profile-test-refresh-not-a-real-credential",
      expires_at: session.expires_at, refresh_expires_at: session.expires_at,
      session: { ...session, permissions: controls.denied ? [] : permissions },
    });
    if (apiPath === "/auth/session") return success({ ...session, permissions: controls.denied ? [] : permissions });
    if (apiPath === "/auth/session/scopes") return success([{
      ...session, tenant_name: "演示物业", community_name: "演示小区", permissions: controls.denied ? [] : permissions,
    }]);
    if (apiPath === "/profile") {
      if (route.request().method() !== "GET") {
        controls.writes += 1;
        await new Promise((resolve) => setTimeout(resolve, controls.saveDelay));
        return success({ ...profile, ...route.request().postDataJSON(), version: 2 });
      }
      return success(profile);
    }
    if (apiPath === "/settings") return success({ in_app_notifications_enabled: true, wechat_notifications_enabled: false, version: 1 });
    if (apiPath === "/subscription/current") return success(subscription);
    if (apiPath === "/plans") return success([plan]);
    if (apiPath === "/entitlements/current") return success({
      subscription_id: subscription.subscription_id, tenant_id: tenantId, plan_code: plan.code,
      subscription_status: "active", access_mode: "full", access_ends_at: subscription.access_ends_at,
      entitlements: [["building", "楼栋管理"], ["shop", "商铺管理"], ["parking", "车位管理"]].map(([code, name]) => ({
        code: `${code}.enabled`, name, description: "仅供测试", kind: "boolean",
        value: !controls.locked, available: !controls.locked, write_allowed: !controls.locked,
      })),
    });
    if (apiPath === "/notifications/unread-count") return success({ count: 3 });
    if (apiPath === "/notifications") return success({ items: [], next_cursor: null, has_more: false });
    if (apiPath === "/profile/access-summary") return success({ roles: [{ code: "OWNER", name: "负责人" }], plan: { ...plan, status: "active", access_mode: "full" }, permissions: [], can_manage_roles: true });
    if (apiPath === "/profile/avatar/content") {
      return route.fulfill({
        status: 200,
        contentType: "image/png",
        body: Buffer.from(
          "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
          "base64",
        ),
      });
    }
    return failure();
  });
  return controls;
}

async function screenshot(page: Page, name: string) {
  mkdirSync(evidenceDirectory, { recursive: true });
  await page.screenshot({ path: path.join(evidenceDirectory, `${name}.png`), fullPage: true, animations: "disabled" });
  if (name === "home-390") {
    await page.screenshot({ path: path.join(evidenceDirectory, "home-viewport-390.png"), animations: "disabled" });
  }
}

async function openHome(page: Page) {
  await page.goto("/#/pages/profile/index");
  await expect(page.getByTestId("profile-name-edit")).toContainText(profile.nickname);
  await expect(page.getByTestId("profile-building-entry")).toHaveCount(0);
}

test("轻量首页顺序、身份、触控及快捷入口", async ({ page }) => {
  await mockApi(page);
  await openHome(page);
  await expect(page.locator(".me__sub")).toContainText("演示小区");
  await expect(page.getByTestId("profile-name-edit")).toContainText("负责人");
  await expect(page.locator(".profile-menu__heading")).toHaveText(["账户管理", "设置与支持"]);
  await expect(page.getByTestId("profile-menu-business")).toHaveCount(0);
  // 需求：账户管理里去掉「个人资料」「当前小区」，只剩协作相关两项
  await expect(page.getByTestId("profile-menu-account").locator(".profile-menu__title")).toHaveText(["我的群组", "成员与权限"]);
  // VIP 入口由套餐条承担，列表里不再重复
  await expect(page.getByTestId("profile-vip-card")).toContainText("查看权益");
  await expect(page.locator(".profile-menu__row")).toHaveCount(6);
  for (const viewport of [{ width: 390, height: 844 }, { width: 320, height: 740 }, { width: 375, height: 812 }, { width: 844, height: 390 }]) {
    await page.setViewportSize(viewport);
    const layout = await page.evaluate(() => ({
      overflow: document.documentElement.scrollWidth > innerWidth + 1,
      small: [...document.querySelectorAll("button, uni-button")].filter((button) => {
        const rect = button.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0 && (rect.width < 44 || rect.height < 44);
      }).map((button) => button.textContent),
    }));
    expect(layout).toEqual({ overflow: false, small: [] });
    await screenshot(page, `home-${viewport.width}`);
  }
  await page.getByTestId("profile-action-members").click();
  await expect(page).toHaveURL(/profile\/members/);
});

test("资料与消息局部失败可独立重试", async ({ page }) => {
  const controls = await mockApi(page);
  controls.failed.add("/profile");
  controls.failed.add("/notifications/unread-count");
  await page.goto("/#/pages/profile/index");
  await expect(page.getByTestId("profile-error")).toBeVisible();
  await expect(page.getByTestId("profile-unread-error")).toBeVisible();
  await expect(page.getByTestId("profile-vip-card")).toContainText(plan.name);
  await screenshot(page, "home-partial-error");
  const subscriptionReads = controls.reads.get("/subscription/current");
  controls.failed.clear();
  await page.getByText("重试资料", { exact: true }).click();
  await expect(page.getByTestId("profile-name-edit")).toContainText(profile.nickname);
  await page.getByText("重试消息", { exact: true }).click();
  await expect(page.getByTestId("profile-action-notifications")).toContainText("3 条未读");
  expect(controls.reads.get("/subscription/current")).toBe(subscriptionReads);
});

test("套餐失败可重新同步", async ({ page }) => {
  const controls = await mockApi(page);
  controls.failed.add("/subscription/current");
  await page.goto("/#/pages/profile/index");
  await expect(page.getByTestId("profile-subscription-error")).toBeVisible();
  await expect(page.getByTestId("profile-vip-card")).toContainText("待同步");
  await screenshot(page, "home-entitlements-error");
  controls.failed.clear();
  await page.getByText("重试套餐", { exact: true }).click();
  await expect(page.getByTestId("profile-vip-card")).not.toContainText("待同步");
  await expect(page.getByTestId("profile-building-entry")).toHaveCount(0);
});

test("返回首页刷新失败保留同账号资料和套餐但不放行业务", async ({ page }) => {
  const controls = await mockApi(page);
  await openHome(page);
  // 需求：头像与姓名在个人卡上直接编辑，个人资料页只保留深链
  await page.goto("/#/pages/profile/account/index");
  await expect(page.locator(".account-form")).toBeVisible();
  controls.failed.add("/profile");
  controls.failed.add("/subscription/current");
  await page.goBack();
  await expect(page.getByTestId("profile-error")).toBeVisible();
  await expect(page.getByTestId("profile-name-edit")).toContainText(profile.nickname);
  await expect(page.getByTestId("profile-vip-card")).toContainText(plan.name);
  await expect(page.getByTestId("profile-vip-card")).toContainText("待同步");
  await expect(page.getByTestId("profile-building-entry")).toHaveCount(0);
  await screenshot(page, "home-refresh-error-retains-data");
});

test("个人资料卡加载已保存 Logo", async ({ page }) => {
  const controls = await mockApi(page);
  const previousAvatar = profile.avatar_file_id;
  profile.avatar_file_id = "avatar-file-1";
  try {
    await page.goto("/#/pages/profile/account/index");
    await expect(page.locator(".account-avatar__image")).toBeVisible();
    expect(controls.reads.get("/profile/avatar/content")).toBeGreaterThan(0);
    await screenshot(page, "account-saved-logo");
  } finally {
    profile.avatar_file_id = previousAvatar;
  }
});

test("资料保存中禁用输入并只提交一次", async ({ page }) => {
  const controls = await mockApi(page);
  controls.saveDelay = 800;
  await page.goto("/#/pages/profile/account/index");
  const nickname = page.locator(".account-form input").first();
  await expect(nickname).toBeVisible();
  await nickname.fill("演示资料新名称");
  const savedResponse = page.waitForResponse((response) => response.url().endsWith("/profile") && response.request().method() !== "GET");
  await page.getByTestId("save-profile").click();
  await expect(nickname).toBeDisabled();
  await expect(page.getByTestId("choose-profile-avatar")).toHaveAttribute("disabled");
  // 保存反馈改成弹窗（toast），不再在页面顶部挂 inline 提示
  await expect(page.locator("uni-toast").getByText("个人资料已保存", { exact: true })).toBeVisible();
  expect(controls.writes).toBe(1);
  await expect(nickname).toHaveValue("演示资料新名称");
  await screenshot(page, "account-saved");
  const response = await savedResponse;
  writeFileSync(path.resolve(evidenceDirectory, "../profile-save-api.json"), JSON.stringify({
    source: "Playwright mocked API; not a real backend result",
    url: response.url(), method: response.request().method(),
    methodOverride: response.request().headers()["x-http-method-override"],
    request: response.request().postDataJSON(), status: response.status(), response: await response.json(),
  }, null, 2));
});

test("十个子页面沿用暖色背景并保存状态截图", async ({ page }) => {
  await mockApi(page);
  for (const name of ["account", "settings", "notifications", "subscription", "permissions", "groups", "members", "roles", "audit", "import"]) {
    await page.goto(`/#/pages/profile/${name}/index`);
    await expect(page.locator(".app-page--warm").last()).toBeVisible();
    await expect(page.getByText(/正在加载|正在读取|正在核对/)).toHaveCount(0);
    if (name === "subscription") {
      for (const width of [320, 390]) {
        await page.setViewportSize({ width, height: 844 });
        const copy = await page.locator(".plan-row__copy").boundingBox();
        expect(copy?.width).toBeGreaterThan(200);
      }
    }
    await screenshot(page, `subpage-${name}`);
  }
});

test("未登录入口可达，且「我的」不再有小区切换行", async ({ page }) => {
  await page.goto("/#/pages/profile/index");
  await expect(page.getByTestId("profile-guest-login")).toBeVisible();
  await screenshot(page, "home-guest");
  await page.getByText("微信一键登录", { exact: true }).click();
  await expect(page).toHaveURL(/auth\/login/);
  await mockApi(page);
  await page.reload();
  await openHome(page);
  // 需求：小区切换功能从「我的」移除，改由各模块页顶部的小区切换器承担
  await expect(page.getByTestId("profile-action-scope")).toHaveCount(0);
  await page.goto("/#/pages/onboarding/scopes/index");
  await expect(page.locator(".scope-section__title")).toContainText("我的小区");
});
