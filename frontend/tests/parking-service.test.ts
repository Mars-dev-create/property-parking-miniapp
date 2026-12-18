import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import { upload } from "@/api/upload";
import {
  bindParkingSubject,
  bindParkingVehicle,
  createParkingLedger,
  deleteParkingLedger,
  getParkingLedger,
  getParkingLayout,
  getParkingSpace,
  listParkingLedgers,
  listParkingSubjects,
  listParkingVehicles,
  parkingFileContentPath,
  previewParkingLedger,
  regenerateParkingLedger,
  unbindParkingFile,
  unbindParkingSubject,
  unbindParkingVehicle,
  updateParkingLedger,
  updateParkingSpace,
  uploadParkingFile,
} from "@/services/parking";

vi.mock("@/api/request", () => ({ request: vi.fn() }));
vi.mock("@/api/upload", () => ({ upload: vi.fn() }));

describe("parking service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({
      data: {},
      meta: { request_id: "parking-service-test" },
    });
    vi.mocked(upload).mockResolvedValue({
      data: {},
      meta: { request_id: "parking-upload-test" },
    });
  });

  it("uses ledger list and final preview contracts", async () => {
    const input = {
      ledger_name: "地下车库一期",
      generation_mode: "rules" as const,
      rules: {
        defaults: {
          space_type: "normal" as const,
          charging_enabled: false,
          mechanical_level: null,
        },
        segments: [
          {
            floor_label: "B1",
            zone_name: "A区",
            count: 20,
            number_prefix: "A-",
            start_number: 1,
            number_width: 3,
          },
        ],
        floor_overrides: [],
        zone_overrides: [],
        intersection_overrides: [],
      },
    };

    await listParkingLedgers();
    await previewParkingLedger(input);
    await createParkingLedger({ ...input, preview_fingerprint: "a".repeat(64) });
    await getParkingLedger("ledger id");
    await updateParkingLedger("ledger id", { name: "更新车库", version: 2 });
    await regenerateParkingLedger("ledger id", {
      ...input,
      preview_fingerprint: "b".repeat(64),
      version: 2,
    });
    await deleteParkingLedger("ledger id", { version: 3, reason: "删除未使用车库" });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/parking-ledgers?page_size=20" },
      {
        path: "/parking-ledgers/actions/preview",
        method: "POST",
        data: input,
      },
      {
        path: "/parking-ledgers",
        method: "POST",
        data: { ...input, preview_fingerprint: "a".repeat(64) },
      },
      { path: "/parking-ledgers/ledger%20id" },
      {
        path: "/parking-ledgers/ledger%20id",
        method: "PATCH",
        data: { name: "更新车库", version: 2 },
      },
      {
        path: "/parking-ledgers/ledger%20id/actions/regenerate",
        method: "POST",
        data: {
          ...input,
          preview_fingerprint: "b".repeat(64),
          version: 2,
        },
      },
      {
        path: "/parking-ledgers/ledger%20id",
        method: "DELETE",
        data: { version: 3, reason: "删除未使用车库" },
      },
    ]);
  });

  it("uses layout, space, relationship and attachment contracts", async () => {
    await getParkingLayout("ledger id", {
      cursor: "next cursor",
      search: "B2 A区",
      occupancy: "occupied",
      fee_status: "arrears",
    });
    await getParkingSpace("ledger id", "space id");
    await getParkingSpace("ledger id", "space id", true);
    await updateParkingSpace("ledger id", "space id", {
      version: 2,
      charging_enabled: true,
    });
    await listParkingSubjects("ledger id", "space id", true);
    await bindParkingSubject("ledger id", "space id", {
      subject_id: "subject id",
      relation_type: "owner",
      is_primary: true,
      source: "manual",
    });
    await unbindParkingSubject("ledger id", "space id", "subject binding", {
      version: 1,
      reason: "关系结束",
    });
    await listParkingVehicles("ledger id", "space id");
    await bindParkingVehicle("ledger id", "space id", {
      vehicle_id: "vehicle id",
      relation_type: "resident",
      is_primary: true,
      source: "manual",
    });
    await unbindParkingVehicle("ledger id", "space id", "vehicle binding", {
      version: 1,
      reason: "车辆迁出",
    });
    await uploadParkingFile("ledger id", "space id", "/tmp/parking.png");
    await unbindParkingFile("ledger id", "space id", "file binding", {
      version: 1,
      reason: "附件失效",
    });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      {
        path:
          "/parking-ledgers/ledger%20id/layout?cursor=next%20cursor&page_size=50&search=B2%20A%E5%8C%BA&occupancy=occupied&fee_status=arrears",
      },
      { path: "/parking-ledgers/ledger%20id/spaces/space%20id" },
      { path: "/parking-ledgers/ledger%20id/spaces/space%20id?include_sensitive=true" },
      {
        path: "/parking-ledgers/ledger%20id/spaces/space%20id",
        method: "PATCH",
        data: { version: 2, charging_enabled: true },
      },
      { path: "/parking-ledgers/ledger%20id/spaces/space%20id/subjects?include_sensitive=true" },
      {
        path: "/parking-ledgers/ledger%20id/spaces/space%20id/subjects",
        method: "POST",
        data: {
          subject_id: "subject id",
          relation_type: "owner",
          is_primary: true,
          source: "manual",
        },
      },
      {
        path: "/parking-ledgers/ledger%20id/spaces/space%20id/subjects/subject%20binding",
        method: "DELETE",
        data: { version: 1, reason: "关系结束" },
      },
      { path: "/parking-ledgers/ledger%20id/spaces/space%20id/vehicles" },
      {
        path: "/parking-ledgers/ledger%20id/spaces/space%20id/vehicles",
        method: "POST",
        data: {
          vehicle_id: "vehicle id",
          relation_type: "resident",
          is_primary: true,
          source: "manual",
        },
      },
      {
        path: "/parking-ledgers/ledger%20id/spaces/space%20id/vehicles/vehicle%20binding",
        method: "DELETE",
        data: { version: 1, reason: "车辆迁出" },
      },
      {
        path: "/parking-ledgers/ledger%20id/spaces/space%20id/files/file%20binding",
        method: "DELETE",
        data: { version: 1, reason: "附件失效" },
      },
    ]);
    expect(upload).toHaveBeenCalledWith({
      path: "/parking-ledgers/ledger%20id/spaces/space%20id/files",
      filePath: "/tmp/parking.png",
    });
    expect(parkingFileContentPath("ledger id", "space id", "file id")).toBe(
      "/parking-ledgers/ledger%20id/spaces/space%20id/files/file%20id/content",
    );
  });
});
