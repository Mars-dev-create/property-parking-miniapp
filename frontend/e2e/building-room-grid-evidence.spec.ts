import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

/**
 * 房号在真机被截断的回归用例。
 *
 * iOS / Android 的中文字体数字是比例宽度（"1" 比 "2" 窄），比微信开发者工具里的字体更宽。
 * 房号一旦贴着可用宽度上限，真机就渲染成 “2-…”，而开发者工具看起来完全正常。
 * 这里锁定两条约束：
 *  1. 没有客户类型角标时，房号必须能用满整格内容宽度 —— 不许为不存在的角标预留位置；
 *  2. 有角标时，房号不得压到角标上。
 */
const evidence = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261006-room-grid-real-device/ui-h5",
);
const buildingId = "11111111-1111-4111-8111-111111111111";
const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";
const unitId = "unit-test";
const floors = [1, 2, 3, 5, 6, 7, 8];
const refugeFloor = 4;
const suffixes = ["01", "02", "03", "04"];
/** 给定客户类型角标的房号，用来覆盖「有角标」分支。 */
const badgedRooms = new Set(["2-04", "7-03"]);

function room(floor: number, suffix: string) {
  const displayName = `${floor}-${suffix}`;
  return {
    room_id: `room-${displayName}`,
    floor_no: floor,
    room_no: suffix,
    display_name: displayName,
    status: "active",
    living_status: "unknown",
    billing_status: "not_created",
    owner_registration_status: "not_registered",
    customer_type: badgedRooms.has(displayName) ? "A" : null,
    version: 1,
    feature_summary: [],
    feature_extra_count: 0,
  };
}

async function prepare(page: Page) {
  const permissions = [
    "building.read",
    "building.write",
    "building.delete",
    "utility_fee.write",
    "property_fee.record",
    "room_feature.read",
    "room_feature.write",
  ];
  const summary = {
    session_id: "test-session",
    user_id: "test-user",
    tenant_id: tenantId,
    community_id: communityId,
    community_timezone: "Asia/Shanghai",
    business_date: "2026-10-06",
    business_year: 2026,
    role_codes: ["OWNER"],
    permissions,
    expires_at: "2099-01-01T00:00:00Z",
  };
  const building = {
    building_id: buildingId,
    name: "16栋",
    status: "active",
    unit_count: 1,
    room_count: floors.length * suffixes.length,
    version: 1,
    completeness_status: "incomplete",
    overdue_count: 0,
  };
  await page.addInitScript(() =>
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: { refreshToken: "fake-room-grid-refresh-for-test-only", refreshExpiresAt: Date.now() + 86400000 },
      }),
    ),
  );
  await page.route("http://127.0.0.1:8000/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const api = url.pathname.replace("/api/v1", "");
    let data: unknown;
    let status = 200;
    if (api === "/auth/refresh") {
      data = {
        access_token: "fake-ui-access",
        refresh_token: "fake-room-grid-refresh-for-test-only",
        expires_at: summary.expires_at,
        refresh_expires_at: summary.expires_at,
        session: summary,
      };
    } else if (api === "/auth/session") {
      data = summary;
    } else if (api === "/auth/session/scopes") {
      data = [{ ...summary, tenant_name: "虚构验收物业", community_name: "虚构验收小区" }];
    } else if (api === "/buildings") {
      data = { items: [building], next_cursor: null, has_more: false };
    } else if (api === `/buildings/${buildingId}`) {
      data = {
        ...building,
        tenant_id: tenantId,
        community_id: communityId,
        floor_count: floors.length + 1,
        generation: {
          version: 2,
          mode: "rules",
          start_floor: 1,
          highest_floor: 8,
          default_rooms_per_floor: suffixes.length,
          numbering_style: "floor_dash_sequence",
          units: [{ unit_no: 1, name: "1单元" }],
          skipped_floors: [],
          floor_overrides: [{ start_floor: refugeFloor, end_floor: refugeFloor, usage: "refuge" }],
        },
        units: [{ unit_id: unitId, unit_no: 1, name: "1单元", status: "active", room_count: building.room_count }],
      };
    } else if (api === `/units/${unitId}/rooms`) {
      data = {
        unit_id: unitId,
        building_id: buildingId,
        items: floors.flatMap((floor) => suffixes.map((suffix) => room(floor, suffix))),
        next_cursor: null,
        has_more: false,
      };
    } else {
      status = 404;
      data = { error: { code: "NOT_FOUND", message: "验收模拟：未提供的接口", request_id: "room-grid-test", details: {} } };
    }
    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(status >= 400 ? data : { data, meta: { request_id: "room-grid-test" } }),
    });
  });
}

test("房号在真机视口下不被省略号截断", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building/index");
  await expect(page.locator(".outer-room-cell").first()).toBeVisible();

  const metrics = await page.$$eval(".outer-room-cell", (cells) =>
    cells.map((cell) => {
      const number = cell.querySelector(".outer-room-cell__number") as HTMLElement | null;
      const badge = cell.querySelector(".outer-room-cell__type") as HTMLElement | null;
      const style = getComputedStyle(cell);
      // 房号盒是收缩到文字的，直接量盒子只会得到文字宽度。
      // 把宽度撑到远超上限，让 max-width 生效，量出来的才是真正留给文字的可用宽度与右边界。
      const previousWidth = number?.style.width ?? "";
      if (number) number.style.width = "1000px";
      const availableWidth = number?.getBoundingClientRect().width ?? 0;
      const reservedRight = number?.getBoundingClientRect().right ?? 0;
      if (number) number.style.width = previousWidth;
      return {
        text: number?.textContent ?? "",
        clipped: number ? number.scrollWidth > number.clientWidth + 1 : true,
        availableWidth,
        reservedRight,
        // clientWidth 已经扣掉边框，才是房号真正的可用空间起点。
        contentWidth: cell.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight),
        hasBadge: Boolean(badge),
        badgeLeft: badge?.getBoundingClientRect().left ?? null,
      };
    }),
  );

  expect(metrics).toHaveLength(floors.length * suffixes.length);

  // 1. 真机上房号被截断的直接表现就是出现省略号，这里先兜住最外层症状。
  expect(metrics.filter((item) => item.clipped).map((item) => item.text)).toEqual([]);

  // 2. 没有角标就不许为角标预留宽度。可用宽度被砍掉 46rpx 后只剩约 37px，
  //    真机字体比测试机宽一成多，正好把 “2-02” 顶出界渲染成 “2-…”。
  const reservedWithoutBadge = metrics
    .filter((item) => !item.hasBadge && item.availableWidth < item.contentWidth - 1)
    .map(
      (item) =>
        `${item.text}: 可用 ${item.availableWidth.toFixed(1)} / 内容宽 ${item.contentWidth.toFixed(1)}`,
    );
  expect(reservedWithoutBadge).toEqual([]);

  // 3. 有角标的房号要为角标让位：占位边界不能压到角标，也不能被挤得放不下房号。
  const badged = metrics.filter((item) => item.hasBadge);
  expect(badged.length).toBeGreaterThan(0);
  expect(
    badged
      .filter((item) => item.reservedRight > (item.badgeLeft ?? 0) + 1)
      .map((item) => `${item.text}: 占位到 ${item.reservedRight.toFixed(1)}，角标左侧 ${(item.badgeLeft ?? 0).toFixed(1)}`),
  ).toEqual([]);
  expect(badged.filter((item) => item.clipped).map((item) => item.text)).toEqual([]);
  // 真机字体最多比测试机宽约 8%，让位后仍要留出余量。
  expect(Math.min(...badged.map((item) => item.availableWidth))).toBeGreaterThan(38);

  fs.mkdirSync(evidence, { recursive: true });
  await page.screenshot({ path: path.join(evidence, "01-room-grid-390.png"), fullPage: true });

  // 小屏只截视口：fullPage 拼接会把固定定位的底部 tab 画到页面中间，看着像布局错位。
  await page.setViewportSize({ width: 320, height: 568 });
  await page.screenshot({ path: path.join(evidence, "02-room-grid-320.png") });
});
