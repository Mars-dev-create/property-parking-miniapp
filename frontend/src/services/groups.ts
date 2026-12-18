import { request } from "@/api/request";

export type GroupStatus = "active" | "inactive" | "archived";
export type GroupAssetType = "building" | "shop" | "parking_ledger";

export type GroupAssetOption = {
  id: string;
  name: string;
  status: string;
  selected: boolean;
};

export type GroupRoleOption = {
  id: string;
  code: string;
  name: string;
  status: string;
};

export type GroupResources = {
  all_community: boolean;
  building_ids: string[];
  shop_ids: string[];
  parking_ledger_ids: string[];
};

export type ManagedGroup = {
  group_id: string;
  name: string;
  community_id: string | null;
  community_name: string;
  status: GroupStatus;
  default_role_code: string;
  default_role_name: string;
  invite_expires_in_hours: number;
  invite_max_uses: number;
  active_member_count: number;
  active_invitation_count: number;
  resources: GroupResources;
  version: number;
  is_owner_group: boolean;
  is_group_owner: boolean;
  owner_display_name: string | null;
  invite_code: string | null;
  invite_code_expires_at: string | null;
  invite_code_used_count: number;
  invite_code_max_uses: number;
  can_delete: boolean;
};

export type GroupOverview = {
  groups: ManagedGroup[];
  assignable_roles: GroupRoleOption[];
  total_groups: number;
  active_group_count: number;
  next_cursor: string | null;
  has_more: boolean;
};

export type GroupAssetPage = {
  items: GroupAssetOption[];
  next_cursor: string | null;
  has_more: boolean;
};

export type GroupListFilters = {
  cursor?: string;
  page_size?: number;
  query?: string;
  status?: GroupStatus;
};

export type GroupAssetFilters = {
  asset_type: GroupAssetType;
  cursor?: string;
  page_size?: number;
  query?: string;
  selected_only?: boolean;
};

export type UpdateGroupInput = {
  expected_version: number;
  name: string;
  default_role_code: string;
  invite_expires_in_hours: number;
  invite_max_uses: number;
  all_community: boolean;
  building_ids: string[];
  shop_ids: string[];
  parking_ledger_ids: string[];
  reason: string;
};

export type GroupActionInput = {
  expected_version: number;
  reason: string;
};

function groupQuery(input: GroupListFilters): string {
  return [
    input.cursor ? `cursor=${encodeURIComponent(input.cursor)}` : "",
    `page_size=${input.page_size ?? 20}`,
    input.query ? `query=${encodeURIComponent(input.query)}` : "",
    input.status ? `status=${input.status}` : "",
  ]
    .filter(Boolean)
    .join("&");
}

export async function getGroupOverview(
  filters: GroupListFilters = {},
): Promise<GroupOverview> {
  const response = await request<GroupOverview>({ path: `/groups?${groupQuery(filters)}` });
  return response.data;
}

export async function listGroupAssets(
  groupId: string,
  filters: GroupAssetFilters,
): Promise<GroupAssetPage> {
  const query = [
    `asset_type=${filters.asset_type}`,
    filters.cursor ? `cursor=${encodeURIComponent(filters.cursor)}` : "",
    `page_size=${filters.page_size ?? 20}`,
    filters.query ? `query=${encodeURIComponent(filters.query)}` : "",
    filters.selected_only ? "selected_only=true" : "",
  ]
    .filter(Boolean)
    .join("&");
  const response = await request<GroupAssetPage>({
    path: `/groups/${groupId}/assets?${query}`,
  });
  return response.data;
}

export async function createGroup(
  name: string,
  reason: string,
  communityId?: string,
): Promise<ManagedGroup> {
  const response = await request<ManagedGroup>({
    path: "/groups",
    method: "POST",
    // community_id 决定群组归属哪个小区：不传则落到当前会话小区。
    data: communityId ? { name, reason, community_id: communityId } : { name, reason },
  });
  return response.data;
}

export async function updateGroup(
  groupId: string,
  input: UpdateGroupInput,
): Promise<ManagedGroup> {
  const response = await request<ManagedGroup>({
    path: `/groups/${groupId}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function transitionGroup(
  groupId: string,
  action: "deactivate" | "restore",
  input: GroupActionInput,
): Promise<ManagedGroup> {
  const response = await request<ManagedGroup>({
    path: `/groups/${groupId}/actions/${action}`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function deleteGroup(
  groupId: string,
  input: GroupActionInput,
): Promise<{ group_id: string; deleted: boolean }> {
  const response = await request<{ group_id: string; deleted: boolean }>({
    path: `/groups/${groupId}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}


export type GroupInviteCode = {
  group_id: string;
  code: string;
  status: "active" | "revoked";
  created_at: string;
  expires_at: string;
  max_uses: number;
  used_count: number;
};

export async function regenerateGroupInviteCode(
  groupId: string,
): Promise<GroupInviteCode> {
  const response = await request<GroupInviteCode>({
    path: `/groups/${groupId}/invite-code/regenerate`,
    method: "POST",
  });
  return response.data;
}

export async function revokeGroupInviteCode(
  groupId: string,
): Promise<{ group_id: string; status: "revoked"; revoked_at: string }> {
  const response = await request<{ group_id: string; status: "revoked"; revoked_at: string }>({
    path: `/groups/${groupId}/invite-code`,
    method: "DELETE",
  });
  return response.data;
}

export type LeaveGroupInput = {
  successor_user_id?: string;
  reason?: string;
};

export type LeaveGroupResult = {
  group_id: string;
  left: boolean;
  successor_user_id: string | null;
  group_deleted: boolean;
  granted_member_manage: boolean;
};

export async function leaveGroup(
  groupId: string,
  input: LeaveGroupInput = {},
): Promise<LeaveGroupResult> {
  const response = await request<LeaveGroupResult>({
    path: `/groups/${groupId}/actions/leave`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export type TransferGroupOwnerResult = {
  group_id: string;
  owner_user_id: string;
  granted_member_manage: boolean;
};

export async function transferGroupOwner(
  groupId: string,
  successorUserId: string,
  reason = "",
): Promise<TransferGroupOwnerResult> {
  const response = await request<TransferGroupOwnerResult>({
    path: `/groups/${groupId}/actions/transfer-owner`,
    method: "POST",
    data: { successor_user_id: successorUserId, reason },
  });
  return response.data;
}
