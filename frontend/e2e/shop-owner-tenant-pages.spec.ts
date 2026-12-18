import { expect, test, type Page } from "@playwright/test";

const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";
const buildingId = "44444444-4444-4444-8444-444444444444";
const emptyBuildingId = "55555555-5555-4555-8555-555555555555";
const emptyShopId = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const ownerShopId = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
const tenantShopId = "cccccccc-cccc-4ccc-8ccc-cccccccccccc";

const permissions = [
  "shop.read",
  "shop.write",
  "shop.delete",
  "shop_fee.record",
  "utility_fee.write",
];

const summary = {
  session_id: "shop-owner-tenant-session",
  user_id: "shop-owner-tenant-user",
  tenant_id: tenantId,
  community_id: communityId,
  community_timezone: "Asia/Shanghai",
  business_date: "2026-09-17",
  business_year: 2026,
  role_codes: ["OWNER"],
  permissions,
  expires_at: "2099-01-01T00:00:00Z",
};

const building = {
  building_id: buildingId,
  name: "虚构商铺验收楼",
  status: "active",
  unit_count: 1,
  room_count: 0,
  completeness_status: "incomplete",
  overdue_count: 0,
  version: 1,
};

const emptyBuilding = {
  ...building,
  building_id: emptyBuildingId,
  name: "虚构空楼栋",
};

function subject(id: string, name: string, phone: string) {
  return {
    subject_id: id,
    tenant_id: tenantId,
    subject_type: "individual",
    display_name: name,
    individual_name: name,
    organization_name: null,
    display_credit_code: null,
    full_credit_code: null,
    status: "active",
    version: 1,
    contacts: [
      {
        contact_id: `${id}-phone`,
        contact_type: "phone",
        label: "mobile",
        is_primary: true,
        display_value: phone,
        full_value: phone,
      },
    ],
    assets: [],
    has_note: false,
    note: null,
    idempotency_replayed: false,
  };
}

function binding(
  shopId: string,
  bindingId: string,
  relationType: "owner" | "tenant",
  person: ReturnType<typeof subject>,
  primary: boolean,
) {
  return {
    binding_id: bindingId,
    shop_id: shopId,
    subject: person,
    relation_type: relationType,
    is_primary: primary,
    source: "manual",
    status: "active",
    started_at: "2026-01-01T00:00:00Z",
    ended_at: null,
    version: 1,
    idempotency_replayed: false,
  };
}

function shopItem(
  shopId: string,
  shopNo: string,
  name: string,
  extra: Record<string, unknown> = {},
) {
  return {
    shop_id: shopId,
    building_id: buildingId,
    building_name: "虚构商铺验收楼",
    shop_no: shopNo,
    name,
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
    tenant_id: tenantId,
    community_id: communityId,
    remark: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...extra,
  };
}

const ownerPerson = subject("sub-owner-test", "虚构店主张三", "13800001111");
const tenantPersonA = subject("sub-tenant-a", "虚构租户李四", "13900002222");
const tenantPersonB = subject("sub-tenant-b", "虚构租户王五", "13700003333");

const shops = {
  [emptyShopId]: {
    shop: shopItem(emptyShopId, "空铺A01", "虚构空铺便利店"),
    subjects: [] as ReturnType<typeof binding>[],
  },
  [ownerShopId]: {
    shop: shopItem(ownerShopId, "负责B02", "虚构有主商铺", {
      operation_status: "self_operated",
    }),
    subjects: [binding(ownerShopId, "bind-owner-1", "owner", ownerPerson, true)],
  },
  [tenantShopId]: {
    shop: shopItem(tenantShopId, "双租C03", "虚构双租商铺", {
      operation_status: "leased",
    }),
    subjects: [
      binding(tenantShopId, "bind-tenant-a", "tenant", tenantPersonA, true),
      binding(tenantShopId, "bind-tenant-b", "tenant", tenantPersonB, false),
    ],
  },
};

function shopFromPath(api: string): (typeof shops)[typeof emptyShopId] | undefined {
  const match = api.match(
    /^\/shops\/([0-9a-f-]{36})(?:\/(aggregate|subjects|bills|utility-records|utility-meters))?/,
  );
  if (!match) return undefined;
  return shops[match[1] as keyof typeof shops];
}

function isEmptyShopPath(api: string): boolean {
  return api === "/shops/" || api.startsWith("/shops//") || api.startsWith("/shops/?");
}

async function prepare(page: Page) {
  await page.addInitScript(() =>
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: {
          refreshToken: "fake-shop-owner-tenant-ui-refresh-for-test-only",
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
    const record = shopFromPath(api);
    if (api === "/auth/refresh") {
      data = {
        access_token: "fake-shop-ui-access",
        refresh_token: "fake-shop-owner-tenant-ui-refresh-for-test-only",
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
          tenant_name: "虚构验收物业",
          community_name: "虚构验收小区",
        },
      ];
    } else if (api === "/buildings" || api.startsWith("/buildings?")) {
      data = { items: [building, emptyBuilding], next_cursor: null, has_more: false };
    } else if (api.startsWith("/statistics/dashboard")) {
      data = {
        year: 2026,
        selected_month: null,
        data_type: "all",
        selected_building_id: null,
        selected_parking_ledger_id: null,
        cards: [
          { key: "shop", total_count: 3, leased_count: 1, rate: "33.3" },
          {
            key: "shop_fee",
            billed_shops: 1,
            paid_shops: 1,
            unpaid_shops: 0,
            overdue_shops: 0,
            overdue_amount: "0.00",
          },
        ],
        utility_trends: null,
        utility_source_labels: [],
      };
    } else if (api === "/shops" || api.startsWith("/shops?")) {
      const requestedBuilding = url.searchParams.get("building_id");
      const items = Object.values(shops).map((item) => item.shop);
      data = {
        items: requestedBuilding
          ? items.filter((item) => item.building_id === requestedBuilding)
          : items,
        next_cursor: null,
        has_more: false,
      };
    } else if (record && api.endsWith("/aggregate")) {
      data = {
        shop: record.shop,
        subjects: {
          shop_id: record.shop.shop_id,
          items: record.subjects,
          total: record.subjects.length,
        },
        files: [],
      };
    } else if (record && (api.endsWith("/subjects") || api.includes("/subjects?"))) {
      data = {
        shop_id: record.shop.shop_id,
        items: record.subjects,
        total: record.subjects.length,
      };
    } else if (record && api.includes("/bills")) {
      data = { shop_id: record.shop.shop_id, items: [], total: 0 };
    } else if (record && api.includes("/utility-records")) {
      data = {
        room_id: null,
        shop_id: record.shop.shop_id,
        parking_space_id: null,
        items: [],
        total: 0,
      };
    } else if (record && api.includes("/utility-meters")) {
      data = {
        room_id: null,
        shop_id: record.shop.shop_id,
        parking_space_id: null,
        items: [],
        total: 0,
      };
    } else if (record && /^\/shops\/[0-9a-f-]{36}$/.test(api)) {
      data = record.shop;
    } else if (api === "/subjects/actions/search") {
      data = { items: [], next_cursor: null, has_more: false };
    } else if (isEmptyShopPath(api)) {
      status = 404;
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
                code: isEmptyShopPath(api) ? "RESOURCE_NOT_FOUND" : "TEST_UNAVAILABLE",
                message: isEmptyShopPath(api)
                  ? "请求的资源不存在"
                  : "验收模拟：服务暂不可用",
                request_id: "shop-owner-tenant-test",
                details: {},
              },
            }
          : { data, meta: { request_id: "shop-owner-tenant-test" } },
      ),
    });
  });
}

async function openShopPanel(page: Page, shopNo: string) {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  const card = page.getByTestId("shop-card").filter({ hasText: shopNo }).first();
  await expect(card).toBeVisible();
  await expect(page.locator("uni-tabbar")).toBeVisible();
  await card.click();
  await expect(page.locator(".shop-detail__title")).toContainText(shopNo);
  await expect(page.getByText("商户门牌号", { exact: true })).toBeVisible();
  await expect(page.getByText("业主信息", { exact: true })).toBeVisible();
  await expect(page.getByTestId("shop-detail-edit")).toBeVisible();
  await expect(page.locator("uni-tabbar")).toBeHidden();
}

function pageHash(page: Page): string {
  return new URL(page.url()).hash;
}

test("无绑定入口行展示胶囊并进入对应操作态", async ({ page }) => {
  await prepare(page);
  await openShopPanel(page, "空铺A01");
  await expect(page.getByTestId("shop-owner-chip-create")).toHaveCount(0);
  await expect(page.getByTestId("shop-owner-chip-bind")).toBeVisible();
  await expect(page.getByTestId("shop-tenant-chip-create")).toHaveCount(0);
  await expect(page.getByTestId("shop-tenant-chip-bind")).toBeVisible();
  await expect(page.getByTestId("shop-card-toggle-owner").getByText("查看 ›", { exact: true })).toHaveCount(0);
  expect(
    await page.getByTestId("shop-card-toggle-owner").evaluate((el) => el.tagName.toLowerCase()),
  ).not.toMatch(/button/);
  const titleBox = await page
    .getByTestId("shop-card-toggle-owner")
    .getByText("业主信息", { exact: true })
    .boundingBox();
  const bindBox = await page.getByTestId("shop-owner-chip-bind").boundingBox();
  expect(titleBox).toBeTruthy();
  expect(bindBox).toBeTruthy();
  expect(bindBox!.y).toBeGreaterThan(titleBox!.y + titleBox!.height - 2);
  expect(await page.getByTestId("shop-card-toggle-owner").getByText("未登记", { exact: true })).toBeVisible();
  expect(await page.getByTestId("shop-owner-chip-bind").innerText()).toBe("绑定已有主体");

  // 空关系行的整行点击就是“添加”，不再额外放一个添加按钮
  await page.getByTestId("shop-card-toggle-owner").click();
  await expect(page.getByTestId("shop-subject-operation-title")).toHaveText("添加业主信息");
  expect(
    await page.getByTestId("page-nav-header-back").evaluate((el) => el.tagName.toLowerCase()),
  ).not.toMatch(/button/);
  expect(
    await page.getByTestId("shop-subject-operation-cancel").evaluate((el) => el.tagName.toLowerCase()),
  ).not.toMatch(/button/);
  const backBox = await page.getByTestId("page-nav-header-back").boundingBox();
  const pageTitleBox = await page.getByText("业主信息 · 空铺A01", { exact: true }).boundingBox();
  const cancelBox = await page.getByTestId("shop-subject-operation-cancel").boundingBox();
  const opTitleBox = await page.getByTestId("shop-subject-operation-title").boundingBox();
  expect(backBox).toBeTruthy();
  expect(pageTitleBox).toBeTruthy();
  expect(cancelBox).toBeTruthy();
  expect(opTitleBox).toBeTruthy();
  expect(pageTitleBox!.x).toBeGreaterThan(backBox!.x + backBox!.width - 2);
  expect(cancelBox!.x).toBeGreaterThan(opTitleBox!.x + opTitleBox!.width - 2);
  await expect(page.getByText("业主信息 · 空铺A01", { exact: true })).toBeVisible();
  await expect(page.getByText("虚构商铺验收楼 · 空铺A01", { exact: true })).toHaveCount(0);
  await expect(page.getByText("身份", { exact: true })).toHaveCount(0);
  await expect(page.getByText("是否主要", { exact: true })).toHaveCount(0);
  await expect(page.getByText("关系优先级", { exact: true })).toHaveCount(0);
  await expect(page.getByText("主要关系", { exact: true })).toHaveCount(0);
  await expect(page.getByText("普通关系", { exact: true })).toHaveCount(0);
  await expect(page.getByText("商铺关系", { exact: true })).toHaveCount(0);
  await expect(page.getByText("主要关系只在同一关系类型内唯一；经营者不会自动成为业主。")).toHaveCount(0);
  expect(pageHash(page)).toContain("/pages/shop-extra/owner/index");
  expect(pageHash(page)).toContain("action=create");
  expect(pageHash(page)).toContain(`shop_id=${emptyShopId}`);

  await page.goBack();
  await expect(page.getByTestId("shop-tenant-chip-bind")).toBeVisible();
  await page.getByTestId("shop-tenant-chip-bind").click();
  await expect(page.getByTestId("shop-subject-operation-title")).toHaveText("绑定已有主体");
  await expect(page.getByText("租户信息 · 空铺A01", { exact: true })).toBeVisible();
  await expect(page.getByText("没有可绑定的人")).toBeVisible();
  await expect(page.getByText("搜索结果只展示脱敏联系方式与已有资产，不返回敏感明文。")).toHaveCount(0);
  await expect(page.getByText("没有找到可绑定的业务数据")).toHaveCount(0);
  expect(pageHash(page)).toContain("/pages/shop-extra/tenant/index");
  expect(pageHash(page)).toContain("action=bind");
});

test("单条业主标签进入主体详情且不打开关系调整", async ({ page }) => {
  await prepare(page);
  await openShopPanel(page, "负责B02");
  await expect(page.getByTestId("shop-owner-subject-tag-sub-owner-test")).toBeVisible();
  await expect(page.getByTestId("shop-card-toggle-owner").getByText("查看 ›", { exact: true })).toBeVisible();
  await expect(page.getByTestId("shop-owner-chip-create")).toHaveCount(0);
  await expect(page.getByTestId("shop-owner-chip-bind")).toHaveCount(0);

  await page.locator(".shop-panel__close").click();
  await expect(page.locator("uni-tabbar")).toBeVisible();
  await page.getByTestId("shop-card").filter({ hasText: "负责B02" }).first().click();
  await expect(page.locator("uni-tabbar")).toBeHidden();

  await page.getByTestId("shop-card-toggle-owner").click();
  await expect(page.getByTestId("shop-subject-operation-title")).toHaveCount(0);
  await expect(page.getByText("业主信息 · 负责B02", { exact: true })).toBeVisible();
  await expect(page.getByTestId("shop-subject-row-sub-owner-test")).toContainText("虚构店主张三");
  await expect(page.getByText("调整", { exact: true })).toHaveCount(0);
  expect(pageHash(page)).toContain("/pages/shop-extra/owner/index");
  expect(pageHash(page)).not.toContain("action=");
});

test("两条租户关系进入列表且不自动打开操作面板", async ({ page }) => {
  await prepare(page);
  await openShopPanel(page, "双租C03");
  await expect(
    page
      .getByTestId("shop-card-toggle-tenant")
      .getByTestId("shop-tenant-subject-tag-sub-tenant-a")
  ).toBeVisible();
  await expect(page.getByTestId("shop-tenant-subject-tag-sub-tenant-b")).toBeVisible();
  await expect(page.getByTestId("shop-owner-chip-create")).toHaveCount(0);
  await expect(page.getByTestId("shop-owner-chip-bind")).toBeVisible();
  await expect(page.getByTestId("shop-tenant-chip-create")).toHaveCount(0);
  await expect(page.getByTestId("shop-card-toggle-owner")).not.toContainText("虚构租户李四");
  await expect(page.getByTestId("shop-card-toggle-owner").getByText("查看 ›", { exact: true })).toHaveCount(0);
  await expect(page.getByTestId("shop-card-toggle-tenant").getByText("查看 ›", { exact: true })).toBeVisible();

  await page.getByTestId("shop-card-toggle-tenant").click();
  await expect(page.getByTestId("shop-subject-row-sub-tenant-a")).toBeVisible();
  await expect(page.getByTestId("shop-subject-row-sub-tenant-b")).toBeVisible();
  await expect(page.getByTestId("shop-subject-operation-title")).toHaveCount(0);
  expect(pageHash(page)).toContain("/pages/shop-extra/tenant/index");
  expect(pageHash(page)).not.toContain("action=");
});

function collectShopResourcePaths(page: Page, suffix: string): string[] {
  const paths: string[] = [];
  page.on("request", (request) => {
    const url = request.url();
    if (!url.includes("/api/v1/shops/")) return;
    const pathname = new URL(url).pathname.replace("/api/v1", "");
    if (pathname.includes(suffix)) paths.push(pathname);
  });
  return paths;
}

test("打开商铺费页不会用空 shop_id 拉账单", async ({ page }) => {
  await prepare(page);
  const billPaths = collectShopResourcePaths(page, "/bills");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/#/pages/shop-extra/fee/index?shop_id=${emptyShopId}`);
  await expect(page.getByTestId("shop-billing-section")).toBeVisible();
  await expect(page.getByText("空铺A01")).toBeVisible();
  await expect(page.getByText("商铺费账单加载失败")).toHaveCount(0);
  await expect(page.getByText("请求的资源不存在")).toHaveCount(0);
  expect(billPaths).toEqual(
    expect.arrayContaining([expect.stringContaining(`/shops/${emptyShopId}/bills`)]),
  );
  expect(billPaths.some((path) => path.startsWith("/shops//") || path === "/shops/bills")).toBe(
    false,
  );
});

test("打开水电页不会用空 shop_id 拉表计", async ({ page }) => {
  await prepare(page);
  const meterPaths = collectShopResourcePaths(page, "/utility-meters");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/#/pages/shop-extra/utility/index?shop_id=${emptyShopId}`);
  await expect(page.getByTestId("utilities-section")).toBeVisible();
  await expect(page.getByText("空铺A01")).toBeVisible();
  await expect(page.getByText("水电数据加载失败")).toHaveCount(0);
  await expect(page.getByText("请求的资源不存在")).toHaveCount(0);
  expect(
    meterPaths.some((path) => path.startsWith("/shops//") || path === "/shops/utility-meters"),
  ).toBe(false);
  expect(meterPaths.some((path) => path.includes(emptyShopId))).toBe(true);
});

test("按楼栋筛选为空时保留筛选栏和楼栋下拉", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  await expect(page.getByTestId("shop-card").filter({ hasText: "空铺A01" })).toBeVisible();

  await page.getByTestId("shop-building-select").click();
  await expect(page.getByTestId("shop-building-menu")).toBeVisible();
  await page
    .getByTestId("shop-building-menu")
    .getByText("虚构空楼栋", { exact: true })
    .click();

  await expect(page.locator(".shop-toolbar")).toBeVisible();
  await expect(page.getByTestId("shop-building-select")).toContainText("虚构空楼栋");
  await expect(page.getByText("已加载 0 间", { exact: true })).toBeVisible();
  await expect(page.locator(".filter-status")).toContainText("虚构空楼栋");
  await expect(page.getByText("没有符合当前筛选条件的商铺。", { exact: true })).toBeVisible();

  await page.locator(".filter-status__clear").click();

  await expect(page.getByText("共 3 间", { exact: true })).toBeVisible();
  await expect(page.getByTestId("shop-building-select")).toContainText("全部楼栋");
  await expect(page.getByText("没有符合当前筛选条件的商铺。", { exact: true })).toHaveCount(0);
  await expect(page.getByTestId("shop-card")).toHaveCount(3);
});
