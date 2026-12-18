import { request } from "@/api/request";
import type { BuildingPlanInput } from "@/services/buildings";
import { listAvailableScopes } from "@/services/scopes";
import type { useScopeStore } from "@/stores/scope";

type ScopeStore = ReturnType<typeof useScopeStore>;

export type WorkspaceInitializationData = {
  tenant_id: string;
  community_id: string;
  group_id: string;
  membership_id: string;
  subscription_id: string;
  trial_plan_code: string;
  trial_starts_at: string;
  trial_ends_at: string;
  idempotency_replayed: boolean;
};

export type WorkspaceBootstrapData = WorkspaceInitializationData & {
  building_id: string;
  building_name: string;
  building_unit_count: number;
  building_floor_count: number;
  building_room_count: number;
  building_special_floor_count: number;
};

export async function createWorkspace(
  input: { tenantName: string; communityName: string },
  scopeStore: ScopeStore,
): Promise<WorkspaceInitializationData> {
  const response = await request<WorkspaceInitializationData>({
    path: "/tenants",
    method: "POST",
    data: {
      tenant_name: input.tenantName,
      community_name: input.communityName,
    },
  });

  scopeStore.setScope(response.data.tenant_id, response.data.community_id, {
    tenantName: input.tenantName,
    communityName: input.communityName,
  });
  try {
    const availableScopes = await listAvailableScopes();
    const createdScope = availableScopes.find(
      (scope) =>
        scope.tenant_id === response.data.tenant_id &&
        scope.community_id === response.data.community_id,
    );
    if (createdScope) {
      scopeStore.setScope(response.data.tenant_id, response.data.community_id, {
        tenantName: createdScope.tenant_name,
        communityName: createdScope.community_name,
        businessTimezone: createdScope.community_timezone,
        roleCodes: createdScope.role_codes,
        permissions: createdScope.permissions,
      });
    }
  } catch {
    // The workspace transaction already succeeded. Keep its confirmed scope IDs and names;
    // a later session refresh will hydrate the access snapshot.
  }
  return response.data;
}

export async function bootstrapWorkspace(
  input: {
    tenantName: string;
    communityName: string;
    firstBuilding: BuildingPlanInput;
  },
  scopeStore: ScopeStore,
): Promise<WorkspaceBootstrapData> {
  const response = await request<WorkspaceBootstrapData>({
    path: "/tenants/bootstrap",
    method: "POST",
    data: {
      tenant_name: input.tenantName,
      community_name: input.communityName,
      first_building: input.firstBuilding,
    },
  });

  scopeStore.setScope(response.data.tenant_id, response.data.community_id, {
    tenantName: input.tenantName,
    communityName: input.communityName,
  });
  try {
    const availableScopes = await listAvailableScopes();
    const createdScope = availableScopes.find(
      (scope) =>
        scope.tenant_id === response.data.tenant_id &&
        scope.community_id === response.data.community_id,
    );
    if (createdScope) {
      scopeStore.setScope(response.data.tenant_id, response.data.community_id, {
        tenantName: createdScope.tenant_name,
        communityName: createdScope.community_name,
        businessTimezone: createdScope.community_timezone,
        roleCodes: createdScope.role_codes,
        permissions: createdScope.permissions,
      });
    }
  } catch {
    // The bootstrap transaction already succeeded; the next session refresh hydrates access details.
  }
  return response.data;
}
