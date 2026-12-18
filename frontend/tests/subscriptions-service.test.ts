import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import {
  getCurrentEntitlements,
  getCurrentSubscription,
  getSubscriptionOverview,
  listPlans,
} from "@/services/subscriptions";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

describe("subscription service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("uses the three server-owned read contracts", async () => {
    vi.mocked(request)
      .mockResolvedValueOnce({ data: [], meta: { request_id: "plans" } })
      .mockResolvedValueOnce({ data: { subscription_id: "sub" }, meta: { request_id: "sub" } })
      .mockResolvedValueOnce({ data: { subscription_id: "sub" }, meta: { request_id: "ent" } });

    await listPlans();
    await getCurrentSubscription();
    await getCurrentEntitlements();

    expect(request).toHaveBeenNthCalledWith(1, { path: "/plans" });
    expect(request).toHaveBeenNthCalledWith(2, { path: "/subscription/current" });
    expect(request).toHaveBeenNthCalledWith(3, { path: "/entitlements/current" });
  });

  it("loads the overview in parallel and returns one stable shape", async () => {
    vi.mocked(request).mockImplementation(async ({ path }) => ({
      data:
        path === "/plans"
          ? [{ plan_id: "plan" }]
          : { subscription_id: "subscription" },
      meta: { request_id: path },
    }));

    const result = await getSubscriptionOverview();
    expect(result.plans).toEqual([{ plan_id: "plan" }]);
    expect(result.subscription).toEqual({ subscription_id: "subscription" });
    expect(result.entitlements).toEqual({ subscription_id: "subscription" });
  });
});
