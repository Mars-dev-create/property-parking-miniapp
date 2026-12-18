import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

/**
 * 用户在真机提的第二批反馈（商铺模块 + 户号弹层 + 账期选择器）。
 *
 * 8 条：弹层去掉客户性质标签、小区切换列表要刷、新建商铺去掉取消、
 * 新建后顶部指标要同步、筛选键图标、弹层关闭键统一、物业费金额不溢出、上下年份解耦。
 */
const evidence = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261006-shop-period-polish/ui-h5",
);
const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";
const communityB = "44444444-4444-4444-8444-444444444444";
const shopId = "55555555-5555-4555-8555-555555555555";

function shoot(page: Page, name: string, options: { fullPage?: boolean } = {}) {
  fs.mkdirSync(evidence, { recursive: true });
  return page.screenshot({
    path: path.join(evidence, `${name}.png`),
    fullPage: options.fullPage ?? false,
    animations: "disabled",
  });
}

function shopItem(overrides: Record<string, unknown> = {}) {
  return {
    shop_id: shopId,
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
    ...overrides,
  };
}

function dashboard(total: number) {
  const card = (key: string, totalCount: number, leased: number, rate: number) => ({
    key,
    label: key,
    total_count: totalCount,
    leased_count: leased,
    rate,
    overdue_shops: 0,
    amount: 0,
    overdue_amount: 0,
  });
  return {
    year: 2026,
    data_type: "all",
    cards: [card("shop", total, 0, 0), card("shop_fee", total, 0, 0)],
    buildings: [],
    updated_at: "2026-10-06T00:00:00Z",
  };
}

async function prepare(page: Page) {
  const permissions = [
    "shop.read",
    "shop.write",
    "shop_fee.record",
    "building.read",
    "building.write",
    "statistics.read",
    "community_scope.bind",
    "property_fee.record",
    "utility_fee.write",
    "room_feature.read",
    "room_feature.write",
  ];
  const summary = {
    session_id: "s",
    user_id: "u",
    tenant_id: tenantId,
    community_id: communityId,
    community_timezone: "Asia/Shanghai",
    business_date: "2026-10-06",
    business_year: 2026,
    role_codes: ["OWNER"],
    permissions,
    expires_at: "2099-01-01T00:00:00Z",
  };
  const state = {
    shops: [shopItem()],
    /** 第一次只给一个小区，第二次给两个——模拟「有时只显示一个」。 */
    scopeCalls: 0,
    dashboardCalls: 0,
    createdPayload: null as Record<string, unknown> | null,
  };
  const scopeFor = (id: string, name: string) => ({
    tenant_id: tenantId,
    tenant_name: "虚构验收物业",
    community_id: id,
    community_name: name,
    community_timezone: "Asia/Shanghai",
    role_codes: ["OWNER"],
    permissions,
  });
  await page.addInitScript(() => {
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: { refreshToken: "fake-shop-period-refresh-for-test-only", refreshExpiresAt: Date.now() + 86400000 },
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
        refresh_token: "fake-shop-period-refresh-for-test-only",
        expires_at: summary.expires_at,
        refresh_expires_at: summary.expires_at,
        session: summary,
      };
    } else if (api === "/auth/session") {
      data = summary;
    } else if (api === "/auth/session/scopes") {
      state.scopeCalls += 1;
      data =
        state.scopeCalls <= 2
          ? [scopeFor(communityId, "水岸庄园")]
          : [scopeFor(communityId, "水岸庄园"), scopeFor(communityB, "碧水云庭")];
    } else if (api === "/auth/session/scope") {
      data = summary;
    } else if (api === "/buildings") {
      data = { items: [], next_cursor: null, has_more: false };
    } else if (api === "/shops" && route.request().method() === "POST") {
      state.createdPayload = route.request().postDataJSON() as Record<string, unknown>;
      const created = shopItem({ shop_id: "66666666-6666-4666-8666-666666666666", shop_no: "111", business_type: "retail" });
      state.shops = [created, ...state.shops];
      data = created;
    } else if (api === "/shops") {
      data = { items: state.shops, next_cursor: null, has_more: false };
    } else if (api === "/statistics/dashboard") {
      state.dashboardCalls += 1;
      data = dashboard(state.shops.length);
    } else if (api === `/shops/${shopId}/aggregate`) {
      data = {
        shop: shopItem({
          building_id: null, building_name: null, name: "老王便利店",
          contact_name: "王老板", contact_phone: "13800001111",
          business_hours: "08:00-22:00", address: "", remark: "",
        }),
        subjects: { items: [], total: 0 },
        files: [],
      };
    } else if (api === `/shops/${shopId}/bills`) {
      data = {
        shop_id: shopId,
        items: [{
          bill_id: "shop-bill-1", shop_id: shopId, billing_year: 2026,
          billing_period_start: "2026-01-01", billing_period_end: "2026-12-31",
          amount_due: "30000.00", discount_amount: "0.00", amount_payable: "30000.00",
          amount_paid: "0.00", outstanding_amount: "30000.00", due_date: "2026-12-31",
          status: "issued", is_overdue: false, pricing_snapshot: {}, version: 1,
          issued_at: "2026-01-01T00:00:00Z",
        }],
        total: 1,
      };
    } else if (api === `/shops/${shopId}/utility-meters`) {
      data = {
        shop_id: shopId,
        items: [{
          meter_id: "shop-meter-1", room_id: null, shop_id: shopId, parking_space_id: null,
          utility_type: "electricity", meter_kind: "fixed", meter_number: "E-20",
          installed_on: null, initial_reading: "12.000", status: "active", version: 1,
          deactivated_at: null,
        }],
        total: 1,
      };
    } else if (api === `/shops/${shopId}/utility-records`) {
      data = {
        shop_id: shopId,
        items: [{
          record_id: "shop-record-1", room_id: null, shop_id: shopId, parking_space_id: null,
          meter_id: "shop-meter-1", utility_type: "electricity", billing_year: 2026,
          billing_month: 11, previous_reading: "12.000", current_reading: "46.000",
          usage_amount: "34.000", unit_price: "0.8", amount_payable: "27.20",
          amount_paid: "0.00", outstanding_amount: "27.20", due_date: "2026-11-30",
          reading_status: "issued", payment_status: "unpaid",
        }],
        total: 1,
      };
    } else if (api.startsWith("/shops/")) {
      data = {};
    } else if (api === "/rooms/room-test") {
      data = {
        room_id: "room-test", tenant_id: tenantId, community_id: communityId,
        building_id: "b", building_name: "16栋", unit_id: "u", unit_no: 1, unit_name: "1单元",
        floor_no: 1, room_no: "01", display_name: "1-01", status: "active", version: 1,
        area_sqm: null, living_status: "long_stay", room_tags: [], usage_purpose: "unknown",
        customer_nature_score: null, customer_type: null, property_fee_mode: "prepay",
        property_fee_months: 0, property_fee_monthly_fee: "0.00",
        property_fee_period_start: null, property_fee_period_end: null, owner_voice: "",
      };
    } else if (api === "/rooms/room-test/property-fee-years") {
      data = { room_id: "room-test", items: [], total: 0 };
    } else if (api === "/rooms/room-test/bills") {
      // 一年 144 万，把「本期费用 / 已缴 / 未缴」都撑到最长，验证不溢出
      data = {
        room_id: "room-test",
        items: [{
          bill_id: "bill-1", room_id: "room-test", billing_year: 2026,
          billing_period_start: "2026-01-01", billing_period_end: "2026-12-31",
          amount_due: "1444000.00", discount_amount: "0.00", amount_payable: "1444000.00",
          amount_paid: "0.00", outstanding_amount: "1444000.00", due_date: "2026-09-30",
          status: "issued", is_overdue: true, pricing_snapshot: {}, version: 1, issued_at: "2026-01-01T00:00:00Z",
        }, {
          // 真实场景：单月账期 + 四位数金额，行内要挤下 待缴/逾期/金额/登记缴费/⋯
          bill_id: "bill-2", room_id: "room-test", billing_year: 2026,
          billing_period_start: "2026-09-01", billing_period_end: "2026-09-30",
          amount_due: "1200.00", discount_amount: "0.00", amount_payable: "1200.00",
          amount_paid: "0.00", outstanding_amount: "1200.00", due_date: "2026-09-30",
          status: "issued", is_overdue: true, pricing_snapshot: {}, version: 1, issued_at: "2026-09-01T00:00:00Z",
        }],
        total: 2,
      };
    } else {
      status = 404;
      data = { error: { code: "NOT_FOUND", message: "验收模拟：未提供的接口", request_id: "shop-polish", details: {} } };
    }
    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(status >= 400 ? data : { data, meta: { request_id: "shop-polish" } }),
    });
  });
  return state;
}

test("商铺小区切换每次打开都刷新，不会只剩一个小区", async ({ page }) => {
  const state = await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  const trigger = page.locator(".community-dropdown__trigger");
  await expect(trigger).toBeVisible();
  await expect(trigger).toContainText("水岸庄园");

  // 展开必须重新拉一次小区列表；旧实现只在 setup 拉一次，会一直停在残缺的列表上
  const before = state.scopeCalls;
  await trigger.click();
  await expect.poll(() => state.scopeCalls).toBeGreaterThan(before);
  await expect(page.locator(".community-dropdown__option")).toHaveCount(2);
  await expect(page.locator(".community-dropdown__panel")).toContainText("碧水云庭");
  await shoot(page, "02-community-dropdown-refreshed");
});

test("新建商铺面板只留左上返回键，标题居中", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  await page.locator(".shop-toolbar__create").click();
  await expect(page.locator(".shop-panel__back")).toBeVisible();

  // 新建面板不再有右上角关闭键，也不再有「取消」文字键
  await expect(page.getByTestId("shop-panel-close")).toHaveCount(0);
  await expect(page.locator(".shop-panel__cancel")).toHaveCount(0);

  // 标题必须在面板正中：两侧没有占位元素时，标题盒中心应等于面板中心
  const panelBox = await page.locator(".shop-panel").boundingBox();
  const titleBox = await page.locator(".shop-panel__title").boundingBox();
  expect(panelBox && titleBox).toBeTruthy();
  const panelCenter = panelBox!.x + panelBox!.width / 2;
  const titleCenter = titleBox!.x + titleBox!.width / 2;
  expect(Math.abs(titleCenter - panelCenter)).toBeLessThan(3);

  await shoot(page, "03-shop-create-panel");
});

test("详情面板商铺费与水电费按楼栋口径展示", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  await page.getByTestId("shop-card").first().click();
  await expect(page.getByTestId("shop-detail-fee-value")).toBeVisible();

  // 待缴口径与楼栋物业费一致：金额 + 上一周期
  await expect(page.getByTestId("shop-detail-fee-value")).toContainText("待缴金额");
  await expect(page.getByTestId("shop-detail-fee-remind")).toHaveText("去催缴");
  const relation = page.getByTestId("shop-card-toggle-fee");
  await expect(relation).toContainText("上一周期");

  // 水电卡片带「抄表」动作位，与楼栋户号弹层一致
  await expect(page.locator(".shop-meter__action").first()).toHaveText("抄表");
  await expect(page.locator(".shop-meter__title").first()).toContainText("表 ·");

  // 详情面板右上角仍保留关闭键（与户号弹层同款 close.png）
  await expect(page.locator(".shop-panel__close img")).toHaveAttribute("src", "/static/figma/close.png");
  await shoot(page, "09-shop-detail-fee-utility");

  // 商户门牌号与联系人都走行内编辑：点一下该行直接出现输入框
  await page.getByTestId("shop-detail-fact").first().click();
  await expect(page.getByTestId("shop-detail-inline-save")).toBeVisible();
  // uni-app H5 把 <input> 渲染成 uni-input，真正的输入节点在里面
  const inlineInput = page.locator(".shop-kv__input input");
  await expect(inlineInput).toBeVisible();
  expect(await inlineInput.count()).toBe(1);
  expect(await inlineInput.inputValue()).toBe("101");
  await shoot(page, "11-shop-detail-inline-edit", { fullPage: false });
});

test("新建商铺后顶部四个指标跟着刷新", async ({ page }) => {
  const state = await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  await expect(page.getByTestId("shop-summary")).toContainText("1");
  const before = state.dashboardCalls;

  await page.locator(".shop-toolbar__create").click();
  await page.locator(".app-field").filter({ hasText: "商户门牌号" }).locator("input").fill("111");
  await page.locator(".app-field").filter({ hasText: "面积（㎡）" }).locator("input").fill("12");
  await page.getByTestId("submit-shop").click();
  await expect(page.locator(".shop-notice").filter({ hasText: "商铺已创建并可使用" })).toBeVisible();

  // 指标接口必须被重新拉一次，且落回新总数
  await expect.poll(() => state.dashboardCalls).toBeGreaterThan(before);
  await expect(page.getByTestId("shop-summary")).toContainText("2");
  await shoot(page, "04-shop-summary-after-create", { fullPage: true });
});

test("筛选键用画出来的漏斗图标", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  const button = page.locator(".shop-toolbar__filter");
  await expect(button).toBeVisible();
  await expect(button.locator("image, img")).toHaveCount(0);
  await expect(button.locator(".shop-toolbar__filter-bar")).toHaveCount(3);
  const widths = await button
    .locator(".shop-toolbar__filter-bar")
    .evaluateAll((nodes) => nodes.map((node) => Math.round(node.getBoundingClientRect().width)));
  expect(widths[0]).toBeGreaterThan(widths[1]);
  expect(widths[1]).toBeGreaterThan(widths[2]);
  await shoot(page, "05-shop-filter-icon", { fullPage: true });
});

test("物业费金额位数变多也不会溢出卡片", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/#/pages/building-extra/room-fee/index?room_id=room-test`);
  await expect(page.getByTestId("room-fee-period")).toBeVisible();

  const fits = await page.evaluate(() => {
    const hero = document.querySelector(".fee-period__hero");
    const card = hero?.closest(".fee-period") ?? hero?.parentElement;
    if (!hero || !card) return null;
    const heroBox = hero.getBoundingClientRect();
    const cardBox = card.getBoundingClientRect();
    const cardStyle = getComputedStyle(card);
    const inner = {
      left: cardBox.left + parseFloat(cardStyle.paddingLeft),
      right: cardBox.right - parseFloat(cardStyle.paddingRight),
    };
    const values = Array.from(hero.querySelectorAll(".fee-period__value")).map((node) => {
      const box = node.getBoundingClientRect();
      return { left: box.left, right: box.right };
    });
    return { heroBox: { left: heroBox.left, right: heroBox.right }, inner, values };
  });
  expect(fits).not.toBeNull();
  for (const value of fits!.values) {
    expect(value.left).toBeGreaterThanOrEqual(fits!.inner.left - 1);
    expect(value.right).toBeLessThanOrEqual(fits!.inner.right + 1);
  }
  // 账单行：待缴 + 逾期 + 金额 + 登记缴费 + ⋯ 五个元素挤一行时不许顶出卡片
  const rowMetrics = await page.evaluate(() => {
    const rows = Array.from(document.querySelectorAll(".fee-row__line"));
    return rows.map((row) => {
      const style = getComputedStyle(row);
      const box = row.getBoundingClientRect();
      const inner = box.right - parseFloat(style.paddingRight);
      return {
        innerRight: Math.round(inner),
        children: Array.from(row.children).map((child) => {
          const childBox = child.getBoundingClientRect();
          return {
            cls: (child.className || "").toString().slice(0, 40),
            text: (child.textContent || "").trim().slice(0, 12),
            width: Math.round(childBox.width),
            right: Math.round(childBox.right),
          };
        }),
      };
    });
  });
  console.log("[fee-row]", JSON.stringify(rowMetrics));
  // 三点（⋯）必须在所有行落在同一列，不能随金额/状态长短左右漂
  const moreRights = await page.locator(".fee-row__more").evaluateAll((nodes) =>
    nodes.map((node) => Math.round(node.getBoundingClientRect().right)),
  );
  expect(moreRights.length).toBeGreaterThan(1);
  expect(new Set(moreRights).size).toBe(1);

  const overflowing = rowMetrics.flatMap((row) =>
    row.children.filter((child) => child.right > row.innerRight + 1).map((child) => `${child.text}(${child.cls})`),
  );
  expect(overflowing).toEqual([]);
  await shoot(page, "06-fee-hero-fits");
});

test("账期选择器上下年份互不绑定", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/#/pages/building-extra/room-fee/index?room_id=room-test`);
  await page.getByTestId("period-picker").click();
  const sheet = page.getByTestId("period-picker-sheet");
  await expect(sheet).toBeVisible();

  const titles = sheet.locator(".period-picker__panel-title");
  const topBefore = Number.parseInt(await titles.nth(0).innerText(), 10);
  const bottomBefore = Number.parseInt(await titles.nth(1).innerText(), 10);
  // 初始是相邻两年
  expect(bottomBefore - topBefore).toBe(1);

  // 只把上面板往回拨两次：下面板必须原地不动，两段年份彻底脱钩
  await sheet.getByTestId("period-picker-panel-0-prev-1").click();
  await sheet.getByTestId("period-picker-panel-0-prev-1").click();
  await expect(titles.nth(1)).toHaveText(`${bottomBefore}年`);
  const topAfter = Number.parseInt(await titles.nth(0).innerText(), 10);
  expect(topAfter).toBe(topBefore - 2);
  expect(bottomBefore - topAfter).toBeGreaterThan(1);
  await shoot(page, "07-period-picker-decoupled");
});

test("无商铺空态同时给出新建与批量新增", async ({ page }) => {
  const state = await prepare(page);
  state.shops = [];
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  await expect(page.getByText("暂无商铺", { exact: true })).toBeVisible();
  await expect(page.getByText("新建商铺", { exact: true })).toBeVisible();
  await expect(page.getByText("批量新增商铺", { exact: true })).toBeVisible();
  await shoot(page, "12-shop-empty-state", { fullPage: false });

  // 第二条出路直接进批量面板
  await page.getByText("批量新增商铺", { exact: true }).click();
  await expect(page.locator(".shop-panel__subtitle")).toContainText("一次可建多间相邻铺位");
  await shoot(page, "13-shop-empty-batch-panel", { fullPage: false });
});
