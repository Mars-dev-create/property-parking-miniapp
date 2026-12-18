import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261030-payment-ui",
);
fs.mkdirSync(evidenceDirectory, { recursive: true });

const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";
const orderId = "44444444-4444-4444-8444-444444444444";

const session = {
  session_id: "payment-flow-session",
  user_id: "payment-flow-user",
  tenant_id: tenantId,
  community_id: communityId,
  community_timezone: "Asia/Shanghai",
  business_date: "2026-10-30",
  business_year: 2026,
  role_codes: ["OWNER"],
  permissions: ["member.manage"],
  expires_at: "2099-01-01T00:00:00Z",
};

const currentPlan = {
  plan_id: "plan-basic",
  code: "basic",
  name: "基础版",
  trial_days: 0,
  price: {
    currency: "CNY",
    monthly_cents: null,
    quarterly_cents: null,
    annual_cents: null,
    billing_period_months: 1,
    purchasable: false,
  },
  entitlements: [],
};

const purchasablePlan = {
  plan_id: "plan-pro",
  code: "professional",
  name: "专业版",
  trial_days: 0,
  price: {
    currency: "CNY",
    monthly_cents: 9900,
    quarterly_cents: 24900,
    annual_cents: 89900,
    billing_period_months: 12,
    purchasable: true,
  },
  entitlements: [
    {
      code: "building.enabled",
      name: "楼栋与户号",
      description: "维护住宅楼栋、户号和基础费用。",
      kind: "boolean" as const,
      value: true,
    },
  ],
};

const baseOrder = {
  order_id: orderId,
  tenant_id: tenantId,
  plan_id: purchasablePlan.plan_id,
  plan_code: purchasablePlan.code,
  plan_name: purchasablePlan.name,
  billing_cycle: "monthly" as const,
  amount_cents: 9900,
  currency: "CNY",
  status: "pending" as const,
  provider: "huifu" as const,
  req_seq_id: "HF20261030120000paymentflow",
  provider_order_id: null,
  provider_transaction_id: null,
  pay_params: {
    appId: "wx-payment-flow-test",
    timeStamp: "1700000000",
    nonceStr: "payment-flow-nonce",
    package: "prepay_id=payment-flow",
    signType: "RSA",
    paySign: "payment-flow-sign",
  },
  expires_at: "2026-10-30T12:10:00Z",
  paid_at: null,
  failure_message: null,
  created_at: "2026-10-30T12:00:00Z",
};

async function prepare(
  page: Page,
  options: { payParams?: Record<string, string> | null; orderStatuses?: string[] } = {},
) {
  const statuses = options.orderStatuses ?? ["pending", "paid"];
  let pollIndex = 0;

  await page.addInitScript(() =>
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: {
          refreshToken: "fake-payment-flow-refresh-for-test-only",
          refreshExpiresAt: Date.now() + 86400000,
        },
      }),
    ),
  );

  await page.route("http://127.0.0.1:8000/api/v1/**", async (route) => {
    const request = route.request();
    const api = new URL(request.url()).pathname.replace("/api/v1", "");
    let data: unknown = null;
    let status = 200;

    if (api === "/auth/refresh") {
      data = {
        access_token: "fake-payment-flow-access",
        refresh_token: "fake-payment-flow-refresh-for-test-only",
        expires_at: session.expires_at,
        refresh_expires_at: session.expires_at,
        session,
      };
    } else if (api === "/auth/session") {
      data = session;
    } else if (api === "/auth/session/scopes") {
      data = [
        {
          tenant_id: tenantId,
          tenant_name: "虚构支付验收物业",
          community_id: communityId,
          community_name: "虚构支付验收小区",
          community_timezone: "Asia/Shanghai",
          role_codes: ["OWNER"],
          permissions: session.permissions,
        },
      ];
    } else if (api === "/plans") {
      data = [currentPlan, purchasablePlan];
    } else if (api === "/subscription/current") {
      data = {
        subscription_id: "sub-payment-flow",
        tenant_id: tenantId,
        status: "trial",
        source: "trial",
        starts_at: "2026-10-01T00:00:00Z",
        ends_at: "2026-10-31T00:00:00Z",
        grace_ends_at: null,
        access_ends_at: "2026-11-21T00:00:00Z",
        remaining_days: 28,
        access_mode: "full",
        plan: currentPlan,
      };
    } else if (api === "/entitlements/current") {
      data = {
        subscription_id: "sub-payment-flow",
        tenant_id: tenantId,
        plan_code: currentPlan.code,
        subscription_status: "trial",
        access_mode: "full",
        access_ends_at: "2026-11-21T00:00:00Z",
        entitlements: [
          {
            code: "building.enabled",
            name: "楼栋与户号",
            description: "维护住宅楼栋、户号和基础费用。",
            kind: "boolean",
            value: true,
            available: true,
            write_allowed: true,
          },
        ],
      };
    } else if (api === "/subscriptions/orders" && request.method() === "POST") {
      data = {
        ...baseOrder,
        pay_params: options.payParams === undefined ? baseOrder.pay_params : options.payParams,
      };
      status = 201;
    } else if (api === `/subscriptions/orders/${orderId}`) {
      const nextStatus = statuses[Math.min(pollIndex, statuses.length - 1)];
      pollIndex += 1;
      data = {
        ...baseOrder,
        status: nextStatus,
        paid_at: nextStatus === "paid" ? "2026-10-30T12:01:00Z" : null,
      };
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
                message: "支付流程验收：接口不可用",
                request_id: "payment-flow-test",
                details: {},
              },
            }
          : { data, meta: { request_id: "payment-flow-test" } },
      ),
    });
  });
}

async function openVipPage(page: Page) {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/subscription/index");
  await expect(page.getByText("可用套餐", { exact: true })).toBeVisible();
  await expect(page.getByText("专业版", { exact: true })).toBeVisible();
}

async function startPurchase(page: Page) {
  await page.locator(".plan-row").filter({ hasText: "专业版" }).click();
  await page.getByText("去支付", { exact: true }).click();
}

test("支付成功：下单、拉起微信支付、轮询到已支付并提示权益生效", async ({ page }) => {
  await prepare(page, { orderStatuses: ["pending", "paid"] });
  await openVipPage(page);
  await page.evaluate(() => {
    const runtime = (window as unknown as { uni?: { requestPayment?: unknown } }).uni;
    if (!runtime) throw new Error("uni runtime missing");
    runtime.requestPayment = (options: {
      success?: (result: unknown) => void;
    }) => options.success?.({});
  });

  await startPurchase(page);

  await expect(page.getByText("支付成功，会员权益已生效", { exact: true })).toBeVisible({
    timeout: 10_000,
  });
  await expect(page.getByText("开通成功", { exact: true })).toBeVisible();
  const screenshot = await page.screenshot({
    path: path.join(evidenceDirectory, "01-payment-success-390.png"),
    fullPage: true,
    animations: "disabled",
  });
  await test.info().attach("支付成功-390", {
    body: screenshot,
    contentType: "image/png",
  });
});

test("支付取消：微信支付取消后提示已取消支付", async ({ page }) => {
  await prepare(page);
  await openVipPage(page);
  await page.evaluate(() => {
    const runtime = (window as unknown as { uni?: { requestPayment?: unknown } }).uni;
    if (!runtime) throw new Error("uni runtime missing");
    runtime.requestPayment = (options: {
      fail?: (result: { errMsg: string }) => void;
    }) => options.fail?.({ errMsg: "requestPayment:fail cancel" });
  });

  await startPurchase(page);

  await expect(page.getByText("已取消支付", { exact: true })).toBeVisible({
    timeout: 10_000,
  });
  const screenshot = await page.screenshot({
    path: path.join(evidenceDirectory, "02-payment-cancel-390.png"),
    fullPage: true,
    animations: "disabled",
  });
  await test.info().attach("支付取消-390", {
    body: screenshot,
    contentType: "image/png",
  });
});

test("支付失败：微信支付失败后提示重新尝试", async ({ page }) => {
  await prepare(page);
  await openVipPage(page);
  await page.evaluate(() => {
    const runtime = (window as unknown as { uni?: { requestPayment?: unknown } }).uni;
    if (!runtime) throw new Error("uni runtime missing");
    runtime.requestPayment = (options: {
      fail?: (result: { errMsg: string }) => void;
    }) => options.fail?.({ errMsg: "requestPayment:fail system error" });
  });

  await startPurchase(page);

  await expect(page.getByText("支付失败，请重试", { exact: true })).toBeVisible({
    timeout: 10_000,
  });
  const screenshot = await page.screenshot({
    path: path.join(evidenceDirectory, "03-payment-failure-390.png"),
    fullPage: true,
    animations: "disabled",
  });
  await test.info().attach("支付失败-390", {
    body: screenshot,
    contentType: "image/png",
  });
});

test("支付参数缺失：不拉起微信支付并提示重试", async ({ page }) => {
  await prepare(page, { payParams: null });
  await openVipPage(page);
  await page.evaluate(() => {
    const runtime = (window as unknown as { uni?: { requestPayment?: unknown } }).uni;
    if (!runtime) throw new Error("uni runtime missing");
    runtime.requestPayment = () => {
      throw new Error("支付参数缺失时不应拉起微信支付");
    };
  });

  await startPurchase(page);

  await expect(page.getByText("支付参数缺失，请重试", { exact: true })).toBeVisible({
    timeout: 10_000,
  });
  const screenshot = await page.screenshot({
    path: path.join(evidenceDirectory, "04-payment-missing-params-390.png"),
    fullPage: true,
    animations: "disabled",
  });
  await test.info().attach("支付参数缺失-390", {
    body: screenshot,
    contentType: "image/png",
  });
});
