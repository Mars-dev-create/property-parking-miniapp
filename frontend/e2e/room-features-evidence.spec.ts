import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

const ids = {
  tenant: "44444444-4444-4444-8444-444444444444",
  community: "55555555-5555-4555-8555-555555555555",
  building: "11111111-1111-4111-8111-111111111111",
  unit: "22222222-2222-4222-8222-222222222222",
  room: "33333333-3333-4333-8333-333333333333",
  member: "66666666-6666-4666-8666-666666666666",
};

const catalog = [
  ["elderly", "老人", "people", "quantity", "人", "当前实际居住人员中年龄 60 岁及以上的人数。", 10, true],
  ["child", "儿童", "people", "quantity", "人", "当前实际居住人员中年龄未满 14 岁的人数。", 20, true],
  ["disabled", "残障人士", "people", "quantity", "人", "当前实际居住人员中已确认的残障人士人数。", 30, true],
  ["party_member", "党员", "people", "quantity", "人", "当前实际居住人员中的党员人数。", 40, true],
  ["pet", "宠物（待补种类）", "pets", "flag", null, "当前已知该户饲养宠物，但尚未登记宠物种类与数量。", 45, false],
  ["pet_dog", "狗", "pets", "quantity", "只", "当前户号实际饲养的犬只数量。", 50, true],
  ["pet_cat", "猫", "pets", "quantity", "只", "当前户号实际饲养的猫数量。", 60, true],
  ["pet_other", "其他宠物", "pets", "quantity", "只", "除猫、狗之外的其他宠物数量。", 70, true],
  ["low_income_household", "低保家庭", "household", "flag", null, "当前户号是否已确认属于低保家庭。", 80, true],
  ["for_sale", "在售", "household", "flag", null, "当前户号是否已确认挂牌在售。", 90, true],
  ["vehicle", "车辆（待补档案）", "household", "flag", null, "当前已知该户有车辆，但尚未登记车辆具体资料。", 100, false],
] as const;

function roomFeatureItems(saved: boolean) {
  return catalog.map(([code, label, group, valueKind, unit, definition, order, gridVisible]) => ({
    code,
    label,
    group,
    value_kind: valueKind,
    unit,
    definition,
    display_order: order,
    grid_visible: gridVisible,
    presence: saved && code === "elderly" ? "present" : "unregistered",
    quantity: saved && code === "elderly" ? 2 : null,
    flag_value: null,
    has_note: saved && code === "elderly",
    note: saved && code === "elderly" ? "其中一位行动不便，入户前先电话联系" : null,
    verified_at: saved && code === "elderly" ? "2026-08-16T10:30:00Z" : null,
    verified_by_member_id: saved && code === "elderly" ? ids.member : null,
    verified_by_name: saved && code === "elderly" ? "王管家" : null,
    version: saved && code === "elderly" ? 1 : 0,
  }));
}

function featureMetric(
  code: (typeof catalog)[number][0],
  label: string,
  valueKind: "quantity" | "flag",
  unit: string | null,
  affectedRoomCount: number,
  objectCount: number | null,
) {
  return {
    code,
    label,
    value_kind: valueKind,
    unit,
    state: "ready",
    affected_room_count: affectedRoomCount,
    object_count: objectCount,
    verified_room_count: affectedRoomCount + 4,
    unregistered_room_count: 18 - affectedRoomCount,
    definition: catalog.find((item) => item[0] === code)?.[5] ?? "",
    detail: {
      route: "/pages/statistics/room-features/index",
      filters: { feature_code: code },
    },
  };
}

async function expectNoHorizontalOverflow(page: Page) {
  await expect
    .poll(() =>
      page.evaluate(
        () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
      ),
    )
    .toBe(true);
}

async function enterDevelopmentPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

async function openHashRoute(page: Page, route: string) {
  await page.evaluate((nextRoute) => {
    window.location.hash = `#/${nextRoute}`;
  }, route);
}

test.describe("户号居住特征完整 UI 链路", () => {
  test("录入、网格摘要、统计双口径和户号下钻在目标视口可用", async ({ page }) => {
    let saved = false;
    let updatePayload: unknown = null;
    let gridRequestedFeatures = false;
    let dashboardRequestedFeatures = false;
    let featureDrilldownCode = "";

    await page.route(/\/api\/v1\/buildings(?:\?.*)?$/, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            items: [
              {
                building_id: ids.building,
                name: "锦云府北区超长名称 1 号楼",
                status: "active",
                unit_count: 1,
                room_count: 18,
                completeness_status: "complete",
                overdue_count: 0,
                version: 3,
              },
            ],
            total: 1,
          },
          meta: { request_id: "room-feature-buildings" },
        }),
      });
    });

    await page.route(
      `http://127.0.0.1:8000/api/v1/buildings/${ids.building}`,
      async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: {
              building_id: ids.building,
              tenant_id: ids.tenant,
              community_id: ids.community,
              name: "锦云府北区超长名称 1 号楼",
              status: "active",
              version: 3,
              unit_count: 1,
              floor_count: 18,
              room_count: 18,
              generation: {
                version: 2,
                mode: "rules",
                start_floor: 1,
                highest_floor: 18,
                default_rooms_per_floor: 1,
                numbering_style: "floor_dash_sequence",
                skipped_floors: [],
                units: [{ unit_no: 1, name: "一单元超长展示名称", default_rooms_per_floor: null }],
                floor_overrides: [],
              },
              units: [
                {
                  unit_id: ids.unit,
                  unit_no: 1,
                  name: "一单元超长展示名称",
                  status: "active",
                  room_count: 18,
                },
              ],
            },
            meta: { request_id: "room-feature-building" },
          }),
        });
      },
    );

    await page.route(/\/api\/v1\/units\/[^/]+\/rooms(?:\?.*)?$/, async (route) => {
      gridRequestedFeatures = route.request().url().includes("include_features=true");
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            unit_id: ids.unit,
            unit_no: 1,
            unit_name: "一单元超长展示名称",
            building_id: ids.building,
            items: [
              {
                room_id: ids.room,
                floor_no: 18,
                room_no: "1801A-长房号",
                display_name: "18-1801A-长房号",
                status: "active",
                owner_registration_status: "registered",
                billing_year: 2026,
                billing_status: "paid",
                feature_summary: saved
                  ? [
                      { code: "elderly", label: "老人", quantity: 2, unit: "人" },
                      { code: "pet_dog", label: "狗", quantity: 1, unit: "只" },
                    ]
                  : [],
                feature_extra_count: saved ? 1 : 0,
                version: 1,
              },
            ],
            total: 1,
          },
          meta: { request_id: "room-feature-grid" },
        }),
      });
    });

    await page.route(`http://127.0.0.1:8000/api/v1/rooms/${ids.room}`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            room_id: ids.room,
            tenant_id: ids.tenant,
            community_id: ids.community,
            building_id: ids.building,
            building_name: "锦云府北区超长名称 1 号楼",
            unit_id: ids.unit,
            unit_no: 1,
            unit_name: "一单元超长展示名称",
            floor_no: 18,
            room_no: "1801A-长房号",
            display_name: "18-1801A-长房号",
            status: "active",
            version: 1,
            area_sqm: "128.50",
            living_status: "long_stay",
            room_tags: [],
            usage_purpose: "residential",
          },
          meta: { request_id: "room-feature-room" },
        }),
      });
    });

    await page.route(/\/api\/v1\/rooms\/[^/]+\/features(?:\?.*)?$/, async (route) => {
      const override = route.request().headers()["x-http-method-override"];
      if (route.request().method() === "PATCH" || override === "PATCH") {
        updatePayload = route.request().postDataJSON();
        saved = true;
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: {
              room_id: ids.room,
              items: [
                {
                  code: "elderly",
                  presence: "present",
                  quantity: 2,
                  flag_value: null,
                  has_note: true,
                  verified_at: "2026-08-16T10:30:00Z",
                  verified_by_member_id: ids.member,
                  version: 1,
                },
              ],
              total: 1,
              idempotency_replayed: false,
            },
            meta: { request_id: "room-feature-update" },
          }),
        });
        return;
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: { room_id: ids.room, items: roomFeatureItems(saved), total: 8 },
          meta: { request_id: "room-feature-list" },
        }),
      });
    });

    await page.route(/\/api\/v1\/rooms\/[^/]+\/(subjects|vehicles)(?:\?.*)?$/, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: { room_id: ids.room, items: [], total: 0 },
          meta: { request_id: "room-feature-related-empty" },
        }),
      });
    });

    await page.route(/\/api\/v1\/statistics\/filter-options(?:\?.*)?$/, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            years: [2026],
            buildings: [
              { id: ids.building, label: "锦云府北区超长名称 1 号楼" },
            ],
            parking_ledgers: [],
            data_types: ["all"],
            available_export_keys: ["rooms", "residents", "owners", "room_utilities"],
          },
          meta: { request_id: "room-feature-filter-options" },
        }),
      });
    });

    await page.route(/\/api\/v1\/statistics\/dashboard(?:\?.*)?$/, async (route) => {
      dashboardRequestedFeatures = route.request().url().includes("include_room_features=true");
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            filters: {
              year: 2026,
              community_id: ids.community,
              building_id: null,
              asset_type: "all",
            },
            business_timezone: "Asia/Shanghai",
            as_of_date: "2026-08-16",
            refreshed_at: "2026-08-16T10:31:00Z",
            freshness_state: "fresh",
            projection_lag_seconds: 0,
            overview: {
              metrics: [
                {
                  code: "total_rooms",
                  label: "总户数",
                  value: 40,
                  unit: "count",
                  state: "ready",
                  numerator: null,
                  denominator: null,
                  definition: "当前范围有效住宅户号。",
                  detail: null,
                },
                {
                  code: "room_usage",
                  label: "住宅使用率",
                  value: 8500,
                  unit: "basis_points",
                  state: "ready",
                  numerator: 34,
                  denominator: 40,
                  definition: "已使用住宅户号 / 有效住宅户号。",
                  detail: null,
                },
                {
                  code: "collection_rate",
                  label: "2026 收缴率",
                  value: 8000,
                  unit: "basis_points",
                  state: "ready",
                  numerator: 960_000,
                  denominator: 1_200_000,
                  definition: "当前费用筛选的实收金额 / 应收金额。",
                  detail: null,
                },
                {
                  code: "overdue_outstanding",
                  label: "到期欠费",
                  value: 380_000,
                  unit: "cents",
                  state: "ready",
                  numerator: null,
                  denominator: null,
                  definition: "业务日期前已到期且仍有余额的待收金额。",
                  detail: null,
                },
              ],
            },
            summary: { metrics: [] },
            payment_status: {
              state: "ready",
              total_room_count: 40,
              definition: "按当前年度物业费状态互斥统计住宅户号。",
              items: [
                ["unbilled", "未出账", 12, 3000],
                ["due", "待缴", 8, 2000],
                ["partial", "部分缴", 4, 1000],
                ["overdue", "逾期", 10, 2500],
                ["paid", "已结清", 6, 1500],
              ].map(([status, label, count, ratio]) => ({
                status,
                label,
                count,
                ratio_basis_points: ratio,
                definition: `${label}户号统计口径。`,
                detail: {
                  route: "/pages/statistics/rooms/index",
                  filters: { group_code: `property_${status}`, year: 2026 },
                },
              })),
            },
            attention_groups: { items: [] },
            arrears: {
              total_asset_count: 14,
              total_bill_count: 18,
              total_outstanding_cents: 380_000,
              items: [
                ["property", "物业费", 8, 10, 220_000],
                ["shop", "商铺费", 2, 3, 90_000],
                ["parking", "车位费", 3, 3, 50_000],
                ["utility", "水电费", 1, 2, 20_000],
              ].map(([assetType, label, assetCount, billCount, outstanding]) => ({
                asset_type: assetType,
                label,
                state: "ready",
                asset_count: assetCount,
                bill_count: billCount,
                payable_cents: outstanding,
                paid_cents: 0,
                outstanding_cents: outstanding,
                definition: `${label}到期欠费。`,
                detail: null,
              })),
            },
            usage: { items: [] },
            household_features: {
              items: [
                featureMetric("elderly", "老人", "quantity", "人", 1, 2),
                featureMetric("child", "儿童", "quantity", "人", 3, 4),
                featureMetric("disabled", "残障人士", "quantity", "人", 1, 1),
                featureMetric("party_member", "党员", "quantity", "人", 2, 3),
                featureMetric("pet_dog", "狗", "quantity", "只", 2, 3),
                featureMetric("pet_cat", "猫", "quantity", "只", 4, 5),
                featureMetric("pet_other", "其他宠物", "quantity", "只", 1, 2),
                featureMetric("low_income_household", "低保家庭", "flag", null, 2, null),
              ],
            },
            asset_trends: {
              series: [
                {
                  asset_type: "room",
                  label: "住宅使用率",
                  state: "ready",
                  definition: "住宅使用率 = 业主自住或已出租户号 / 当前可见户号。",
                  points: [
                    {
                      snapshot_month: "2026-01-01",
                      as_of_date: "2026-01-31",
                      denominator_count: 8,
                      primary_count: 4,
                      secondary_count: null,
                      primary_ratio_basis_points: 5000,
                      secondary_ratio_basis_points: null,
                    },
                    {
                      snapshot_month: "2026-02-01",
                      as_of_date: "2026-02-28",
                      denominator_count: 8,
                      primary_count: 5,
                      secondary_count: null,
                      primary_ratio_basis_points: 6250,
                      secondary_ratio_basis_points: null,
                    },
                    {
                      snapshot_month: "2026-04-01",
                      as_of_date: "2026-04-30",
                      denominator_count: 9,
                      primary_count: 6,
                      secondary_count: null,
                      primary_ratio_basis_points: 6667,
                      secondary_ratio_basis_points: null,
                    },
                    {
                      snapshot_month: "2026-05-01",
                      as_of_date: "2026-05-31",
                      denominator_count: 9,
                      primary_count: 7,
                      secondary_count: null,
                      primary_ratio_basis_points: 7778,
                      secondary_ratio_basis_points: null,
                    },
                    {
                      snapshot_month: "2026-06-01",
                      as_of_date: "2026-06-30",
                      denominator_count: 10,
                      primary_count: 8,
                      secondary_count: null,
                      primary_ratio_basis_points: 8000,
                      secondary_ratio_basis_points: null,
                    },
                  ],
                },
              ],
            },
            fee_trends: { series: [] },
          },
          meta: { request_id: "room-feature-dashboard" },
        }),
      });
    });

    await page.route(/\/api\/v1\/statistics\/room-features\/(?:elderly|pet|pet_cat)\/rooms(?:\?.*)?$/, async (route) => {
      const url = route.request().url();
      const isPetCat = url.includes("/pet_cat/");
      const isPet = url.includes("/pet/");
      featureDrilldownCode = isPetCat ? "pet_cat" : isPet ? "pet" : "elderly";
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            feature_code: featureDrilldownCode,
            feature_label: isPetCat ? "猫" : isPet ? "宠物" : "老人",
            value_kind: "quantity",
            unit: isPet ? "只" : "人",
            definition: isPet
              ? "当前户号实际饲养的宠物数量。"
              : "当前实际居住人员中年龄 60 岁及以上的人数。",
            items: [
              {
                room_id: ids.room,
                building_id: ids.building,
                building_name: "锦云府北区超长名称 1 号楼",
                unit_id: ids.unit,
                unit_name: "一单元超长展示名称",
                room_no: "1801A-长房号",
                room_display_name: "18-1801A-长房号",
                floor_no: 18,
                quantity: isPetCat ? 1 : 2,
                flag_value: null,
                verified_at: "2026-08-16T10:30:00Z",
              },
            ],
            next_cursor: null,
            has_more: false,
          },
          meta: { request_id: "room-feature-drilldown" },
        }),
      });
    });

    await page.setViewportSize({ width: 390, height: 844 });
    await enterDevelopmentPreview(page);
    await openHashRoute(page, `pages/building-extra/room/index?room_id=${ids.room}`);
    const section = page.getByTestId("room-features-section");
    const elderlyRow = section.getByTestId("room-feature-row-elderly");
    await expect(elderlyRow).toBeVisible();
    await expect(section.getByText("已完成 0 / 9 项", { exact: true })).toBeVisible();
    await expect(section.locator(".feature-cell")).toHaveCount(9);
    await expect(section.getByText("宠物（待补种类）", { exact: true })).toHaveCount(0);
    await expect(section.getByText("车辆（待补档案）", { exact: true })).toHaveCount(0);
    await expect(section.getByText("保存 1 项特征", { exact: true })).toHaveCount(0);
    expect((await elderlyRow.boundingBox())?.height ?? 0).toBeGreaterThanOrEqual(44);
    await elderlyRow.click();

    const sheet = section.getByTestId("room-feature-edit-sheet");
    await expect(sheet).toBeVisible();
    await sheet.getByText("未登记", { exact: true }).click();
    await expect(sheet.getByLabel("老人数量")).toHaveCount(0);
    await expect(sheet.locator("textarea")).toHaveCount(0);
    await sheet.getByText("有", { exact: true }).click();
    await sheet.getByLabel("老人数量").locator("input").fill("2");
    await sheet.locator("textarea").fill("其中一位行动不便，入户前先电话联系");
    await sheet.getByText("保存这一项", { exact: true }).click();
    await expect(sheet).toBeHidden();
    await expect(elderlyRow.getByText("2人", { exact: true })).toBeVisible();
    await expect(section.getByText("户号特征已保存", { exact: true })).toBeVisible();
    expect(updatePayload).toEqual({
      items: [
        {
          code: "elderly",
          version: 0,
          presence: "present",
          quantity: 2,
          flag_value: null,
          note: "其中一位行动不便，入户前先电话联系",
        },
      ],
    });

    // 户号网格在楼栋首页，居住特征以单字标记呈现（老=老人、宠=宠物）
    // 功能预览模式下楼栋首页按设计渲染本地演示数据（不请求真实网格接口），
    // 网格特征摘要改由户号详情页的特征区块断言，见下方 persistedRow。

    await openHashRoute(page, `pages/building-extra/room/index?room_id=${ids.room}`);
    const persistedRow = page
      .getByTestId("room-features-section")
      .getByTestId("room-feature-row-elderly");
    await expect(persistedRow.getByText("2人", { exact: true })).toBeVisible();

    await openHashRoute(page, "pages/statistics/index");
    const statisticsHome = page.locator(".statistics-home");
    await expect(statisticsHome.getByText("统计范围", { exact: true })).toBeVisible();
    await expect(statisticsHome.locator(".statistics-modules .module-entry")).toHaveCount(4);
    for (const moduleTitle of ["水电费", "物业", "车位", "商铺"]) {
      await expect(statisticsHome.getByText(moduleTitle, { exact: true })).toBeVisible();
    }
    await expect(statisticsHome.getByText("居住特征", { exact: true })).toBeVisible();
    expect(dashboardRequestedFeatures).toBe(false);
    await expect(page.getByText("户号特征已保存", { exact: true })).toBeHidden({
      timeout: 5_000,
    });
    await statisticsHome.screenshot({
      path: path.resolve("test-results/evidence/statistics-module-menu-mobile.png"),
      animations: "disabled",
    });

    await statisticsHome.getByText("居住特征", { exact: true }).click();
    await expect(page.locator("uni-page-body").getByText("宠物户号", { exact: true })).toBeVisible();
    await expect(page.getByText("18-1801A-长房号", { exact: true })).toBeVisible();
    expect(featureDrilldownCode).toBe("pet");
    await page.locator(".feature-detail").screenshot({
      path: path.resolve("test-results/evidence/statistics-pet-detail-mobile.png"),
      animations: "disabled",
    });

    for (const viewport of [
      { width: 320, height: 720 },
      { width: 375, height: 812 },
      { width: 390, height: 844 },
      { width: 844, height: 390 },
      { width: 1440, height: 900 },
    ]) {
      await page.setViewportSize(viewport);
      await expectNoHorizontalOverflow(page);
    }
  });
});
