import { request } from "@/api/request";

export type MemberStatus = "active" | "suspended" | "removed";
export type MemberScopeType =
  | "TENANT_ALL"
  | "COMMUNITY_SET"
  | "BUILDING_SET"
  | "TEAM_SET"
  | "SELF";

export type MemberGroup = {
  id: string;
  name: string;
  community_id: string | null;
  default_role_code: string;
  default_role_name: string;
  invite_expires_in_hours: number;
  invite_max_uses: number;
};

export type MemberRole = {
  code: string;
  name: string;
  permissions: string[];
  assignable: boolean;
};

export type MemberBuilding = {
  id: string;
  community_id: string;
  name: string;
  status: string;
  selected: boolean;
};

export type ManagedMember = {
  membership_id: string;
  group_id: string;
  group_name: string;
  community_id: string | null;
  user_id: string;
  display_name: string;
  role_code: string;
  role_name: string;
  data_scope_type: MemberScopeType;
  community_ids: string[];
  building_ids: string[];
  status: MemberStatus;
  joined_at: string;
  left_at: string | null;
  version: number;
  is_self: boolean;
  is_owner: boolean;
  is_group_owner?: boolean;
  effective_permissions?: string[];
};

export type MemberOverview = {
  roles: MemberRole[];
  members: ManagedMember[];
};

export type MemberMetadata = Pick<MemberOverview, "roles"> & {
  total_members?: number;
  active_invitation_count?: number;
  unused_invitation_count?: number;
};

export type MemberGroupPage = {
  items: MemberGroup[];
  next_cursor: string | null;
  has_more: boolean;
};

export type MemberPage = {
  items: ManagedMember[];
  next_cursor: string | null;
  has_more: boolean;
};

export type MemberBuildingPage = {
  items: MemberBuilding[];
  next_cursor: string | null;
  has_more: boolean;
};

export type MemberListFilters = {
  cursor?: string;
  page_size?: number;
  query?: string;
  status?: MemberStatus;
  group_id?: string;
  membership_id?: string;
};

export type MemberGroupFilters = Pick<MemberListFilters, "cursor" | "page_size" | "query">;

export type MemberBuildingFilters = Pick<
  MemberListFilters,
  "cursor" | "page_size" | "query"
> & {
  membership_id: string;
  selected_only?: boolean;
};

export type UpdateMemberInput = {
  version: number;
  role_code: string;
  data_scope_type: MemberScopeType;
  community_ids: string[];
  building_ids: string[];
  status: MemberStatus;
  reason: string;
};

export type UpdatedMember = ManagedMember & {
  idempotency_replayed: boolean;
};

function cursorQuery(input: {
  cursor?: string;
  page_size?: number;
  query?: string;
  status?: MemberStatus;
  group_id?: string;
  membership_id?: string;
  selected_only?: boolean;
}): string {
  return [
    input.membership_id ? `membership_id=${encodeURIComponent(input.membership_id)}` : "",
    input.group_id ? `group_id=${encodeURIComponent(input.group_id)}` : "",
    input.cursor ? `cursor=${encodeURIComponent(input.cursor)}` : "",
    `page_size=${input.page_size ?? 20}`,
    input.query ? `query=${encodeURIComponent(input.query)}` : "",
    input.status ? `status=${input.status}` : "",
    input.selected_only ? "selected_only=true" : "",
  ]
    .filter(Boolean)
    .join("&");
}

export async function getMemberMetadata(): Promise<MemberMetadata> {
  const response = await request<MemberMetadata>({ path: "/members/metadata" });
  return response.data;
}

export async function listMemberGroups(
  filters: MemberGroupFilters = {},
): Promise<MemberGroupPage> {
  const response = await request<MemberGroupPage>({
    path: `/members/group-options?${cursorQuery(filters)}`,
  });
  return response.data;
}

export async function listMembers(
  filters: MemberListFilters = {},
): Promise<MemberPage> {
  const response = await request<MemberPage>({ path: `/members?${cursorQuery(filters)}` });
  return response.data;
}

export async function listMemberBuildings(
  filters: MemberBuildingFilters,
): Promise<MemberBuildingPage> {
  const response = await request<MemberBuildingPage>({
    path: `/members/building-options?${cursorQuery(filters)}`,
  });
  return response.data;
}

export async function updateMember(
  membershipId: string,
  input: UpdateMemberInput,
): Promise<UpdatedMember> {
  const response = await request<UpdatedMember>({
    path: `/members/${membershipId}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export type MemberPermissionDetail = {
  membership_id: string;
  role_code: string;
  role_permissions: string[];
  overrides: Record<string, boolean>;
  version: number;
};

export async function getMemberPermissions(
  membershipId: string,
): Promise<MemberPermissionDetail> {
  const response = await request<MemberPermissionDetail>({
    path: `/members/${membershipId}/permissions`,
  });
  return response.data;
}

export type UpdateMemberPermissionsInput = {
  version: number;
  overrides: Record<string, boolean>;
  reason?: string;
};

export async function updateMemberPermissions(
  membershipId: string,
  input: UpdateMemberPermissionsInput,
): Promise<MemberPermissionDetail> {
  const response = await request<MemberPermissionDetail>({
    path: `/members/${membershipId}/permissions`,
    method: "PUT",
    data: input,
  });
  return response.data;
}
