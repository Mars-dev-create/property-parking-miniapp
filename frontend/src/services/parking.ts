import { request } from "@/api/request";
import { upload } from "@/api/upload";
import type { ParkingSpace } from "@/domain/assets/types";
import type {
  NewSubjectInput,
  NewVehicleInput,
  SubjectData,
  VehicleData,
} from "@/services/buildings";
import type { FileBindingData, FileUnboundData, UploadedFileData } from "@/services/shops";

export type ParkingGenerationMode = "rules" | "explicit";
export type ParkingLedgerStatus = "active";
export type ParkingSpaceType = "normal" | "tandem" | "accessible" | "mechanical";
export type MechanicalLevel = "upper" | "middle" | "lower";
export type ParkingOccupancy = "vacant" | "reserved" | "occupied" | "disabled";
export type ParkingFeeFilter = "arrears" | "clear";
export type ParkingSubjectRelationType = "owner" | "tenant" | "user" | "contact";
export type ParkingVehicleRelationType = "resident" | "tenant" | "visitor" | "other";

export type ParkingSpaceAttributes = {
  space_type: ParkingSpaceType;
  charging_enabled: boolean;
  mechanical_level?: MechanicalLevel | null;
};

export type ParkingSpaceAttributeOverride = Partial<ParkingSpaceAttributes>;

export type ParkingRuleSegment = {
  floor_label: string;
  zone_name: string;
  count: number;
  number_prefix: string;
  start_number: number;
  number_width: number;
};

export type ParkingFloorOverride = ParkingSpaceAttributeOverride & {
  floor_label: string;
};

export type ParkingZoneOverride = ParkingSpaceAttributeOverride & {
  zone_name: string;
};

export type ParkingIntersectionOverride = ParkingSpaceAttributeOverride & {
  floor_label: string;
  zone_name: string;
};

export type ParkingRulesInput = {
  defaults: ParkingSpaceAttributes;
  segments: ParkingRuleSegment[];
  floor_overrides: ParkingFloorOverride[];
  zone_overrides: ParkingZoneOverride[];
  intersection_overrides: ParkingIntersectionOverride[];
};

export type ExplicitParkingSpaceInput = ParkingSpaceAttributes & {
  space_no: string;
  floor_label: string;
  zone_name: string;
  position_order: number;
  parent_space_no?: string | null;
};

export type PreviewParkingLedgerInput = {
  ledger_name: string;
  generation_mode: ParkingGenerationMode;
  rules?: ParkingRulesInput;
  explicit_spaces?: ExplicitParkingSpaceInput[];
};

export type ParkingPreviewSpaceData = ExplicitParkingSpaceInput;

export type ParkingPreviewIssueData = {
  severity: "conflict" | "warning";
  code: string;
  message: string;
  space_nos: string[];
};

export type ParkingPreviewGroupData = {
  floor_label: string;
  zone_name: string;
  spaces: ParkingPreviewSpaceData[];
};

export type ParkingLedgerPreviewData = {
  ledger_name: string;
  generation_mode: ParkingGenerationMode;
  total_spaces: number;
  valid: boolean;
  fingerprint: string | null;
  conflicts: ParkingPreviewIssueData[];
  warnings: ParkingPreviewIssueData[];
  groups: ParkingPreviewGroupData[];
};

export type ParkingLedgerListItem = {
  ledger_id: string;
  name: string;
  generation_mode: ParkingGenerationMode;
  total_spaces: number;
  registered_spaces: number;
  occupied_spaces: number;
  vacant_spaces: number;
  arrears_spaces: number;
  status: ParkingLedgerStatus;
  version: number;
};

export type ParkingLedgerListData = {
  items: ParkingLedgerListItem[];
  next_cursor: string | null;
  has_more: boolean;
};

export type CreateParkingLedgerInput = PreviewParkingLedgerInput & {
  preview_fingerprint: string;
};

export type RegenerateParkingLedgerInput = CreateParkingLedgerInput & {
  version: number;
};

export type ParkingLedgerProtectionData = {
  can_regenerate: boolean;
  has_business_history: boolean;
  reasons: string[];
};

export type ParkingLedgerDetailData = {
  ledger_id: string;
  tenant_id: string;
  community_id: string;
  name: string;
  generation_mode: ParkingGenerationMode;
  status: ParkingLedgerStatus;
  version: number;
  total_spaces: number;
  protection?: ParkingLedgerProtectionData;
  created_at: string;
  updated_at: string;
};

export type ParkingLedgerGenerationData = {
  ledger_id: string;
  version: number;
  generation: PreviewParkingLedgerInput;
};

export type CreateParkingLedgerData = {
  ledger_id: string;
  tenant_id: string;
  community_id: string;
  name: string;
  generation_mode: ParkingGenerationMode;
  total_spaces: number;
  status: "active";
  version: number;
  idempotency_replayed: boolean;
};

export type ParkingLedgerMutationData = {
  ledger_id: string;
  name: string;
  status: ParkingLedgerStatus;
  version: number;
  idempotency_replayed: boolean;
};

export type ParkingLedgerDeletedData = {
  ledger_id: string;
  deleted: true;
  idempotency_replayed: boolean;
};

export type ParkingUsageType = "owner_use" | "rented" | "self_leased";

export type ParkingSpaceWithUsage = ParkingSpace & {
  usageType: ParkingUsageType | null;
};

export type ParkingSpaceSummaryData = {
  space_id: string;
  space_no: string;
  floor_label: string;
  zone_name: string;
  position_order: number;
  space_type: ParkingSpaceType;
  charging_enabled: boolean;
  mechanical_level?: MechanicalLevel | null;
  usage_type?: ParkingUsageType | null;
  parent_space_no?: string | null;
  status: ParkingLedgerStatus;
  occupancy: ParkingOccupancy;
  has_registration: boolean;
  has_arrears: boolean;
  subject_count: number;
  vehicle_count: number;
  attachment_count: number;
  version: number;
};

export type ParkingLayoutFilterInput = {
  cursor?: string;
  page_size?: number;
  search?: string;
  occupancy?: ParkingOccupancy;
  fee_status?: ParkingFeeFilter;
};

export type ParkingLedgerLayoutData = {
  ledger_id: string;
  name: string;
  status: ParkingLedgerStatus;
  total_spaces: number;
  filtered_count: number;
  items: ParkingSpaceSummaryData[];
  next_cursor: string | null;
  has_more: boolean;
};

export type ParkingSubjectBindingData = {
  binding_id: string;
  ledger_id: string;
  space_id: string;
  subject: SubjectData;
  relation_type: ParkingSubjectRelationType;
  is_primary: boolean;
  source: "manual" | "import";
  status: "active" | "inactive";
  started_at: string;
  ended_at: string | null;
  version: number;
  idempotency_replayed: boolean;
};

export type ParkingSubjectsListData = {
  ledger_id: string;
  space_id: string;
  items: ParkingSubjectBindingData[];
  total: number;
};

export type BindParkingSubjectInput = {
  subject_id?: string;
  subject?: NewSubjectInput;
  relation_type: ParkingSubjectRelationType;
  is_primary: boolean;
  source: "manual";
};

export type ParkingVehicleBindingData = {
  binding_id: string;
  ledger_id: string;
  space_id: string;
  vehicle: VehicleData;
  relation_type: ParkingVehicleRelationType;
  is_primary: boolean;
  source: "manual" | "import";
  status: "active" | "inactive";
  started_at: string;
  ended_at: string | null;
  version: number;
  idempotency_replayed: boolean;
};

export type ParkingVehiclesListData = {
  ledger_id: string;
  space_id: string;
  items: ParkingVehicleBindingData[];
  total: number;
};

export type BindParkingVehicleInput = {
  vehicle_id?: string;
  vehicle?: NewVehicleInput;
  relation_type: ParkingVehicleRelationType;
  is_primary: boolean;
  source: "manual";
};

export type ParkingSpaceDetailData = {
  space: ParkingSpaceSummaryData;
  subjects: ParkingSubjectsListData;
  vehicles: ParkingVehiclesListData;
  files: FileBindingData[];
};

export type ParkingSpaceMutationData = {
  space_id: string;
  space_type: ParkingSpaceType;
  charging_enabled: boolean;
  mechanical_level: MechanicalLevel | null;
  usage_type: ParkingUsageType | null;
  status: ParkingLedgerStatus;
  version: number;
  idempotency_replayed: boolean;
};

export type ParkingRelationshipUnboundData = {
  binding_id: string;
  ledger_id: string;
  space_id: string;
  related_id: string;
  status: "inactive";
  occupancy: ParkingOccupancy;
  ended_at: string;
  version: number;
  idempotency_replayed: boolean;
};

export async function listParkingLedgers(
  cursor?: string,
  pageSize = 20,
): Promise<ParkingLedgerListData> {
  const query = [
    cursor ? `cursor=${encodeURIComponent(cursor)}` : "",
    `page_size=${pageSize}`,
  ]
    .filter(Boolean)
    .join("&");
  const response = await request<ParkingLedgerListData>({
    path: `/parking-ledgers?${query}`,
  });
  return response.data;
}

export async function previewParkingLedger(
  input: PreviewParkingLedgerInput,
): Promise<ParkingLedgerPreviewData> {
  const response = await request<ParkingLedgerPreviewData>({
    path: "/parking-ledgers/actions/preview",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function createParkingLedger(
  input: CreateParkingLedgerInput,
): Promise<CreateParkingLedgerData> {
  const response = await request<CreateParkingLedgerData>({
    path: "/parking-ledgers",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function getParkingLedger(
  ledgerId: string,
): Promise<ParkingLedgerDetailData> {
  const response = await request<ParkingLedgerDetailData>({
    path: `/parking-ledgers/${encodeURIComponent(ledgerId)}`,
  });
  return response.data;
}

export async function updateParkingLedger(
  ledgerId: string,
  input: { name: string; version: number },
): Promise<ParkingLedgerMutationData> {
  const response = await request<ParkingLedgerMutationData>({
    path: `/parking-ledgers/${encodeURIComponent(ledgerId)}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function regenerateParkingLedger(
  ledgerId: string,
  input: RegenerateParkingLedgerInput,
): Promise<CreateParkingLedgerData> {
  const response = await request<CreateParkingLedgerData>({
    path: `/parking-ledgers/${encodeURIComponent(ledgerId)}/actions/regenerate`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function deleteParkingLedger(
  ledgerId: string,
  input: { version: number; reason: string },
): Promise<ParkingLedgerDeletedData> {
  const response = await request<ParkingLedgerDeletedData>({
    path: `/parking-ledgers/${encodeURIComponent(ledgerId)}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}

function parkingSpacePath(ledgerId: string, spaceId: string): `/${string}` {
  return `/parking-ledgers/${encodeURIComponent(ledgerId)}/spaces/${encodeURIComponent(spaceId)}`;
}

export async function getParkingLayout(
  ledgerId: string,
  filters: ParkingLayoutFilterInput = {},
): Promise<ParkingLedgerLayoutData> {
  const query = [
    filters.cursor ? `cursor=${encodeURIComponent(filters.cursor)}` : "",
    `page_size=${filters.page_size ?? 50}`,
    filters.search ? `search=${encodeURIComponent(filters.search)}` : "",
    filters.occupancy ? `occupancy=${encodeURIComponent(filters.occupancy)}` : "",
    filters.fee_status ? `fee_status=${encodeURIComponent(filters.fee_status)}` : "",
  ]
    .filter(Boolean)
    .join("&");
  const response = await request<ParkingLedgerLayoutData>({
    path: `/parking-ledgers/${encodeURIComponent(ledgerId)}/layout?${query}`,
  });
  return response.data;
}

export async function getParkingSpace(
  ledgerId: string,
  spaceId: string,
  includeSensitive = false,
): Promise<ParkingSpaceDetailData> {
  const suffix = includeSensitive ? "?include_sensitive=true" : "";
  const response = await request<ParkingSpaceDetailData>({
    path: `${parkingSpacePath(ledgerId, spaceId)}${suffix}`,
  });
  return response.data;
}

export async function updateParkingSpace(
  ledgerId: string,
  spaceId: string,
  input: {
    version: number;
    space_type?: ParkingSpaceType;
    charging_enabled?: boolean;
    mechanical_level?: MechanicalLevel | null;
    usage_type?: ParkingUsageType | null;
  },
): Promise<ParkingSpaceMutationData> {
  const response = await request<ParkingSpaceMutationData>({
    path: parkingSpacePath(ledgerId, spaceId),
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function listParkingSubjects(
  ledgerId: string,
  spaceId: string,
  includeSensitive = false,
): Promise<ParkingSubjectsListData> {
  const suffix = includeSensitive ? "?include_sensitive=true" : "";
  const response = await request<ParkingSubjectsListData>({
    path: `${parkingSpacePath(ledgerId, spaceId)}/subjects${suffix}`,
  });
  return response.data;
}

export async function bindParkingSubject(
  ledgerId: string,
  spaceId: string,
  input: BindParkingSubjectInput,
): Promise<ParkingSubjectBindingData> {
  const response = await request<ParkingSubjectBindingData>({
    path: `${parkingSpacePath(ledgerId, spaceId)}/subjects`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function unbindParkingSubject(
  ledgerId: string,
  spaceId: string,
  bindingId: string,
  input: { version: number; reason: string },
): Promise<ParkingRelationshipUnboundData> {
  const response = await request<ParkingRelationshipUnboundData>({
    path: `${parkingSpacePath(ledgerId, spaceId)}/subjects/${encodeURIComponent(bindingId)}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}

export async function listParkingVehicles(
  ledgerId: string,
  spaceId: string,
  includeSensitive = false,
): Promise<ParkingVehiclesListData> {
  const suffix = includeSensitive ? "?include_sensitive=true" : "";
  const response = await request<ParkingVehiclesListData>({
    path: `${parkingSpacePath(ledgerId, spaceId)}/vehicles${suffix}`,
  });
  return response.data;
}

export async function bindParkingVehicle(
  ledgerId: string,
  spaceId: string,
  input: BindParkingVehicleInput,
): Promise<ParkingVehicleBindingData> {
  const response = await request<ParkingVehicleBindingData>({
    path: `${parkingSpacePath(ledgerId, spaceId)}/vehicles`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function unbindParkingVehicle(
  ledgerId: string,
  spaceId: string,
  bindingId: string,
  input: { version: number; reason: string },
): Promise<ParkingRelationshipUnboundData> {
  const response = await request<ParkingRelationshipUnboundData>({
    path: `${parkingSpacePath(ledgerId, spaceId)}/vehicles/${encodeURIComponent(bindingId)}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}

export async function uploadParkingFile(
  ledgerId: string,
  spaceId: string,
  filePath: string,
): Promise<UploadedFileData> {
  const response = await upload<UploadedFileData>({
    path: `${parkingSpacePath(ledgerId, spaceId)}/files`,
    filePath,
  });
  return response.data;
}

export function parkingFileContentPath(
  ledgerId: string,
  spaceId: string,
  fileId: string,
): `/${string}` {
  return `${parkingSpacePath(ledgerId, spaceId)}/files/${encodeURIComponent(fileId)}/content`;
}

export async function unbindParkingFile(
  ledgerId: string,
  spaceId: string,
  bindingId: string,
  input: { version: number; reason: string },
): Promise<FileUnboundData> {
  const response = await request<FileUnboundData>({
    path: `${parkingSpacePath(ledgerId, spaceId)}/files/${encodeURIComponent(bindingId)}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}
