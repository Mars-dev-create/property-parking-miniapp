import { request } from "@/api/request";
import { upload } from "@/api/upload";
import type { ParkingBill } from "@/domain/assets/types";

export type PricingMethod = "fixed" | "area" | "custom";
export type PropertyBillStatus =
  | "issued"
  | "partially_paid"
  | "paid"
  | "overdue"
  | "void";
export type PaymentMethod = "cash" | "bank_transfer" | "wechat" | "other";

export type CustomRoomAmountInput = {
  room_id: string;
  amount_due: string;
  discount_amount: string;
};

export type GeneratePropertyBillsInput = {
  billing_period_start: string;
  billing_period_end: string;
  pricing_method: PricingMethod;
  /**
   * 已有账单时的处理策略：
   * abort = 默认整批失败；skip = 跳过已有月份；overwrite = 作废后重建。
   */
  conflict_policy?: "abort" | "skip" | "overwrite";
  fixed_amount?: string;
  unit_price?: string;
  discount_amount?: string;
  custom_amounts?: CustomRoomAmountInput[];
  building_id?: string;
  unit_id?: string;
  room_id?: string;
};

export type PropertyBillData = {
  bill_id: string;
  room_id: string;
  billing_year: number;
  billing_period_start: string;
  billing_period_end: string;
  amount_due: string;
  discount_amount: string;
  amount_payable: string;
  amount_paid: string;
  outstanding_amount: string;
  due_date: string;
  status: PropertyBillStatus;
  is_overdue?: boolean;
  pricing_snapshot: Record<string, unknown>;
  version: number;
  issued_at: string | null;
};

export type GeneratePropertyBillsData = {
  batch_id: string;
  created_count: number;
  items: PropertyBillData[];
  idempotency_replayed: boolean;
  /** skip 模式跳过的户号月数。 */
  skipped_count?: number;
  /** overwrite 模式作废重建的原账单数。 */
  voided_count?: number;
  /** skip 模式跳过的账期列表（ISO 日期）。 */
  skipped_periods?: string[];
};

export type PropertyBillPreviewIssueReason = "existing_bill" | "missing_area";

export type PropertyBillPreviewIssueData = {
  room_id: string;
  display_name: string;
  reasons: PropertyBillPreviewIssueReason[];
};

export type PropertyBillPreviewLineData = {
  room_id: string;
  display_name: string;
  amount_due: string | null;
  discount_amount: string | null;
  amount_payable: string | null;
  reasons: PropertyBillPreviewIssueReason[];
};

export type PreviewPropertyBillsData = {
  billing_period_start: string;
  billing_period_end: string;
  target_count: number;
  ready_count: number;
  existing_bill_count: number;
  missing_area_count: number;
  can_generate: boolean;
  amount_due: string | null;
  discount_amount: string | null;
  amount_payable: string | null;
  issues: PropertyBillPreviewIssueData[];
  issues_truncated: boolean;
  lines: PropertyBillPreviewLineData[];
  lines_truncated: boolean;
};


export type GenerateShopBillInput = {
  shop_id: string;
  billing_year: number;
  start_month?: number;
  end_year?: number;
  end_month?: number;
  pricing_method: PricingMethod;
  fixed_amount?: string;
  unit_price?: string;
  custom_amount?: string;
  discount_amount?: string;
  due_date: string;
};

export type ParkingBillingType = "management_fee" | "rent";

export type GenerateParkingBillsInput = {
  ledger_id: string;
  space_ids?: string[];
  billing_period_start: string;
  billing_period_end: string;
  fixed_amount: string;
  discount_amount?: string;
  bill_type?: ParkingBillingType;
  due_date: string;
};

export type ParkingBillPreviewIssueData = {
  space_id: string;
  space_no: string;
  reasons: ["existing_bill"];
};

export type PreviewParkingBillsData = GenerateParkingBillsInput & {
  target_count: number;
  ready_count: number;
  existing_bill_count: number;
  can_generate: boolean;
  amount_due: string;
  discount_amount: string;
  amount_payable: string;
  issues: ParkingBillPreviewIssueData[];
  issues_truncated: boolean;
};


export type ShopBillData = Omit<PropertyBillData, "room_id"> & {
  shop_id: string;
};

export type ParkingBillData = Omit<PropertyBillData, "room_id"> & {
  ledger_id: string;
  space_id: string;
  bill_type?: ParkingBillingType;
};

export type ParkingBillWithType = ParkingBill & {
  billType: ParkingBillingType | null;
};

export type GenerateShopBillData = {
  batch_id: string;
  created_count: 1;
  items: ShopBillData[];
  idempotency_replayed: boolean;
};

export type ShopBillsData = {
  shop_id: string;
  items: ShopBillData[];
  total: number;
};

export type GenerateParkingBillsData = {
  batch_id: string;
  created_count: number;
  items: ParkingBillData[];
  idempotency_replayed: boolean;
};

export type ParkingBillsData = {
  space_id: string;
  items: ParkingBillData[];
  total: number;
};

export type RoomBillsData = {
  room_id: string;
  items: PropertyBillData[];
  total: number;
};


export type BillRiskActionInput = {
  version: number;
  reason: string;
};

export type RecordPaymentInput = {
  version: number;
  amount: string;
  method: PaymentMethod;
  paid_at: string;
  proof_file_id?: string;
};

export type ReversePaymentInput = {
  bill_version: number;
  reason: string;
};

export type PaymentData = {
  payment_id: string;
  bill_id: string;
  amount: string;
  method: PaymentMethod;
  source: "manual" | "reversal";
  status: "succeeded" | "reversed";
  paid_at: string;
  operator_member_id: string;
  reason: string | null;
  proof_file_id: string | null;
  reverses_payment_id: string | null;
  version: number;
};

export type PaymentMutationData = {
  bill: PropertyBillData;
  payment: PaymentData;
  idempotency_replayed: boolean;
};

export type BillPaymentsData = {
  bill_id: string;
  items: PaymentData[];
  total: number;
};

export type PaymentProofData = {
  proof_file_id: string;
  original_name: string;
  content_type: "image/jpeg" | "image/png" | "application/pdf";
  size_bytes: number;
  sha256: string;
  created_at: string;
  idempotency_replayed: boolean;
};

export async function generatePropertyBills(
  input: GeneratePropertyBillsInput,
): Promise<GeneratePropertyBillsData> {
  const response = await request<GeneratePropertyBillsData>({
    path: "/billing/property-bills/actions/generate",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function previewPropertyBills(
  input: GeneratePropertyBillsInput,
): Promise<PreviewPropertyBillsData> {
  const response = await request<PreviewPropertyBillsData>({
    path: "/billing/property-bills/actions/preview",
    method: "POST",
    data: input,
  });
  return response.data;
}



export async function generateShopBill(
  input: GenerateShopBillInput,
): Promise<GenerateShopBillData> {
  const response = await request<GenerateShopBillData>({
    path: "/billing/shop-bills/actions/generate",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function generateParkingBills(
  input: GenerateParkingBillsInput,
): Promise<GenerateParkingBillsData> {
  const response = await request<GenerateParkingBillsData>({
    path: "/billing/parking-bills/actions/generate",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function previewParkingBills(
  input: GenerateParkingBillsInput,
): Promise<PreviewParkingBillsData> {
  const response = await request<PreviewParkingBillsData>({
    path: "/billing/parking-bills/actions/preview",
    method: "POST",
    data: input,
  });
  return response.data;
}



export async function uploadParkingPaymentProof(
  filePath: string,
): Promise<PaymentProofData> {
  const response = await upload<PaymentProofData>({
    path: "/parking-payment-proofs",
    filePath,
  });
  return response.data;
}

export async function uploadPaymentProof(filePath: string): Promise<PaymentProofData> {
  const response = await upload<PaymentProofData>({
    path: "/billing/payment-proofs",
    filePath,
  });
  return response.data;
}

export async function listRoomBills(
  roomId: string,
  billingYear?: number,
): Promise<RoomBillsData> {
  const suffix = billingYear ? `?billing_year=${billingYear}` : "";
  const response = await request<RoomBillsData>({
    path: `/rooms/${roomId}/bills${suffix}`,
  });
  return response.data;
}

// ---- 跨年欠费合并缴纳 ----

export type SettleRoomArrearsInput = {
  method: PaymentMethod;
  paid_at: string;
  /** 不传表示结清全部欠费；传了不得超过全部欠费总额。 */
  amount?: string;
  /** 与账单顺序一一对应：第 N 张账单用第 N 个凭证。 */
  proof_files?: string[];
  note?: string;
};

export type SettleRoomArrearsLine = {
  bill_id: string;
  billing_period_start: string;
  billing_period_end: string;
  amount_cents: number;
  paid_cents_before: number;
  paid_cents_after: number;
  payment_id: string;
  proof_file_id: string | null;
};

export type SettleRoomArrearsData = {
  batch_id: string;
  room_id: string;
  total_amount: string;
  allocated_amount: string;
  bill_count: number;
  lines: SettleRoomArrearsLine[];
  idempotency_replayed?: boolean;
};

/** 按户号一次性结清全部欠费（可跨年）。 */
export async function settleRoomArrears(
  roomId: string,
  input: SettleRoomArrearsInput,
): Promise<SettleRoomArrearsData> {
  const response = await request<SettleRoomArrearsData>({
    path: `/rooms/${roomId}/actions/settle-arrears`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function listShopBills(
  shopId: string,
  billingYear?: number,
): Promise<ShopBillsData> {
  const suffix = billingYear ? `?billing_year=${billingYear}` : "";
  const response = await request<ShopBillsData>({
    path: `/shops/${encodeURIComponent(shopId)}/bills${suffix}`,
  });
  return response.data;
}



export async function recordShopPayment(
  billId: string,
  input: RecordPaymentInput,
): Promise<{ bill: ShopBillData; payment: PaymentData; idempotency_replayed: boolean }> {
  const response = await request<{
    bill: ShopBillData;
    payment: PaymentData;
    idempotency_replayed: boolean;
  }>({
    path: `/shop-bills/${encodeURIComponent(billId)}/actions/record-payment`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function voidShopBill(
  billId: string,
  input: BillRiskActionInput,
): Promise<ShopBillData> {
  const response = await request<ShopBillData>({
    path: `/shop-bills/${encodeURIComponent(billId)}/actions/void`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function listShopPayments(billId: string): Promise<BillPaymentsData> {
  const response = await request<BillPaymentsData>({
    path: `/shop-bills/${encodeURIComponent(billId)}/payments`,
  });
  return response.data;
}

export async function reverseShopPayment(
  paymentId: string,
  input: ReversePaymentInput,
): Promise<{ bill: ShopBillData; payment: PaymentData; idempotency_replayed: boolean }> {
  const response = await request<{
    bill: ShopBillData;
    payment: PaymentData;
    idempotency_replayed: boolean;
  }>({
    path: `/shop-payments/${encodeURIComponent(paymentId)}/actions/reverse`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function listParkingBills(
  spaceId: string,
  billingYear?: number,
): Promise<ParkingBillsData> {
  const suffix = billingYear ? `?billing_year=${billingYear}` : "";
  const response = await request<ParkingBillsData>({
    path: `/parking-spaces/${encodeURIComponent(spaceId)}/bills${suffix}`,
  });
  return response.data;
}



export async function recordParkingPayment(
  billId: string,
  input: RecordPaymentInput,
): Promise<{ bill: ParkingBillData; payment: PaymentData; idempotency_replayed: boolean }> {
  const response = await request<{
    bill: ParkingBillData;
    payment: PaymentData;
    idempotency_replayed: boolean;
  }>({
    path: `/parking-bills/${encodeURIComponent(billId)}/actions/record-payment`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function voidParkingBill(
  billId: string,
  input: BillRiskActionInput,
): Promise<ParkingBillData> {
  const response = await request<ParkingBillData>({
    path: `/parking-bills/${encodeURIComponent(billId)}/actions/void`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function listParkingPayments(billId: string): Promise<BillPaymentsData> {
  const response = await request<BillPaymentsData>({
    path: `/parking-bills/${encodeURIComponent(billId)}/payments`,
  });
  return response.data;
}

export async function reverseParkingPayment(
  paymentId: string,
  input: ReversePaymentInput,
): Promise<{ bill: ParkingBillData; payment: PaymentData; idempotency_replayed: boolean }> {
  const response = await request<{
    bill: ParkingBillData;
    payment: PaymentData;
    idempotency_replayed: boolean;
  }>({
    path: `/parking-payments/${encodeURIComponent(paymentId)}/actions/reverse`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function getBill(billId: string): Promise<PropertyBillData> {
  const response = await request<PropertyBillData>({ path: `/bills/${billId}` });
  return response.data;
}



export async function recordPayment(
  billId: string,
  input: RecordPaymentInput,
): Promise<PaymentMutationData> {
  const response = await request<PaymentMutationData>({
    path: `/bills/${billId}/actions/record-payment`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function voidBill(
  billId: string,
  input: BillRiskActionInput,
): Promise<PropertyBillData> {
  const response = await request<PropertyBillData>({
    path: `/bills/${billId}/actions/void`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function listPayments(billId: string): Promise<BillPaymentsData> {
  const response = await request<BillPaymentsData>({
    path: `/bills/${billId}/payments`,
  });
  return response.data;
}

export async function reversePayment(
  paymentId: string,
  input: ReversePaymentInput,
): Promise<PaymentMutationData> {
  const response = await request<PaymentMutationData>({
    path: `/payments/${paymentId}/actions/reverse`,
    method: "POST",
    data: input,
  });
  return response.data;
}
