import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { shootWithRetry } from "./support/screenshot";

/**
 * 下拉刷新（用户第 3 条）：三个入口页各自真实拉一次，不是只看配置。
 * 断言口径 = 对应接口的请求计数在「下拉之后」增加，截图留档。
 */
const evidence = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261007-pull-down-refresh/ui-h5",
);
const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";
const communityB = "44444444-4444-4444-8444-444444444444";

function shoot(page: Page, name: string) {
  // 退避重试：Windows 上文件会被杀毒/索引短暂占用
  return shootWithRetry(page, evidence, name);
}

/** 合成一次下拉手势：uni-app H5 的下拉刷新监听页面的 touch 序列，位移要过阈值。 */
async function pullDown(page: Page) {
  await page.evaluate(() => {
    const target = document.querySelector("uni-page-body") ?? document.body;
    const point = (y: number) =>
      new Touch({ identifier: 1, target, clientX: 160, clientY: y, pageX: 160, pageY: y });
    const fire = (type: string, y: number, active: boolean) => {
      const touch = point(y);
      target.dispatchEvent(
        new TouchEvent(type, {
          bubbles: true,
          cancelable: true,
          touches: active ? [touch] : [],
          targetTouches: active ? [touch] : [],
          changedTouches: [touch],
        }),
      );
    };
    fire("touchstart", 120, true);
    for (const y of [170, 220, 270, 320, 360]) fire("touchmove", y, true);
    fire("touchend", 360, false);
  });
}

async function prepare(page: Page) {
  const permissions = [
    "shop.read",
    "shop.write",
    "building.read",
    "building.write",
    "statistics.read",
    "property_fee.record",
    "utility_fee.write",
  ];
  const summary = {
    session_id: "s",
    user_id: "u",
    tenant_id: tenantId,
    community_id: communityId,
    community_timezone: "Asia/Shanghai",
    business_date: "2026-10-07",
    business_year: 2026,
    role_codes: ["OWNER"],
    permissions,
    expires_at: "2099-01-01T00:00:00Z",
  };
  const state = { buildings: 0, shops: 0, rooms: 0 };
  await page.addInitScript(() => {
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: {
          refreshToken: "fake-pull-down-refresh-for-test-only",
          refreshExpiresAt: Date.now() + 86400000,
        },
      }),
    );
  });
  await page.route("http://127.0.0.1:8000/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const api = url.pathname.replace("/api/v1", "");
    let data: unknown = {};
    let status = 200;
    if (api === "/auth/refresh") {
      data = {
        access_token: "fake-ui-access",
        refresh_token: "fake-pull-down-refresh-for-test-only",
        expires_at: summary.expires_at,
        refresh_expires_at: summary.expires_at,
        session: summary,
      };
    } else if (api === "/auth/session" || api === "/auth/session/scope") {
      data = summary;
    } else if (api === "/auth/session/scopes") {
      data = [
        {
          tenant_id: tenantId,
          tenant_name: "虚构验收物业",
          community_id: communityId,
          community_name: "水岸庄园",
          community_timezone: "Asia/Shanghai",
          role_codes: ["OWNER"],
          permissions,
        },
        {
          tenant_id: tenantId,
          tenant_name: "虚构验收物业",
          community_id: communityB,
          community_name: "碧水云庭",
          community_timezone: "Asia/Shanghai",
          role_codes: ["OWNER"],
          permissions,
        },
      ];
    } else if (api === "/buildings") {
      state.buildings += 1;
      data = {
        items: [
          {
            building_id: "b-1",
            name: "16栋",
            floor_count: 12,
            room_count: 48,
            unit_count: 2,
            status: "active",
            version: 1,
          },
        ],
        next_cursor: null,
        has_more: false,
      };
    } else if (api === "/shops") {
      state.shops += 1;
      data = {
        items: [
          {
            shop_id: "55555555-5555-4555-8555-555555555555",
            shop_no: "101",
            building_id: null,
            building_name: null,
            floor_no: 1,
            area_sqm: "12.00",
            business_type: "retail",
            operation_status: "vacant",
            usage_type: "shop",
            name: "老王便利店",
            contact_name: "",
            contact_phone: "",
            business_hours: "",
            version: 1,
          },
        ],
        next_cursor: null,
        has_more: false,
      };
    } else if (api === "/rooms/room-test") {
      state.rooms += 1;
      data = {
        room_id: "room-test",
        tenant_id: tenantId,
        community_id: communityId,
        building_id: "b-1",
        building_name: "16栋",
        unit_id: "u",
        unit_no: 1,
        unit_name: "1单元",
        floor_no: 1,
        room_no: "01",
        display_name: "1-01",
        status: "active",
        version: 1,
        area_sqm: null,
        living_status: "long_stay",
        room_tags: [],
        usage_purpose: "unknown",
        customer_nature_score: null,
        customer_type: null,
        property_fee_mode: "prepay",
        property_fee_months: 0,
        property_fee_monthly_fee: "0.00",
        property_fee_period_start: null,
        property_fee_period_end: null,
        owner_voice: "",
      };
    } else if (api === "/rooms/room-test/property-fee-years") {
      data = { room_id: "room-test", items: [], total: 0 };
    } else if (api === "/rooms/room-test/bills") {
      data = {
        room_id: "room-test",
        items: [
          {
            bill_id: "bill-1",
            room_id: "room-test",
            billing_year: 2026,
            billing_period_start: "2026-09-01",
            billing_period_end: "2026-09-30",
            amount_due: "1200.00",
            discount_amount: "0.00",
            amount_payable: "1200.00",
            amount_paid: "0.00",
            outstanding_amount: "1200.00",
            due_date: "2026-09-30",
            status: "issued",
            is_overdue: true,
            pricing_snapshot: {},
            version: 1,
            issued_at: "2026-09-01T00:00:00Z",
          },
        ],
        total: 1,
      };
    } else if (api === "/statistics/dashboard") {
      data = { year: 2026, data_type: "all", cards: [], buildings: [], updated_at: "2026-10-07T00:00:00Z" };
    } else if (api === "/profile" || api === "/auth/session/entitlements") {
      data = {};
    }
    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify({ data, meta: { request_id: "pull-down-refresh" } }),
    });
  });
  return state;
}

test("楼栋页下拉刷新会重新拉楼栋列表", async ({ page }) => {
  const state = await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building/index");
  await expect(page.getByText("16栋")).toBeVisible();
  const before = state.buildings;

  await pullDown(page);
  await expect.poll(() => state.buildings, { timeout: 5000 }).toBeGreaterThan(before);
  await shoot(page, "01-building-pull-down");
});

test("商铺页下拉刷新会重新拉商铺列表", async ({ page }) => {
  const state = await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  await expect(page.getByText("101", { exact: true })).toBeVisible();
  const before = state.shops;

  await pullDown(page);
  await expect.poll(() => state.shops, { timeout: 5000 }).toBeGreaterThan(before);
  await shoot(page, "02-shop-pull-down");
});

test("物业费页下拉刷新会重新拉户号与账单", async ({ page }) => {
  const state = await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building-extra/room-fee/index?room_id=room-test");
  await expect(page.getByTestId("room-fee-period")).toBeVisible();
  const before = state.rooms;

  await pullDown(page);
  await expect.poll(() => state.rooms, { timeout: 5000 }).toBeGreaterThan(before);
  await shoot(page, "03-room-fee-pull-down");
});
