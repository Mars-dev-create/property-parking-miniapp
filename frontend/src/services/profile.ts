import { downloadFile } from "@/api/download";
import { request } from "@/api/request";
import { upload } from "@/api/upload";

export type ProfileScopeData = {
  tenant_id: string;
  tenant_name: string;
  community_id: string;
  community_name: string;
};

export type ProfileData = {
  user_id: string;
  nickname: string | null;
  city_code: string | null;
  avatar_file_id: string | null;
  default_scope: ProfileScopeData | null;
  version: number;
};

export type UpdateProfileInput = {
  version: number;
  nickname: string | null;
  city_code: string | null;
  default_scope: {
    tenant_id: string;
    community_id: string;
  } | null;
};

export type AvatarData = {
  file_id: string;
  content_type: "image/jpeg" | "image/png";
  size_bytes: number;
  profile_version: number;
  idempotency_replayed: boolean;
};

export type ProfileGroupMembershipData = {
  group_id: string;
  group_name: string;
  group_status: "active" | "inactive" | "archived";
  community_id: string;
  community_name: string;
  role_code: string;
  role_name: string;
  data_scope_type:
    | "TENANT_ALL"
    | "COMMUNITY_SET"
    | "BUILDING_SET"
    | "TEAM_SET"
    | "SELF";
  joined_at: string;
  is_owner_group: boolean;
  is_group_owner: boolean;
  invite_code: string | null;
  invite_code_expires_at: string | null;
  invite_code_used_count: number;
  invite_code_max_uses: number;
  /** 我在本群的昵称，群内可见；为空表示用全局昵称。 */
  my_nickname?: string | null;
  /** 我给这个群起的备注，只有自己可见。 */
  my_remark?: string | null;
};

export type ProfileAccessRoleData = {
  code: string;
  name: string;
};

export type ProfileAccessPlanData = {
  code: string;
  name: string;
  status: "trial" | "active" | "grace" | "cancelled" | "expired";
  access_mode: "full" | "read_only";
};

export type ProfilePermissionAccessData = {
  code: string;
  name: string;
  description: string;
  category: string;
  risk_level: "low" | "medium" | "high";
  granted: boolean;
  entitlement_code: string | null;
  entitlement_available: boolean;
  entitlement_write_allowed: boolean;
};

export type ProfileAccessSummaryData = {
  roles: ProfileAccessRoleData[];
  plan: ProfileAccessPlanData | null;
  permissions: ProfilePermissionAccessData[];
  can_manage_roles: boolean;
  can_manage_groups?: boolean;
  is_tenant_owner?: boolean;
};

export async function getProfile(): Promise<ProfileData> {
  const response = await request<ProfileData>({ path: "/profile" });
  return response.data;
}

export async function getProfileGroups(): Promise<ProfileGroupMembershipData[]> {
  const response = await request<ProfileGroupMembershipData[]>({ path: "/profile/groups" });
  return response.data;
}

export async function getProfileAccessSummary(): Promise<ProfileAccessSummaryData> {
  const response = await request<ProfileAccessSummaryData>({
    path: "/profile/access-summary",
  });
  return response.data;
}

export async function updateProfile(input: UpdateProfileInput): Promise<ProfileData> {
  const response = await request<ProfileData>({
    path: "/profile",
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function uploadAvatar(filePath: string): Promise<AvatarData> {
  const response = await upload<AvatarData>({
    path: "/profile/avatar",
    filePath,
  });
  return response.data;
}

export async function downloadAvatar(): Promise<string> {
  return downloadFile({ path: "/profile/avatar/content" });
}
