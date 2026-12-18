import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

/**
 * 第三轮细节改动证据：
 * 1) 车位详情按 GPT 稿改版（基础信息网格 + 主体段 + 绑定车辆 + 单一「车位操作」入口）；
 * 2) 店铺详情联系人可同时改姓名与手机号；
 * 3) 店铺编辑态有右上角 ✕，且不再显示「关联与凭证」。
 */
const evidence = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261008-round3-details/ui-h5",
);
const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";

function shoot(page: Page, name: string, options: { fullPage?: boolean } = {}) {
  fs.mkdirSync(evidence, { recursive: true });
  return page.screenshot({
    path: path.join(evidence, `${name}.png`),
    fullPage: options.fullPage ?? false,
    animations: "disabled",
  });
}

async function enterPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("进入功能预览", { exact: true })).toBeVisible();
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

async function grantPreviewParkingEntitlement(page: Page) {
  await page.evaluate(() => {
    const tenant = "00000000-0000-4000-8000-000000000001";
    const now = new Date().toISOString();
    const expiresAt = new Date(Date.now() + 86_400_000).toISOString();
    (globalThis as { uni?: { setStorageSync?: (key: string, value: string) => void } }).uni?.setStorageSync?.(
      "property-parking:subscriptions:v1",
      JSON.stringify({
        schemaVersion: 1,
        data: {
          subscriptions: {
            [tenant]: {
              tenantId: tenant,
              status: "active",
              planCode: "monthly",
              startsAt: now,
              expiresAt,
              trialGrantedAt: null,
              version: 1,
              updatedAt: now,
              source: "local_demo",
            },
          },
        },
      }),
    );
  });
}

test("车位详情：基础信息网格 + 车辆段 + 单一车位操作入口", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enterPreview(page);
  await grantPreviewParkingEntitlement(page);
  await page.getByText("车位", { exact: true }).last().click();
  await page.waitForTimeout(1200);
  await page.locator(".parking-slot").first().click();
  await page.getByText("查看详情", { exact: true }).click();
  await expect(page.locator(".space-card").first()).toBeVisible();

  // 基础信息网格六项都取现有字段
  const facts = await page.locator(".space-fact").evaluateAll((nodes) =>
    nodes.map((node) => ({
      key: node.querySelector(".space-fact__k")?.textContent?.trim(),
      value: node.querySelector(".space-fact__v")?.textContent?.trim(),
    })),
  );
  expect(facts.map((item) => item.key)).toEqual([
    "车位编号",
    "车位类型",
    "区域位置",
    "使用状态",
    "车位费状态",
    "显示顺序",
  ]);
  expect(facts.every((item) => (item.value ?? "").length > 0)).toBe(true);
  // 这个演示车位没有住户：按设计稿显示单段空态
  await expect(page.locator(".space-empty__title")).toContainText("尚未绑定住户");
  await expect(page.getByTestId("parking-detail-vehicle")).toBeVisible();
  // 底部只有一个主入口
  await expect(page.getByText("编辑车位", { exact: true })).toHaveCount(0);
  await shoot(page, "01-parking-detail", { fullPage: true });

  // 车位操作面板：预览态是只读的（编辑入口按 editable 渲染），这里只验面板能开
  await page.getByText("车位操作", { exact: true }).click();
  await expect(page.getByTestId("parking-quick-row-owner")).toBeVisible();
  await shoot(page, "02-parking-quick-sheet");
  await page.getByTestId("parking-quick-close").click();

  // 车位主体页（设计稿 02）：已登记的主体 + 补充动作
  await page.getByTestId("parking-detail-bind-subject").click();
  await expect(page.locator(".parking-relation")).toBeVisible();
  const subjectSheet = page.getByTestId("parking-subject-operation-sheet");
  await expect(subjectSheet).toBeVisible();
  await subjectSheet.locator(".subject-operation-sheet__close").click();
  await expect(subjectSheet).toHaveCount(0);
  await shoot(page, "05-parking-subjects", { fullPage: true });
  await page.goBack();
  await expect(page.locator(".asset-hero-no")).toBeVisible();
});

async function prepareShop(page: Page) {
  const permissions = ["shop.read", "shop.write", "shop.delete"];
  const summary = {
    session_id: "s",
    user_id: "u",
    tenant_id: tenantId,
    community_id: communityId,
    community_timezone: "Asia/Shanghai",
    business_date: "2026-10-08",
    business_year: 2026,
    role_codes: ["OWNER"],
    permissions,
    expires_at: "2099-01-01T00:00:00Z",
  };
  const shopId = "55555555-5555-4555-8555-555555555555";
  const shop = {
    shop_id: shopId,
    shop_no: "205",
    building_id: null,
    building_name: null,
    floor_no: 1,
    area_sqm: "12.00",
    business_type: "retail",
    operation_status: "vacant",
    usage_type: "shop",
    name: "虚构便利店",
    contact_name: "殷文炫",
    contact_phone: "14300004412",
    business_hours: "09:00-22:00",
    address: "1层101",
    remark: "",
    version: 1,
  };
  await page.addInitScript(() => {
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: { refreshToken: "fake-round3-details-for-test-only", refreshExpiresAt: Date.now() + 86400000 },
      }),
    );
  });
  await page.route("http://127.0.0.1:8000/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const api = url.pathname.replace("/api/v1", "");
    let data: unknown = {};
    if (api === "/auth/refresh") {
      data = {
        access_token: "fake-ui-access",
        refresh_token: "fake-round3-details-for-test-only",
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
      ];
    } else if (api === "/buildings") {
      data = { items: [], next_cursor: null, has_more: false };
    } else if (api === "/shops") {
      data = { items: [shop], next_cursor: null, has_more: false };
    } else if (api === `/shops/${shopId}/aggregate`) {
      data = { shop, subjects: { shop_id: shopId, items: [], total: 0 }, files: [] };
    } else if (api === `/shops/${shopId}/bills`) {
      data = { shop_id: shopId, items: [], total: 0 };
    } else if (api === `/shops/${shopId}/utility-meters` || api === `/shops/${shopId}/utility-records`) {
      data = { room_id: null, shop_id: shopId, parking_space_id: null, items: [], total: 0 };
    } else if (api.startsWith("/shops/")) {
      data = {};
    } else if (api === "/statistics/dashboard") {
      data = { year: 2026, data_type: "all", cards: [], buildings: [], updated_at: "2026-10-08T00:00:00Z" };
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ data, meta: { request_id: "round3-details" } }),
    });
  });
}

test("店铺详情：联系人姓名与手机号都能就地改；编辑态有 ✕ 且不带关联与凭证", async ({ page }) => {
  await prepareShop(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/shop/index");
  await page.getByTestId("shop-card").first().click();
  await expect(page.locator(".shop-detail__title")).toContainText("205");

  // 联系人行：两个输入框，手机号可改
  await page.getByTestId("shop-detail-fact").nth(1).click();
  await expect(page.getByTestId("shop-detail-inline-name")).toBeVisible();
  // uni-app H5 把 <input> 渲染成 uni-input，真正的输入节点在里面
  const phoneInput = page.locator('[data-testid="shop-detail-inline-phone"] input');
  await expect(phoneInput).toBeVisible();
  expect(await phoneInput.inputValue()).toBe("14300004412");
  await shoot(page, "03-shop-contact-inline");
  await page.getByTestId("shop-detail-inline-cancel").click();

  // 编辑态：右上角 ✕ 在，关联与凭证不在
  await page.getByTestId("shop-detail-edit").click();
  await expect(page.locator(".shop-panel__close")).toBeVisible();
  await expect(page.getByText("关联与凭证", { exact: true })).toHaveCount(0);
  await expect(page.getByText("图片档案", { exact: true })).toHaveCount(0);
  await shoot(page, "04-shop-edit-mode", { fullPage: true });
});
