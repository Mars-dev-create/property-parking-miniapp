import { expect, test, type Page, type Route } from "@playwright/test";
import path from "node:path";

const apiPrefix = "http://127.0.0.1:8000/api/v1";
const tenantId = "11111111-1111-4111-8111-111111111111";
const firstCommunityId = "22222222-2222-4222-8222-222222222222";
const secondCommunityId = "33333333-3333-4333-8333-333333333333";

const scopes = [
  {
    tenant_id: tenantId,
    tenant_name: "宏景物业",
    community_id: firstCommunityId,
    community_name: "锦云府一期",
    community_timezone: "Asia/Shanghai",
    role_codes: ["OWNER"],
    permissions: ["building.read", "community.manage"],
  },
  {
    tenant_id: tenantId,
    tenant_name: "宏景物业",
    community_id: secondCommunityId,
    community_name: "锦云府二期",
    community_timezone: "Asia/Shanghai",
    role_codes: ["GENERAL_MANAGER"],
    permissions: ["building.read", "community.manage"],
  },
];

function success(data: unknown, requestId: string) {
  return JSON.stringify({ data, meta: { request_id: requestId } });
}

async function fulfillApi(route: Route) {
  const request = route.request();
  const url = new URL(request.url());
  const apiPath = url.pathname.replace("/api/v1", "");
  if (apiPath === "/auth/refresh") {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success(
        {
          access_token: "access-token-workspace-test",
          refresh_token: "refresh-token-workspace-test-that-is-long-enough",
          expires_at: "2099-08-17T14:00:00+08:00",
          refresh_expires_at: "2099-09-17T14:00:00+08:00",
          session: {
            session_id: "session-workspace",
            user_id: "user-workspace",
            tenant_id: tenantId,
            community_id: firstCommunityId,
            community_timezone: "Asia/Shanghai",
            business_date: "2026-08-17",
            business_year: 2026,
            role_codes: ["OWNER"],
            permissions: ["building.read", "community.manage"],
            expires_at: "2099-08-17T14:00:00+08:00",
          },
        },
        "refresh-workspace",
      ),
    });
    return;
  }
  if (apiPath === "/auth/session/scopes") {
    await route.fulfill({ status: 200, contentType: "application/json", body: success(scopes, "scopes-workspace") });
    return;
  }
  if (apiPath === "/auth/session/scope") {
    const selectedId = (request.postDataJSON() as { community_id: string }).community_id;
    const selected = scopes.find((scope) => scope.community_id === selectedId) ?? scopes[0]!;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success(
        {
          session_id: "session-workspace",
          user_id: "user-workspace",
          tenant_id: selected.tenant_id,
          community_id: selected.community_id,
          community_timezone: "Asia/Shanghai",
          business_date: "2026-08-17",
          business_year: 2026,
          role_codes: selected.role_codes,
          permissions: selected.permissions,
          expires_at: "2099-08-17T14:00:00+08:00",
        },
        `scope-${selected.community_id}`,
      ),
    });
    return;
  }
  if (apiPath === "/profile") {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success(
        {
          user_id: "user-workspace",
          nickname: "项目负责人",
          city_code: "110105",
          avatar_file_id: null,
          default_scope: null,
          version: 1,
        },
        "profile-workspace",
      ),
    });
    return;
  }
  if (apiPath === "/settings") {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success(
        {
          in_app_notifications_enabled: true,
          wechat_notifications_enabled: false,
                    version: 1,
        },
        "settings-workspace",
      ),
    });
    return;
  }
  if (apiPath === "/communities") {
    await route.fulfill({ status: 200, contentType: "application/json", body: success({ items: [] }, "communities-workspace") });
    return;
  }
  if (apiPath === "/buildings") {
    await route.fulfill({ status: 200, contentType: "application/json", body: success({ items: [], next_cursor: null, has_more: false }, "buildings-workspace") });
    return;
  }
  await route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ error: { code: "NOT_FOUND", message: `未模拟 ${apiPath}`, request_id: "workspace-not-found", details: {} } }) });
}

async function loginAndOpenSettings(page: Page) {
  await page.addInitScript(
    ({ recentKey, sessionKey, storedTenantId, storedCommunityId }) => {
      localStorage.setItem(
        sessionKey,
        JSON.stringify({
          type: "object",
          data: {
            refreshToken: "refresh-token-workspace-test-that-is-long-enough",
            refreshExpiresAt: Date.now() + 86_400_000,
          },
        }),
      );
      localStorage.setItem(
        recentKey,
        JSON.stringify({
          type: "object",
          data: [
            {
              tenantId: storedTenantId,
              communityId: storedCommunityId,
            },
          ],
        }),
      );
    },
    {
      sessionKey: "property-auth-refresh-v1",
      recentKey: "property-recent-scopes-v2:user-workspace",
      storedTenantId: tenantId,
      storedCommunityId: firstCommunityId,
    },
  );
  await page.route(`${apiPrefix}/**`, fulfillApi);
  await page.goto("/#/pages/profile/settings/index");
  await expect(page.getByText("系统设置", { exact: true }).first()).toBeVisible();
}

test("业务子页不再展示当前小区切换卡片", async ({ page }) => {
  test.setTimeout(60_000);
  await page.setViewportSize({ width: 390, height: 844 });
  await loginAndOpenSettings(page);

  await expect(page.getByTestId("scope-context-trigger")).toHaveCount(0);
  await expect(page.getByTestId("scope-drawer")).toHaveCount(0);
  await expect(page.getByText("系统设置", { exact: true }).first()).toBeVisible();

  const mobileOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
  );
  expect(mobileOverflow).toBe(false);
  await page.screenshot({ path: path.resolve("test-results/evidence/scope-switcher-mobile.png"), fullPage: true, animations: "disabled" });

  await page.setViewportSize({ width: 1440, height: 1000 });
  const desktopOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
  );
  expect(desktopOverflow).toBe(false);
  await page.screenshot({ path: path.resolve("test-results/evidence/scope-switcher-desktop.png"), fullPage: true, animations: "disabled" });
});
