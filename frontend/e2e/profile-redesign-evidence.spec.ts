import { expect, test, type Page } from "@playwright/test";

const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";

async function prepare(page: Page) {
  const permissions = ["building.read", "building.write", "statistics.read", "export.execute"];
  const summary = {
    session_id: "s", user_id: "u", tenant_id: tenantId, community_id: communityId,
    community_timezone: "Asia/Shanghai", business_date: "2026-10-14", business_year: 2026,
    role_codes: ["OWNER"], permissions, expires_at: "2099-01-01T00:00:00Z",
  };
  await page.addInitScript(() => {
    localStorage.setItem("property-auth-refresh-v1", JSON.stringify({
      type: "object",
      data: { refreshToken: "fake-profile-redesign-for-test-only", refreshExpiresAt: Date.now() + 86400000 },
    }));
  });
  await page.route("http://127.0.0.1:8000/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const api = url.pathname.replace("/api/v1", "");
    let data: unknown = {};
    if (api === "/auth/refresh") {
      data = { access_token: "fake", refresh_token: "fake-profile-redesign-for-test-only", expires_at: summary.expires_at, refresh_expires_at: summary.expires_at, session: summary };
    } else if (api === "/auth/session" || api === "/auth/session/scope") {
      data = summary;
    } else if (api === "/auth/session/scopes") {
      data = [{ tenant_id: tenantId, tenant_name: "虚构验收物业", community_id: communityId, community_name: "水岸庄园", community_timezone: "Asia/Shanghai", role_codes: ["OWNER"], permissions }];
    } else if (api === "/profile") {
      data = { user_id: "u", nickname: "simon", city_code: null, avatar_file_id: null, default_scope: null, version: 1 };
    } else if (api === "/profile/groups") {
      data = [{ group_id: "g1", name: "水岸庄园物业群", role: "OWNER", member_count: 6 }];
    } else if (api === "/profile/access-summary") {
      data = { permissions, roles: ["OWNER"] };
    } else if (api === "/subscription/current") {
      // 必须用当前契约的嵌套 price，否则 planPriceLabel 会读到 undefined，副标题计算抛错后
      // Vue 会保留上一次渲染的文本，断言就变成空转。
      data = { subscription_id: "sub-1", tenant_id: tenantId, status: "trial", source: "trial", starts_at: "2026-10-01T00:00:00Z", ends_at: "2026-10-31T00:00:00Z", grace_ends_at: null, access_ends_at: "2026-11-12T00:00:00Z", remaining_days: 12, access_mode: "full", plan: { plan_id: "plan-1", code: "professional", name: "专业版", trial_days: 30, price: { currency: "CNY", monthly_cents: null, annual_cents: null, purchasable: false }, entitlements: [] } };
    } else if (api === "/entitlements/current") {
      data = { entitlements: [
        { code: "parking.enabled", name: "车位管理", kind: "boolean", available: true },
        { code: "export.enabled", name: "数据导出", kind: "boolean", available: true },
        { code: "shop.enabled", name: "商铺管理", kind: "boolean", available: true },
        { code: "custom_rbac.enabled", name: "自定义角色权限", kind: "boolean", available: true },
      ] };
    } else if (api === "/notifications/unread-count" || api.includes("unread")) {
      data = { count: 3 };
    } else if (api === "/buildings") {
      data = { items: [], next_cursor: null, has_more: false };
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ data, meta: { request_id: "profile-redesign" } }) });
  });
}

/**
 * 「我的」改版证据：浅色个人卡 + 一行套餐条 + 一条通栏入口 + 两张分组卡 + 退出/版本。
 * 设计稿：design-preview/profile-page-redesign/index.html（02-redesign）
 */
test("我的改版：结构、数据与入口都按设计稿落地", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/index");
  await expect(page.locator(".me-card")).toBeVisible();
  await page.waitForTimeout(1200);
  await page.screenshot({ path: "../harness/evidence/runs/20261014-profile-redesign/ui-h5/01-profile-redesign.png", fullPage: true });
  const info = await page.evaluate(() => ({
    badge: document.querySelector(".plan__badge")?.textContent?.trim(),
    plan: document.querySelector(".plan__title")?.textContent?.trim(),
    planSub: document.querySelector(".plan__sub")?.textContent?.trim(),
    banner: document.querySelector(".banner__meta")?.textContent?.trim(),
    rows: Array.from(document.querySelectorAll(".profile-menu__title")).map((n) => n.textContent?.trim()),
  }));
  // 结构：分组标题在卡片外、账户管理不再重复 VIP、入口收成一条通栏
  // 需求：资料完整度整块取消
  await expect(page.locator(".me__meter")).toHaveCount(0);
  // 编辑资料只保留个人卡右上角一个入口；待补只做说明，不再给第二个链接
  await expect(page.getByTestId("profile-completeness-fix")).toHaveCount(0);
  expect(info.badge).toBe("试用中");
  expect(info.plan).toBe("专业版");
  // 徽标已写「试用中」，副标题说"接下来会发生什么"：剩余天数与可用截止日，不再重复状态词
  expect(info.planSub).toContain("剩余 12 天");
  expect(info.planSub).toContain("可用至");
  expect(info.planSub).not.toContain("试用中");
  // 需求：套餐卡不再列权益 chips
  await expect(page.locator(".plan-feature")).toHaveCount(0);
  expect(info.rows).toEqual(["我的群组", "成员与权限", "系统设置", "消息通知", "权限说明", "隐私协议"]);
  await expect(page.getByTestId("profile-building-entry")).toHaveCount(0);
  await expect(page.getByTestId("profile-shortcuts")).toHaveCount(0);
  // 需求：头像与姓名在个人卡上直接可编辑，不再有「编辑资料」按钮
  await expect(page.getByTestId("profile-avatar-edit")).toBeVisible();
  await expect(page.getByTestId("profile-name-edit")).toContainText("simon");
  // 需求：账户管理里不再有「个人资料」「当前小区」两行
  expect(info.rows).toEqual(["我的群组", "成员与权限", "系统设置", "消息通知", "权限说明", "隐私协议"]);
  // 触控下限：个人卡与套餐条都是可点按钮
  const heights = await page.evaluate(() =>
    [".me", ".plan-card"].map((sel) => Math.round(document.querySelector(sel)?.getBoundingClientRect().height ?? 0)),
  );
  for (const height of heights) expect(height).toBeGreaterThanOrEqual(44);
});

test("套餐条副标题不重复标题里的试用天数", async ({ page }) => {
  await prepare(page);
  // 覆盖套餐：试用套餐的名称就是「30 天试用版」，副标题必须换说别的信息
  await page.route(
    "http://127.0.0.1:8000/api/v1/subscription/current",
    async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            subscription_id: "sub-2",
            tenant_id: tenantId,
            status: "trial",
            source: "trial",
            starts_at: "2026-10-01T00:00:00Z",
            ends_at: "2026-10-31T00:00:00Z",
            grace_ends_at: null,
            access_ends_at: "2026-11-12T00:00:00Z",
            remaining_days: 30,
            access_mode: "full",
            plan: {
              plan_id: "plan-trial",
              code: "trial",
              name: "30 天试用版",
              trial_days: 30,
              price: { currency: "CNY", monthly_cents: null, annual_cents: null, purchasable: false },
              entitlements: [],
            },
          },
          meta: { request_id: "profile-trial" },
        }),
      });
    },
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/index");
  await expect(page.locator(".plan__title")).toHaveText("30 天试用版");
  const subline = (await page.locator(".plan__sub").textContent())?.trim() ?? "";
  expect(subline).not.toBe("");
  expect(subline).not.toContain("30 天试用");
  expect(subline).toContain("剩余 30 天");
});
