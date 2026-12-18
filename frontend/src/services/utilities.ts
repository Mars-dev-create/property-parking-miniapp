import { request } from "@/api/request";
import { upload } from "@/api/upload";

export type UtilityType = "water" | "electricity";
export type UtilityMeterKind = "fixed" | "manual" | "property";
export type UtilityMeterStatus = "active" | "inactive";
export type UtilityReadingStatus =
  | "issued"
  | "corrected"
  | "void";
export type UtilityPaymentStatus = "unpaid" | "partially_paid" | "paid";
export type UtilityPaymentMethod = "cash" | "bank_transfer" | "wechat" | "other";
export type UtilityBatchEligibility =
  | "ready"
  | "missing_meter"
  | "existing_record"
  | "period_not_newer"
  | "inactive_room";

export type UtilityMeterData = {
  meter_id: string;
  room_id: string | null;
  shop_id: string | null;
  parking_space_id: string | null;
  utility_type: UtilityType;
  meter_kind: UtilityMeterKind;
  meter_number: string | null;
  installed_on: string | null;
  initial_reading: string;
  status: UtilityMeterStatus;
  version: number;
  deactivated_at: string | null;
};

export type UtilityMeterMutationData = UtilityMeterData & {
  idempotency_replayed: boolean;
};

export type UtilityMeterListData = {
  room_id: string | null;
  shop_id: string | null;
  parking_space_id: string | null;
  items: UtilityMeterData[];
  total: number;
};

export type UtilityRecordData = {
  record_id: string;
  room_id: string | null;
  shop_id: string | null;
  parking_space_id: string | null;
  meter_id: string;
  utility_type: UtilityType;
  billing_year: number;
  billing_month: number;
  previous_reading: string;
  current_reading: string;
  usage_amount: string;
  unit_price: string;
  amount_payable: string;
  amount_paid: string;
  outstanding_amount: string;
  due_date: string;
  reading_status: UtilityReadingStatus;
  payment_status: UtilityPaymentStatus;
  pricing_snapshot: Record<string, unknown>;
  supersedes_id: string | null;
  version: number;
  issued_at: string | null;
};

export type UtilityRecordMutationData = UtilityRecordData & {
  idempotency_replayed: boolean;
};

export type UtilityRecordListData = {
  room_id: string | null;
  shop_id: string | null;
  parking_space_id: string | null;
  items: UtilityRecordData[];
  total: number;
};

export type CreateUtilityMeterInput = {
  utility_type: UtilityType;
  meter_kind: UtilityMeterKind;
  meter_number?: string;
  installed_on?: string;
  initial_reading: string;
};

export type UtilityMeterBatchEligibility =
  | "ready"
  | "existing_meter"
  | "inactive_room";

export type PreviewUnitUtilityMetersInput = {
  utility_type: UtilityType;
  installed_on: string;
};

export type UnitUtilityMeterPreviewItemData = {
  room_id: string;
  floor_no: number;
  room_no: string;
  display_name: string;
  room_status: string;
  eligibility: UtilityMeterBatchEligibility;
  existing_meter_id: string | null;
  existing_meter_number: string | null;
};

export type UnitUtilityMeterBatchPreviewData = PreviewUnitUtilityMetersInput & {
  unit_id: string;
  building_id: string;
  unit_name: string;
  target_room_count: number;
  ready_count: number;
  existing_meter_count: number;
  inactive_room_count: number;
  can_create: boolean;
  preview_token: string;
  items: UnitUtilityMeterPreviewItemData[];
};

export type CreateUnitUtilityMetersInput = PreviewUnitUtilityMetersInput & {
  preview_token: string;
  entries: Array<{
    room_id: string;
    meter_number: string;
    initial_reading: string;
  }>;
};

export type CreatedUnitUtilityMeterItemData = {
  meter_id: string;
  room_id: string;
  meter_number: string;
  initial_reading: string;
};

export type CreateUnitUtilityMetersData = PreviewUnitUtilityMetersInput & {
  operation_id: string;
  unit_id: string;
  created_count: number;
  items: CreatedUnitUtilityMeterItemData[];
  idempotency_replayed: boolean;
};

export type ReplaceUtilityMeterInput = {
  version: number;
  new_meter_number: string;
  replaced_at: string;
  old_final_reading: string;
  new_initial_reading: string;
  reason: string;
};

export type UtilityMeterReplacementData = {
  replacement_id: string;
  old_meter: UtilityMeterData;
  new_meter: UtilityMeterData;
  old_final_reading: string;
  new_initial_reading: string;
  replaced_at: string;
  reason: string;
  idempotency_replayed: boolean;
};

export type CreateUtilityRecordInput = {
  utility_type: UtilityType;
  billing_year: number;
  billing_month: number;
  current_reading: string;
  unit_price: string;
  due_date: string;
};

export type PreviewUnitUtilityRecordsInput = {
  utility_type: UtilityType;
  billing_year: number;
  billing_month: number;
  unit_price: string;
  due_date: string;
};

export type UnitUtilityRecordPreviewItemData = {
  room_id: string;
  floor_no: number;
  room_no: string;
  display_name: string;
  room_status: string;
  eligibility: UtilityBatchEligibility;
  meter_id: string | null;
  meter_number: string | null;
  previous_reading: string | null;
  latest_billing_year: number | null;
  latest_billing_month: number | null;
  existing_record_id: string | null;
  existing_reading_status: UtilityReadingStatus | null;
};

export type UnitUtilityRecordBatchPreviewData = PreviewUnitUtilityRecordsInput & {
  unit_id: string;
  building_id: string;
  unit_name: string;
  target_room_count: number;
  ready_count: number;
  missing_meter_count: number;
  existing_record_count: number;
  period_not_newer_count: number;
  inactive_room_count: number;
  can_create: boolean;
  preview_token: string;
  items: UnitUtilityRecordPreviewItemData[];
};

export type CreateUnitUtilityRecordsInput = PreviewUnitUtilityRecordsInput & {
  preview_token: string;
  entries: Array<{ room_id: string; current_reading: string }>;
};

export type CreatedUnitUtilityRecordItemData = {
  record_id: string;
  room_id: string;
  previous_reading: string;
  current_reading: string;
  usage_amount: string;
};

export type CreateUnitUtilityRecordsData = {
  operation_id: string;
  unit_id: string;
  utility_type: UtilityType;
  billing_year: number;
  billing_month: number;
  created_count: number;
  items: CreatedUnitUtilityRecordItemData[];
  idempotency_replayed: boolean;
};


export type UpdateUtilityRecordInput = {
  version: number;
  current_reading?: string;
  unit_price?: string;
  due_date?: string;
};

export type UtilityActionInput = { version: number };
export type UtilityRiskActionInput = UtilityActionInput & { reason: string };
export type CorrectUtilityRecordInput = UtilityRiskActionInput & {
  current_reading: string;
  unit_price: string;
  due_date: string;
};

export type RecordUtilityPaymentInput = {
  version: number;
  amount: string;
  method: UtilityPaymentMethod;
  paid_at: string;
  proof_file_id?: string;
};

export type ReverseUtilityPaymentInput = {
  bill_version: number;
  reason: string;
};

export type UtilityPaymentData = {
  payment_id: string;
  utility_record_id: string;
  amount: string;
  method: UtilityPaymentMethod;
  source: "manual" | "reversal";
  status: "succeeded" | "reversed";
  paid_at: string;
  operator_member_id: string;
  reason: string | null;
  proof_file_id: string | null;
  reverses_payment_id: string | null;
  version: number;
};

export type UtilityPaymentMutationData = {
  record: UtilityRecordData;
  payment: UtilityPaymentData;
  idempotency_replayed: boolean;
};

export type UtilityPaymentsData = {
  utility_record_id: string;
  items: UtilityPaymentData[];
  total: number;
};

export type UtilityPaymentProofData = {
  proof_file_id: string;
  original_name: string;
  content_type: "image/jpeg" | "image/png" | "application/pdf";
  size_bytes: number;
  sha256: string;
  created_at: string;
  idempotency_replayed: boolean;
};

export async function listRoomUtilityMeters(
  roomId: string,
): Promise<UtilityMeterListData> {
  const response = await request<UtilityMeterListData>({
    path: `/rooms/${roomId}/utility-meters`,
  });
  return response.data;
}

export async function createRoomUtilityMeter(
  roomId: string,
  input: CreateUtilityMeterInput,
): Promise<UtilityMeterMutationData> {
  const response = await request<UtilityMeterMutationData>({
    path: `/rooms/${roomId}/utility-meters`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function previewUnitUtilityMeters(
  unitId: string,
  input: PreviewUnitUtilityMetersInput,
): Promise<UnitUtilityMeterBatchPreviewData> {
  const response = await request<UnitUtilityMeterBatchPreviewData>({
    path: `/units/${encodeURIComponent(unitId)}/utility-meters/actions/batch-preview`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function createUnitUtilityMeters(
  unitId: string,
  input: CreateUnitUtilityMetersInput,
): Promise<CreateUnitUtilityMetersData> {
  const response = await request<CreateUnitUtilityMetersData>({
    path: `/units/${encodeURIComponent(unitId)}/utility-meters/actions/batch-create`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function listShopUtilityMeters(
  shopId: string,
): Promise<UtilityMeterListData> {
  const response = await request<UtilityMeterListData>({
    path: `/shops/${encodeURIComponent(shopId)}/utility-meters`,
  });
  return response.data;
}

export async function createShopUtilityMeter(
  shopId: string,
  input: CreateUtilityMeterInput,
): Promise<UtilityMeterMutationData> {
  const response = await request<UtilityMeterMutationData>({
    path: `/shops/${encodeURIComponent(shopId)}/utility-meters`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function listParkingUtilityMeters(
  parkingSpaceId: string,
): Promise<UtilityMeterListData> {
  const response = await request<UtilityMeterListData>({
    path: `/parking-spaces/${encodeURIComponent(parkingSpaceId)}/utility-meters`,
  });
  return response.data;
}

export async function createParkingUtilityMeter(
  parkingSpaceId: string,
  input: CreateUtilityMeterInput,
): Promise<UtilityMeterMutationData> {
  const response = await request<UtilityMeterMutationData>({
    path: `/parking-spaces/${encodeURIComponent(parkingSpaceId)}/utility-meters`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function replaceUtilityMeter(
  meterId: string,
  input: ReplaceUtilityMeterInput,
): Promise<UtilityMeterReplacementData> {
  const response = await request<UtilityMeterReplacementData>({
    path: `/utility-meters/${meterId}/actions/replace`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export type SetUtilityMeterKindInput = {
  version: number;
  meter_kind: UtilityMeterKind;
  meter_number?: string;
};

export async function setUtilityMeterKind(
  meterId: string,
  input: SetUtilityMeterKindInput,
): Promise<UtilityMeterMutationData> {
  const response = await request<UtilityMeterMutationData>({
    path: `/utility-meters/${meterId}/actions/set-kind`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function listRoomUtilityRecords(
  roomId: string,
  billingYear?: number,
): Promise<UtilityRecordListData> {
  const query = billingYear ? `?billing_year=${billingYear}` : "";
  const response = await request<UtilityRecordListData>({
    path: `/rooms/${roomId}/utility-records${query}`,
  });
  return response.data;
}

export async function createRoomUtilityRecord(
  roomId: string,
  input: CreateUtilityRecordInput,
): Promise<UtilityRecordMutationData> {
  const response = await request<UtilityRecordMutationData>({
    path: `/rooms/${roomId}/utility-records`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function previewUnitUtilityRecords(
  unitId: string,
  input: PreviewUnitUtilityRecordsInput,
): Promise<UnitUtilityRecordBatchPreviewData> {
  const response = await request<UnitUtilityRecordBatchPreviewData>({
    path: `/units/${encodeURIComponent(unitId)}/utility-records/actions/batch-preview`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function createUnitUtilityRecords(
  unitId: string,
  input: CreateUnitUtilityRecordsInput,
): Promise<CreateUnitUtilityRecordsData> {
  const response = await request<CreateUnitUtilityRecordsData>({
    path: `/units/${encodeURIComponent(unitId)}/utility-records/actions/batch-create`,
    method: "POST",
    data: input,
  });
  return response.data;
}



export async function listShopUtilityRecords(
  shopId: string,
  billingYear?: number,
): Promise<UtilityRecordListData> {
  const query = billingYear ? `?billing_year=${billingYear}` : "";
  const response = await request<UtilityRecordListData>({
    path: `/shops/${encodeURIComponent(shopId)}/utility-records${query}`,
  });
  return response.data;
}

export async function createShopUtilityRecord(
  shopId: string,
  input: CreateUtilityRecordInput,
): Promise<UtilityRecordMutationData> {
  const response = await request<UtilityRecordMutationData>({
    path: `/shops/${encodeURIComponent(shopId)}/utility-records`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function listParkingUtilityRecords(
  parkingSpaceId: string,
  billingYear?: number,
): Promise<UtilityRecordListData> {
  const query = billingYear ? `?billing_year=${billingYear}` : "";
  const response = await request<UtilityRecordListData>({
    path: `/parking-spaces/${encodeURIComponent(parkingSpaceId)}/utility-records${query}`,
  });
  return response.data;
}

export async function createParkingUtilityRecord(
  parkingSpaceId: string,
  input: CreateUtilityRecordInput,
): Promise<UtilityRecordMutationData> {
  const response = await request<UtilityRecordMutationData>({
    path: `/parking-spaces/${encodeURIComponent(parkingSpaceId)}/utility-records`,
    method: "POST",
    data: input,
  });
  return response.data;
}

async function runUtilityRecordAction(
  recordId: string,
  action: "void" | "correct",
  input: UtilityRiskActionInput | CorrectUtilityRecordInput,
): Promise<UtilityRecordMutationData> {
  const response = await request<UtilityRecordMutationData>({
    path: `/utility-records/${encodeURIComponent(recordId)}/actions/${action}`,
    method: "POST",
    data: input,
  });
  return response.data;
}



export function voidUtilityRecord(
  recordId: string,
  input: UtilityRiskActionInput,
): Promise<UtilityRecordMutationData> {
  return runUtilityRecordAction(recordId, "void", input);
}

export function correctUtilityRecord(
  recordId: string,
  input: CorrectUtilityRecordInput,
): Promise<UtilityRecordMutationData> {
  return runUtilityRecordAction(recordId, "correct", input);
}

export async function recordUtilityPayment(
  recordId: string,
  input: RecordUtilityPaymentInput,
): Promise<UtilityPaymentMutationData> {
  const response = await request<UtilityPaymentMutationData>({
    path: `/utility-records/${encodeURIComponent(recordId)}/actions/record-payment`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function listUtilityPayments(
  recordId: string,
): Promise<UtilityPaymentsData> {
  const response = await request<UtilityPaymentsData>({
    path: `/utility-records/${encodeURIComponent(recordId)}/payments`,
  });
  return response.data;
}

export async function reverseUtilityPayment(
  paymentId: string,
  input: ReverseUtilityPaymentInput,
): Promise<UtilityPaymentMutationData> {
  const response = await request<UtilityPaymentMutationData>({
    path: `/utility-payments/${encodeURIComponent(paymentId)}/actions/reverse`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function uploadUtilityPaymentProof(
  recordId: string,
  filePath: string,
): Promise<UtilityPaymentProofData> {
  const response = await upload<UtilityPaymentProofData>({
    path: `/utility-records/${encodeURIComponent(recordId)}/payment-proofs`,
    filePath,
  });
  return response.data;
}

export function utilityPaymentProofContentPath(
  proofFileId: string,
): `/${string}` {
  return `/utility-payment-proofs/${encodeURIComponent(proofFileId)}/content`;
}
