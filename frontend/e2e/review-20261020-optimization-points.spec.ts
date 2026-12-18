import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

/**
 * 2026-10-20 UX 评审定位截图：
 * 1) 「我的」页分组标题与菜单项都叫「系统设置」；
 * 2) 商铺详情「关联与凭证」卡入口密度；
 * 3) 群组卡邀请码可点击复制但没有复制图标/提示；
 * 4) 旧后端缺 0059 字段时，群组邀请码到期/用量信息整行消失。
 */
const evidence = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261020-ux-review-points/ui-h5",
);
const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";
const permissions = [
  "building.read",
  "building.write",
  "shop.read",
  "shop.write",
  "shop.delete",
  "parking.read",
  "parking.write",
  "statistics.read",
  "member.manage",
  "community.manage",
];

type Mark = {
  selector: string;
  label: string;
  dashed?: boolean;
  labelPos?: "above" | "below" | "right";
};

/**
 * 用 fixed 定位的批注框圈出问题位置。先滚动目标到视口内再截图。
 */
async function annotate(
  page: Page,
  marks: Mark[],
  scrollSelector = marks[0]?.selector,
  legendBottom = false,
) {
  await page.evaluate((selector) => {
    document.querySelectorAll("[data-review-mark]").forEach((node) => node.remove());
    const target = selector ? document.querySelector(selector) : null;
    target?.scrollIntoView({ block: "center", behavior: "instant" });
  }, scrollSelector);
  await page.waitForTimeout(250);
  await page.evaluate(({ items, legendBottom: useLegend }) => {
    document.querySelectorAll("[data-review-mark]").forEach((node) => node.remove());
    const placed: Array<{ top: number; bottom: number }> = [];
    items.forEach((item, index) => {
      const target = document.querySelector(item.selector);
      if (!target) return;
      const rect = target.getBoundingClientRect();
      const box = document.createElement("div");
      box.setAttribute("data-review-mark", "");
      box.style.cssText = [
        "position:fixed",
        `left:${Math.max(2, rect.left - 5)}px`,
        `top:${Math.max(2, rect.top - 5)}px`,
        `width:${Math.min(window.innerWidth - 4, rect.width + 10)}px`,
        `height:${rect.height + 10}px`,
        `border:2px ${item.dashed ? "dashed" : "solid"} #e11d48`,
        "border-radius:8px",
        "box-sizing:border-box",
        "pointer-events:none",
        "z-index:2147483000",
      ].join(";");
      if (useLegend) {
        const badge = document.createElement("span");
        badge.textContent = String(index + 1);
        badge.style.cssText = [
          "position:absolute",
          "left:-2px",
          "top:-11px",
          "min-width:18px",
          "height:18px",
          "padding:0 4px",
          "border-radius:9px",
          "background:#e11d48",
          "color:#fff",
          "font:700 11px/18px -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif",
          "text-align:center",
          "box-sizing:border-box",
        ].join(";");
        box.append(badge);
        document.body.append(box);
        return;
      }
      const label = document.createElement("div");
      label.textContent = `${index + 1}. ${item.label}`;
      let left = Math.max(2, rect.left - 5);
      let top: number;
      if (item.labelPos === "right") {
        left = Math.min(window.innerWidth - 12, rect.right + 8);
        top = Math.max(2, rect.top);
      } else if (item.labelPos === "below" || rect.top <= 44) {
        top = rect.bottom + 8;
      } else {
        top = rect.top - 32;
      }
      // 同一区域的多条批注错开，避免标签互相盖住
      for (let guard = 0; guard < 24; guard += 1) {
        const clash = placed.some(
          (prev) => top < prev.bottom + 3 && top + 23 > prev.top,
        );
        if (!clash) break;
        top += top + 40 < window.innerHeight ? 30 : -30;
      }
      top = Math.max(2, Math.min(window.innerHeight - 26, top));
      placed.push({ top, bottom: top + 23 });
      label.style.cssText = [
        "position:fixed",
        `left:${left}px`,
        `top:${top}px`,
        "max-width:" + Math.max(120, window.innerWidth - left - 8) + "px",
        "background:#e11d48",
        "color:#fff",
        "font:600 12px/1.4 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif",
        "padding:3px 8px",
        "border-radius:6px",
        "white-space:nowrap",
        "overflow:hidden",
        "text-overflow:ellipsis",
        "pointer-events:none",
        "z-index:2147483001",
      ].join(";");
      document.body.append(box, label);
    });
    if (!useLegend) return;
    const lineHeight = 26;
    const startTop = window.innerHeight - 80 - items.length * lineHeight;
    items.forEach((item, index) => {
      const legend = document.createElement("div");
      legend.textContent = `${index + 1}. ${item.label}`;
      legend.style.cssText = [
        "position:fixed",
        "left:8px",
        `top:${startTop + index * lineHeight}px`,
        "max-width:" + (window.innerWidth - 16) + "px",
        "background:#e11d48",
        "color:#fff",
        "font:600 12px/1.4 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif",
        "padding:4px 8px",
        "border-radius:6px",
        "white-space:nowrap",
        "overflow:hidden",
        "text-overflow:ellipsis",
        "pointer-events:none",
        "z-index:2147483001",
      ].join(";");
      document.body.append(legend);
    });
  }, { items: marks, legendBottom });
  await page.waitForTimeout(120);
}

async function shoot(page: Page, name: string) {
  fs.mkdirSync(evidence, { recursive: true });
  await page.screenshot({
    path: path.join(evidence, `${name}.png`),
    animations: "disabled",
  });
}

const session = {
  session_id: "review-session",
  user_id: "review-user",
  tenant_id: tenantId,
  community_id: communityId,
  community_timezone: "Asia/Shanghai",
  business_date: "2026-10-20",
  business_year: 2026,
  role_codes: ["OWNER"],
  permissions,
  expires_at: "2099-01-01T00:00:00Z",
};

async function mockBase(page: Page, apiBase: string) {
  await page.addInitScript(() => {
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: {
          refreshToken: "review-fixture-refresh-token-not-a-real-credential-0002",
          refreshExpiresAt: Date.now() + 86400000,
        },
      }),
    );
  });
  await page.route(`${apiBase}/**`, async (route) => {
    const api = new URL(route.request().url()).pathname.replace("/api/v1", "");
    const success = (data: unknown) =>
      route.fulfill({ json: { data, meta: { request_id: "ux-review-points" } } });

    if (api === "/auth/refresh")
      return success({
        access_token: "review-access",
        refresh_token: "review-fixture-refresh-token-not-a-real-credential-0002",
        expires_at: session.expires_at,
        refresh_expires_at: session.expires_at,
        session,
      });
    if (api === "/auth/session" || api === "/auth/session/scope") return success(session);
    if (api === "/auth/session/scopes")
      return success([
        {
          tenant_id: tenantId,
          tenant_name: "虚构验收物业",
          community_id: communityId,
          community_name: "水岸庄园",
          community_timezone: "Asia/Shanghai",
          role_codes: ["OWNER"],
          permissions,
        },
      ]);
    if (api === "/profile")
      return success({
        user_id: session.user_id,
        nickname: "simon",
        city_code: "110000",
        avatar_file_id: null,
        default_scope: { tenant_id: tenantId, community_id: communityId },
        version: 1,
      });
    if (api === "/settings")
      return success({
        in_app_notifications_enabled: true,
        wechat_notifications_enabled: false,
                version: 1,
      });
    if (api === "/subscription/current")
      return success({
        subscription_id: "sub-review",
        tenant_id: tenantId,
        status: "active",
        source: "purchase",
        starts_at: "2026-10-01T00:00:00Z",
        ends_at: "2026-11-30T00:00:00Z",
        grace_ends_at: null,
        access_ends_at: "2026-11-30T00:00:00Z",
        remaining_days: 41,
        access_mode: "full",
        plan: {
          plan_id: "plan-review",
          code: "professional",
          name: "专业版",
          trial_days: 30,
          price: { currency: "CNY", monthly_cents: 9900, annual_cents: null, purchasable: true },
          entitlements: [],
        },
      });
    if (api === "/plans")
      return success([
        {
          plan_id: "plan-review",
          code: "professional",
          name: "专业版",
          trial_days: 30,
          price: { currency: "CNY", monthly_cents: 9900, annual_cents: null, purchasable: true },
          entitlements: [],
        },
      ]);
    if (api === "/entitlements/current")
      return success({
        subscription_id: "sub-review",
        tenant_id: tenantId,
        plan_code: "professional",
        subscription_status: "active",
        access_mode: "full",
        access_ends_at: "2026-11-30T00:00:00Z",
        entitlements: [
          ["shop", "商铺管理"],
          ["parking", "车位管理"],
          ["building", "楼栋管理"],
          ["export", "数据导出"],
        ].map(([code, name]) => ({
          code: `${code}.enabled`,
          name,
          description: "仅用于界面评审",
          kind: "boolean",
          value: true,
          available: true,
          write_allowed: true,
        })),
      });
    if (api === "/notifications/unread-count") return success({ count: 3 });
    if (api === "/notifications") return success({ items: [], next_cursor: null, has_more: false });
    if (api === "/profile/access-summary")
      return success({
        can_manage_members: true,
        can_manage_roles: true,
        can_manage_groups: true,
        is_tenant_owner: true,
        can_create_groups: true,
      });
    if (api === "/communities")
      return success({
        items: [
          {
            community_id: communityId,
            tenant_id: tenantId,
            name: "水岸庄园",
            city_code: null,
            has_address: true,
            logo_file_id: null,
            timezone: "Asia/Shanghai",
            status: "active",
            version: 1,
            building_count: 16,
            room_count: 64,
            shop_count: 2,
            parking_ledger_count: 1,
            created_at: "2026-08-01T00:00:00Z",
            updated_at: "2026-08-01T00:00:00Z",
            protection: { has_business_data: true, can_deactivate: true, can_delete: false, reasons: [] },
          },
        ],
      });
    if (api === "/members/metadata")
      return success({
        roles: [{ code: "OWNER", name: "负责人", assignable: false, permissions }],
        communities: [{ community_id: communityId, name: "水岸庄园" }],
        total_members: 1,
        active_invitation_count: 1,
        unused_invitation_count: 1,
      });
    return success({});
  });
}

test("我的：设置分组与系统设置菜单层级清晰", async ({ page }) => {
  await mockBase(page, "http://127.0.0.1:8000/api/v1");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/index");
  await expect(page.getByTestId("profile-menu-system")).toBeVisible();
  await expect(
    page.locator('[data-testid="profile-menu-system"] .profile-menu__heading'),
  ).toHaveText("设置与支持");
  await annotate(page, [
    {
      selector: '[data-testid="profile-menu-system"] .profile-menu__heading',
      label: "分组标题：设置与支持",
      labelPos: "right",
    },
    {
      selector: '[data-testid="profile-action-settings"]',
      label: "菜单项：系统设置",
    },
  ]);
  await shoot(page, "01-profile-settings-hierarchy");
});

test("商铺详情：关联与凭证入口密度", async ({ page }) => {
  const apiBase = "http://127.0.0.1:8000/api/v1";
  await mockBase(page, apiBase);
  const shopId = "55555555-5555-4555-8555-555555555555";
  const shop = {
    shop_id: shopId,
    shop_no: "205",
    building_id: null,
    building_name: null,
    floor_no: 1,
    area_sqm: "12.00",
    business_type: "retail",
    operation_status: "vacant",
    usage_type: "shop",
    name: "虚构便利店",
    contact_name: "殷文炫",
    contact_phone: "14300004412",
    business_hours: "09:00-22:00",
    address: "1层101",
    remark: "",
    status: "active",
    version: 1,
    has_remark: false,
  };
  await page.route(`${apiBase}/shops*`, async (route) => {
    await route.fulfill({
      json: { data: { items: [shop], next_cursor: null, has_more: false }, meta: { request_id: "ux-review-shops" } },
    });
  });
  await page.route(`${apiBase}/shops/${shopId}/aggregate*`, async (route) => {
    await route.fulfill({
      json: {
        data: {
          shop,
          subjects: { shop_id: shopId, items: [], total: 0 },
          files: [],
        },
        meta: { request_id: "ux-review-shop-aggregate" },
      },
    });
  });
  await page.route(`${apiBase}/shops/${shopId}/bills*`, async (route) => {
    await route.fulfill({ json: { data: { shop_id: shopId, items: [], total: 0 }, meta: { request_id: "ux-review-shop-bills" } } });
  });
  for (const suffix of ["utility-meters", "utility-records"]) {
    await page.route(`${apiBase}/shops/${shopId}/${suffix}*`, async (route) => {
      await route.fulfill({
        json: {
          data: { room_id: null, shop_id: shopId, parking_space_id: null, items: [], total: 0 },
          meta: { request_id: "ux-review-shop-utility" },
        },
      });
    });
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  await page.getByTestId("shop-card").first().click();
  await expect(page.getByText("关联与凭证", { exact: true })).toBeVisible();
  await expect(page.getByTestId("shop-owner-chip-create")).toHaveCount(0);
  await expect(page.getByTestId("shop-tenant-chip-create")).toHaveCount(0);
  await expect(
    page.getByTestId("shop-card-toggle-owner").getByText("未登记", { exact: true }),
  ).toBeVisible();
  await page.evaluate(() => {
    const title = Array.from(document.querySelectorAll(".shop-section__title")).find(
      (node) => node.textContent?.trim() === "关联与凭证",
    );
    title?.setAttribute("data-review-anchor", "relation-card");
  });
  await annotate(
    page,
    [
      {
        selector: '[data-testid="shop-card-toggle-owner"]',
        label: "业主行：整行即添加，行内只留“绑定已有主体”",
      },
      {
        selector: '[data-testid="shop-card-toggle-tenant"]',
        label: "租户行：同样 2 个入口",
      },
    ],
    '[data-review-anchor="relation-card"]',
    true,
  );
  await shoot(page, "02-shop-relation-card-density");
});

function groupFixtures(legacyBackend: boolean) {
  const inviteMeta = legacyBackend
    ? {}
    : {
        invite_code_expires_at: "2026-10-21T09:00:00Z",
        invite_code_used_count: 0,
        invite_code_max_uses: 20,
      };
  return {
    profileGroups: [
      {
        group_id: "g-1",
        group_name: "水岸庄园物业群",
        group_status: "active",
        community_id: communityId,
        community_name: "水岸庄园",
        role_code: "OWNER",
        role_name: "负责人",
        data_scope_type: "COMMUNITY_SET",
        joined_at: "2026-08-01T00:00:00Z",
        is_owner_group: true,
        is_group_owner: false,
        invite_code: "JZHV37",
        ...inviteMeta,
      },
    ],
    groups: [
      {
        group_id: "g-1",
        name: "水岸庄园物业群",
        community_id: communityId,
        community_name: "水岸庄园",
        status: "active",
        default_role_code: "CLERK",
        default_role_name: "文员",
        invite_expires_in_hours: 24,
        invite_max_uses: 20,
        active_member_count: 6,
        active_invitation_count: 1,
        resources: { building_ids: [], shop_ids: [], parking_ledger_ids: [], all_community: true },
        version: 1,
        is_owner_group: true,
        is_group_owner: true,
        invite_code: "JZHV37",
        ...inviteMeta,
        can_delete: false,
      },
    ],
  };
}

async function prepareGroups(page: Page, legacyBackend: boolean) {
  await mockBase(page, "http://127.0.0.1:8000/api/v1");
  const fixtures = groupFixtures(legacyBackend);
  await page.route("http://127.0.0.1:8000/api/v1/profile/groups*", async (route) => {
    await route.fulfill({ json: { data: fixtures.profileGroups, meta: { request_id: "ux-review-profile-groups" } } });
  });
  await page.route("http://127.0.0.1:8000/api/v1/groups*", async (route) => {
    await route.fulfill({
      json: {
        data: {
          groups: fixtures.groups,
          assignable_roles: [
            { code: "MANAGER", name: "小区经理" },
            { code: "SECURITY_CLEANER", name: "保洁/保安" },
          ],
          next_cursor: null,
          has_more: false,
        },
        meta: { request_id: "ux-review-groups" },
      },
    });
  });
}

test("我的群组：邀请码复制入口有图标和可访问名称", async ({ page }) => {
  await prepareGroups(page, false);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/groups/index");
  const invite = page.locator(".membership-row__invite");
  await expect(invite).toContainText("邀请码 JZHV37");
  await expect(invite).toHaveAttribute("aria-label", "复制邀请码");
  await expect(invite.locator(".app-icon")).toHaveCount(1);
  await annotate(
    page,
    [
      {
        selector: ".membership-row__invite",
        label: "邀请码 chip 带复制图标和 aria-label",
      },
      {
        selector: ".membership-row__invite-meta",
        label: "到期/用量仍单独一行",
      },
    ],
    ".membership-row",
    true,
  );
  await shoot(page, "03-group-invite-copy-affordance");
});

test("旧后端：成员统计的未使用邀请码兜底为 0", async ({ page }) => {
  const apiBase = "http://127.0.0.1:8000/api/v1";
  await mockBase(page, apiBase);
  await page.route(`${apiBase}/members*`, async (route) => {
    await route.fulfill({
      json: {
        data: {
          items: [
            {
              membership_id: "m-1",
              group_id: "g-1",
              group_name: "水岸庄园物业群",
              community_id: communityId,
              user_id: session.user_id,
              display_name: "simon",
              role_code: "OWNER",
              role_name: "负责人",
              data_scope_type: "TENANT_ALL",
              community_ids: [communityId],
              building_ids: [],
              status: "active",
              joined_at: "2026-08-01T00:00:00Z",
              left_at: null,
              version: 1,
              is_self: true,
              is_owner: true,
            },
          ],
          next_cursor: null,
          has_more: false,
        },
        meta: { request_id: "ux-review-members-legacy" },
      },
    });
  });
  await page.route(`${apiBase}/members/metadata*`, async (route) => {
    await route.fulfill({
      json: {
        data: {
          roles: [{ code: "OWNER", name: "负责人", assignable: false, permissions }],
          communities: [{ community_id: communityId, name: "水岸庄园" }],
          total_members: 1,
          active_invitation_count: 1,
          // 旧后端没有 unused_invitation_count
        },
        meta: { request_id: "ux-review-members-metadata-legacy" },
      },
    });
  });
  await page.route(`${apiBase}/roles*`, async (route) => {
    await route.fulfill({
      json: {
        data: { permissions: [], system_roles: [], custom_roles: [] },
        meta: { request_id: "ux-review-roles-legacy" },
      },
    });
  });
  await page.route(`${apiBase}/members/group-options*`, async (route) => {
    await route.fulfill({
      json: {
        data: { items: [], next_cursor: null, has_more: false },
        meta: { request_id: "ux-review-group-options-legacy" },
      },
    });
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/members/index");
  await expect(page.getByTestId("member-stats")).toBeVisible();
  await expect(page.locator(".member-stat").nth(2).locator(".member-stat__value")).toHaveText("—");
  await annotate(
    page,
    [
      {
        selector: ".member-stat:nth-child(3)",
        label: "旧后端缺该字段时显示 —，不再误报为 0",
      },
    ],
    '[data-testid="member-stats"]',
    true,
  );
  await shoot(page, "05-members-unused-invitation-unknown");
});

test("旧后端：缺 0059 字段时到期/用量整行消失", async ({ page }) => {
  await prepareGroups(page, true);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/groups/index");
  await expect(page.locator(".membership-row__invite")).toContainText("邀请码 JZHV37");
  await expect(page.locator(".membership-row__invite-meta")).toHaveCount(0);
  await annotate(
    page,
    [
      {
        selector: ".membership-row__invite",
        label: "旧后端只返回邀请码，没有到期时间与用量字段",
      },
      {
        selector: ".membership-row__copy",
        label: "这里缺少“到期 · 已用/上限”行（0059 后端才返回）",
        dashed: true,
      },
    ],
    ".membership-row",
    true,
  );
  await shoot(page, "04-group-invite-meta-missing-old-backend");
});
