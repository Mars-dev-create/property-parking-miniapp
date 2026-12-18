import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

/**
 * 本轮两项物业费改动：
 * ① 逾期行不再重复显示「待缴」；
 * ② 账单明细展开区改为方案 B（金额表 + 缴费时间线 + 并排动作）。
 */
const evidence = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261008-fee-detail-b/ui-h5",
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

async function prepare(page: Page) {
  const permissions = ["building.read", "building.write", "property_fee.record"];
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
  await page.addInitScript(() => {
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: { refreshToken: "fake-fee-detail-b-refresh-for-test-only", refreshExpiresAt: Date.now() + 86400000 },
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
        refresh_token: "fake-fee-detail-b-refresh-for-test-only",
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
    } else if (api === "/rooms/room-test") {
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
            // 逾期且未缴：用来验证「逾期」不再和「待缴」并排
            bill_id: "bill-overdue",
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
          {
            // 有流水的一张：展开后看方案 B 的金额表与时间线
            bill_id: "bill-partial",
            room_id: "room-test",
            billing_year: 2026,
            billing_period_start: "2026-10-01",
            billing_period_end: "2026-10-31",
            amount_due: "1200.00",
            discount_amount: "0.00",
            amount_payable: "1200.00",
            amount_paid: "500.00",
            outstanding_amount: "700.00",
            due_date: "2026-10-31",
            status: "partially_paid",
            is_overdue: false,
            pricing_snapshot: {},
            version: 1,
            issued_at: "2026-10-01T00:00:00Z",
          },
          {
            bill_id: "bill-paid",
            room_id: "room-test",
            billing_year: 2026,
            billing_period_start: "2026-11-01",
            billing_period_end: "2026-11-30",
            amount_due: "1200.00",
            discount_amount: "0.00",
            amount_payable: "1200.00",
            amount_paid: "1200.00",
            outstanding_amount: "0.00",
            due_date: "2026-11-30",
            status: "paid",
            is_overdue: false,
            pricing_snapshot: {},
            version: 1,
            issued_at: "2026-11-01T00:00:00Z",
          },
        ],
        total: 3,
      };
    } else if (api === "/bills/bill-partial/payments") {
      data = {
        bill_id: "bill-partial",
        items: [
          {
            payment_id: "pay-1",
            bill_id: "bill-partial",
            amount: "500.00",
            method: "wechat",
            status: "succeeded",
            source: "manual",
            paid_at: "2026-10-08T14:20:00Z",
            reason: "",
          },
          {
            payment_id: "pay-2",
            bill_id: "bill-partial",
            amount: "200.00",
            method: "cash",
            status: "reversed",
            source: "reversal",
            paid_at: "2026-10-05T09:12:00Z",
            reason: "业主申请退回",
          },
        ],
        total: 2,
      };
    } else if (api.endsWith("/payments")) {
      data = { bill_id: "x", items: [], total: 0 };
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ data, meta: { request_id: "fee-detail-b" } }),
    });
  });
}

test("逾期行只留「逾期」，不再并排「待缴」", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building-extra/room-fee/index?room_id=room-test");
  const overdueRow = page.getByTestId("room-fee-bill").filter({ hasText: "2026年9月" });
  await expect(overdueRow).toBeVisible();
  await expect(overdueRow.getByText("逾期", { exact: true })).toBeVisible();
  expect(await overdueRow.getByText("待缴", { exact: true }).count()).toBe(0);
  // 没逾期的那张仍然显示状态胶囊
  const paidRow = page.getByTestId("room-fee-bill").filter({ hasText: "2026年11月" });
  await expect(paidRow.getByText("已缴清", { exact: true })).toBeVisible();
  await shoot(page, "01-overdue-without-pending", { fullPage: true });
});

test("展开账单是天数金额表 + 缴费时间线 + 并排动作", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building-extra/room-fee/index?room_id=room-test");
  const partialRow = page.getByTestId("room-fee-bill").filter({ hasText: "2026年10月" });
  await partialRow.getByTestId("room-fee-payments").click();
  const detail = page.getByTestId("room-fee-detail");
  await expect(detail).toBeVisible();

  // 金额表：未缴为主角，应付/已缴在下面
  await expect(detail.getByText("账单详情", { exact: true })).toBeVisible();
  const rows = await detail.locator(".fee-detail__amount").evaluateAll((nodes) =>
    nodes.map((node) => ({
      key: node.querySelector(".fee-detail__k")?.textContent?.trim(),
      value: node.querySelector(".fee-detail__v")?.textContent?.trim(),
    })),
  );
  expect(rows).toEqual([
    { key: "未缴", value: "¥700.00" },
    { key: "应付", value: "¥1200.00" },
    { key: "已缴", value: "¥500.00" },
  ]);

  // 时间线：两笔，撤销过的用灰点
  await expect(detail.locator(".fee-flow")).toHaveCount(2);
  await expect(detail.locator(".fee-flow__meta").first()).toContainText("微信");
  await expect(detail.locator(".fee-flow__meta").first()).toContainText("有效");
  await expect(detail.locator(".fee-flow--reversed")).toHaveCount(1);

  // 动作并排且都在卡片内
  const acts = await detail.locator(".fee-detail__acts").evaluate((node) => {
    const box = node.getBoundingClientRect();
    const buttons = Array.from(node.children).map((child) => {
      const childBox = child.getBoundingClientRect();
      return { right: childBox.right, left: childBox.left };
    });
    return { left: box.left, right: box.right, buttons };
  });
  // 部分缴费的账单只能登记缴费（作废只对未缴账单开放），所以这里是 1 个按钮
  await expect(detail.getByTestId("room-fee-detail-register")).toBeVisible();
  expect(acts.buttons.length).toBeGreaterThanOrEqual(1);
  for (const button of acts.buttons) {
    expect(button.left).toBeGreaterThanOrEqual(acts.left - 1);
    expect(button.right).toBeLessThanOrEqual(acts.right + 1);
  }
  await shoot(page, "02-detail-scheme-b", { fullPage: true });
});
