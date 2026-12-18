import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { shootWithRetry } from "./support/screenshot";

/**
 * 「我的」子页改版证据：公共段/行组件落到系统设置、消息通知、个人资料三个页面上。
 * 设计稿：design-preview/profile-subpages-redesign/index.html
 */
const evidence = path.resolve(process.cwd(), "../harness/evidence/runs/20261015-profile-subpages/ui-h5");
const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";

function shoot(page: Page, name: string) {
  // 退避重试：Windows 上文件会被杀毒/索引短暂占用
  return shootWithRetry(page, evidence, name);
}

const hoursAgo = (hours: number) => new Date(Date.now() - hours * 3600_000).toISOString();

/** 按"当天 0 点 + 偏移"造时间：通知按自然日分组，用 hoursAgo 会在凌晨跨天导致断言不稳。 */
function todayAt(hours: number, minutes = 0): string {
  const date = new Date();
  date.setHours(hours, minutes, 0, 0);
  return date.toISOString();
}

/** 昨天的同一时刻。 */
function yesterdayAt(hours: number, minutes = 0): string {
  const date = new Date();
  date.setDate(date.getDate() - 1);
  date.setHours(hours, minutes, 0, 0);
  return date.toISOString();
}

async function prepare(page: Page) {
  const permissions = ["building.read", "statistics.read"];
  const summary = {
    session_id: "s", user_id: "u", tenant_id: tenantId, community_id: communityId,
    community_timezone: "Asia/Shanghai", business_date: "2026-10-15", business_year: 2026,
    role_codes: ["OWNER"], permissions, expires_at: "2099-01-01T00:00:00Z",
  };
  await page.addInitScript(() => {
    localStorage.setItem("property-auth-refresh-v1", JSON.stringify({
      type: "object",
      data: { refreshToken: "fake-profile-subpages-for-test-only", refreshExpiresAt: Date.now() + 86400000 },
    }));
  });
  await page.route("http://127.0.0.1:8000/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const api = url.pathname.replace("/api/v1", "");
    let data: unknown = {};
    if (api === "/auth/refresh") {
      data = { access_token: "fake", refresh_token: "fake-profile-subpages-for-test-only", expires_at: summary.expires_at, refresh_expires_at: summary.expires_at, session: summary };
    } else if (api === "/auth/session" || api === "/auth/session/scope") {
      data = summary;
    } else if (api === "/auth/session/scopes") {
      data = [{ tenant_id: tenantId, tenant_name: "虚构验收物业", community_id: communityId, community_name: "水岸庄园", community_timezone: "Asia/Shanghai", role_codes: ["OWNER"], permissions }];
    } else if (api === "/settings") {
      data = { in_app_notifications_enabled: true, wechat_notifications_enabled: false, version: 1 };
    } else if (api === "/profile") {
      data = { user_id: "u", nickname: "simon", city_code: null, avatar_file_id: null, default_scope: null, version: 1 };
    } else if (api === "/subscription/current") {
      data = { subscription_id: "sub-1", tenant_id: tenantId, status: "trial", source: "trial", starts_at: hoursAgo(240), ends_at: hoursAgo(-288), grace_ends_at: null, access_ends_at: hoursAgo(-288), remaining_days: 12, access_mode: "full", plan: { code: "professional", name: "专业版", price_cents: 9900, price_period: "month", period_days: 30 } };
    } else if (api === "/entitlements/current") {
      data = { entitlements: [{ code: "parking.enabled", name: "车位管理", kind: "boolean", available: true }] };
    } else if (api === "/notifications/unread-count") {
      data = { count: 2 };
    } else if (api.startsWith("/notifications")) {
      data = {
        items: [
          { notification_id: "n-1", notification_type: "payment", title: "16栋 1-01 已欠费 1200 元", content_summary: "欠费提醒", tenant_id: tenantId, tenant_name: "虚构验收物业", community_id: communityId, community_name: "水岸庄园", business_type: "property_fee", business_id: null, target: { route: "/pages/building/index", label: "查看户号" }, read_at: null, is_read: false, created_at: todayAt(9, 30) },
          { notification_id: "n-2", notification_type: "system", title: "试用版还有 12 天到期", content_summary: "到期提醒", tenant_id: tenantId, tenant_name: "虚构验收物业", community_id: communityId, community_name: "水岸庄园", business_type: "subscription", business_id: null, target: null, read_at: null, is_read: false, created_at: todayAt(8, 10) },
          { notification_id: "n-3", notification_type: "team", title: "张三 加入了水岸庄园物业群", content_summary: "成员变动", tenant_id: tenantId, tenant_name: "虚构验收物业", community_id: communityId, community_name: "水岸庄园", business_type: "group", business_id: null, target: null, read_at: yesterdayAt(15), is_read: true, created_at: yesterdayAt(14, 40) },
        ],
        next_cursor: null,
        has_more: false,
      };
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ data, meta: { request_id: "profile-subpages" } }) });
  });
}

test("系统设置：标签颜色常显 + 开关状态", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/settings/index");
  await expect(page.locator(".group-section").first()).toBeVisible();
  // 标签目录直接展示颜色和名称，不写死数量、不折叠。
  await expect(page.getByTestId("room-mark-catalog")).toBeVisible();
  await expect(page.locator(".settings-mark")).toHaveCount(8);
  await expect(page.getByText("6 种标签颜色", { exact: true })).toHaveCount(0);
  await expect(page.getByTestId("in-app-notifications")).toBeVisible();
  await expect(page.getByTestId("wechat-notifications")).toBeVisible();
  await expect(page.getByTestId("clear-local-cache")).toBeVisible();
  await shoot(page, "01-settings-mark-colors");
});

test("消息通知：日期分组 + 相对时间 + 未读胶囊 + 表头全部已读", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/notifications/index");
  await expect(page.getByTestId("notification-n-1")).toBeVisible();
  // 按自然日分组：第一条在"今天"、第二条在"昨天"。
  // 这里只验分组标签与顺序，不钉死当天的未读数——凌晨跑时"几小时前"会落到前一天。
  const dayLabels = await page.locator(".notifications-day").allInnerTexts();
  expect(dayLabels[0]).toMatch(/^今天/);
  expect(dayLabels[1]).toMatch(/^昨天/);
  // 相对时间：最近一条用"刚刚/分钟前"
  // 相对时间用相对表达，不显示绝对日期
  await expect(page.getByTestId("notification-n-1")).toContainText(/刚刚|分钟前|小时前/);
  await expect(page.locator(".notification-row__unread")).toHaveCount(2);
  await expect(page.getByTestId("notifications-read-all")).toBeVisible();
  await shoot(page, "03-notifications-grouped");
});

test("个人资料：身份不重复、默认小区可选、取消与保存并排", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/account/index");
  await expect(page.locator(".account-identity")).toBeVisible();
  // 身份块不再重复展示小区（那一项在表单里叫「默认进入的小区」）
  await expect(page.locator(".account-identity")).not.toContainText("水岸庄园");
  await expect(page.getByTestId("cancel-profile")).toBeVisible();
  await expect(page.getByTestId("save-profile")).toBeVisible();

  // 名称占第一行、职位在第二行：两行必须纵向错开，且名称字号更大
  const name = await page.locator(".account-identity__name").boundingBox();
  const role = await page.locator(".account-identity__role").boundingBox();
  expect(name).not.toBeNull();
  expect(role).not.toBeNull();
  expect(role!.y).toBeGreaterThanOrEqual(name!.y + name!.height - 2);
  const nameFont = await page
    .locator(".account-identity__name")
    .evaluate((node) => parseFloat(getComputedStyle(node).fontSize));
  const roleFont = await page
    .locator(".account-identity__role")
    .evaluate((node) => parseFloat(getComputedStyle(node).fontSize));
  expect(nameFont).toBeGreaterThan(roleFont);

  await shoot(page, "04-account");
});
