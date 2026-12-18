import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

/**
 * 户号详情 / 弹层 / 费用页返回键的整批验收。
 *
 * 6 条需求：楼栋页筛选不显示避难层、居住状态字段排版、客户标签可增可删、
 * 住户与居住详情标题位置、费用页返回键样式、户号弹层标签折叠与展开。
 *
 * 真机与开发者工具都是 mp-weixin：`--native-navigation-top` 由自定义导航计算得出。
 * H5 里这个变量是空的，所以这里手动注入，才能复现真机上的标题与返回键位置。
 */
const evidence = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261006-resident-detail-polish/ui-h5",
);
const NATIVE_TOP_PX = 48;

const buildingId = "11111111-1111-4111-8111-111111111111";
const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";
const unitId = "unit-test";
const roomId = "room-test";
const floors = [1, 2, 3, 5, 6, 7, 8];
const refugeFloor = 4;
const suffixes = ["01", "02", "03", "04"];
/** 弹层折叠阈值是 3，给 5 个标签才能同时看到 +2 与展开态。 */
const roomTags = ["有车", "需要重点跟进的长期欠费户", "独居老人", "宠物家庭", "顶层渗水"];

type PatchedRoom = Record<string, unknown> | null;

function room(floor: number, suffix: string) {
  const displayName = `${floor}-${suffix}`;
  return {
    room_id: displayName === "1-01" ? roomId : `room-${displayName}`,
    floor_no: floor,
    room_no: suffix,
    display_name: displayName,
    status: "active",
    living_status: displayName === "1-01" ? "long_stay" : "unknown",
    billing_status: "not_created",
    owner_registration_status: "not_registered",
    customer_type: suffix === "01" ? "A" : null,
    version: 1,
    feature_summary: [],
    feature_extra_count: 0,
  };
}

function roomDetail(patch: PatchedRoom = {}) {
  return {
    room_id: roomId,
    tenant_id: tenantId,
    community_id: communityId,
    building_id: buildingId,
    building_name: "16栋",
    unit_id: unitId,
    unit_no: 1,
    unit_name: "1单元",
    floor_no: 1,
    room_no: "01",
    display_name: "1-01",
    status: "active",
    version: 1,
    area_sqm: null,
    living_status: "long_stay",
    room_tags: roomTags,
    usage_purpose: "unknown",
    customer_nature_score: 4,
    customer_type: "A",
    property_fee_mode: "prepay",
    property_fee_months: 0,
    property_fee_monthly_fee: "0.00",
    property_fee_period_start: null,
    property_fee_period_end: null,
    owner_voice: "",
    ...patch,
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
  const state = { patchedRoom: null as PatchedRoom, featuredRoom: roomDetail() };
  await page.addInitScript(() => {
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: { refreshToken: "fake-resident-polish-refresh-for-test-only", refreshExpiresAt: Date.now() + 86400000 },
      }),
    );
  });
  await page.route("http://127.0.0.1:8000/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const api = url.pathname.replace("/api/v1", "");
    let data: unknown;
    let status = 200;
    if (api === "/auth/refresh") {
      data = {
        access_token: "fake-ui-access",
        refresh_token: "fake-resident-polish-refresh-for-test-only",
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
    } else if (api === `/rooms/${roomId}`) {
      if (route.request().method() !== "GET") state.patchedRoom = route.request().postDataJSON();
      data = state.featuredRoom;
    } else if (api === `/rooms/${roomId}/subjects`) {
      data = { room_id: roomId, items: [], total: 0 };
    } else if (api === `/rooms/${roomId}/bills` || api === `/rooms/${roomId}/property-fee-years`) {
      data = { room_id: roomId, items: [], total: 0 };
    } else if (api === `/rooms/${roomId}/utility-meters` || api === `/rooms/${roomId}/utility-records`) {
      data = { room_id: roomId, items: [], total: 0 };
    } else {
      status = 404;
      data = { error: { code: "NOT_FOUND", message: "验收模拟：未提供的接口", request_id: "polish", details: {} } };
    }
    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(status >= 400 ? data : { data, meta: { request_id: "polish" } }),
    });
  });
  return state;
}

/**
 * 复现 mp-weixin 的自定义导航安全区。H5 下 getNativeNavigationStyle() 返回空对象，
 * 所有页面都按 top=0 渲染，不注入就量不出真机上的标题与返回键位置。
 */
async function emulateNativeNavigation(page: Page) {
  await page.addStyleTag({
    content: `:root { --native-navigation-top: ${NATIVE_TOP_PX}px; --native-navigation-height: 32px; }`,
  });
}

async function openResidentPage(page: Page) {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/#/pages/building-extra/room-resident/index?room_id=${roomId}`);
  await emulateNativeNavigation(page);
  await expect(page.locator(".resident-card").first()).toBeVisible();
}

function shoot(page: Page, name: string, options: { fullPage?: boolean } = {}) {
  fs.mkdirSync(evidence, { recursive: true });
  return page.screenshot({ path: path.join(evidence, `${name}.png`), fullPage: options.fullPage ?? true });
}

test("筛选房源时不显示避难层", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building/index");
  await expect(page.locator(".outer-room-cell").first()).toBeVisible();
  // 未筛选：避难层作为楼层占位行保留
  await expect(page.locator(".floor-refuge-row")).toHaveCount(1);
  await shoot(page, "01-floor-grid-with-refuge");

  // 筛选客户类型 A：网格仍有命中户号，但避难层这个空占位行不该再出现
  await page.getByTestId("room-filter-entry").click();
  await page.getByTestId("room-filter-customer-type").click();
  await page.getByTestId("class-option").filter({ hasText: "A类" }).first().click();
  await shoot(page, "02-filter-sheet-actions-above-tabbar", { fullPage: false });
  await page.getByTestId("room-filter-confirm").click();
  await expect(page.getByTestId("room-filter-result")).toBeVisible();
  await expect(page.locator(".outer-room-cell").first()).toBeVisible();
  await expect(page.locator(".floor-refuge-row")).toHaveCount(0);
  await shoot(page, "03-floor-grid-filtered-no-refuge");
});

test("居住状态两个字段同款标签同高控件", async ({ page }) => {
  await prepare(page);
  await openResidentPage(page);

  const statusCard = page.locator(".resident-card").filter({ hasText: "居住状态" }).first();
  const labels = statusCard.locator(".field-label");
  await expect(labels).toHaveCount(2);
  await expect(labels.nth(0)).toHaveText("入住时间");
  await expect(labels.nth(1)).toHaveText("居住人数");

  const labelStyles = await labels.evaluateAll((nodes) =>
    nodes.map((node) => {
      const style = getComputedStyle(node);
      return `${style.fontSize}|${style.fontWeight}|${style.color}`;
    }),
  );
  expect(new Set(labelStyles).size).toBe(1);

  const controlHeights = await statusCard
    .locator(".picker-control, .field-input")
    .evaluateAll((nodes) => nodes.map((node) => Math.round(node.getBoundingClientRect().height)));
  await expect(controlHeights).toHaveLength(2);
  expect(new Set(controlHeights).size).toBe(1);

  // 底部有固定操作条，卡片要滚到视口中部才不会被挡住
  await statusCard.evaluate((node) => node.scrollIntoView({ block: "center" }));
  await shoot(page, "04-living-status-fields", { fullPage: false });
});

test("自定义标签可新增、可见、可删除并随保存提交", async ({ page }) => {
  const state = await prepare(page);
  await openResidentPage(page);

  const tagCard = page.locator(".resident-card").filter({ hasText: "客户信息" }).first();
  // 预置的 5 个标签来自 room_tags，其中 4 个不是预设项，必须全部渲染出来
  const customChips = page.getByTestId("resident-custom-tags").locator(".custom-tag-chip");
  await expect(customChips).toHaveCount(roomTags.length);
  await expect(page.getByTestId("resident-custom-tags")).toContainText("需要重点跟进的长期欠费户");
  await tagCard.evaluate((node) => node.scrollIntoView({ block: "center" }));
  await shoot(page, "05-customer-tags-existing", { fullPage: false });

  // 新增一个自定义标签
  await tagCard.locator(".custom-tag-input").locator("input").fill("楼道堆物");
  await tagCard.locator(".custom-tag-button").click();
  await expect(customChips).toHaveCount(roomTags.length + 1);
  await expect(page.getByTestId("resident-custom-tags")).toContainText("楼道堆物");
  await shoot(page, "06-customer-tags-added", { fullPage: false });

  // 删除刚加的那个
  await customChips.filter({ hasText: "楼道堆物" }).locator(".custom-tag-chip__remove").click();
  await expect(customChips).toHaveCount(roomTags.length);
  await expect(page.getByTestId("resident-custom-tags")).not.toContainText("楼道堆物");

  // 删除一个原有的，确认删除会进入保存载荷
  await customChips.filter({ hasText: "顶层渗水" }).locator(".custom-tag-chip__remove").click();
  await page.locator(".bottom-button--save").click();
  await expect.poll(() => state.patchedRoom).not.toBeNull();
  const payload = state.patchedRoom as { room_tags?: string[] };
  expect(payload.room_tags).toContain("需要重点跟进的长期欠费户");
  expect(payload.room_tags).not.toContain("顶层渗水");
  expect(payload.room_tags).not.toContain("楼道堆物");
});

test("住户与居住详情标题与返回键在同一行且只让一次安全区", async ({ page }) => {
  await prepare(page);
  await openResidentPage(page);

  const header = page.locator(".resident-header");
  const title = page.locator(".resident-header__title");
  const back = page.locator(".resident-header__back");

  const box = await header.boundingBox();
  const titleBox = await title.boundingBox();
  const backBox = await back.boundingBox();
  expect(box && titleBox && backBox).toBeTruthy();

  // 标题垂直居中在导航栏里；重复让安全区会把它推到导航条下沿之外
  const headerBandTop = box!.y + NATIVE_TOP_PX;
  const headerBandBottom = box!.y + box!.height;
  const titleCenter = titleBox!.y + titleBox!.height / 2;
  expect(titleCenter).toBeGreaterThan(headerBandTop);
  expect(titleCenter).toBeLessThan(headerBandBottom);
  expect(Math.abs(titleCenter - (headerBandTop + headerBandBottom) / 2)).toBeLessThan(6);

  // 返回键与标题同一水平线
  const backCenter = backBox!.y + backBox!.height / 2;
  expect(Math.abs(backCenter - titleCenter)).toBeLessThan(8);
  // 44px 触控区
  expect(backBox!.height).toBeGreaterThanOrEqual(43);

  await shoot(page, "07-resident-header", { fullPage: false });
});

test("物业费与水电费页用同一个返回键", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });

  for (const [route, name] of [
    [`/#/pages/building-extra/room-fee/index?room_id=${roomId}`, "08-fee-header"],
    [`/#/pages/building-extra/room-utility/index?room_id=${roomId}`, "09-utility-header"],
  ] as const) {
    await page.goto(route);
    await emulateNativeNavigation(page);
    const back = page.getByTestId("page-nav-header-back").first();
    await expect(back).toBeVisible();
    await expect(back.locator(".page-back__glyph")).toHaveText("‹");
    const box = await back.boundingBox();
    expect(box!.height).toBeGreaterThanOrEqual(43);
    await shoot(page, name, { fullPage: false });
  }
});

test("户号弹层标签超过 3 个折成 +N，点击展开并可横向滑动", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building/index");
  await page.locator(".outer-room-cell").first().click();
  const tags = page.getByTestId("room-sheet-tags");
  await expect(tags).toBeVisible();

  // 折叠：3 个标签 + “+4”，+N 只统计没显示出来的那些
  const chips = tags.locator(".room-quick-sheet__class");
  await expect(chips).toHaveCount(4);
  await expect(page.getByTestId("room-sheet-tags-more")).toHaveText("+2");
  await shoot(page, "10-sheet-tags-collapsed", { fullPage: false });

  // 展开：全部标签 + “收起”，整排放进可横向滑动的容器
  await page.getByTestId("room-sheet-tags-more").click();
  await expect(tags.locator(".room-quick-sheet__tag-track .room-quick-sheet__class")).toHaveCount(5);
  await expect(page.getByTestId("room-sheet-tags-less")).toHaveText("收起");
  // 收起必须留在滚动容器外，否则要滚到最右才点得到
  expect(
    await page.getByTestId("room-sheet-tags-less").evaluate((node) => Boolean(node.closest(".room-quick-sheet__tag-scroll"))),
  ).toBe(false);
  // scroll-view 在 H5 里是 uni-scroll-view 包一层真正滚动的 div，要找到那个元素。
  const scroller = await tags.locator(".room-quick-sheet__tag-scroll").evaluate((node) => {
    const candidates = [node, ...Array.from(node.querySelectorAll("*"))] as HTMLElement[];
    const found = candidates.find(
      (element) =>
        element.scrollWidth > element.clientWidth + 1 &&
        /auto|scroll/.test(getComputedStyle(element).overflowX),
    );
    return found ? { scrollWidth: found.scrollWidth, clientWidth: found.clientWidth } : null;
  });
  expect(scroller).not.toBeNull();
  expect(scroller!.scrollWidth).toBeGreaterThan(scroller!.clientWidth);
  await shoot(page, "11-sheet-tags-expanded", { fullPage: false });

  await page.getByTestId("room-sheet-tags-less").click();
  await expect(page.getByTestId("room-sheet-tags-more")).toHaveText("+2");
});

test("户号弹层标签行不再展示客户性质", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building/index");
  await page.locator(".outer-room-cell").first().click();
  const tags = page.getByTestId("room-sheet-tags");
  await expect(tags).toBeVisible();

  // 客户性质与客户类型都从标签行移到了标题行，标签行只剩欠费与自定义标签
  await expect(tags).not.toContainText("满意客户");
  await expect(tags).not.toContainText("4分");
  await expect(tags).not.toContainText("长住");
  const titleRow = page.locator(".room-quick-sheet__title-row");
  await expect(titleRow).toContainText("长住");
  // 客户类型与客户性质都在第二行
  const metaRow = page.locator(".room-quick-sheet__meta-row");
  await expect(metaRow).toContainText("重点客户");
  await expect(metaRow).toContainText("满意客户");
  await expect(page.getByTestId("room-quick-sheet-type")).toBeVisible();
  await expect(page.getByTestId("room-quick-sheet-nature")).toBeVisible();
  // 这张属于本轮商铺/弹层整改的证据，写到对应的 run 目录里
  const shopRun = path.resolve(process.cwd(), "../harness/evidence/runs/20261006-shop-period-polish/ui-h5");
  fs.mkdirSync(shopRun, { recursive: true });
  await page.screenshot({ path: path.join(shopRun, "08-sheet-tags-without-nature.png"), fullPage: false, animations: "disabled" });
});
