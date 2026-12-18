import { request } from "@/api/request";
import { downloadFile } from "@/api/download";
import { upload } from "@/api/upload";

export type CommunityStatus = "active" | "inactive" | "archived";

export type CommunityProtectionData = {
  has_business_data: boolean;
  can_deactivate: boolean;
  can_delete: boolean;
  reasons: string[];
};

export type CommunityListItem = {
  community_id: string;
  tenant_id: string;
  name: string;
  city_code: string | null;
  has_address: boolean;
  logo_file_id: string | null;
  timezone: string;
  status: CommunityStatus;
  version: number;
  building_count: number;
  room_count: number;
  shop_count: number;
  parking_ledger_count: number;
  created_at: string;
  updated_at: string;
  protection: CommunityProtectionData;
};

export type CommunityDetailData = CommunityListItem & {
  address: string | null;
};

export type CommunityMutationData = CommunityDetailData & {
  idempotency_replayed: boolean;
};

export type CommunityDeletedData = {
  community_id: string;
  deleted: true;
  idempotency_replayed: boolean;
};

export type CommunityLogoData = {
  community_id: string;
  file_id: string;
  content_type: "image/jpeg" | "image/png";
  size_bytes: number;
  idempotency_replayed: boolean;
};

export type CommunityInput = {
  name: string;
  city_code?: string | null;
  address?: string | null;
  timezone?: string;
};

export async function listCommunities(): Promise<CommunityListItem[]> {
  const response = await request<{ items: CommunityListItem[] }>({
    path: "/communities",
  });
  return response.data.items;
}

export async function getCommunity(communityId: string): Promise<CommunityDetailData> {
  const response = await request<CommunityDetailData>({
    path: `/communities/${encodeURIComponent(communityId)}`,
  });
  return response.data;
}

export async function createCommunity(
  input: CommunityInput,
): Promise<CommunityMutationData> {
  const response = await request<CommunityMutationData>({
    path: "/communities",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function updateCommunity(
  communityId: string,
  input: CommunityInput & { expected_version: number; reason: string },
): Promise<CommunityMutationData> {
  const response = await request<CommunityMutationData>({
    path: `/communities/${encodeURIComponent(communityId)}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function uploadCommunityLogo(
  communityId: string,
  filePath: string,
): Promise<CommunityLogoData> {
  return (
    await upload<CommunityLogoData>({
      path: `/communities/${encodeURIComponent(communityId)}/logo`,
      filePath,
    })
  ).data;
}

export async function downloadCommunityLogo(communityId: string): Promise<string> {
  return downloadFile({
    path: `/communities/${encodeURIComponent(communityId)}/logo/content`,
  });
}

export async function activateCommunity(
  communityId: string,
  input: { expected_version: number; reason: string },
): Promise<CommunityMutationData> {
  const response = await request<CommunityMutationData>({
    path: `/communities/${encodeURIComponent(communityId)}/actions/activate`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function deactivateCommunity(
  communityId: string,
  input: { expected_version: number; reason: string },
): Promise<CommunityMutationData> {
  const response = await request<CommunityMutationData>({
    path: `/communities/${encodeURIComponent(communityId)}/actions/deactivate`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function deleteCommunity(
  communityId: string,
  input: { expected_version: number; reason: string },
): Promise<CommunityDeletedData> {
  const response = await request<CommunityDeletedData>({
    path: `/communities/${encodeURIComponent(communityId)}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}
