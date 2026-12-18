import { describe, expect, it } from "vitest";

import {
  permissionDisplayLabel,
  permissionDisplayState,
} from "@/pages/profile/permissions/model";
import type { ProfilePermissionAccessData } from "@/services/profile";

const permission: ProfilePermissionAccessData = {
  code: "parking.write",
  name: "车位编辑",
  description: "",
  category: "车位",
  risk_level: "medium",
  granted: true,
  entitlement_code: "parking.enabled",
  entitlement_available: true,
  entitlement_write_allowed: true,
};

describe("profile permission explanation model", () => {
  it("explains role, plan and read-only restrictions separately", () => {
    expect(permissionDisplayState({ ...permission, granted: false })).toBe("role-denied");
    expect(permissionDisplayState({ ...permission, entitlement_available: false })).toBe(
      "plan-locked",
    );
    expect(permissionDisplayState({ ...permission, entitlement_write_allowed: false })).toBe(
      "read-only",
    );
    expect(permissionDisplayState(permission)).toBe("available");
    expect(permissionDisplayLabel("plan-locked")).toBe("套餐未开通");
  });

  it("keeps read permissions usable in an expired read-only subscription", () => {
    expect(
      permissionDisplayState({
        ...permission,
        code: "parking.read",
        entitlement_write_allowed: false,
      }),
    ).toBe("available");
  });
});
