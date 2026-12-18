import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { shootWithRetry } from "./support/screenshot";

/**
 * 「选择小区 / 我的群组 / 成员与权限」按设计稿 v2 重排的证据。
 * 设计稿：design-preview/profile-scope-group-member-redesign-v2/index.html
 */
const evidence = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261015-scope-group-member-v2/ui-h5",
);
const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";
const secondCommunityId = "44444444-4444-4444-8444-444444444444";

function shoot(page: Page, name: string) {
  // 退避重试：Windows 上文件会被杀毒/索引短暂占用
  return shootWithRetry(page, evidence, name);
}

const member = (
  id: string,
  name: string,
  role: string,
  scope: string,
  extra: Record<string, unknown> = {},
) => ({
  membership_id: id,
  group_id: "g-1",
  group_name: "水岸庄园物业群",
  community_id: communityId,
  user_id: `u-${id}`,
  display_name: name,
  role_code:
    {
      负责人: "OWNER",
      总经理: "GENERAL_MANAGER",
      经理: "MANAGER",
      文员: "CLERK",
      会计: "ACCOUNTANT",
      "保洁/保安": "SECURITY_CLEANER",
      水电工: "UTILITY_WORKER",
    }[role] ?? "SECURITY_CLEANER",
  role_name: role,
  data_scope_type: scope,
  community_ids: [communityId],
  building_ids: scope === "BUILDING_SET" ? ["b-1", "b-2"] : [],
  status: "active",
  joined_at: "2026-08-01T00:00:00Z",
  left_at: null,
  version: 1,
  is_self: false,
  is_owner: false,
  ...extra,
});

async function prepare(page: Page) {
  const permissions = ["building.read", "member.manage", "community.manage"];
  const summary = {
    session_id: "s",
    user_id: "u",
    tenant_id: tenantId,
    community_id: communityId,
    community_timezone: "Asia/Shanghai",
    business_date: "2026-10-15",
    business_year: 2026,
    role_codes: ["OWNER"],
    permissions,
    expires_at: "2099-01-01T00:00:00Z",
  };
  await page.addInitScript(() => {
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: { refreshToken: "fake-scope-group-v2-for-test-only", refreshExpiresAt: Date.now() + 86400000 },
      }),
    );
  });
  await page.route("http://127.0.0.1:8000/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const api = url.pathname.replace("/api/v1", "");
    let data: unknown = {};
    if (api === "/auth/refresh") {
      data = {
        access_token: "fake",
        refresh_token: "fake-scope-group-v2-for-test-only",
        expires_at: summary.expires_at,
        refresh_expires_at: summary.expires_at,
        session: summary,
      };
    } else if (api === "/auth/session" || api === "/auth/session/scope") {
      data = summary;
    } else if (api === "/auth/session/scopes") {
      data = [
        { tenant_id: tenantId, tenant_name: "虚构验收物业", community_id: communityId, community_name: "水岸庄园", community_timezone: "Asia/Shanghai", role_codes: ["OWNER"], permissions },
        { tenant_id: tenantId, tenant_name: "虚构验收物业", community_id: secondCommunityId, community_name: "测试小区", community_timezone: "Asia/Shanghai", role_codes: ["MANAGER"], permissions: ["building.read"] },
      ];
    } else if (api === "/communities") {
      const meta = (
        id: string,
        name: string,
        status: string,
        buildings: number,
      ) => ({
        community_id: id,
        tenant_id: tenantId,
        name,
        city_code: null,
        has_address: true,
        logo_file_id: null,
        timezone: "Asia/Shanghai",
        status,
        version: 1,
        building_count: buildings,
        room_count: buildings * 4,
        shop_count: 2,
        parking_ledger_count: 1,
        created_at: "2026-08-01T00:00:00Z",
        updated_at: "2026-08-01T00:00:00Z",
        protection: { has_business_data: true, can_deactivate: true, can_delete: false, reasons: [] },
      });
      data = {
        items: [
          meta(communityId, "水岸庄园", "active", 16),
          meta(secondCommunityId, "测试小区", "inactive", 3),
        ],
      };
    } else if (api === "/subscription/current") {
      await route.fulfill({
        status: 404,
        json: {
          error: {
            code: "RESOURCE_NOT_FOUND",
            message: "当前物业没有订阅",
            request_id: "subscription-none",
            details: {},
          },
        },
      });
      return;
    } else if (api === "/entitlements/current") {
      data = {
        subscription_id: "sub-1",
        tenant_id: tenantId,
        plan_code: "trial",
        subscription_status: "trial",
        access_mode: "full",
        access_ends_at: "2026-11-30T00:00:00Z",
        entitlements: [
          { code: "shop.enabled", name: "商铺管理", kind: "boolean", value: true, available: false, write_allowed: false },
          { code: "parking.enabled", name: "车位管理", kind: "boolean", value: true, available: true, write_allowed: true },
        ],
      };
    } else if (api.startsWith("/shops")) {
      data = {
        items: [1, 2, 3].map((n) => ({
          shop_id: `s-${n}`,
          building_id: "b-1",
          building_name: "虚构商铺验收楼",
          shop_no: `10${n}`,
          name: `虚构商铺${n}`,
          floor_no: 1,
          area_sqm: "28.00",
          business_type: "retail",
          operation_status: "vacant",
          contact_name: null,
          contact_phone: null,
          business_hours: null,
          address: null,
          status: "active",
          version: 1,
          has_remark: false,
        })),
        next_cursor: null,
        has_more: false,
      };
    } else if (api === "/settings") {
      data = { in_app_notifications_enabled: true, wechat_notifications_enabled: false, version: 1 };
    } else if (api === "/profile") {
      data = { user_id: "u", nickname: "simon", city_code: null, avatar_file_id: null, default_scope: null, version: 1 };
    } else if (api === "/profile/groups") {
      data = [
        { group_id: "g-1", group_name: "水岸庄园物业群", group_status: "active", community_id: communityId, community_name: "水岸庄园", role_code: "OWNER", role_name: "负责人", data_scope_type: "COMMUNITY_SET", joined_at: "2026-08-01T00:00:00Z", is_owner_group: true, is_group_owner: false, invite_code: "JZHV37", invite_code_expires_at: "2026-10-21T09:00:00Z", invite_code_used_count: 0, invite_code_max_uses: 20 },
        { group_id: "g-2", group_name: "夜班巡检组", group_status: "active", community_id: communityId, community_name: "水岸庄园", role_code: "SECURITY_CLEANER", role_name: "保洁/保安", data_scope_type: "BUILDING_SET", joined_at: "2026-08-02T00:00:00Z", is_owner_group: false, is_group_owner: false, invite_code: "NIGHT1", invite_code_expires_at: "2026-10-21T09:00:00Z", invite_code_used_count: 3, invite_code_max_uses: 10 },
      ];
    } else if (api === "/profile/access-summary") {
      data = { can_manage_members: true, can_manage_roles: true, can_manage_groups: true, is_tenant_owner: true, can_create_groups: true };
    } else if (api === "/members/metadata") {
      data = {
        roles: [
          { code: "OWNER", name: "负责人", assignable: false, permissions: ["community.manage", "building.read", "building.write", "parking.read", "parking.write", "shop.read", "shop.write", "statistics.read", "export.execute", "utility_fee.write", "member.manage", "room_feature.read", "room_feature.write"] },
          { code: "GENERAL_MANAGER", name: "总经理", assignable: true, permissions: ["community.manage", "building.read", "building.write", "parking.read", "parking.write", "shop.read", "shop.write", "statistics.read", "export.execute", "utility_fee.write"] },
          { code: "MANAGER", name: "经理", assignable: true, permissions: ["building.read", "building.write", "parking.read", "parking.write", "shop.read", "shop.write", "statistics.read", "utility_fee.write"] },
          { code: "CLERK", name: "文员", assignable: true, permissions: ["building.read", "building.write", "parking.read", "shop.read", "statistics.read", "utility_fee.write"] },
          { code: "ACCOUNTANT", name: "会计", assignable: true, permissions: ["building.read", "parking.read", "shop.read", "statistics.read", "export.execute", "utility_fee.write"] },
          { code: "SECURITY_CLEANER", name: "保洁/保安", assignable: true, permissions: ["building.read", "parking.read", "shop.read"] },
          { code: "UTILITY_WORKER", name: "水电工", assignable: true, permissions: ["building.read", "parking.read", "shop.read", "statistics.read", "utility_fee.write"] },
        ],
        communities: [{ community_id: communityId, name: "水岸庄园" }],
        total_members: 7,
        active_invitation_count: 1,
        unused_invitation_count: 1,
      };
    } else if (api === "/roles") {
      data = {
        permissions: [
          { code: "building.read", name: "楼栋查看", description: "查看楼栋与户号", risk_level: "low", category: "楼栋管理" },
          { code: "building.write", name: "楼栋编辑", description: "编辑楼栋与户号", risk_level: "medium", category: "楼栋管理" },
          { code: "member.manage", name: "成员管理", description: "管理群组成员", risk_level: "high", category: "成员管理" },
        ],
        system_roles: [
          { role_id: "role-clerk", code: "CLERK", name: "文员", is_system: true, permissions: ["building.read", "building.write"], permission_count: 2, active_member_count: 1, version: 1, can_copy: true, can_edit: false, can_deactivate: false },
        ],
        custom_roles: [
          { role_id: "role-ops", code: "CUSTOM_OPS", name: "运营协管", is_system: false, permissions: ["building.read"], permission_count: 1, active_member_count: 0, version: 1, can_copy: false, can_edit: true, can_deactivate: true },
        ],
      };
    } else if (api === "/members/group-options") {
      data = {
        items: [
          { id: "g-1", name: "水岸庄园物业群", community_id: communityId, default_role_code: "SECURITY_CLEANER", default_role_name: "保洁/保安", invite_expires_in_hours: 24, invite_max_uses: 20 },
        ],
        next_cursor: null,
        has_more: false,
      };
    } else if (api === "/members/invitations") {
      data = {
        items: [
          { invitation_id: "inv-1", group_id: "g-1", group_name: "水岸庄园物业群", status: "active", used_count: 1, max_uses: 20, expires_at: "2026-10-16T08:00:00Z", created_at: "2026-10-15T08:00:00Z", can_revoke: true },
        ],
        next_cursor: null,
        has_more: false,
      };
    } else if (api.startsWith("/members/") && api.endsWith("/permissions")) {
      data = {
        membership_id: "m-3",
        role_code: "MANAGER",
        role_permissions: ["building.read", "building.write"],
        overrides: {},
        version: 1,
      };
    } else if (api === "/members") {
      data = {
        items: [
          member("m-1", "simon", "负责人", "TENANT_ALL", { is_self: true, is_owner: true }),
          member("m-2", "赵总", "总经理", "TENANT_ALL"),
          member("m-3", "张三", "经理", "BUILDING_SET"),
          member("m-3b", "张三", "文员", "COMMUNITY_SET", {
            user_id: "u-m-3",
            group_id: "g-2",
            group_name: "夜班巡检组",
          }),
          member("m-4", "王五", "文员", "COMMUNITY_SET"),
          member("m-5", "钱会计", "会计", "COMMUNITY_SET"),
          member("m-6", "李四", "保洁/保安", "COMMUNITY_SET", { status: "suspended" }),
          member("m-7", "孙师傅", "水电工", "COMMUNITY_SET"),
        ],
        next_cursor: null,
        has_more: false,
      };
    } else if (api === "/groups") {
      data = {
        groups: [
          { group_id: "g-1", name: "水岸庄园物业群", community_id: communityId, community_name: "水岸庄园", status: "active", default_role_code: "SECURITY_CLEANER", default_role_name: "保洁/保安", invite_expires_in_hours: 24, invite_max_uses: 20, active_member_count: 6, active_invitation_count: 1, resources: { building_ids: [], shop_ids: [], parking_ledger_ids: [], all_community: true }, version: 1, is_owner_group: true, is_group_owner: false, invite_code: "JZHV37", invite_code_expires_at: "2026-10-21T09:00:00Z", invite_code_used_count: 0, invite_code_max_uses: 20, can_delete: false },
          { group_id: "g-2", name: "夜班巡检组", community_id: communityId, community_name: "水岸庄园", status: "active", default_role_code: "SECURITY_CLEANER", default_role_name: "保洁/保安", invite_expires_in_hours: 12, invite_max_uses: 10, active_member_count: 4, active_invitation_count: 1, resources: { building_ids: ["b-1"], shop_ids: [], parking_ledger_ids: [], all_community: false }, version: 1, is_owner_group: false, is_group_owner: true, invite_code: "NIGHT1", invite_code_expires_at: "2026-10-21T09:00:00Z", invite_code_used_count: 3, invite_code_max_uses: 10, can_delete: true },
          { group_id: "g-3", name: "商铺收费组", community_id: communityId, community_name: "水岸庄园", status: "inactive", default_role_code: "CLERK", default_role_name: "文员", invite_expires_in_hours: 24, invite_max_uses: 5, active_member_count: 3, active_invitation_count: 0, resources: { building_ids: [], shop_ids: ["s-1"], parking_ledger_ids: [], all_community: false }, version: 1, is_owner_group: false, is_group_owner: true, invite_code: null, invite_code_expires_at: null, invite_code_used_count: 0, invite_code_max_uses: 0, can_delete: true },
        ],
        assignable_roles: [
          { code: "MANAGER", name: "小区经理" },
          { code: "SECURITY_CLEANER", name: "保洁/保安" },
        ],
        next_cursor: null,
        has_more: false,
      };
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ data, meta: { request_id: "scope-group-v2" } }),
    });
  });
}

test("选择小区：当前工作小区独立成块，列表带状态与楼栋数", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/onboarding/scopes/index");

  // 页内不再重复标题，导航栏自己说清楚
  await expect(page.getByText("选择当前工作小区")).toHaveCount(0);

  // 当前工作小区是独立一块，带「当前」徽标与状态标签
  const currentCard = page.getByTestId("scope-current-card");
  await expect(currentCard).toBeVisible();
  await expect(currentCard).toContainText("水岸庄园");
  await expect(currentCard.locator(".current-card__badge")).toHaveText("当前");
  await expect(currentCard.locator(".current-card__tags")).toContainText("有权限");

  // 列表是平铺的「我的小区（N）」，不再按组织分组
  await expect(page.locator(".scope-section__title")).toHaveText("我的小区（2）");
  await expect(page.locator(".scope-row")).toHaveCount(2);
  await expect(page.locator(".scope-row--current")).toContainText("水岸庄园");
  await expect(page.locator(".scope-copy__meta").first()).toContainText("负责人");

  // 筛选只保留「全部」与「我的负责」
  await expect(page.locator(".scope-chip")).toHaveCount(2);
  await expect(page.getByTestId("scope-filter-all")).toHaveClass(/scope-chip--on/);
  await page.getByTestId("scope-filter-owner").click();
  await expect(page.getByTestId("scope-filter-owner")).toHaveClass(/scope-chip--on/);
  await page.getByTestId("scope-filter-all").click();

  // 新增是右下角悬浮键
  await expect(page.getByTestId("scope-create-fab")).toBeVisible();
  await shoot(page, "01-scope-picker");

  // 搜索无结果时给出可行动的空态
  await page.locator(".scope-search input").fill("不存在的小区");
  await expect(page.getByText("没有匹配的小区", { exact: true })).toBeVisible();
  await shoot(page, "02-scope-picker-no-match");
});

test("我的群组：统计压成一行、群组行给成员数与默认角色", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/groups/index");
  await expect(page.getByTestId("group-stats")).toContainText("本小区共 3 个群组");
  await expect(page.getByTestId("group-stats")).toContainText("2 个使用中");
  // 三格统计卡已删除
  await expect(page.locator(".group-stats")).toHaveCount(0);
  await expect(page.locator(".membership-row").first()).toContainText("负责人");
  await expect(page.locator(".membership-row").first()).toContainText("邀请码 JZHV37");
  await expect(page.locator(".membership-row").first().locator(".membership-row__invite-meta"))
    .toContainText("已用 0/20");
  await expect(page.getByTestId("owner-group-manage")).toHaveCount(1);
  // 管理优先：g-2 既加入又管理，只出现在管理区；加入区只保留负责人组
  await expect(page.locator(".membership-row")).toHaveCount(1);
  await expect(page.locator(".group-row").first()).toContainText("位成员");
  await expect(page.locator(".group-row")).toHaveCount(2);
  await expect(page.locator(".group-status")).toHaveCount(1);
  // 每群直接展示当前唯一邀请码及到期/使用次数，不再有数量标签
  await expect(page.locator(".group-tags")).toHaveCount(0);
  await expect(page.locator(".group-row").first()).toContainText("NIGHT1");
  await expect(page.locator(".group-row").first().locator(".group-row__invite-meta"))
    .toContainText("已用 3/10");
  // 筛选收成一行：搜索框 + 「筛选 · 状态」，没有独立的状态选择与清除/应用按钮
  await expect(page.locator(".group-search__input")).toBeVisible();
  await expect(page.getByTestId("group-status-filter")).toContainText("全部");
  await expect(page.getByText("应用筛选", { exact: true })).toHaveCount(0);
  // 主操作在底部动作条
  await expect(page.getByTestId("group-create-entry")).toBeVisible();
  await expect(page.getByTestId("group-join-entry")).toBeVisible();
  await shoot(page, "03-my-groups");
});

test("配置群组只保留邀请码和操作，不再有编辑字段", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/groups/index");

  // 群组行点击已改为进聊天，配置入口是行内齿轮
  await page
    .getByTestId("managed-group-row")
    .first()
    .getByTestId("managed-group-editor")
    .click();
  await expect(page).toHaveURL(/#\/pages\/profile\/groups\/index/);
  const editor = page.getByTestId("group-editor");
  await expect(editor).toBeVisible();
  const invite = editor.getByTestId("group-editor-invite");
  await expect(invite).toBeVisible();
  await expect(invite).toContainText("NIGHT1");
  await expect(invite).toContainText("已用 3/10");
  await expect(invite).toContainText("到期");
  await expect(invite.getByText("分享给同事加入", { exact: true })).toHaveCount(0);
  const copy = invite.locator(".group-invite-card__copy");
  await expect(copy).toBeVisible();
  await expect(copy).toHaveAttribute("aria-label", "复制邀请码");
  const codeBox = await invite.locator(".group-invite-card__code").boundingBox();
  const copyBox = await copy.boundingBox();
  expect(codeBox).not.toBeNull();
  expect(copyBox).not.toBeNull();
  expect(codeBox!.x).toBeLessThan(copyBox!.x);
  await expect(editor.getByTestId("group-editor-transfer")).toBeVisible();
  await expect(editor.getByTestId("group-editor-leave")).toBeVisible();
  const stopAction = editor.getByTestId("group-editor-toggle-status");
  await expect(stopAction).toBeVisible();
  await expect(stopAction.locator(".editor-action__label")).toHaveCSS(
    "color",
    "rgb(201, 54, 61)",
  );
  const deleteAction = editor.getByTestId("group-editor-delete");
  await expect(deleteAction).toBeVisible();
  await expect(deleteAction.locator(".editor-action__label")).toHaveCSS(
    "color",
    "rgb(201, 54, 61)",
  );
  await expect(editor.getByText("更多操作", { exact: true })).toBeVisible();
  await expect(editor.getByText("危险操作", { exact: true })).toHaveCount(0);
  await expect(editor.locator(".editor-action__hint")).toHaveCount(0);
  await expect(editor.locator("input")).toHaveCount(0);
  await expect(editor.getByText("保存配置", { exact: true })).toHaveCount(0);
  await shoot(page, "06-group-config-actions");
});

test("管理区群主没有成员记录也能移交，加入区不显示移交", async ({ page }) => {
  await prepare(page);
  // 负责人组的齿轮是「管理负责人组」，成员身份面板要由普通加入组触发；
  // 这里追加一个既不属于管理区、也不是负责人组的普通加入组。
  await page.route("**/api/v1/profile/groups", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: [
          { group_id: "g-4", group_name: "绿化养护组", group_status: "active", community_id: communityId, community_name: "水岸庄园", role_code: "SECURITY_CLEANER", role_name: "保洁/保安", data_scope_type: "COMMUNITY_SET", joined_at: "2026-08-03T00:00:00Z", is_owner_group: false, is_group_owner: false, invite_code: null, invite_code_expires_at: null, invite_code_used_count: 0, invite_code_max_uses: 0 },
        ],
        meta: { request_id: "scope-group-v2-joined-only" },
      }),
    });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/groups/index");

  // g-3 不在 profile/groups 中：群主仍可移交，但没有成员记录时不能退出
  await page
    .getByTestId("managed-group-row")
    .nth(1)
    .getByTestId("managed-group-editor")
    .click();
  const editor = page.getByTestId("group-editor");
  await expect(editor.getByTestId("group-editor-transfer")).toBeVisible();
  await expect(editor.getByTestId("group-editor-leave")).toHaveCount(0);
  await expect(editor.getByTestId("group-editor-toggle-status")).toBeVisible();

  await page.getByLabel("关闭群组配置").click();
  await expect(editor).toHaveCount(0);
  // 加入区普通成员：行点击进聊天，齿轮进身份面板，只显示退出
  await expect(page.getByTestId("joined-group-membership")).toHaveCount(1);
  await page.getByTestId("joined-group-membership").click();
  await expect(editor).toBeVisible();
  await expect(editor).toContainText("绿化养护组");
  await expect(editor.getByTestId("group-editor-transfer")).toHaveCount(0);
  await expect(editor.getByTestId("group-editor-leave")).toBeVisible();
  await expect(editor.getByTestId("group-editor-toggle-status")).toHaveCount(0);
  await expect(editor.getByTestId("group-editor-delete")).toHaveCount(0);
});

test("负责人组管理入口只显示邀请码和成员，不显示移交/退出", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/groups/index");

  await page.getByTestId("owner-group-manage").click();
  const editor = page.getByTestId("group-editor");
  await expect(editor).toBeVisible();
  await expect(editor.getByTestId("group-editor-invite")).toBeVisible();
  await expect(editor.getByTestId("group-members")).toBeVisible();
  await expect(editor.getByTestId("group-editor-transfer")).toHaveCount(0);
  await expect(editor.getByTestId("group-editor-leave")).toHaveCount(0);
  await expect(editor.getByTestId("group-editor-toggle-status")).toHaveCount(0);
  await expect(editor.getByTestId("group-editor-delete")).toHaveCount(0);
});

test("群组成员编辑跳转到成员页并自动打开编辑弹窗", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/groups/index");

  await page
    .getByTestId("managed-group-row")
    .first()
    .getByTestId("managed-group-editor")
    .click();
  const groupEditor = page.getByTestId("group-editor");
  await expect(groupEditor.getByTestId("group-members")).toBeVisible();
  const memberRow = groupEditor.locator(".group-member-row", { hasText: "张三" }).first();
  await memberRow.getByText("编辑", { exact: true }).click();

  await expect(page.getByTestId("member-group-filter")).toBeVisible();
  const memberEditor = page.getByTestId("member-editor");
  await expect(memberEditor).toBeVisible();
  await expect(memberEditor).toContainText("调整 张三");
});

test("普通成员可查看邀请码并退出群组，管理操作隐藏", async ({ page }) => {
  await prepare(page);
  await page.route("**/api/v1/profile/access-summary", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: { roles: [], plan: null, permissions: [], can_manage_roles: false, can_manage_groups: false, is_tenant_owner: false },
        meta: { request_id: "profile-access-member" },
      }),
    });
  });
  await page.route("**/api/v1/profile/groups", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: [
          {
            group_id: "g-1",
            group_name: "水岸庄园物业群",
            group_status: "active",
            community_id: communityId,
            community_name: "水岸庄园",
            role_code: "SECURITY_CLEANER",
            role_name: "保洁/保安",
            data_scope_type: "COMMUNITY_SET",
            joined_at: "2026-08-01T00:00:00Z",
            is_owner_group: false,
            is_group_owner: false,
            invite_code: "JZHV37",
            invite_code_expires_at: "2026-10-21T09:00:00Z",
            invite_code_used_count: 0,
            invite_code_max_uses: 20,
          },
        ],
        meta: { request_id: "profile-groups-member" },
      }),
    });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/groups/index");
  await expect(page.getByTestId("group-stats")).toHaveText("已加入 1 个群组");
  await page.getByTestId("joined-group-membership").click();
  const editor = page.getByTestId("group-editor");
  const overview = editor.getByTestId("group-editor-overview");
  await expect(overview).toContainText("使用中");
  await expect(overview).toContainText("—");
  await expect(editor.getByTestId("group-editor-invite")).toContainText("JZHV37");
  await expect(editor.getByTestId("group-editor-leave")).toBeVisible();
  await expect(editor.getByTestId("group-editor-transfer")).toHaveCount(0);
  await expect(editor.getByTestId("group-editor-toggle-status")).toHaveCount(0);
  await expect(editor.getByTestId("group-editor-delete")).toHaveCount(0);
  await expect(editor.getByText("保存配置", { exact: true })).toHaveCount(0);
});

test("成员与权限：成员列表在首屏，角色落到第二行", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/members/index");
  const stats = page.getByTestId("member-stats");
  await expect(stats.locator(".member-stat__value").nth(0)).toHaveText("7");
  await expect(stats.locator(".member-stat__label").nth(0)).toHaveText("团队成员");
  await expect(stats.locator(".member-stat__value").nth(1)).toHaveText("1");
  await expect(stats.locator(".member-stat__label").nth(1)).toHaveText("有效邀请码");
  await expect(stats.locator(".member-stat__value").nth(2)).toHaveText("1");
  await expect(stats.locator(".member-stat__label").nth(2)).toHaveText("未使用邀请码");
  await expect(page.getByTestId("member-tab-members")).toHaveClass(/member-tab--active/);
  await expect(page.getByTestId("member-tab-roles")).toBeVisible();
  await expect(page.locator(".member-stats__item")).toHaveCount(0);

  const firstRow = page.locator(".member-row").first();
  await expect(firstRow.locator(".member-row__role")).toHaveText("负责人");
  await expect(firstRow.locator(".member-row__scope")).toContainText("物业全部小区");
  // 按成员聚合：张三在 g-1、g-2 各有一条成员关系，但只渲染一行
  await expect(page.locator(".member-row")).toHaveCount(7);
  const zhang = page.locator(".member-row").filter({ hasText: "张三" });
  await expect(zhang).toHaveCount(1);
  const zhangGroups = zhang.locator(".member-meta-action").filter({ hasText: "所属群组" });
  await expect(zhangGroups).toContainText("2 个");
  // 当前账号可查看群组，但列表只读
  const selfRow = page.locator(".member-row--current").first();
  await expect(selfRow.locator(".member-row__self")).toHaveText("当前账号");
  const selfGroups = selfRow.locator(".member-meta-action").filter({ hasText: "所属群组" });
  await expect(selfGroups).toContainText("1 个");
  await selfGroups.click();
  const selfGroupsSheet = page.getByTestId("member-groups-sheet");
  await expect(selfGroupsSheet).toBeVisible();
  await expect(selfGroupsSheet.locator(".member-groups-sheet__row--readonly")).toHaveCount(1);
  await selfGroupsSheet.locator(".member-groups-sheet__row--readonly").first().click();
  await expect(page.getByTestId("member-editor")).toHaveCount(0);
  await selfGroupsSheet.locator(".member-groups-sheet__close").click();
  await expect(selfGroupsSheet).toHaveCount(0);
  // 合并权限默认只显示数量，展开后才渲染标签
  const selfPerms = selfRow.locator(".member-meta-action").filter({ hasText: "合并权限" });
  await expect(selfPerms).toContainText("项");
  await expect(selfRow.locator(".member-perms-panel")).toHaveCount(0);
  await selfPerms.click();
  await expect(selfRow.locator(".member-perms-panel")).toBeVisible();
  await shoot(page, "05-members-permissions-expanded");
  await selfRow.locator(".member-perms__collapse").click();
  await expect(selfRow.locator(".member-perms-panel")).toHaveCount(0);
  // 同一时间只展开一人的权限，展开另一人会收起当前行
  await zhang.locator(".member-meta-action").filter({ hasText: "合并权限" }).click();
  await expect(selfRow.locator(".member-perms-panel")).toHaveCount(0);
  await expect(zhang.locator(".member-perms-panel")).toBeVisible();
  await zhang.locator(".member-perms__collapse").click();
  // 非在职成员才带状态胶囊
  await expect(page.locator(".member-status")).toHaveCount(1);
  // 邀请码统一由群组页管理，成员页只保留只读统计和入口
  await expect(page.locator(".invite-form")).toHaveCount(0);
  await expect(page.getByTestId("member-invite-open")).toHaveCount(0);
  await expect(page.getByTestId("member-invite-sheet")).toHaveCount(0);
  await expect(page.locator(".member-invite-handoff")).toContainText(
    "邀请码在「我的群组」生成和管理",
  );
  await shoot(page, "04-members-permissions");
  await page.locator(".member-invite-handoff").click();
  await expect(page).toHaveURL(/#\/pages\/profile\/groups\/index/);
});

test("成员为空时显示明确空态", async ({ page }) => {
  await prepare(page);
  await page.route("**/api/v1/members?*", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: { items: [], next_cursor: null, has_more: false },
        meta: { request_id: "members-empty" },
      }),
    });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/members/index");
  await expect(page.getByText("当前小区还没有成员。")).toBeVisible();
});

test("成员紧凑列表在 320px 不产生横向溢出", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 320, height: 844 });
  await page.goto("/#/pages/profile/members/index");

  await expect(page.locator(".member-list")).toBeVisible();
  await expect(page.locator(".member-row").first()).toBeVisible();
  const overflow = await page.locator(".member-list").evaluate((element) => ({
    scrollWidth: element.scrollWidth,
    clientWidth: element.clientWidth,
  }));
  expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.clientWidth + 1);
  await expect(page.locator(".member-row__meta").first()).toBeVisible();
  await shoot(page, "07-members-compact-320");
});

test("角色模板并入成员页，权限只展示当前勾选状态", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/members/index");

  await page.getByTestId("member-tab-roles").click();
  await expect(page.getByText("岗位权限配置")).toBeVisible();
  await expect(page.getByTestId("member-tab-roles")).toHaveClass(/member-tab--active/);
  await expect(page.getByText("复制", { exact: true })).toHaveCount(0);
  await expect(page.locator(".role-empty")).toHaveCount(0);
  await shoot(page, "09-roles-list");

  const roleDetail = page.getByTestId("role-detail");
  await page.getByTestId("role-row-clerk").click();
  await expect(roleDetail).toContainText("查看角色权限");
  await expect(roleDetail.locator(".permission-row")).toHaveCount(2);
  await expect(roleDetail.getByText("保存角色", { exact: true })).toHaveCount(0);
  await shoot(page, "10-role-system-readonly");
  await page.getByTestId("role-editor-close").click();

  await page.getByTestId("role-row-custom_ops").click();
  await expect(roleDetail).toContainText("编辑自定义角色");
  await expect(roleDetail.locator(".permission-row")).toHaveCount(3);
  await expect(roleDetail.locator(".permission-row--enabled")).toHaveCount(1);
  await shoot(page, "11-role-custom-editable");
  await page.getByTestId("role-editor-close").click();

  await page.getByText("新建角色", { exact: true }).click();
  await expect(roleDetail).toContainText("新建自定义角色");
  await expect(roleDetail.locator(".permission-row")).toHaveCount(3);
  await expect(roleDetail.locator(".permission-row--enabled")).toHaveCount(3);
  await expect(roleDetail.getByText("创建模板", { exact: true })).toHaveCount(0);
  await shoot(page, "12-role-create-default-all");
  await page.getByTestId("role-editor-close").click();

  await page.getByTestId("member-tab-members").click();
  const zhang = page.locator(".member-row").filter({ hasText: "张三" });
  await zhang.locator(".member-meta-action").filter({ hasText: "所属群组" }).click();
  const groupsSheet = page.getByTestId("member-groups-sheet");
  await expect(groupsSheet).toBeVisible();
  await expect(groupsSheet.locator(".member-groups-sheet__row")).toHaveCount(2);
  await expect(groupsSheet.locator(".member-groups-sheet__name").first()).not.toBeEmpty();
  await expect(groupsSheet.locator(".member-groups-sheet__role").first()).not.toBeEmpty();
  await expect(groupsSheet.locator(".member-groups-sheet__scope").first()).not.toBeEmpty();
  await groupsSheet.locator(".member-groups-sheet__row").first().click();
  const editor = page.getByTestId("member-editor");
  await expect(editor).toBeVisible();
  await expect(editor.getByTestId("member-role-summary")).toContainText("角色模板");
  await expect(editor.locator(".role-permission-preview")).toHaveCount(0);

  await editor.locator(".permission-toggle").click();
  const summary = editor.locator(".permission-toggle__summary");
  await expect(summary).toContainText("当前权限");
  await expect(editor.getByText("覆盖", { exact: false })).toHaveCount(0);
  const firstRow = editor.locator(".permission-row").first();
  await expect(firstRow.locator(".permission-check")).toBeVisible();
  await expect(firstRow.locator(".permission-row__description")).toHaveCount(0);
  await expect(firstRow.locator(".permission-state")).toHaveCount(0);
  await expect(firstRow.getByText("恢复模板")).toHaveCount(0);

  const before = await summary.innerText();
  await firstRow.locator(".permission-check").click();
  await expect(summary).not.toHaveText(before);
  await firstRow.locator(".permission-check").click();
  await expect(summary).toHaveText(before);

  // 关闭成员编辑后回到「所属群组」列表，而不是直接回成员列表
  await editor.locator(".member-editor__close").click();
  await expect(editor).toHaveCount(0);
  await expect(groupsSheet).toBeVisible();
  await groupsSheet.locator(".member-groups-sheet__close").click();
  await expect(groupsSheet).toHaveCount(0);
});

test("未开通 VIP：新人看到「新人首月免费，点击领取」", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  const overlay = page.getByTestId("vip-locked-overlay");
  await expect(overlay).toBeVisible();
  // 夹具里没有订阅记录 → 从未购买过 → 走新人文案
  await expect(overlay).toContainText("新人首月免费，点击领取");
  // 半透明蒙版保留内容，但不能盖住页面标题栏
  await expect(page.locator(".vip-lock__default")).toBeVisible();
  const headerBox = await page.locator(".page-nav-header").boundingBox();
  const overlayBox = await overlay.boundingBox();
  expect(headerBox).not.toBeNull();
  expect(overlayBox).not.toBeNull();
  expect(overlayBox!.y).toBeGreaterThanOrEqual(headerBox!.y + headerBox!.height - 1);
  await expect(page.getByTestId("shop-card").first()).toBeVisible();
  await shoot(page, "05-shop-vip-locked-new-user");
});

test("车位未开通 VIP 时显示半透明锁定态", async ({ page }) => {
  await prepare(page);
  const entitlementBody = {
    subscription_id: "sub-1",
    tenant_id: tenantId,
    plan_code: "TRIAL",
    subscription_status: "trial",
    access_mode: "full",
    access_ends_at: "2099-01-01T00:00:00Z",
    entitlements: [
      { code: "parking.enabled", name: "车位管理", kind: "boolean", value: true, available: false, write_allowed: false },
    ],
  };
  await page.route("**/api/v1/entitlements/current", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ data: entitlementBody, meta: { request_id: "parking-vip-locked" } }),
    });
  });
  await page.route("**/api/v1/subscription/current", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          subscription_id: "sub-1",
          tenant_id: tenantId,
          status: "trial",
          source: "trial",
          starts_at: "2026-10-01T00:00:00Z",
          ends_at: "2099-01-01T00:00:00Z",
          grace_ends_at: null,
          access_ends_at: "2099-01-01T00:00:00Z",
          remaining_days: 30,
          access_mode: "full",
          plan: {
            plan_id: "plan-1",
            name: "试用版",
            code: "TRIAL",
            trial_days: 30,
            price: { currency: "CNY", monthly_cents: null, quarterly_cents: null, annual_cents: null, billing_period_months: 1, purchasable: false },
            entitlements: [],
          },
        },
        meta: { request_id: "parking-vip-subscription" },
      }),
    });
  });
  const ledger = {
    ledger_id: "p-1", name: "B1 地下车库", generation_mode: "rules", total_spaces: 3,
    registered_spaces: 1, occupied_spaces: 1, vacant_spaces: 2, arrears_spaces: 0,
    status: "active", version: 1,
  };
  const layoutItems = [
    { space_id: "s-1", space_no: "B1-A-001", floor_label: "B1", zone_name: "A", position_order: 1, space_type: "normal", charging_enabled: false, status: "active", occupancy: "occupied", has_registration: true, has_arrears: false, subject_count: 1, vehicle_count: 1, attachment_count: 0, version: 1 },
    { space_id: "s-2", space_no: "B1-A-002", floor_label: "B1", zone_name: "A", position_order: 2, space_type: "normal", charging_enabled: false, status: "active", occupancy: "vacant", has_registration: false, has_arrears: false, subject_count: 0, vehicle_count: 0, attachment_count: 0, version: 1 },
    { space_id: "s-3", space_no: "B1-A-003", floor_label: "B1", zone_name: "A", position_order: 3, space_type: "normal", charging_enabled: false, status: "active", occupancy: "vacant", has_registration: false, has_arrears: false, subject_count: 0, vehicle_count: 0, attachment_count: 0, version: 1 },
  ];
  await page.route("**/api/v1/parking-ledgers**", async (route) => {
    const url = new URL(route.request().url());
    const pathname = url.pathname;
    let data: unknown = {};
    if (pathname.endsWith("/parking-ledgers")) {
      data = { items: [ledger], next_cursor: null, has_more: false };
    } else if (pathname.endsWith("/parking-ledgers/p-1")) {
      data = { ledger_id: "p-1", tenant_id: tenantId, community_id: communityId, name: "B1 地下车库", generation_mode: "rules", status: "active", version: 1, total_spaces: 3, created_at: "2026-10-01T00:00:00Z", updated_at: "2026-10-01T00:00:00Z" };
    } else if (pathname.endsWith("/parking-ledgers/p-1/generation")) {
      data = { ledger_id: "p-1", version: 1, generation: { generation_mode: "rules", rules: { segments: [{ floor_label: "B1", zone_name: "A", count: 3, start_number: 1, number_width: 3 }] } } };
    } else if (pathname.endsWith("/parking-ledgers/p-1/layout")) {
      data = { ledger_id: "p-1", name: "B1 地下车库", status: "active", total_spaces: 3, filtered_count: 3, items: layoutItems, next_cursor: null, has_more: false };
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ data, meta: { request_id: "parking-vip-locked-data" } }) });
  });
  await page.route("**/api/v1/parking-maps**", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ data: [], meta: { request_id: "parking-vip-map" } }) });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/parking/layout/index?id=p-1");
  const overlay = page.getByTestId("vip-locked-overlay");
  await expect(overlay).toBeVisible();
  const overlayBox = await overlay.boundingBox();
  expect(overlayBox).not.toBeNull();
  expect(overlayBox!.y).toBeGreaterThanOrEqual(43);
  await shoot(page, "06-parking-vip-locked");
});

test("新建群组：只展示六位邀请码，不打开配置弹窗", async ({ page }) => {
  await prepare(page);
  await page.route("**/api/v1/groups*", async (route) => {
    if (route.request().method() !== "POST") {
      await route.fallback();
      return;
    }
    await route.fulfill({
      json: {
        data: {
          group_id: "g-new",
          name: "新建验证组",
          community_id: communityId,
          community_name: "水岸庄园",
          status: "active",
          default_role_code: "CLERK",
          default_role_name: "文员",
          invite_expires_in_hours: 24,
          invite_max_uses: 20,
          active_member_count: 0,
          active_invitation_count: 1,
          resources: { all_community: false, building_ids: [], shop_ids: [], parking_ledger_ids: [] },
          version: 1,
          is_owner_group: false,
          is_group_owner: true,
          owner_display_name: "simon",
          invite_code: "ABC123",
          invite_code_expires_at: "2026-10-21T09:00:00Z",
          invite_code_used_count: 0,
          invite_code_max_uses: 20,
          can_delete: true,
          idempotency_replayed: false,
        },
        meta: { request_id: "group-create" },
      },
    });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/groups/index");
  await page.getByTestId("group-create-entry").click();
  await expect(page.getByTestId("group-create-sheet")).toBeVisible();
  const inputs = page.locator(".group-create-sheet__form input");
  await inputs.nth(0).fill("新建验证组");
  await inputs.nth(1).fill("验证创建后只展示邀请码");
  await page.getByTestId("group-create-submit").click();
  const result = page.getByTestId("group-invite-result");
  await expect(result).toBeVisible();
  await expect(result).toContainText("ABC123");
  await expect(result).toContainText("最多使用 20 次");
  await expect(page.getByTestId("group-editor")).toHaveCount(0);
  await shoot(page, "06-group-invite-result");
});
