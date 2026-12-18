import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/PHASE-1N/ui",
);

const ids = {
  room: "33333333-3333-4333-8333-333333333333",
  building: "11111111-1111-4111-8111-111111111111",
  unit: "22222222-2222-4222-8222-222222222222",
  tenant: "44444444-4444-4444-8444-444444444444",
  community: "55555555-5555-4555-8555-555555555555",
  bill: "66666666-6666-4666-8666-666666666666",
  proof: "77777777-7777-4777-8777-777777777777",
  payment: "88888888-8888-4888-8888-888888888888",
};

function success(data: unknown, requestId: string) {
  return JSON.stringify({ data, meta: { request_id: requestId } });
}

function evidencePath(fileName: string): string {
  fs.mkdirSync(evidenceDirectory, { recursive: true });
  return path.join(evidenceDirectory, fileName);
}

async function screenshotBilling(page: Page, fileName: string) {
  await page.getByTestId("billing-section").screenshot({
    path: evidencePath(fileName),
    animations: "disabled",
  });
}

async function waitForToastToClose(page: Page) {
  const toast = page.locator(".uni-toast");
  if (await toast.count()) {
    await expect(toast).toBeHidden({ timeout: 5_000 });
  }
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

function propertyBill(status: "issued" | "paid" = "issued") {
  const paid = status === "paid";
  return {
    bill_id: ids.bill,
    room_id: ids.room,
    billing_year: 2026,
    billing_period_start: "2026-01-01",
    billing_period_end: "2026-12-31",
    amount_due: "1200.00",
    discount_amount: "0.00",
    amount_payable: "1200.00",
    amount_paid: paid ? "1200.00" : "0.00",
    outstanding_amount: paid ? "0.00" : "1200.00",
    due_date: "2026-12-31",
    status,
    pricing_snapshot: { method: "fixed", fixed_amount: "1200.00" },
    version: paid ? 4 : 3,
    issued_at: "2026-08-11T02:00:00Z",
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
      body: success({ items: [], total: 0 }, "ui-billing-buildings"),
    });
  });
  await page.route(`**/api/v1/rooms/${ids.room}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success(roomDetail(), "ui-billing-room"),
    });
  });
  await page.route(`**/api/v1/rooms/${ids.room}/people`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success({ room_id: ids.room, items: [], total: 0 }, "ui-billing-people"),
    });
  });
  await page.route(`**/api/v1/rooms/${ids.room}/vehicles*`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success({ room_id: ids.room, items: [], total: 0 }, "ui-billing-vehicles"),
    });
  });
}

async function openRoom(page: Page) {
  await page.evaluate((roomId) => {
    window.location.hash = `#/pages/building-extra/room/index?room_id=${roomId}`;
  }, ids.room);
  await page.waitForURL(new RegExp(`pages/building-extra/room/index\\?room_id=${ids.room}`));
  await expect(page.getByText("物业费账单", { exact: true })).toBeVisible();
}

test("Phase 1N 户号物业费与真实凭证上传 UI 闭环", async ({ page }) => {
  let currentBill = propertyBill();
  let proofUploaded = false;
  let paymentRecorded = false;

  await routeBase(page);
  await page.route(`**/api/v1/rooms/${ids.room}/bills*`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success(
        { room_id: ids.room, items: [currentBill], total: 1 },
        "ui-billing-list",
      ),
    });
  });
  await page.route("**/api/v1/billing/payment-proofs", async (route) => {
    expect(route.request().method()).toBe("POST");
    expect(route.request().headers()["idempotency-key"]).toBeTruthy();
    proofUploaded = true;
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: success(
        {
          proof_file_id: ids.proof,
          original_name: "bank-receipt.png",
          content_type: "image/png",
          size_bytes: 67,
          sha256: "a".repeat(64),
          created_at: "2026-08-11T03:00:00Z",
          idempotency_replayed: false,
        },
        "ui-billing-proof",
      ),
    });
  });
  await page.route(`**/api/v1/bills/${ids.bill}/actions/record-payment`, async (route) => {
    expect(proofUploaded).toBe(true);
    expect(route.request().method()).toBe("POST");
    expect(route.request().postDataJSON()).toEqual({
      version: 3,
      amount: "1200.00",
      method: "cash",
      paid_at: expect.stringMatching(/\+08:00$/),
      proof_file_id: ids.proof,
    });
    paymentRecorded = true;
    currentBill = propertyBill("paid");
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: success(
        {
          bill: currentBill,
          payment: {
            payment_id: ids.payment,
            bill_id: ids.bill,
            amount: "1200.00",
            method: "cash",
            source: "manual",
            status: "succeeded",
            paid_at: "2026-08-11T03:00:00Z",
            operator_member_id: "99999999-9999-4999-8999-999999999999",
            reason: null,
            proof_file_id: ids.proof,
            reverses_payment_id: null,
            version: 1,
          },
          idempotency_replayed: false,
        },
        "ui-billing-payment",
      ),
    });
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await enableDevelopmentPreview(page);
  await openRoom(page);
  await page.addStyleTag({ content: ".uni-page-head { display: none !important; }" });
  await expect(page.getByText("待缴", { exact: true })).toBeVisible();
  await screenshotBilling(page, "01-billing-issued-mobile-390.png");

  await page.getByTestId(`record-payment-${ids.bill}`).click();
  await expect(page.getByText("人工登记，不发起在线支付", { exact: true })).toBeVisible();
  const fileChooserPromise = page.waitForEvent("filechooser");
  await page.getByTestId("choose-payment-proof").click();
  const fileChooser = await fileChooserPromise;
  await fileChooser.setFiles({
    name: "bank-receipt.png",
    mimeType: "image/png",
    buffer: Buffer.from(
      "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489" +
        "0000000d4944415408d763f8cfc0f01f00050001ff89993d1d0000000049454e44" +
        "ae426082",
      "hex",
    ),
  });
  await expect(page.getByText(/bank-receipt\.png/)).toBeVisible();
  await screenshotBilling(page, "02-billing-payment-proof-mobile-390.png");

  await page.getByTestId("submit-billing-operation").click();
  await expect(page.getByText("已缴清", { exact: true })).toBeVisible();
  expect(paymentRecorded).toBe(true);
  await waitForToastToClose(page);
  await screenshotBilling(page, "03-billing-paid-success-mobile-390.png");

  await page.setViewportSize({ width: 320, height: 720 });
  await expect
    .poll(() =>
      page.evaluate(
        () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
      ),
    )
    .toBe(true);
  await screenshotBilling(page, "04-billing-paid-small-mobile-320.png");

  await page.setViewportSize({ width: 844, height: 390 });
  await screenshotBilling(page, "05-billing-paid-landscape-844x390.png");
});
