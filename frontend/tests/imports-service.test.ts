import { beforeEach, describe, expect, it, vi } from "vitest";

import { downloadAndOpenXlsx } from "@/api/download";
import { request } from "@/api/request";
import { upload } from "@/api/upload";
import {
  confirmImport,
  downloadImportErrors,
  downloadImportTemplate,
  preflightImport,
} from "@/services/imports";

vi.mock("@/api/download", () => ({ downloadAndOpenXlsx: vi.fn() }));
vi.mock("@/api/request", () => ({ request: vi.fn() }));
vi.mock("@/api/upload", () => ({ upload: vi.fn() }));

describe("import service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(downloadAndOpenXlsx).mockResolvedValue();
    vi.mocked(upload).mockResolvedValue({
      data: {
        import_id: "import-1",
        status: "preflight_ready",
        original_name: "data.xlsx",
        size_bytes: 100,
        expires_at: "2026-08-13T00:00:00Z",
        summary: {
          building_count: 1,
          room_count: 4,
          person_count: 1,
          person_binding_count: 1,
          vehicle_count: 1,
          vehicle_binding_count: 1,
          error_count: 0,
        },
        errors: [],
        can_confirm: true,
      },
      meta: { request_id: "preflight-1" },
    });
    vi.mocked(request).mockResolvedValue({
      data: {
        import_id: "import-1",
        status: "completed",
        imported_at: "2026-08-12T00:00:00Z",
        idempotency_replayed: false,
        summary: {
          building_count: 1,
          room_count: 4,
          person_count: 1,
          person_binding_count: 1,
          vehicle_count: 1,
          vehicle_binding_count: 1,
          error_count: 0,
        },
      },
      meta: { request_id: "confirm-1" },
    });
  });

  it("downloads the official template and scoped error report", async () => {
    await downloadImportTemplate();
    await downloadImportErrors("import-1");

    expect(downloadAndOpenXlsx).toHaveBeenNthCalledWith(1, "/imports/template");
    expect(downloadAndOpenXlsx).toHaveBeenNthCalledWith(
      2,
      "/imports/import-1/errors",
    );
  });

  it("uploads for preflight and confirms through the governed action", async () => {
    await preflightImport("/tmp/data.xlsx");
    await confirmImport("import-1");

    expect(upload).toHaveBeenCalledWith({
      path: "/imports/preflight",
      filePath: "/tmp/data.xlsx",
    });
    expect(request).toHaveBeenCalledWith({
      path: "/imports/import-1/actions/confirm",
      method: "POST",
    });
  });
});
