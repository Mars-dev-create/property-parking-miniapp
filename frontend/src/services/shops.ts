import { request } from "@/api/request";
import { upload } from "@/api/upload";
import type { NewSubjectInput, SubjectData } from "@/services/buildings";

export type ShopStatus = "active";
export type ShopBusinessType =
  | "retail"
  | "catering"
  | "service"
  | "office"
  | "warehouse"
  | "other";
export type ShopOperationStatus =
  | "unverified"
  | "self_operated"
  | "leased"
  | "vacant"
  | "renovating";
export type ShopSubjectRelationType = "owner" | "tenant" | "operator" | "contact";

export type ShopListItem = {
  shop_id: string;
  building_id: string | null;
  building_name: string | null;
  shop_no: string;
  name: string | null;
  floor_no: number;
  area_sqm: string;
  business_type: ShopBusinessType;
  operation_status: ShopOperationStatus;
  contact_name: string | null;
  contact_phone: string | null;
  business_hours: string | null;
  address: string | null;
  status: ShopStatus;
  version: number;
  has_remark: boolean;
  has_arrears?: boolean;
};

export type ShopDetail = ShopListItem & {
  tenant_id: string;
  community_id: string;
  remark: string | null;
  created_at: string;
  updated_at: string;
};

export type ShopListSummary = {
  total: number;
  vacant: number;
  leased: number;
  self_operated: number;
  renovating: number;
  unverified: number;
  arrears: number;
};

export type ShopListData = {
  items: ShopListItem[];
  summary?: ShopListSummary;
  next_cursor: string | null;
  has_more: boolean;
};

export type ShopFilters = {
  building_id?: string;
  operation_status?: ShopOperationStatus;
  business_type?: ShopBusinessType;
  keyword?: string;
  overdue_only?: boolean;
  cursor?: string;
  page_size?: number;
};

export type CreateShopInput = {
  building_id: string | null;
  shop_no: string;
  name: string | null;
  floor_no: number;
  area_sqm: string;
  business_type: ShopBusinessType;
  operation_status: ShopOperationStatus;
  contact_name: string | null;
  contact_phone: string | null;
  business_hours: string | null;
  address: string | null;
  remark: string | null;
};

export type UpdateShopInput = Partial<CreateShopInput> & { version: number };
export type ShopDeleteInput = { version: number; reason?: string };

export type ShopMutationData = {
  shop_id: string;
  shop_no: string;
  status: ShopStatus;
  version: number;
  idempotency_replayed: boolean;
};

export type ShopDeletedData = {
  shop_id: string;
  deleted: true;
  idempotency_replayed: boolean;
};

export type ShopSubjectBindingData = {
  binding_id: string;
  shop_id: string;
  subject: SubjectData;
  relation_type: ShopSubjectRelationType;
  is_primary: boolean;
  source: "manual" | "import" | "self_claim";
  status: "active" | "inactive";
  started_at: string;
  ended_at: string | null;
  version: number;
  idempotency_replayed: boolean;
};

export type ShopSubjectsListData = {
  shop_id: string;
  items: ShopSubjectBindingData[];
  total: number;
};

export type BindShopSubjectInput = {
  subject_id?: string;
  subject?: NewSubjectInput;
  relation_type: ShopSubjectRelationType;
  is_primary: boolean;
  source: "manual";
};

export type UpdateShopSubjectInput = {
  version: number;
  relation_type: ShopSubjectRelationType;
  is_primary: boolean;
};

export type UnbindShopSubjectInput = { version: number; reason: string };

export type FileData = {
  file_id: string;
  original_name: string;
  purpose: "shop_image" | "payment_proof" | "avatar" | "asset_document";
  content_type: "image/jpeg" | "image/png" | "application/pdf";
  size_bytes: number;
  sha256: string;
  scan_status: "clean" | "rejected";
  status: "active" | "deleted";
  expires_at: string | null;
  created_at: string;
  version: number;
};

export type FileBindingData = {
  binding_id: string;
  file: FileData;
  resource_type: "shop" | "payment" | "profile" | "vehicle" | "parking";
  resource_id: string;
  binding_type: "shop_image" | "payment_proof" | "avatar" | "asset_document";
  sort_order: number;
  status: "active" | "inactive";
  version: number;
};

export type UploadedFileData = {
  file: FileData;
  binding: FileBindingData | null;
  idempotency_replayed: boolean;
};

export type FileUnboundData = {
  binding_id: string;
  file_id: string;
  status: "inactive";
  version: number;
  idempotency_replayed: boolean;
};

export type ResourceFilesData = {
  resource_type: "shop" | "payment" | "profile" | "vehicle" | "parking";
  resource_id: string;
  items: FileBindingData[];
  total: number;
};

export type ShopAggregateData = {
  shop: ShopDetail;
  subjects: ShopSubjectsListData;
  files: FileBindingData[];
};

function listPath(filters: ShopFilters): `/${string}` {
  const query = [
    filters.building_id
      ? `building_id=${encodeURIComponent(filters.building_id)}`
      : "",
    filters.operation_status
      ? `operation_status=${encodeURIComponent(filters.operation_status)}`
      : "",
    filters.business_type
      ? `business_type=${encodeURIComponent(filters.business_type)}`
      : "",
    filters.keyword ? `keyword=${encodeURIComponent(filters.keyword)}` : "",
    filters.overdue_only ? "overdue_only=true" : "",
    filters.cursor ? `cursor=${encodeURIComponent(filters.cursor)}` : "",
    `page_size=${filters.page_size ?? 20}`,
  ]
    .filter(Boolean)
    .join("&");
  return `/shops?${query}`;
}

export async function listShops(filters: ShopFilters = {}): Promise<ShopListData> {
  const response = await request<ShopListData>({ path: listPath(filters) });
  return response.data;
}

export async function createShop(input: CreateShopInput): Promise<ShopMutationData> {
  const response = await request<ShopMutationData>({
    path: "/shops",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function getShop(shopId: string): Promise<ShopDetail> {
  const response = await request<ShopDetail>({
    path: `/shops/${encodeURIComponent(shopId)}`,
  });
  return response.data;
}

export async function getShopAggregate(shopId: string): Promise<ShopAggregateData> {
  const response = await request<ShopAggregateData>({
    path: `/shops/${encodeURIComponent(shopId)}/aggregate`,
  });
  return response.data;
}

export async function listShopSubjects(
  shopId: string,
  includeHistory = false,
): Promise<ShopSubjectsListData> {
  const suffix = includeHistory ? "?include_history=true" : "";
  const response = await request<ShopSubjectsListData>({
    path: `/shops/${encodeURIComponent(shopId)}/subjects${suffix}`,
  });
  return response.data;
}

export async function bindShopSubject(
  shopId: string,
  input: BindShopSubjectInput,
): Promise<ShopSubjectBindingData> {
  const response = await request<ShopSubjectBindingData>({
    path: `/shops/${encodeURIComponent(shopId)}/subjects`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function updateShopSubject(
  shopId: string,
  bindingId: string,
  input: UpdateShopSubjectInput,
): Promise<ShopSubjectBindingData> {
  const response = await request<ShopSubjectBindingData>({
    path: `/shops/${encodeURIComponent(shopId)}/subjects/${encodeURIComponent(bindingId)}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function unbindShopSubject(
  shopId: string,
  bindingId: string,
  input: UnbindShopSubjectInput,
): Promise<void> {
  await request({
    path: `/shops/${encodeURIComponent(shopId)}/subjects/${encodeURIComponent(bindingId)}`,
    method: "DELETE",
    data: input,
  });
}

export async function listShopFiles(shopId: string): Promise<ResourceFilesData> {
  const response = await request<ResourceFilesData>({
    path: `/shops/${encodeURIComponent(shopId)}/files`,
  });
  return response.data;
}

export async function uploadShopImage(
  shopId: string,
  filePath: string,
): Promise<UploadedFileData> {
  const response = await upload<UploadedFileData>({
    path: `/shops/${encodeURIComponent(shopId)}/files`,
    filePath,
  });
  return response.data;
}

export function shopImageContentPath(shopId: string, fileId: string): `/${string}` {
  return `/shops/${encodeURIComponent(shopId)}/files/${encodeURIComponent(fileId)}/content`;
}

export async function unbindShopImage(
  shopId: string,
  bindingId: string,
  input: UnbindShopSubjectInput,
): Promise<FileUnboundData> {
  const response = await request<FileUnboundData>({
    path: `/shops/${encodeURIComponent(shopId)}/files/${encodeURIComponent(bindingId)}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}

export async function updateShop(
  shopId: string,
  input: UpdateShopInput,
): Promise<ShopMutationData> {
  const response = await request<ShopMutationData>({
    path: `/shops/${encodeURIComponent(shopId)}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function deleteShop(
  shopId: string,
  input: ShopDeleteInput,
): Promise<ShopDeletedData> {
  const response = await request<ShopDeletedData>({
    path: `/shops/${encodeURIComponent(shopId)}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}
