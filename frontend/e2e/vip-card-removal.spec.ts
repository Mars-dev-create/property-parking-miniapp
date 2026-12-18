import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261025-vip-card-removal/ui",
);
fs.mkdirSync(evidenceDirectory, { recursive: true });

const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";

const summary = {
  session_id: "vip-removal-session",
  user_id: "vip-removal-user",
  tenant_id: tenantId,
  community_id: communityId,
  community_timezone: "Asia/Shanghai",
  business_date: "2026-10-25",
  business_year: 2026,
  role_codes: ["OWNER"],
  permissions: ["statistics.read"],
  expires_at: "2099-01-01T00:00:00Z",
};

async function prepare(page: Page) {
  await page.addInitScript(() =>
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: {
          refreshToken: "fake-vip-removal-ui-refresh-for-test-only",
          refreshExpiresAt: Date.now() + 86400000,
        },
      }),
    ),
  );
  await page.route("http://127.0.0.1:8000/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const api = url.pathname.replace("/api/v1", "");
    let data: unknown = null;
    let status = 200;
    if (api === "/auth/refresh") {
      data = {
        access_token: "fake-vip-removal-access",
        refresh_token: "fake-vip-removal-ui-refresh-for-test-only",
        expires_at: summary.expires_at,
        refresh_expires_at: summary.expires_at,
        session: summary,
      };
    } else if (api === "/auth/session") {
      data = summary;
    } else if (api === "/auth/session/scopes") {
      data = [
        {
          tenant_id: tenantId,
          tenant_name: "虚构验收物业",
          community_id: communityId,
          community_name: "虚构验收小区",
          community_timezone: "Asia/Shanghai",
          role_codes: ["OWNER"],
          permissions: summary.permissions,
        },
      ];
    } else if (api === "/plans") {
      data = [
        {
          plan_id: "plan-pro",
          code: "professional",
          name: "专业版",
          trial_days: 30,
          price: {
            currency: "CNY",
            monthly_cents: 9900,
            annual_cents: null,
            purchasable: false,
          },
          entitlements: ["楼栋与户号", "基础统计"],
        },
      ];
    } else if (api === "/subscription/current") {
      data = {
        subscription_id: "sub-1",
        tenant_id: tenantId,
        status: "trial",
        source: "trial",
        starts_at: "2026-10-01T00:00:00Z",
        ends_at: "2026-10-31T00:00:00Z",
        grace_ends_at: null,
        access_ends_at: "2026-11-21T00:00:00Z",
        remaining_days: 28,
        access_mode: "full",
        plan: {
          plan_id: "plan-pro",
          code: "professional",
          name: "新人首月免费",
          trial_days: 30,
          price: {
            currency: "CNY",
            monthly_cents: null,
            annual_cents: null,
            purchasable: false,
          },
          entitlements: [],
        },
      };
    } else if (api === "/entitlements/current") {
      data = {
        entitlements: [
          {
            code: "building.enabled",
            name: "楼栋与户号",
            description: "维护住宅楼栋、户号和基础费用。",
            kind: "boolean",
            available: true,
          },
          {
            code: "statistics.enabled",
            name: "基础统计",
            description: "查看楼栋、户号和基础结构统计。",
            kind: "boolean",
            available: true,
          },
          {
            code: "shop.enabled",
            name: "商铺管理",
            description: "维护商铺资产、经营主体与商铺费用。",
            kind: "boolean",
            available: true,
          },
        ],
      };
    } else {
      status = 404;
    }

    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(
        status >= 400
          ? {
              error: {
                code: "TEST_UNAVAILABLE",
                message: "VIP 卡片移除验收：接口不可用",
                request_id: "vip-removal-test",
                details: {},
              },
            }
          : { data, meta: { request_id: "vip-removal-test" } },
      ),
    });
  });
}

test("VIP 页面不再显示顶部套餐大卡片", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/subscription/index");

  await expect(page.getByText("VIP会员", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("当前权益", { exact: true })).toBeVisible();
  await expect(page.locator(".vip-hero")).toHaveCount(0);
  await expect(page.getByText("新人首月免费", { exact: true })).toHaveCount(0);
  await expect(page.getByText("剩余天数", { exact: true })).toHaveCount(0);
  await expect(page.getByText("可用套餐", { exact: true })).toBeVisible();

  await page.screenshot({
    path: path.join(evidenceDirectory, "01-vip-without-hero-390.png"),
    fullPage: true,
    animations: "disabled",
  });
});
