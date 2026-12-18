import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

const OUT = path.resolve("../harness/evidence/runs/20260920-落地自查");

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

test("P0 后续证据：登录文字链 / 欠费催缴 / 趋势分段 双视口", async ({ page }) => {
  await page.route("http://127.0.0.1:8000/api/v1/**", async (route) => {
    const api = new URL(route.request().url()).pathname.replace("/api/v1", "");
    let data: unknown = { items: [], total: 0 };
    if (api === "/statistics/filter-options") data = {
      years: [2026],
      buildings: [],
      parking_ledgers: [],
      data_types: ["all", "structure", "utilities", "property_fee", "shop", "shop_fee", "parking", "parking_fee"],
      available_export_keys: ["rooms"],
    };
    else if (api === "/statistics/arrears") data = {
      year: 2026,
      summary: { households: 2, amount: "2700.00" },
      items: [
        { bill_id: "bill-1", room_id: "room-101", building_name: "1 栋", unit_name: "1单元", room_name: "101", billing_year: 2026, amount_payable: "1200.00", amount_paid: "0.00", arrears_amount: "1200.00", due_date: "2026-06-10", status: "overdue" },
        { bill_id: "bill-2", room_id: "room-202", building_name: "2 栋", unit_name: "1单元", room_name: "202", billing_year: 2026, amount_payable: "1500.00", amount_paid: "300.00", arrears_amount: "1200.00", due_date: "2026-08-10", status: "unpaid" },
      ],
      total: 2, page: 1, page_size: 20,
    };
    else if (api === "/statistics/trends") data = {
      trend_type: "property_fee", year: 2026, has_data: true,
      series: [{ key: "amount_payable", label: "应缴" }, { key: "amount_paid", label: "实缴" }],
      items: Array.from({ length: 12 }, (_, index) => ({
        month: index + 1,
        values: { amount_payable: String(1200 * (index + 1)), amount_paid: String(900 * (index + 1)) },
      })),
      scope_note: null,
    };
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ data, meta: { request_id: "p0-followup" } }) }).catch(() => {});
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("进入功能预览", { exact: true })).toBeVisible();
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(OUT, "p0-login-m390.png"), animations: "disabled" });

  await enterDevelopmentPreview(page);
  for (const vp of [
    { width: 390, height: 844, tag: "m390" },
    { width: 1280, height: 900, tag: "d1280" },
  ]) {
    await page.setViewportSize(vp);
    await openHashRoute(page, "pages/statistics/arrears/index?year=2026");
    await expect(page.getByText("欠费金额", { exact: true })).toBeVisible();
    await expect(page.getByText("催缴 ›", { exact: true }).first()).toBeVisible();
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(OUT, `p0-arrears-${vp.tag}.png`), animations: "disabled" });

    await openHashRoute(page, "pages/statistics/trend/index?year=2026&type=property_fee");
    await expect(page.getByTestId("trend-period-switch")).toBeVisible();
    await expect(page.getByTestId("trend-key-numbers")).toBeVisible();
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(OUT, `p0-trend-${vp.tag}.png`), animations: "disabled" });
  }
});