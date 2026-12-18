import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import {
  billingCycleLabel,
  planAmountForCycle,
  planPriceForCycleLabel,
  type Plan,
} from "@/services/subscriptions";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const page = readFileSync(
  resolve(root, "src/pages/profile/subscription/index.vue"),
  "utf8",
);

const plan: Plan = {
  plan_id: "plan-1",
  code: "VIP_YEARLY",
  name: "专业版年卡",
  trial_days: 0,
  price: {
    currency: "CNY",
    monthly_cents: 990,
    quarterly_cents: 2490,
    annual_cents: 8990,
    billing_period_months: 12,
    purchasable: true,
  },
  entitlements: [],
};

describe("VIP payment flow", () => {
  it("selects the amount and label for the chosen billing cycle", () => {
    expect(planAmountForCycle(plan, "monthly")).toBe(990);
    expect(planAmountForCycle(plan, "quarterly")).toBe(2490);
    expect(planAmountForCycle(plan, "annual")).toBe(8990);
    expect(planPriceForCycleLabel(plan, "annual")).toBe("¥89.9/年");
    expect(billingCycleLabel("quarterly")).toBe("按季");
  });

  it("wires order creation and WeChat payment into the VIP page", () => {
    expect(page).toContain("createSubscriptionOrder");
    expect(page).toContain("uni.requestPayment");
    expect(page).toContain("getSubscriptionOrder");
    expect(page).toContain("paying");
    expect(page).toContain("billingCycle");
  });
});
