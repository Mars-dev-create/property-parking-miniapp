import type { SelectedDocument } from "@/api/files";
import type { ImportSummary } from "@/services/imports";

export const MAX_IMPORT_FILE_BYTES = 5 * 1024 * 1024;

export type SummaryItem = {
  key: keyof ImportSummary;
  label: string;
  value: number;
};

export type WorkbookValidation =
  | { ok: true }
  | { ok: false; message: string };

export function validateImportWorkbook(file: SelectedDocument): WorkbookValidation {
  if (!file.fileName.toLowerCase().endsWith(".xlsx")) {
    return { ok: false, message: "请选择官方模板填写后的 .xlsx 文件" };
  }
  if (file.sizeBytes <= 0) {
    return { ok: false, message: "所选文件为空或无法读取文件大小" };
  }
  if (file.sizeBytes > MAX_IMPORT_FILE_BYTES) {
    return { ok: false, message: "Excel 文件不能超过 5MB" };
  }
  return { ok: true };
}

export function formatFileSize(sizeBytes: number): string {
  if (sizeBytes < 1024) return `${sizeBytes} B`;
  if (sizeBytes < 1024 * 1024) return `${(sizeBytes / 1024).toFixed(1)} KB`;
  return `${(sizeBytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function importSummaryItems(summary: ImportSummary): SummaryItem[] {
  return [
    { key: "building_count", label: "楼栋", value: summary.building_count },
    { key: "room_count", label: "户号", value: summary.room_count },
    { key: "person_count", label: "人员", value: summary.person_count },
    {
      key: "person_binding_count",
      label: "人员关系",
      value: summary.person_binding_count,
    },
    { key: "vehicle_count", label: "车辆", value: summary.vehicle_count },
    {
      key: "vehicle_binding_count",
      label: "车辆关系",
      value: summary.vehicle_binding_count,
    },
  ];
}

export function formatExpiry(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", { hour12: false });
}
