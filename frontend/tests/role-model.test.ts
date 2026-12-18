import { describe, expect, it } from "vitest";

import {
  createPermissionMap,
  createRoleDraft,
  groupPermissions,
  permissionRiskLabel,
  validateRoleDraft,
} from "@/domain/roles/model";
import type { ManagedRole, PermissionCatalogItem } from "@/services/roles";

const catalog: PermissionCatalogItem[] = Array.from({ length: 14 }, (_, index) => ({
  code: `permission.${index}`,
  name: `权限 ${index}`,
  description: `权限说明 ${index}`,
  risk_level: index === 0 ? "high" : index === 1 ? "medium" : "low",
  category: index < 7 ? "业务" : "管理",
}));

const source: ManagedRole = {
  role_id: "role-1",
  code: "CLERK",
  name: "文员",
  is_system: true,
  permissions: ["permission.0", "permission.2"],
  permission_count: 2,
  active_member_count: 1,
  version: 1,
  can_copy: true,
  can_edit: false,
  can_deactivate: false,
};

describe("role editor model", () => {
  it("creates an exact permission map from a template", () => {
    expect(createPermissionMap(catalog, source.permissions)).toMatchObject({
      "permission.0": true,
      "permission.1": false,
      "permission.2": true,
    });
    expect(createRoleDraft(catalog, source).name).toBe("文员");
    const blank = createRoleDraft(catalog);
    expect(Object.values(blank.permissions).every(Boolean)).toBe(true);
    expect(blank.name).toBe("");
  });

  it("normalizes valid input and rejects a changed catalog", () => {
    const permissions = createPermissionMap(catalog, source.permissions);
    expect(
      validateRoleDraft(
        { name: "  楼栋   协管 ", permissions, reason: "  新增   岗位 " },
        catalog,
      ),
    ).toEqual({
      ok: true,
      data: { name: "楼栋 协管", permissions, reason: "新增 岗位" },
    });
    expect(
      validateRoleDraft(
        { name: "楼栋协管", permissions: { ...permissions, extra: true }, reason: "新增岗位" },
        catalog,
      ),
    ).toMatchObject({ ok: false });
  });

  it("groups the mobile permission list and labels risk", () => {
    expect(groupPermissions(catalog).map((group) => [group.category, group.items.length])).toEqual([
      ["业务", 7],
      ["管理", 7],
    ]);
    expect(permissionRiskLabel("high")).toBe("高风险");
    expect(permissionRiskLabel("medium")).toBe("需谨慎");
    expect(permissionRiskLabel("low")).toBe("常规");
  });
});
