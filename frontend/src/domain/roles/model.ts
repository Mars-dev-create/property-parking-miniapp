import type {
  ManagedRole,
  PermissionCatalogItem,
  RolePermissionMap,
  UpdateRoleInput,
} from "@/services/roles";

export type RoleEditorMode = "create" | "edit" | "view";

export type RoleEditorDraft = {
  name: string;
  permissions: RolePermissionMap;
  reason: string;
};

export type RoleEditorValidation =
  | { ok: true; data: Omit<UpdateRoleInput, "expected_version"> }
  | { ok: false; message: string };

export function createPermissionMap(
  catalog: readonly PermissionCatalogItem[],
  allowed: readonly string[] = [],
): RolePermissionMap {
  const allowedSet = new Set(allowed);
  return Object.fromEntries(catalog.map((item) => [item.code, allowedSet.has(item.code)]));
}

export function createRoleDraft(
  catalog: readonly PermissionCatalogItem[],
  source?: ManagedRole,
): RoleEditorDraft {
  return {
    name: source?.name ?? "",
    permissions: createPermissionMap(
      catalog,
      source ? source.permissions : catalog.map((item) => item.code),
    ),
    reason: "",
  };
}

export function validateRoleDraft(
  draft: RoleEditorDraft,
  catalog: readonly PermissionCatalogItem[],
): RoleEditorValidation {
  const name = draft.name.trim().replace(/\s+/g, " ");
  const reason = draft.reason.trim().replace(/\s+/g, " ");
  if (name.length < 2 || name.length > 80) {
    return { ok: false, message: "角色名称需为 2-80 个字" };
  }
  if (reason.length > 200) {
    return { ok: false, message: "调整原因不能超过 200 个字" };
  }
  const catalogCodes = new Set(catalog.map((item) => item.code));
  if (
    catalog.length === 0 ||
    Object.keys(draft.permissions).length !== catalog.length ||
    Object.keys(draft.permissions).some((code) => !catalogCodes.has(code))
  ) {
    return { ok: false, message: "权限目录已变化，请刷新后重试" };
  }
  return {
    ok: true,
    data: { name, reason, permissions: { ...draft.permissions } },
  };
}

export { groupPermissions, permissionRiskLabel } from "@/services/roles";
