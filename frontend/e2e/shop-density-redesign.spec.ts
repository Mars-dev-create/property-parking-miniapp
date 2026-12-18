import { expect, test, type Page } from "@playwright/test";
import path from "node:path";
import fs from "node:fs";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261025-shop-density-redesign/ui",
);
fs.mkdirSync(evidenceDirectory, { recursive: true });

const tenantId = "11111111-1111-4111-8111-111111111111";
const communityId = "22222222-2222-4222-8222-222222222222";
const buildingOne = "33333333-3333-4333-8333-333333333333";
const buildingTwo = "44444444-4444-4444-8444-444444444444";

const summary = {
  session_id: "shop-density-session",
  user_id: "shop-density-user",
  tenant_id: tenantId,
  community_id: communityId,
  community_timezone: "Asia/Shanghai",
  business_date: "2026-10-25",
  business_year: 2026,
  role_codes: ["OWNER"],
  permissions: ["shop.read", "shop.write", "shop.delete"],
  expires_at: "2099-01-01T00:00:00Z",
};

const buildings = [
  {
    building_id: buildingOne,
    name: "1栋",
    status: "active",
    unit_count: 1,
    room_count: 0,
    completeness_status: "incomplete",
    overdue_count: 0,
    version: 1,
  },
  {
    building_id: buildingTwo,
    name: "2栋",
    status: "active",
    unit_count: 1,
    room_count: 0,
    completeness_status: "incomplete",
    overdue_count: 0,
    version: 1,
  },
];

const STATUS_CYCLE = [
  "vacant",
  "leased",
  "self_operated",
  "vacant",
  "renovating",
  "leased",
] as const;

const shops = Array.from({ length: 30 }, (_, index) => {
  const building = index < 15 ? buildings[0] : buildings[1];
  const floorNo = index % 2 === 0 ? 1 : 2;
  const operationStatus = STATUS_CYCLE[index % STATUS_CYCLE.length];
  const hasArrears = index % 7 === 3;
  return {
    shop_id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, "0")}`,
    building_id: building.building_id,
    building_name: building.name,
    shop_no: `${building.name.replace("栋", "")}${floorNo}${String(index + 1).padStart(2, "0")}`,
    name:
      operationStatus === "vacant"
        ? null
        : operationStatus === "self_operated"
          ? `自营铺 ${index + 1}`
          : `虚构商户 ${index + 1}`,
    floor_no: floorNo,
    area_sqm: String(10 + (index % 8) * 4),
    business_type: index % 3 === 0 ? "catering" : index % 3 === 1 ? "retail" : "service",
    operation_status: operationStatus,
    contact_name: null,
    contact_phone: null,
    business_hours: null,
    address: null,
    status: "active",
    version: 1,
    has_remark: false,
    has_arrears: hasArrears,
  };
});

function countByStatus(status: string) {
  return shops.filter((shop) => shop.operation_status === status).length;
}

function summaryFor(items: typeof shops) {
  return {
    total: items.length,
    vacant: items.filter((shop) => shop.operation_status === "vacant").length,
    leased: items.filter((shop) => shop.operation_status === "leased").length,
    self_operated: items.filter((shop) => shop.operation_status === "self_operated").length,
    renovating: items.filter((shop) => shop.operation_status === "renovating").length,
    unverified: 0,
    arrears: items.filter((shop) => shop.has_arrears).length,
  };
}

const baseShops = summaryFor(shops);

async function prepare(page: Page) {
  await page.addInitScript(() =>
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: {
          refreshToken: "fake-shop-density-ui-refresh-for-test-only",
          refreshExpiresAt: Date.now() + 86400000,
        },
      }),
    ),
  );
  await page.route("http://127.0.0.1:8000/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const api = url.pathname.replace("/api/v1", "");
    let data: unknown = null;
    let status = 200;

    if (api === "/auth/refresh") {
      data = {
        access_token: "fake-shop-density-access",
        refresh_token: "fake-shop-density-ui-refresh-for-test-only",
        expires_at: summary.expires_at,
        refresh_expires_at: summary.expires_at,
        session: summary,
      };
    } else if (api === "/auth/session") {
      data = summary;
    } else if (api === "/auth/session/scopes") {
      data = [
        {
          ...summary,
          tenant_name: "虚构密度验收物业",
          community_name: "虚构密度验收小区",
        },
      ];
    } else if (api === "/buildings" || api.startsWith("/buildings?")) {
      data = { items: buildings, next_cursor: null, has_more: false };
    } else if (api.startsWith("/statistics/dashboard")) {
      data = {
        year: 2026,
        selected_month: null,
        data_type: "all",
        selected_building_id: null,
        selected_parking_ledger_id: null,
        cards: [
          {
            key: "shop",
            total_count: shops.length,
            leased_count: countByStatus("leased"),
            rate: "46.7",
          },
          {
            key: "shop_fee",
            billed_shops: baseShops.arrears,
            paid_shops: 0,
            unpaid_shops: baseShops.arrears,
            overdue_shops: baseShops.arrears,
            overdue_amount: "0.00",
          },
        ],
        utility_trends: null,
        utility_source_labels: [],
      };
    } else if (api === "/shops" || api.startsWith("/shops?")) {
      const buildingId = url.searchParams.get("building_id");
      const operationStatus = url.searchParams.get("operation_status");
      const businessType = url.searchParams.get("business_type");
      const keyword = (url.searchParams.get("keyword") ?? "").trim().toLowerCase();
      const overdueOnly = url.searchParams.get("overdue_only") === "true";
      const base = shops.filter((shop) => {
        if (buildingId && shop.building_id !== buildingId) return false;
        if (businessType && shop.business_type !== businessType) return false;
        if (
          keyword &&
          !`${shop.shop_no} ${shop.name ?? ""}`.toLowerCase().includes(keyword)
        ) {
          return false;
        }
        return true;
      });
      const items = base.filter((shop) => {
        if (operationStatus && shop.operation_status !== operationStatus) return false;
        if (overdueOnly && !shop.has_arrears) return false;
        return true;
      });
      data = {
        items,
        summary: summaryFor(base),
        next_cursor: null,
        has_more: false,
      };
    } else if (api === "/subscriptions/entitlements/current") {
      data = { entitlements: [] };
    } else if (api === "/exports/catalog") {
      data = { types: [] };
    } else {
      status = 404;
    }

    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(
        status >= 400
          ? {
              error: {
                code: "TEST_UNAVAILABLE",
                message: "密度验收模拟：接口不可用",
                request_id: "shop-density-test",
                details: {},
              },
            }
          : { data, meta: { request_id: "shop-density-test" } },
      ),
    });
  });
}

test("商铺多时按楼栋楼层分组，状态筛选和网格视图可用", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");

  const cards = page.getByTestId("shop-card");
  await expect(cards).toHaveCount(shops.length);
  await expect(page.locator(".shop-group")).toHaveCount(4);
  await expect(page.locator(".shop-group__head").first()).toContainText("1栋");
  await expect(page.locator(".shop-group__head").first()).toContainText("1F");

  await expect(page.getByTestId("shop-summary")).toContainText(String(shops.length));
  await page.screenshot({
    path: path.join(evidenceDirectory, "01-shop-density-list-390.png"),
    fullPage: true,
    animations: "disabled",
  });
  await page.getByTestId("shop-status-select").click();
  await expect(page.getByTestId("shop-status-menu")).toBeVisible();
  const vacantOption = page.getByTestId("shop-status-option-vacant");
  const leasedOption = page.getByTestId("shop-status-option-leased");
  const arrearsOption = page.getByTestId("shop-status-option-arrears");
  await expect(vacantOption).toContainText(String(countByStatus("vacant")));
  await expect(leasedOption).toContainText(String(countByStatus("leased")));
  await expect(arrearsOption).toContainText(String(baseShops.arrears));
  await page.screenshot({
    path: path.join(evidenceDirectory, "04-shop-filter-dropdown-390.png"),
    fullPage: true,
    animations: "disabled",
  });

  await vacantOption.click();
  await expect(page.getByTestId("shop-status-select")).toContainText("空置");
  await expect(cards).toHaveCount(countByStatus("vacant"));

  await page.getByTestId("shop-status-select").click();
  await page.getByTestId("shop-status-option-arrears").click();
  await expect(cards).toHaveCount(baseShops.arrears);
  await expect(page.locator(".shop-row--alert")).toHaveCount(baseShops.arrears);

  await page.getByTestId("shop-status-select").click();
  await page.getByTestId("shop-status-option-all").click();
  await page.getByLabel("网格视图").click();
  await expect(page.locator(".shop-grid")).toHaveCount(4);
  await expect(page.locator(".shop-tile")).toHaveCount(shops.length);
  await page.screenshot({
    path: path.join(evidenceDirectory, "02-shop-density-grid-390.png"),
    fullPage: true,
    animations: "disabled",
  });
  const firstTile = page.locator(".shop-tile").first();
  const secondTile = page.locator(".shop-tile").nth(1);
  const thirdTile = page.locator(".shop-tile").nth(2);
  const [firstBox, secondBox, thirdBox] = await Promise.all([
    firstTile.boundingBox(),
    secondTile.boundingBox(),
    thirdTile.boundingBox(),
  ]);
  expect(firstBox && secondBox && thirdBox).toBeTruthy();
  expect(secondBox!.y).toBeCloseTo(firstBox!.y, 0);
  expect(thirdBox!.y).toBeCloseTo(firstBox!.y, 0);
  expect(secondBox!.x).toBeGreaterThan(firstBox!.x);
  expect(thirdBox!.x).toBeGreaterThan(secondBox!.x);

  await page.locator(".shop-search__input input").fill("101");
  await page.waitForTimeout(500);
  await expect(cards).toHaveCount(1);

  await page.screenshot({
    path: path.join(evidenceDirectory, "03-shop-density-search-390.png"),
    fullPage: true,
    animations: "disabled",
  });

  // 新增商铺入口在工具栏；打开后可切换单个/批量创建。
  await page.getByText("新增商铺", { exact: true }).click();
  await expect(page.getByTestId("shop-create-mode")).toBeVisible();
  await expect(page.locator(".shop-panel__title")).toHaveText("新建商铺");
  await page.screenshot({
    path: path.join(evidenceDirectory, "05-shop-create-single-390.png"),
    fullPage: true,
    animations: "disabled",
  });
  await page.getByTestId("shop-create-mode-batch").click();
  await expect(page.locator(".shop-panel__title")).toHaveText("批量新增商铺");
  await page.screenshot({
    path: path.join(evidenceDirectory, "06-shop-create-batch-390.png"),
    fullPage: true,
    animations: "disabled",
  });
  await page.getByTestId("shop-panel-close").click();
});
