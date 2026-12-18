import { describe, expect, it } from "vitest";

import {
  getConfirmedBoundScope,
  groupAvailableScopes,
  scopeRoleLabel,
} from "../src/pages/onboarding/scopes/model";

const firstScope = {
  tenant_id: "tenant-a",
  tenant_name: "安心物业",
  community_id: "community-a",
  community_name: "安心家园一期",
  community_timezone: "Asia/Shanghai",
  role_codes: ["OWNER"],
  permissions: ["building.read"],
};

describe("scope selector model", () => {
  it("groups server options by tenant without changing scope ids", () => {
    const groups = groupAvailableScopes([
      firstScope,
      {
        ...firstScope,
        community_id: "community-b",
        community_name: "安心家园二期",
      },
      {
        ...firstScope,
        tenant_id: "tenant-b",
        tenant_name: "友邻物业",
        community_id: "community-c",
        community_name: "友邻小区",
      },
    ]);

    expect(groups).toHaveLength(2);
    expect(groups[0]?.tenantId).toBe("tenant-a");
    expect(groups[0]?.scopes.map((scope) => scope.community_id)).toEqual([
      "community-a",
      "community-b",
    ]);
  });

  it("accepts only a binding response matching the selected server option", () => {
    const summary = {
      session_id: "session-a",
      user_id: "user-a",
      tenant_id: "tenant-a",
      community_id: "community-a",
      community_timezone: "Asia/Shanghai",
      business_date: "2026-08-04",
      business_year: 2026,
      role_codes: ["OWNER"],
      permissions: ["building.read"],
      expires_at: "2026-08-04T04:30:00Z",
    };

    expect(getConfirmedBoundScope(summary, firstScope)).toEqual({
      tenantId: "tenant-a",
      communityId: "community-a",
    });
    expect(
      getConfirmedBoundScope(
        { ...summary, community_id: "community-other" },
        firstScope,
      ),
    ).toBeNull();
    expect(
      getConfirmedBoundScope({ ...summary, tenant_id: null }, firstScope),
    ).toBeNull();
  });

  it("uses business-facing role labels in scope navigation", () => {
    expect(scopeRoleLabel(["OWNER", "ACCOUNTANT"])).toBe("负责人 · 会计");
    expect(scopeRoleLabel([])).toBe("有效成员");
  });
});
