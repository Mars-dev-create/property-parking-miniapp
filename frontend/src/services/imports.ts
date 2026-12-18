import { downloadAndOpenXlsx } from "@/api/download";
import { request } from "@/api/request";
import { upload } from "@/api/upload";

export type ImportErrorData = {
  sheet: string;
  row: number;
  column: string;
  message: string;
};

export type ImportSummary = {
  building_count: number;
  room_count: number;
  person_count: number;
  person_binding_count: number;
  vehicle_count: number;
  vehicle_binding_count: number;
  error_count: number;
};

export type ImportPreflightData = {
  import_id: string;
  status: "preflight_ready" | "invalid";
  original_name: string;
  size_bytes: number;
  expires_at: string;
  summary: ImportSummary;
  errors: ImportErrorData[];
  can_confirm: boolean;
};

export type ImportConfirmData = {
  import_id: string;
  status: "completed";
  summary: ImportSummary;
  imported_at: string;
  idempotency_replayed: boolean;
};

export async function downloadImportTemplate(): Promise<void> {
  await downloadAndOpenXlsx("/imports/template");
}

export async function downloadExplicitImportTemplate(): Promise<void> {
  await downloadAndOpenXlsx("/imports/explicit-template");
}

export async function preflightImport(filePath: string): Promise<ImportPreflightData> {
  const response = await upload<ImportPreflightData>({
    path: "/imports/preflight",
    filePath,
  });
  return response.data;
}

export async function confirmImport(importId: string): Promise<ImportConfirmData> {
  const response = await request<ImportConfirmData>({
    path: `/imports/${importId}/actions/confirm`,
    method: "POST",
  });
  return response.data;
}

export async function downloadImportErrors(importId: string): Promise<void> {
  await downloadAndOpenXlsx(`/imports/${importId}/errors`);
}
