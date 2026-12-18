import { request } from "@/api/request";
import { getConfirmedBoundScope } from "@/pages/onboarding/scopes/model";
import {
  getLastScope,
  type ScopePreferenceReadPort,
} from "@/services/scope-preferences";
import type { SessionSummary } from "@/services/auth";
import type { useScopeStore } from "@/stores/scope";

type ScopeStore = ReturnType<typeof useScopeStore>;

export type AvailableScope = {
  tenant_id: string;
  tenant_name: string;
  community_id: string;
  community_name: string;
  community_timezone: string;
  role_codes: string[];
  permissions: string[];
};

export async function listAvailableScopes(): Promise<AvailableScope[]> {
  const response = await request<AvailableScope[]>({
    path: "/auth/session/scopes",
  });
  return response.data;
}

export async function bindAvailableScope(
  selected: AvailableScope,
  scopeStore: ScopeStore,
): Promise<SessionSummary> {
  const response = await request<SessionSummary>({
    path: "/auth/session/scope",
    method: "POST",
    data: {
      tenant_id: selected.tenant_id,
      community_id: selected.community_id,
    },
  });
  const confirmed = getConfirmedBoundScope(response.data, selected);
  if (!confirmed) {
    throw new Error("服务端返回了不匹配的小区作用域");
  }
  scopeStore.setScope(confirmed.tenantId, confirmed.communityId, {
    tenantName: selected.tenant_name,
    communityName: selected.community_name,
    businessTimezone: response.data.community_timezone ?? selected.community_timezone,
    ...(response.data.business_date
      ? { businessDate: response.data.business_date }
      : {}),
    ...(response.data.business_year
      ? { businessYear: response.data.business_year }
      : {}),
    roleCodes: response.data.role_codes,
    permissions: response.data.permissions,
  });
  return response.data;
}

export async function bindLastUsedScope(
  userId: string | null,
  scopeStore: ScopeStore,
  preferenceStorage?: ScopePreferenceReadPort,
): Promise<AvailableScope | null> {
  const last = getLastScope(userId, preferenceStorage);
  if (!last) return null;
  const scopes = await listAvailableScopes();
  const match = scopes.find(
    (scope) =>
      scope.tenant_id === last.tenantId &&
      scope.community_id === last.communityId,
  );
  if (!match) return null;
  await bindAvailableScope(match, scopeStore);
  return match;
}
