import type { SessionSummary } from "@/services/auth";
import type { AvailableScope } from "@/services/scopes";

export type TenantScopeGroup = {
  tenantId: string;
  tenantName: string;
  scopes: AvailableScope[];
};

const ROLE_LABELS: Record<string, string> = {
  OWNER: "负责人",
  GENERAL_MANAGER: "总经理",
  MANAGER: "小区经理",
  CLERK: "文员",
  ACCOUNTANT: "会计",
  MAINTENANCE: "水电工",
  SECURITY_CLEANER: "保洁/保安",
  UTILITY_WORKER: "水电工",
  STAFF: "员工",
  RESIDENT: "住户",
};

export function scopeRoleLabel(roleCodes: readonly string[]): string {
  return roleCodes.map((code) => ROLE_LABELS[code] ?? code).join(" · ") || "有效成员";
}

export function groupAvailableScopes(
  scopes: readonly AvailableScope[],
): TenantScopeGroup[] {
  const groups = new Map<string, TenantScopeGroup>();
  for (const scope of scopes) {
    const current = groups.get(scope.tenant_id);
    if (current) {
      current.scopes.push(scope);
    } else {
      groups.set(scope.tenant_id, {
        tenantId: scope.tenant_id,
        tenantName: scope.tenant_name,
        scopes: [scope],
      });
    }
  }
  return [...groups.values()];
}

export function getConfirmedBoundScope(
  summary: SessionSummary,
  expected: AvailableScope,
): { tenantId: string; communityId: string } | null {
  if (
    summary.tenant_id !== expected.tenant_id ||
    summary.community_id !== expected.community_id
  ) {
    return null;
  }
  return {
    tenantId: summary.tenant_id,
    communityId: summary.community_id,
  };
}
