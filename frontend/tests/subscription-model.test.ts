import { describe, expect, it } from "vitest";

import {
  accessModeLabel,
  entitlementStateTone,
  entitlementValueLabel,
  planPriceLabel,
  planSecondaryPriceLabel,
  subscriptionStatusLabel,
  subscriptionStatusTone,
  visiblePlanFeatures,
} from "@/services/subscriptions";
import type { EffectiveEntitlement, Plan } from "@/services/subscriptions";

const plan: Plan = {
  plan_id: "plan-pro",
  code: "PROFESSIONAL",
  name: "专业版",
  trial_days: 0,
  price: {
    currency: "CNY",
    monthly_cents: 990,
    quarterly_cents: 2490,
    annual_cents: 8990,
    billing_period_months: 1,
    purchasable: true,
  },
  entitlements: [
    { code: "building.enabled", name: "楼栋与户号", description: "", kind: "boolean", value: true },
    { code: "shop.enabled", name: "商铺管理", description: "", kind: "boolean", value: true },
    { code: "members.limit", name: "成员上限", description: "", kind: "limit", value: 50 },
  ],
};

describe("subscription page model", () => {
  it("formats server status and commercial data without inventing purchase success", () => {
    expect(subscriptionStatusLabel("cancelled")).toBe("已取消，周期内可用");
    expect(subscriptionStatusTone("expired")).toBe("error");
    expect(subscriptionStatusTone("grace")).toBe("warning");
    expect(accessModeLabel("read_only")).toBe("仅可查看历史数据");
    expect(planPriceLabel(plan)).toBe("¥9.9/月");
    expect(planSecondaryPriceLabel(plan)).toBe("");
    expect(visiblePlanFeatures(plan)).toBe("楼栋与户号、商铺管理");
    expect(
      planPriceLabel({
        ...plan,
        price: {
          ...plan.price,
          monthly_cents: null,
          quarterly_cents: 2490,
          annual_cents: null,
          billing_period_months: 3,
        },
      }),
    ).toBe("¥24.9/季");
    expect(
      planSecondaryPriceLabel({
        ...plan,
        price: {
          ...plan.price,
          monthly_cents: null,
          quarterly_cents: 2490,
          annual_cents: null,
          billing_period_months: 3,
        },
      }),
    ).toBe("折合 ¥8.3/月");
  });

  it("formats boolean, read-only and limit entitlements with text states", () => {
    const enabled: EffectiveEntitlement = {
      code: "shop.enabled",
      name: "商铺管理",
      description: "",
      kind: "boolean",
      value: true,
      available: true,
      write_allowed: true,
    };
    expect(entitlementValueLabel(enabled)).toBe("可使用");
    expect(entitlementStateTone(enabled)).toBe("success");
    expect(entitlementValueLabel({ ...enabled, write_allowed: false })).toBe("仅查看");
    expect(entitlementStateTone({ ...enabled, write_allowed: false })).toBe("warning");
    expect(entitlementValueLabel({ ...enabled, value: false, available: false })).toBe("未包含");
    expect(entitlementStateTone({ ...enabled, value: false, available: false })).toBe("muted");
    expect(
      entitlementValueLabel({
        ...enabled,
        code: "data.records.limit",
        kind: "limit",
        value: 100000,
        available: true,
      }),
    ).toBe("100,000 条");
  });
});
