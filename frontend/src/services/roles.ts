import { request } from "@/api/request";

export type PermissionRisk = "low" | "medium" | "high";

export type PermissionCatalogItem = {
  code: string;
  name: string;
  description: string;
  risk_level: PermissionRisk;
  category: string;
};

export type ManagedRole = {
  role_id: string;
  code: string;
  name: string;
  is_system: boolean;
  permissions: string[];
  permission_count: number;
  active_member_count: number;
  version: number;
  can_copy: boolean;
  can_edit: boolean;
  can_deactivate: boolean;
};

export type RoleOverview = {
  permissions: PermissionCatalogItem[];
  system_roles: ManagedRole[];
  custom_roles: ManagedRole[];
};

export type RolePermissionMap = Record<string, boolean>;

export type CreateRoleInput = {
  name: string;
  permissions: RolePermissionMap;
  reason: string;
};

export type UpdateRoleInput = CreateRoleInput & {
  expected_version: number;
};

export type DeactivateRoleInput = {
  expected_version: number;
  reason: string;
};

export type RoleMutation = ManagedRole & {
  idempotency_replayed: boolean;
};

export type DeactivatedRole = {
  role_id: string;
  code: string;
  name: string;
  version: number;
  deactivated: boolean;
  idempotency_replayed: boolean;
};

export async function getRoleOverview(): Promise<RoleOverview> {
  const response = await request<RoleOverview>({ path: "/roles" });
  return response.data;
}

export async function createRole(input: CreateRoleInput): Promise<RoleMutation> {
  const response = await request<RoleMutation>({
    path: "/roles",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function updateRole(
  roleId: string,
  input: UpdateRoleInput,
): Promise<RoleMutation> {
  const response = await request<RoleMutation>({
    path: `/roles/${roleId}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function deactivateRole(
  roleId: string,
  input: DeactivateRoleInput,
): Promise<DeactivatedRole> {
  const response = await request<DeactivatedRole>({
    path: `/roles/${roleId}/actions/deactivate`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export function groupPermissions(
  catalog: readonly PermissionCatalogItem[],
): Array<{ category: string; items: PermissionCatalogItem[] }> {
  const groups = new Map<string, PermissionCatalogItem[]>();
  for (const item of catalog) {
    const items = groups.get(item.category) ?? [];
    items.push(item);
    groups.set(item.category, items);
  }
  return [...groups.entries()].map(([category, items]) => ({ category, items }));
}

export function permissionRiskLabel(risk: PermissionCatalogItem["risk_level"]): string {
  switch (risk) {
    case "high":
      return "高风险";
    case "medium":
      return "需谨慎";
    case "low":
      return "常规";
  }
}
