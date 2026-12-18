import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import { acceptInvitation } from "@/services/invitations";
import { listAvailableScopes } from "@/services/scopes";

vi.mock("@/api/request", () => ({ request: vi.fn() }));
vi.mock("@/services/scopes", () => ({ listAvailableScopes: vi.fn() }));

const accepted = {
  invitation_id: "invitation-id",
  membership_id: "membership-id",
  tenant_id: "tenant-id",
  community_id: "community-id",
  group_id: "group-id",
  role_code: "SECURITY_CLEANER",
  used_count: 1,
  max_uses: 20,
  invitation_status: "active",
  idempotency_replayed: false,
};

describe("acceptInvitation", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("binds only the accepted server scope and enriches its display names", async () => {
    vi.mocked(request).mockResolvedValue({
      data: accepted,
      meta: { request_id: "request-accept" },
    });
    vi.mocked(listAvailableScopes).mockResolvedValue([
      {
        tenant_id: "other-tenant",
        tenant_name: "其他物业",
        community_id: "other-community",
        community_name: "其他小区",
        community_timezone: "Asia/Shanghai",
        role_codes: ["OWNER"],
        permissions: ["member.manage"],
      },
      {
        tenant_id: "tenant-id",
        tenant_name: "晨光物业",
        community_id: "community-id",
        community_name: "晨光花园一期",
        community_timezone: "Asia/Shanghai",
        role_codes: ["SECURITY_CLEANER"],
        permissions: [],
      },
    ]);
    const scopeStore = { setScope: vi.fn() };

    await expect(acceptInvitation("A1B2C3", scopeStore)).resolves.toEqual(accepted);

    expect(request).toHaveBeenCalledWith({
      path: "/invites/actions/accept",
      method: "POST",
      data: { code: "A1B2C3" },
    });
    expect(scopeStore.setScope).toHaveBeenNthCalledWith(
      1,
      "tenant-id",
      "community-id",
    );
    expect(scopeStore.setScope).toHaveBeenNthCalledWith(
      2,
      "tenant-id",
      "community-id",
      {
        tenantName: "晨光物业",
        communityName: "晨光花园一期",
        businessTimezone: "Asia/Shanghai",
        roleCodes: ["SECURITY_CLEANER"],
        permissions: [],
      },
    );
  });

  it("keeps confirmed scope IDs when optional name enrichment fails", async () => {
    vi.mocked(request).mockResolvedValue({
      data: accepted,
      meta: { request_id: "request-accept" },
    });
    vi.mocked(listAvailableScopes).mockRejectedValue(new Error("network unavailable"));
    const scopeStore = { setScope: vi.fn() };

    await expect(acceptInvitation("A1B2C3", scopeStore)).resolves.toEqual(accepted);
    expect(scopeStore.setScope).toHaveBeenCalledTimes(1);
    expect(scopeStore.setScope).toHaveBeenCalledWith("tenant-id", "community-id");
  });

  it("does not bind any local scope when invitation acceptance fails", async () => {
    const failure = new Error("invitation revoked");
    vi.mocked(request).mockRejectedValue(failure);
    const scopeStore = { setScope: vi.fn() };

    await expect(acceptInvitation("A1B2C3", scopeStore)).rejects.toBe(failure);
    expect(scopeStore.setScope).not.toHaveBeenCalled();
    expect(listAvailableScopes).not.toHaveBeenCalled();
  });
});
