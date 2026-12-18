import { expect, test, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";

import { shootWithRetry } from "./support/screenshot";

/**
 * 「我的」模块及其全部子页的现状截图，供设计评审使用。
 */
const evidence = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261017-profile-module-review/ui-h5",
);
const tenantId = "11111111-1111-4111-8111-111111111111";
const communityId = "22222222-2222-4222-8222-222222222222";
const permissions = [
  "building.read",
  "building.write",
  "shop.read",
  "shop.write",
  "parking.read",
  "parking.write",
  "statistics.read",
  "export.execute",
  "utility_fee.write",
  "community.manage",
  "member.manage",
  "building.delete",
  "parking.delete",
  "shop.delete",
  "room_feature.read",
  "room_feature.write",
  "room_feature.statistics",
];
const session = {
  session_id: "review-session",
  user_id: "review-user",
  tenant_id: tenantId,
  community_id: communityId,
  community_timezone: "Asia/Shanghai",
  business_date: "2026-10-17",
  business_year: 2026,
  role_codes: ["OWNER"],
  permissions,
  expires_at: "2099-01-01T00:00:00Z",
};
const profile = {
  user_id: session.user_id,
  nickname: "simon",
  city_code: "110000",
  avatar_file_id: null,
  default_scope: { tenant_id: tenantId, community_id: communityId },
  version: 1,
};
const plan = {
  plan_id: "plan-1",
  code: "professional",
  name: "专业版",
  trial_days: 30,
  price: { currency: "CNY", monthly_cents: 9900, annual_cents: null, purchasable: true },
  entitlements: [],
};

async function prepare(page: Page) {
  await page.addInitScript(() => {
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: { refreshToken: "review-fixture-refresh-token-not-a-real-credential-0001", refreshExpiresAt: Date.now() + 86400000 },
      }),
    );
  });
  await page.route("**/api/v1/**", async (route) => {
    const api = new URL(route.request().url()).pathname.replace("/api/v1", "");
    const success = (data: unknown) =>
      route.fulfill({ json: { data, meta: { request_id: "profile-review" } } });

    if (api === "/auth/refresh")
      return success({
        access_token: "review-access",
        refresh_token: "review-fixture-refresh-token-not-a-real-credential-0001",
        expires_at: session.expires_at,
        refresh_expires_at: session.expires_at,
        session,
      });
    if (api === "/auth/session" || api === "/auth/session/scope") return success(session);
    if (api === "/auth/session/scopes")
      return success([
        { ...session, tenant_name: "虚构验收物业", community_name: "水岸庄园" },
      ]);
    if (api === "/profile") return success(profile);
    if (api === "/settings")
      return success({
        in_app_notifications_enabled: true,
        wechat_notifications_enabled: false,
                version: 1,
      });
    if (api === "/subscription/current")
      return success({
        subscription_id: "sub-1",
        tenant_id: tenantId,
        status: "active",
        source: "purchase",
        starts_at: "2026-10-01T00:00:00Z",
        ends_at: "2026-11-30T00:00:00Z",
        grace_ends_at: null,
        access_ends_at: "2026-11-30T00:00:00Z",
        remaining_days: 44,
        access_mode: "full",
        plan,
      });
    if (api === "/plans") return success([plan]);
    if (api === "/entitlements/current")
      return success({
        subscription_id: "sub-1",
        tenant_id: tenantId,
        plan_code: plan.code,
        subscription_status: "active",
        access_mode: "full",
        access_ends_at: "2026-11-30T00:00:00Z",
        entitlements: [
          ["building", "楼栋管理"],
          ["shop", "商铺管理"],
          ["parking", "车位管理"],
          ["export", "数据导出"],
          ["custom_rbac", "自定义角色权限"],
        ].map(([code, name]) => ({
          code: `${code}.enabled`,
          name,
          description: "仅供测试",
          kind: "boolean",
          value: true,
          available: true,
          write_allowed: true,
        })),
      });
    if (api === "/notifications/unread-count") return success({ count: 3 });
    if (api === "/notifications")
      return success({
        items: [
          {
            notification_id: "n-1",
            notification_type: "payment",
            title: "16栋 1-01 已欠费 1200 元",
            content_summary: "欠费提醒",
            tenant_id: tenantId,
            tenant_name: "虚构验收物业",
            community_id: communityId,
            community_name: "水岸庄园",
            business_type: "property_fee",
            business_id: null,
            target: null,
            read_at: null,
            is_read: false,
            created_at: new Date().toISOString(),
          },
        ],
        next_cursor: null,
        has_more: false,
      });
    if (api === "/profile/groups")
      return success([
        {
          group_id: "g-1",
          group_name: "水岸庄园物业群",
          group_status: "active",
          community_id: communityId,
          community_name: "水岸庄园",
          role_code: "OWNER",
          role_name: "负责人",
          data_scope_type: "TENANT_ALL",
          joined_at: "2026-08-01T00:00:00Z",
          is_owner_group: true,
        },
        {
          group_id: "g-2",
          group_name: "夜班巡检组",
          group_status: "active",
          community_id: communityId,
          community_name: "水岸庄园",
          role_code: "SECURITY_CLEANER",
          role_name: "保洁/保安",
          data_scope_type: "BUILDING_SET",
          joined_at: "2026-08-02T00:00:00Z",
          is_owner_group: false,
        },
        {
          group_id: "g-3",
          group_name: "商铺收费组",
          group_status: "active",
          community_id: communityId,
          community_name: "水岸庄园",
          role_code: "CLERK",
          role_name: "文员",
          data_scope_type: "COMMUNITY_SET",
          joined_at: "2026-08-03T00:00:00Z",
          is_owner_group: false,
        },
      ]);
    if (api === "/profile/access-summary")
      return success({
        roles: [{ code: "OWNER", name: "负责人" }],
        plan: { ...plan, status: "active", access_mode: "full" },
        permissions: permissions.map((code) => ({
          code,
          name: PERMISSION_LABELS[code] ?? code,
          category: "资产",
          granted: true,
          entitlement_available: true,
          write_allowed: true,
        })),
        can_manage_roles: true,
        can_manage_members: true,
        can_create_groups: true,
      });
    if (api === "/members/metadata")
      return success({
        roles: [
          { code: "OWNER", name: "负责人", assignable: false, permissions },
          {
            code: "MANAGER",
            name: "经理",
            assignable: true,
            permissions: [
              "building.read",
              "building.write",
              "parking.read",
              "parking.write",
              "shop.read",
              "shop.write",
              "statistics.read",
              "utility_fee.write",
            ],
          },
          {
            code: "SECURITY_CLEANER",
            name: "保洁/保安",
            assignable: true,
            permissions: ["building.read", "parking.read", "shop.read"],
          },
        ],
      });
    if (api === "/members")
      return success({
        items: [
          {
            membership_id: "m-1",
            group_id: "g-1",
            group_name: "水岸庄园物业群",
            community_id: communityId,
            user_id: "review-user",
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
          {
            membership_id: "m-2",
            group_id: "g-1",
            group_name: "水岸庄园物业群",
            community_id: communityId,
            user_id: "u-2",
            display_name: "张三",
            role_code: "MANAGER",
            role_name: "经理",
            data_scope_type: "BUILDING_SET",
            community_ids: [communityId],
            building_ids: ["b-1", "b-2"],
            status: "active",
            joined_at: "2026-08-05T00:00:00Z",
            left_at: null,
            version: 1,
            is_self: false,
            is_owner: false,
          },
          {
            membership_id: "m-3",
            group_id: "g-2",
            group_name: "夜班巡检组",
            community_id: communityId,
            user_id: "u-3",
            display_name: "李四",
            role_code: "SECURITY_CLEANER",
            role_name: "保洁/保安",
            data_scope_type: "COMMUNITY_SET",
            community_ids: [communityId],
            building_ids: [],
            status: "suspended",
            joined_at: "2026-08-06T00:00:00Z",
            left_at: null,
            version: 1,
            is_self: false,
            is_owner: false,
          },
        ],
        next_cursor: null,
        has_more: false,
      });
    if (api === "/members/invitations")
      return success({
        items: [
          {
            invitation_id: "inv-1",
            group_id: "g-1",
            group_name: "水岸庄园物业群",
            default_role_code: "CLERK",
            expires_at: "2026-10-18T08:00:00Z",
            max_uses: 20,
            used_count: 1,
            status: "active",
            version: 1,
          },
        ],
        next_cursor: null,
        has_more: false,
      });
    if (api === "/members/group-options")
      return success({
        items: [
          {
            id: "g-1",
            name: "水岸庄园物业群",
            community_id: communityId,
            default_role_code: "CLERK",
            default_role_name: "文员",
            invite_expires_in_hours: 24,
            invite_max_uses: 20,
          },
        ],
        next_cursor: null,
        has_more: false,
      });
    if (api === "/groups")
      return success({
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
            owner_display_name: "simon",
            invite_code: "WTR8K2",
            invite_code_expires_at: "2026-10-21T09:00:00Z",
            invite_code_used_count: 0,
            invite_code_max_uses: 20,
            can_delete: false,
          },
          {
            group_id: "g-4",
            name: "水电抄表组",
            community_id: communityId,
            community_name: "水岸庄园",
            status: "active",
            default_role_code: "UTILITY_WORKER",
            default_role_name: "水电工",
            invite_expires_in_hours: 24,
            invite_max_uses: 5,
            active_member_count: 5,
            active_invitation_count: 1,
            resources: { building_ids: ["b-1"], shop_ids: [], parking_ledger_ids: [], all_community: false },
            version: 1,
            is_owner_group: false,
            is_group_owner: true,
            owner_display_name: "simon",
            invite_code: "ELEC42",
            invite_code_expires_at: "2026-10-21T09:00:00Z",
            invite_code_used_count: 2,
            invite_code_max_uses: 5,
            can_delete: true,
          },
          {
            group_id: "g-5",
            name: "旧车队组",
            community_id: communityId,
            community_name: "水岸庄园",
            status: "inactive",
            default_role_code: "CLERK",
            default_role_name: "文员",
            invite_expires_in_hours: 24,
            invite_max_uses: 20,
            active_member_count: 0,
            active_invitation_count: 0,
            resources: { building_ids: [], shop_ids: [], parking_ledger_ids: [], all_community: false },
            version: 1,
            is_owner_group: false,
            is_group_owner: true,
            owner_display_name: "simon",
            invite_code: null,
            invite_code_expires_at: null,
            invite_code_used_count: 0,
            invite_code_max_uses: 0,
            can_delete: true,
          },
        ],
        assignable_roles: [{ code: "MANAGER", name: "经理" }],
        next_cursor: null,
        has_more: false,
      });
    if (api === "/roles")
      return success({
        roles: [
          {
            role_id: "r-1",
            code: "OWNER",
            name: "负责人",
            description: "创建小区时自动生成",
            is_system: true,
            is_assignable: false,
            member_count: 1,
            permissions,
            version: 1,
          },
        ],
        assignable_permissions: permissions.map((code) => ({
          code,
          name: PERMISSION_LABELS[code] ?? code,
          category: "资产",
          risk_level: "low",
        })),
      });
    if (api.startsWith("/audit-logs") || api.startsWith("/audit"))
      return success({
        items: [
          {
            audit_id: "a-1",
            action: "profile.update",
            actor_user_id: session.user_id,
            actor_display_name: "simon",
            target_type: "profile",
            target_id: session.user_id,
            result: "success",
            reason: null,
            request_id: "review-1",
            created_at: new Date().toISOString(),
            details: {},
          },
        ],
        next_cursor: null,
        has_more: false,
      });
    if (api.includes("import"))
      return success({ templates: [], jobs: [], items: [], next_cursor: null, has_more: false });
    if (api === "/profile/avatar/content") {
      return route.fulfill({
        status: 200,
        contentType: "image/png",
        body: Buffer.from(
          "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
          "base64",
        ),
      });
    }
    return success({});
  });
}

const PERMISSION_LABELS: Record<string, string> = {
  "community.manage": "小区管理",
  "building.read": "楼栋查看",
  "building.write": "楼栋编辑",
  "building.delete": "楼栋删除",
  "parking.read": "车位查看",
  "parking.write": "车位编辑",
  "parking.delete": "车位删除",
  "shop.read": "商铺查看",
  "shop.write": "商铺编辑",
  "shop.delete": "商铺删除",
  "statistics.read": "统计查看",
  "export.execute": "Excel 导出",
  "utility_fee.write": "水电费登记",
  "member.manage": "成员管理",
  "room_feature.read": "户号特征查看",
  "room_feature.write": "户号特征编辑",
  "room_feature.statistics": "户号特征统计",
};

const pages = [
  { name: "01-profile", route: "pages/profile/index", text: "账户管理" },
  { name: "02-account", route: "pages/profile/account/index", text: "名称与 Logo" },
  { name: "03-settings", route: "pages/profile/settings/index", text: "系统设置" },
  { name: "04-notifications", route: "pages/profile/notifications/index", text: "消息通知" },
  { name: "05-groups", route: "pages/profile/groups/index", text: "我加入的群组" },
  { name: "06-members", route: "pages/profile/members/index", text: "团队成员" },
  { name: "07-subscription", route: "pages/profile/subscription/index", text: "VIP会员" },
  { name: "08-permissions", route: "pages/profile/permissions/index", text: "权限说明" },
  { name: "09-roles", route: "pages/profile/roles/index", text: "角色" },
  { name: "10-audit", route: "pages/profile/audit/index", text: "操作记录" },
  { name: "11-import", route: "pages/profile/import/index", text: "批量导入" },
];

test("「我的」模块与全部子页现状截图", async ({ page }) => {
  const seen = new Set<string>();
  page.on("request", (req) => {
    const u = req.url();
    if (u.includes("/api/v1/")) seen.add(new URL(u).pathname.replace("/api/v1", ""));
  });
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  for (const target of pages) {
    await page.goto(`/#/${target.route}`);
    await page.waitForTimeout(1200);
    await shootWithRetry(page, evidence, target.name);
  }
  console.log("REQUESTED_APIS", JSON.stringify([...seen].sort()));
  expect(pages.length).toBe(11);
});
