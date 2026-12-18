import { request } from "@/api/request";
import { listAvailableScopes } from "@/services/scopes";
import type { useScopeStore } from "@/stores/scope";

type ScopeStore = Pick<ReturnType<typeof useScopeStore>, "setScope">;

export type AcceptedInvitationData = {
  invitation_id: string;
  membership_id: string;
  tenant_id: string;
  community_id: string;
  group_id: string;
  role_code: string;
  used_count: number;
  max_uses: number;
  invitation_status: string;
  idempotency_replayed: boolean;
};

export async function acceptInvitation(
  invitationCode: string,
  scopeStore: ScopeStore,
): Promise<AcceptedInvitationData> {
  const response = await request<AcceptedInvitationData>({
    path: "/invites/actions/accept",
    method: "POST",
    data: { code: invitationCode },
  });

  const accepted = response.data;
  scopeStore.setScope(accepted.tenant_id, accepted.community_id);

  try {
    const availableScopes = await listAvailableScopes();
    const joinedScope = availableScopes.find(
      (scope) =>
        scope.tenant_id === accepted.tenant_id &&
        scope.community_id === accepted.community_id,
    );
    if (joinedScope) {
      scopeStore.setScope(accepted.tenant_id, accepted.community_id, {
        tenantName: joinedScope.tenant_name,
        communityName: joinedScope.community_name,
        businessTimezone: joinedScope.community_timezone,
        roleCodes: joinedScope.role_codes,
        permissions: joinedScope.permissions,
      });
    }
  } catch {
    // The invitation transaction already succeeded. Names are optional display metadata;
    // keep the server-confirmed IDs instead of turning a successful join into a retry trap.
  }

  return accepted;
}
