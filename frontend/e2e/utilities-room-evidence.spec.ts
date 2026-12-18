import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/PHASE-1O/ui",
);

const ids = {
  room: "33333333-3333-4333-8333-333333333333",
  building: "11111111-1111-4111-8111-111111111111",
  unit: "22222222-2222-4222-8222-222222222222",
  tenant: "44444444-4444-4444-8444-444444444444",
  community: "55555555-5555-4555-8555-555555555555",
  meter: "66666666-6666-4666-8666-666666666666",
  record: "77777777-7777-4777-8777-777777777777",
};

function success(data: unknown, requestId: string) {
  return JSON.stringify({ data, meta: { request_id: requestId } });
}

function roomDetail() {
  return {
    room_id: ids.room,
    tenant_id: ids.tenant,
    community_id: ids.community,
    building_id: ids.building,
    building_name: "迎宾 1号楼",
    unit_id: ids.unit,
    unit_no: 1,
    unit_name: "1单元",
    floor_no: 2,
    room_no: "01A",
    display_name: "2-01A",
    status: "active",
    version: 3,
    area_sqm: "98.50",
    living_status: "long_stay",
    room_tags: ["重点关注"],
    usage_purpose: "self_use",
  };
}

function waterMeter() {
  return {
    meter_id: ids.meter,
    room_id: ids.room,
    utility_type: "water",
    meter_kind: "fixed",
    meter_number: "W-2026-001",
    installed_on: "2026-01-01",
    initial_reading: "100.000",
    status: "active",
    version: 1,
    deactivated_at: null,
  };
}

function waterRecord(readingStatus: "draft" | "calculated" | "issued" = "issued") {
  return {
    record_id: ids.record,
    room_id: ids.room,
    meter_id: ids.meter,
    utility_type: "water",
    billing_year: 2026,
    billing_month: 8,
    previous_reading: "100.000",
    current_reading: "112.345",
    usage_amount: "12.345",
    unit_price: "3.5000",
    amount_payable: "43.21",
    amount_paid: "0.00",
    outstanding_amount: "43.21",
    due_date: "2026-08-31",
    reading_status: readingStatus,
    payment_status: "unpaid",
    pricing_snapshot: { usage_amount: "12.345", unit_price: "3.5000" },
    supersedes_id: null,
    version: readingStatus === "draft" ? 1 : readingStatus === "calculated" ? 2 : 3,
    issued_at: readingStatus === "issued" ? "2026-08-12T04:00:00Z" : null,
    idempotency_replayed: false,
  };
}

async function enableDevelopmentPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

async function routeBase(page: Page) {
  await page.route(/\/api\/v1\/buildings(?:\?.*)?$/, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success({ items: [], total: 0 }, "ui-utilities-buildings"),
    });
  });
  await page.route(`**/api/v1/rooms/${ids.room}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success(roomDetail(), "ui-utilities-room"),
    });
  });
  await page.route(`**/api/v1/rooms/${ids.room}/people`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success({ room_id: ids.room, items: [], total: 0 }, "ui-utilities-people"),
    });
  });
  await page.route(`**/api/v1/rooms/${ids.room}/vehicles*`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success({ room_id: ids.room, items: [], total: 0 }, "ui-utilities-vehicles"),
    });
  });
  await page.route(`**/api/v1/rooms/${ids.room}/bills*`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success({ room_id: ids.room, items: [], total: 0 }, "ui-utilities-bills"),
    });
  });
}

async function openRoom(page: Page) {
  await page.evaluate((roomId) => {
    window.location.hash = `#/pages/building-extra/room/index?room_id=${roomId}`;
  }, ids.room);
  await page.waitForURL(new RegExp(`pages/building-extra/room/index\\?room_id=${ids.room}`));
  await expect(page.getByText("水电表计", { exact: true })).toBeVisible();
}

async function saveEvidence(page: Page, name: string) {
  fs.mkdirSync(evidenceDirectory, { recursive: true });
  await page.locator(".utilities-section").screenshot({
    path: path.join(evidenceDirectory, name),
    animations: "disabled",
  });
}

test("Phase 1O 户号水电表计、月度记录和移动响应式", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await routeBase(page);
  await page.route(`**/api/v1/rooms/${ids.room}/utility-meters`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success({ room_id: ids.room, items: [waterMeter()], total: 1 }, "ui-utilities-meters"),
    });
  });
  await page.route(`**/api/v1/rooms/${ids.room}/utility-records*`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success({ room_id: ids.room, items: [waterRecord()], total: 1 }, "ui-utilities-records"),
    });
  });

  await enableDevelopmentPreview(page);
  await openRoom(page);
  await expect(page.getByText("W-2026-001", { exact: true })).toBeVisible();
  await expect(page.getByText("¥43.21", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("更正", { exact: true })).toBeVisible();
  await saveEvidence(page, "01-utilities-water-issued-mobile-390.png");

  await page.getByText("电表", { exact: true }).click();
  await expect(page.getByText("尚未登记电表", { exact: true })).toBeVisible();
  await saveEvidence(page, "02-utilities-electricity-empty-mobile-390.png");

  await page.getByText("登记表计 ›", { exact: true }).click();
  await expect(page.getByText("登记电表", { exact: true })).toBeVisible();
  await saveEvidence(page, "03-utilities-meter-form-mobile-390.png");

  await page.setViewportSize({ width: 320, height: 720 });
  await expect(page.locator("html")).toHaveJSProperty("scrollWidth", 320);
  await saveEvidence(page, "04-utilities-meter-form-small-mobile-320.png");

  await page.setViewportSize({ width: 844, height: 390 });
  await expect(page.locator("html")).toHaveJSProperty("scrollWidth", 844);
  await saveEvidence(page, "05-utilities-meter-form-landscape-844x390.png");
});

test("Phase 1O 户号水电权限错误状态", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await routeBase(page);
  await page.route(`**/api/v1/rooms/${ids.room}/utility-meters`, async (route) => {
    await route.fulfill({
      status: 403,
      contentType: "application/json",
      body: JSON.stringify({
        error: {
          code: "PERMISSION_DENIED",
          message: "当前角色没有户号查看权限",
          request_id: "ui-utilities-denied",
          details: {},
        },
      }),
    });
  });
  await page.route(`**/api/v1/rooms/${ids.room}/utility-records*`, async (route) => {
    await route.fulfill({
      status: 403,
      contentType: "application/json",
      body: JSON.stringify({
        error: {
          code: "PERMISSION_DENIED",
          message: "当前角色没有户号查看权限",
          request_id: "ui-utilities-denied-records",
          details: {},
        },
      }),
    });
  });

  await enableDevelopmentPreview(page);
  await openRoom(page);
  await expect(page.getByText("无权查看水电数据", { exact: true })).toBeVisible();
  await saveEvidence(page, "06-utilities-no-permission-mobile-375.png");
});
