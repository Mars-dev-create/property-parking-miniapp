import {
  downloadFile,
  openCsvDocument,
  openXlsxDocument,
} from "@/api/download";
import { request } from "@/api/request";

export type ExportType =
  | "statistics_workbook"
  | "rooms"
  | "room_utilities"
  | "owners"
  | "residents"
  | "property_arrears"
  | "property_paid"
  | "property_fee_arrears"
  | "property_fee_paid"
  | "shops"
  | "shop_arrears"
  | "shop_paid"
  | "shop_fee_arrears"
  | "shop_fee_paid"
  | "parking_spaces"
  | "vehicles"
  | "annual_parking_fees"
  | "shop_utilities"
  | "parking_utilities";
export type WorkbookSheetType =
  | "rooms"
  | "room_utilities"
  | "owners"
  | "residents"
  | "property_arrears"
  | "property_paid"
  | "shops"
  | "shop_arrears"
  | "shop_paid"
  | "parking_spaces"
  | "vehicles"
  | "annual_parking_fees"
  | "shop_utilities"
  | "parking_utilities";
export type ExportFormat = "csv" | "xlsx";
export type ExportJobStatus =
  | "queued"
  | "running"
  | "succeeded"
  | "failed"
  | "cancelled"
  | "expired";
export type MaskingPolicy = "full" | "masked";

export type ExportFieldData = {
  code: string;
  label: string;
  sensitive: boolean;
};

export type ExportTypeData = {
  export_type: WorkbookSheetType;
  label: string;
  description: string;
  fields: ExportFieldData[];
  available: boolean;
  unavailable_reason: string | null;
};

export type ExportCatalogData = {
  types: ExportTypeData[];
  masking_policy: MaskingPolicy;
  masking_description: string;
};

export type ExportJobData = {
  export_id: string;
  export_type: ExportType;
  output_format: ExportFormat;
  label: string;
  status: ExportJobStatus;
  progress_percent: number;
  filters: Record<string, string | number | string[]>;
  field_codes: string[];
  masking_policy: MaskingPolicy;
  row_count: number | null;
  size_bytes: number | null;
  failure_code: string | null;
  failure_summary: string | null;
  cancel_requested: boolean;
  attempt_count: number;
  version: number;
  created_at: string;
  updated_at: string;
  expires_at: string;
  downloadable: boolean;
  cancellable: boolean;
  retryable: boolean;
};

export type ExportJobListData = {
  items: ExportJobData[];
  next_cursor: string | null;
  has_more: boolean;
};

export type ExportMutationData = {
  job: ExportJobData;
  idempotency_replayed: boolean;
};

export type CreateExportInput = {
  export_type: ExportType;
  export_types?: WorkbookSheetType[];
  output_format: ExportFormat;
  year?: number;
  month?: number;
  building_id?: string;
  parking_ledger_id?: string;
};

export async function getExportCatalog(): Promise<ExportCatalogData> {
  return (await request<ExportCatalogData>({ path: "/exports/catalog" })).data;
}

export async function listExports(
  cursor?: string,
  pageSize = 20,
): Promise<ExportJobListData> {
  const query = [
    cursor ? `cursor=${encodeURIComponent(cursor)}` : "",
    `page_size=${pageSize}`,
  ]
    .filter(Boolean)
    .join("&");
  return (
    await request<ExportJobListData>({
      path: `/exports?${query}`,
    })
  ).data;
}

export async function getExport(exportId: string): Promise<ExportJobData> {
  return (
    await request<ExportJobData>({
      path: `/exports/${encodeURIComponent(exportId)}`,
    })
  ).data;
}

export async function createExport(input: CreateExportInput): Promise<ExportMutationData> {
  return (
    await request<ExportMutationData>({
      path: "/exports",
      method: "POST",
      data: input,
    })
  ).data;
}

export async function cancelExport(job: ExportJobData): Promise<ExportMutationData> {
  return (
    await request<ExportMutationData>({
      path: `/exports/${encodeURIComponent(job.export_id)}/cancel`,
      method: "POST",
      data: { version: job.version, reason: "用户取消导出任务" },
    })
  ).data;
}

export async function retryExport(job: ExportJobData): Promise<ExportMutationData> {
  return (
    await request<ExportMutationData>({
      path: `/exports/${encodeURIComponent(job.export_id)}/retry`,
      method: "POST",
      data: { version: job.version, reason: "用户确认重新生成导出文件" },
    })
  ).data;
}

export async function downloadExport(job: ExportJobData): Promise<void> {
  const grant = (
    await request<{
      export_id: string;
      token: string;
      expires_at: string;
      header_name: "X-Export-Download-Token";
    }>({
      path: `/exports/${encodeURIComponent(job.export_id)}/download-grant`,
      method: "POST",
    })
  ).data;
  const filePath = await downloadFile({
    path: `/exports/${encodeURIComponent(job.export_id)}/content`,
    header: { [grant.header_name]: grant.token },
  });
  if (job.output_format === "xlsx") {
    await openXlsxDocument(filePath);
    return;
  }
  await openCsvDocument(filePath);
}
