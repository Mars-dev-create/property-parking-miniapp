import { expect, test, type Page } from "@playwright/test";

const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";
const roomId = "room-period-test";
const shopId = "dddddddd-dddd-4ddd-8ddd-dddddddddddd";

const permissions = ["property_fee.record", "shop.read", "utility_fee.write"];

const summary = {
  session_id: "period-picker-session",
  user_id: "period-picker-user",
  tenant_id: tenantId,
  community_id: communityId,
  community_timezone: "Asia/Shanghai",
  business_date: "2026-09-21",
  business_year: 2026,
  role_codes: ["OWNER"],
  permissions,
  expires_at: "2099-01-01T00:00:00Z",
};

const room = {
  room_id: roomId,
  tenant_id: tenantId,
  community_id: communityId,
  building_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
  building_name: "虚构账期楼",
  unit_id: "unit-period",
  unit_no: 1,
  unit_name: "1单元",
  floor_no: 1,
  room_no: "01",
  display_name: "1-01",
  status: "active",
  version: 1,
  area_sqm: null,
  living_status: "unknown",
  room_tags: [],
  usage_purpose: "unknown",
  customer_nature_score: null,
  customer_type: "A",
  property_fee_mode: "prepay",
  property_fee_months: 0,
  property_fee_monthly_fee: "0.00",
  property_fee_period_start: null,
  property_fee_period_end: null,
  owner_voice: "",
};

const shop = {
  shop_id: shopId,
  tenant_id: tenantId,
  community_id: communityId,
  building_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
  building_name: "虚构账期楼",
  shop_no: "账期铺01",
  name: "虚构账期商铺",
  floor_no: 1,
  area_sqm: 12.5,
  operation_status: "leased",
  status: "active",
  version: 1,
};

function utilityRecord(month: number, usage: string) {
  return {
    record_id: `rec-water-${month}`,
    tenant_id: tenantId,
    community_id: communityId,
    room_id: null,
    shop_id: shopId,
    parking_space_id: null,
    meter_id: "meter-water-test",
    utility_type: "water",
    billing_year: 2026,
    billing_month: month,
    previous_reading: "0",
    current_reading: usage,
    usage_amount: usage,
    unit_price: "5",
    amount_payable: String(Number(usage) * 5),
    amount_paid: "0",
    outstanding_amount: String(Number(usage) * 5),
    due_date: "2026-12-31",
    reading_status: "issued",
    payment_status: "unpaid",
    pricing_snapshot: {},
    supersedes_id: null,
    version: 1,
    issued_at: null,
  };
}

const utilityRecords = [utilityRecord(3, "10"), utilityRecord(8, "2")];

let feeYearsPayload: unknown = { room_id: roomId, items: [], total: 0 };

function propertyBill(month: number, status: string, payable: string, paid: string) {
  const outstanding = (Number(payable) - Number(paid)).toFixed(2);
  const period = `2026-${String(month).padStart(2, "0")}-01`;
  return {
    bill_id: `bill-period-${month}`,
    room_id: roomId,
    billing_year: 2026,
    billing_period_start: period,
    billing_period_end: period,
    amount_due: payable,
    discount_amount: "0.00",
    amount_payable: payable,
    amount_paid: paid,
    outstanding_amount: outstanding,
    due_date: "2026-12-31",
    status,
    pricing_snapshot: {},
    version: 1,
    issued_at: null,
  };
}

const propertyBills = [
  propertyBill(3, "paid", "100.00", "100.00"),
  propertyBill(8, "overdue", "80.00", "0.00"),
];

async function prepare(page: Page) {
  await page.addInitScript(() =>
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: {
          refreshToken: "fake-period-picker-refresh-for-test-only",
          refreshExpiresAt: Date.now() + 86400000,
        },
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
        access_token: "fake-period-picker-access",
        refresh_token: "fake-period-picker-refresh-for-test-only",
        expires_at: summary.expires_at,
        refresh_expires_at: summary.expires_at,
        session: summary,
      };
    } else if (api === "/auth/session") {
      data = summary;
    } else if (api === "/auth/session/scopes") {
      data = [{ ...summary, tenant_name: "虚构验收物业", community_name: "虚构验收小区" }];
    } else if (api === `/rooms/${roomId}`) {
      data = room;
    } else if (api === `/rooms/${roomId}/property-fee-years`) {
      data = feeYearsPayload;
    } else if (api === `/rooms/${roomId}/bills`) {
      data = { room_id: roomId, items: propertyBills, total: propertyBills.length };
    } else if (api === `/shops/${shopId}`) {
      data = shop;
    } else if (api.includes("/shops/") && api.includes("/utility-records")) {
      data = { room_id: null, shop_id: shopId, parking_space_id: null, items: utilityRecords, total: utilityRecords.length };
    } else if (api.includes("/shops/") && api.includes("/utility-meters")) {
      data = { room_id: null, shop_id: shopId, parking_space_id: null, items: [], total: 0 };
    } else if (api.includes("/shops/") && api.includes("/bills")) {
      data = { shop_id: shopId, items: [], total: 0 };
    } else if (api.includes("/shops/") && api.endsWith("/aggregate")) {
      data = { shop, subjects: { shop_id: shopId, items: [], total: 0 }, files: [] };
    } else if (api === `/shops/${shopId}/subjects`) {
      data = { shop_id: shopId, items: [], total: 0 };
    } else {
      status = 404;
    }
    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(
        status >= 400
          ? { error: { code: "TEST_UNAVAILABLE", message: "验收模拟：服务暂不可用", request_id: "period-picker-test", details: {} } }
          : { data, meta: { request_id: "period-picker-test" } },
      ),
    });
  });
}

test("户号物业费：账期按年月筛选并显示缴费情况", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/#/pages/building-extra/room-fee/index?room_id=${roomId}`);

  await expect(page.getByTestId("period-picker")).toBeVisible();
  await expect(page.getByTestId("period-picker-summary")).toContainText("2026");
  await expect(page.getByTestId("period-picker-summary")).toContainText("整年");
  await expect(page.getByTestId("room-fee-payable")).toHaveText("¥180.00");
  await expect(page.getByTestId("room-fee-paid")).toHaveText("¥100.00");
  await expect(page.getByTestId("room-fee-outstanding")).toHaveText("¥80.00");
  await expect(page.getByTestId("room-fee-payment-status")).toHaveText("待缴");
  await expect(page.getByTestId("room-fee-bill")).toHaveCount(12);

  await page.getByTestId("period-picker").click();
  await expect(page.getByTestId("period-picker-sheet")).toBeVisible();
  await expect(page.getByTestId("period-picker-month").first()).toBeVisible();
  await page.getByTestId("period-picker-cancel").click();
  await expect(page.getByTestId("room-fee-bill")).toHaveCount(12);

  await page.getByTestId("period-picker").click();
  await page.locator('[data-testid="period-picker-month"][data-year="2026"][data-month="3"]').click();
  await page.getByTestId("period-picker-confirm").click();

  await expect(page.getByTestId("period-picker-summary")).toContainText("3 月");
  await expect(page.getByTestId("room-fee-payable")).toHaveText("¥100.00");
  await expect(page.getByTestId("room-fee-payment-status")).toHaveText("已缴清");
  await expect(page.getByTestId("room-fee-bill")).toHaveCount(1);

  await page.getByTestId("period-picker").click();
  await page.locator('[data-testid="period-picker-month"][data-year="2026"][data-month="5"]').click();
  await page.getByTestId("period-picker-confirm").click();
  await expect(page.getByTestId("room-fee-payment-status")).toHaveText("尚未出账");
  // 未出账月份现在是明细里的一张空月卡，金额显示占位符
  await expect(page.getByTestId("room-fee-bill")).toHaveCount(1);
  await expect(page.getByTestId("room-fee-bill-amount")).toHaveText("—");
});

test("商铺水电：账期选择器切月份更新汇总", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/#/pages/shop-extra/utility/index?shop_id=${shopId}`);

  await expect(page.getByTestId("period-picker")).toBeVisible();
  await expect(page.getByTestId("utility-summary")).toBeVisible();

  // 整年账期
  await expect(page.getByTestId("period-picker-summary")).toContainText("整年");

  await page.getByTestId("period-picker").click();
  await expect(page.getByTestId("period-picker-sheet")).toBeVisible();
  await page.locator('[data-testid="period-picker-month"][data-month="3"]').click();
  await page.getByTestId("period-picker-confirm").click();

  await expect(page.getByTestId("period-picker-summary")).toContainText("3 月");
  await expect(page.locator('[data-testid="utility-summary"]')).toContainText("10 吨");
});
