import { describe, expect, it, vi } from "vitest";

import { ApiClientError } from "@/api/response";
import type { ApiRequester } from "@/api/transport";
import { ApiSubscriptionRepository } from "@/repositories/subscription/api";

function success<T>(data: T) {
  return { data, meta: { request_id: "subscription-test" } };
}

const plan = {
  plan_id: "plan-professional",
  code: "PROFESSIONAL",
  name: "专业版",
  trial_days: 0,
  price: {
    currency: "CNY",
    monthly_cents: 29900,
    annual_cents: 299000,
    purchasable: true,
  },
  entitlements: [
    {
      code: "parking.enabled",
      name: "车位管理",
      description: "维护车位事实、使用关系与车位费用。",
      kind: "boolean" as const,
      value: true,
    },
  ],
};

describe("ApiSubscriptionRepository", () => {
  it("uses the server-owned subscription routes for plans", async () => {
    const send = vi.fn().mockResolvedValue(success([plan]));
    const repository = new ApiSubscriptionRepository(send as unknown as ApiRequester);

    const result = await repository.listPlans();

    expect(send).toHaveBeenCalledWith({ path: "/plans" });
    expect(result[0]).toMatchObject({
      code: "yearly",
      name: "专业版",
      priceCents: 29900,
      durationMonths: 1,
      enabled: true,
    });
  });

  it("adapts the canonical subscription and entitlement responses for parking", async () => {
    const send = vi.fn().mockImplementation(async ({ path }: { path: string }) => {
      if (path === "/subscription/current") {
        return success({
          subscription_id: "subscription-1",
          tenant_id: "tenant-1",
          status: "active",
          source: "admin",
          starts_at: "2026-08-01T00:00:00Z",
          ends_at: "2026-09-01T00:00:00Z",
          grace_ends_at: null,
          access_ends_at: "2026-09-01T00:00:00Z",
          remaining_days: 3,
          access_mode: "full",
          plan,
        });
      }
      return success({
        subscription_id: "subscription-1",
        tenant_id: "tenant-1",
        plan_code: "PROFESSIONAL",
        subscription_status: "active",
        access_mode: "full",
        access_ends_at: "2026-09-01T00:00:00Z",
        entitlements: [
          {
            code: "parking.enabled",
            name: "车位管理",
            description: "维护车位事实、使用关系与车位费用。",
            kind: "boolean" as const,
            value: true,
            available: true,
            write_allowed: true,
          },
        ],
      });
    });
    const repository = new ApiSubscriptionRepository(send as unknown as ApiRequester);

    const result = await repository.getSubscription("tenant-1", "2026-08-29T00:00:00Z");

    expect(send).toHaveBeenNthCalledWith(1, { path: "/subscription/current" });
    expect(send).toHaveBeenNthCalledWith(2, { path: "/entitlements/current" });
    expect(result.planCode).toBe("yearly");
    expect(result.entitlements).toEqual(["parking.write"]);
    expect(result.expiresAt).toBe("2026-09-01T00:00:00Z");
  });

  it("treats an unconfigured current subscription as no VIP access", async () => {
    const send = vi.fn().mockRejectedValue(
      new ApiClientError({
        statusCode: 404,
        code: "RESOURCE_NOT_FOUND",
        message: "当前物业尚未配置有效套餐",
        requestId: "subscription-not-found",
        details: {},
      }),
    );
    const repository = new ApiSubscriptionRepository(send as unknown as ApiRequester);

    const result = await repository.getSubscription("tenant-1", "2026-08-29T00:00:00Z");

    expect(result).toMatchObject({
      tenantId: "tenant-1",
      planCode: null,
      status: "none",
      entitlements: [],
    });
  });
});
