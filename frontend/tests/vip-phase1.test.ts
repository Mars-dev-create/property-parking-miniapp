import { describe, expect, it, vi } from "vitest";

vi.mock("@/config/env", () => ({
  appConfig: {
    environment: "test",
    apiBaseUrl: "https://example.test/api/v1",
    wechatLoginEnabled: false,
    previewEnabled: false,
    vipEnabled: false,
  },
}));

import { VipAccessService } from "@/services/vip-access";

describe("VIP phase 1", () => {
  it("allows every VIP entitlement without reading a subscription", async () => {
    const getSubscription = vi.fn();
    const service = new VipAccessService({ getSubscription } as never);

    await expect(service.can("tenant-1", "shop.write")).resolves.toBe(true);
    await expect(service.can("tenant-1", "parking.write")).resolves.toBe(true);
    await expect(service.requireEntitlement("tenant-1", "member.manage")).resolves.toBeUndefined();
    expect(getSubscription).not.toHaveBeenCalled();
  });
});
