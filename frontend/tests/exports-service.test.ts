import { beforeEach, describe, expect, it, vi } from "vitest";

import { downloadFile, openCsvDocument, openXlsxDocument } from "@/api/download";
import { request } from "@/api/request";
import {
  cancelExport,
  createExport,
  downloadExport,
  getExport,
  getExportCatalog,
  listExports,
  retryExport,
  type ExportJobData,
} from "@/services/exports";

vi.mock("@/api/request", () => ({ request: vi.fn() }));
vi.mock("@/api/download", () => ({
  downloadFile: vi.fn(),
  openCsvDocument: vi.fn(),
  openXlsxDocument: vi.fn(),
}));

const job: ExportJobData = {
  export_id: "export id",
  export_type: "owners",
  output_format: "csv",
  label: "业主名册",
  status: "failed",
  progress_percent: 0,
  filters: {},
  field_codes: [],
  masking_policy: "full",
  row_count: null,
  size_bytes: null,
  failure_code: "EXPORT_GENERATION_FAILED",
  failure_summary: "导出生成失败",
  cancel_requested: false,
  attempt_count: 1,
  version: 3,
  created_at: "2026-08-14T00:00:00Z",
  updated_at: "2026-08-14T00:00:00Z",
  expires_at: "2026-08-15T00:00:00Z",
  downloadable: false,
  cancellable: false,
  retryable: true,
};

describe("exports service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({
      data: {},
      meta: { request_id: "exports-service-test" },
    });
    vi.mocked(downloadFile).mockResolvedValue("/tmp/export.csv");
    vi.mocked(openCsvDocument).mockResolvedValue();
    vi.mocked(openXlsxDocument).mockResolvedValue();
  });

  it("uses catalog, history and governed mutation contracts", async () => {
    await getExportCatalog();
    await listExports("export-next", 10);
    await getExport("export id");
    await createExport({
      export_type: "property_arrears",
      output_format: "xlsx",
      year: 2026,
      building_id: "b 1",
    });
    await createExport({
      export_type: "statistics_workbook",
      export_types: ["rooms", "room_utilities"],
      output_format: "xlsx",
      year: 2026,
      month: 8,
    });
    await cancelExport({ ...job, status: "queued", cancellable: true });
    await retryExport(job);

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/exports/catalog" },
      { path: "/exports?cursor=export-next&page_size=10" },
      { path: "/exports/export%20id" },
      {
        path: "/exports",
        method: "POST",
        data: {
          export_type: "property_arrears",
          output_format: "xlsx",
          year: 2026,
          building_id: "b 1",
        },
      },
      {
        path: "/exports",
        method: "POST",
        data: {
          export_type: "statistics_workbook",
          export_types: ["rooms", "room_utilities"],
          output_format: "xlsx",
          year: 2026,
          month: 8,
        },
      },
      {
        path: "/exports/export%20id/cancel",
        method: "POST",
        data: { version: 3, reason: "用户取消导出任务" },
      },
      {
        path: "/exports/export%20id/retry",
        method: "POST",
        data: { version: 3, reason: "用户确认重新生成导出文件" },
      },
    ]);
  });

  it("keeps the one-time token in a request header instead of the URL", async () => {
    vi.mocked(request).mockResolvedValueOnce({
      data: {
        export_id: "export id",
        token: "secret-one-time-token",
        expires_at: "2026-08-14T00:05:00Z",
        header_name: "X-Export-Download-Token",
      },
      meta: { request_id: "grant" },
    });

    await downloadExport({ ...job, status: "succeeded", downloadable: true });

    expect(request).toHaveBeenCalledWith({
      path: "/exports/export%20id/download-grant",
      method: "POST",
    });
    expect(downloadFile).toHaveBeenCalledWith({
      path: "/exports/export%20id/content",
      header: { "X-Export-Download-Token": "secret-one-time-token" },
    });
    expect(openCsvDocument).toHaveBeenCalledWith("/tmp/export.csv");
  });

  it("opens XLSX jobs with the workbook viewer", async () => {
    vi.mocked(request).mockResolvedValueOnce({
      data: {
        export_id: "export id",
        token: "secret-one-time-token",
        expires_at: "2026-08-14T00:05:00Z",
        header_name: "X-Export-Download-Token",
      },
      meta: { request_id: "grant" },
    });
    vi.mocked(downloadFile).mockResolvedValue("/tmp/export.xlsx");

    await downloadExport({
      ...job,
      output_format: "xlsx",
      status: "succeeded",
      downloadable: true,
    });

    expect(openXlsxDocument).toHaveBeenCalledWith("/tmp/export.xlsx");
    expect(openCsvDocument).not.toHaveBeenCalled();
  });
});
