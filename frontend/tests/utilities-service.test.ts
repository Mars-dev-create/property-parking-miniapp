import { beforeEach, describe, expect, it, vi } from "vitest";
import { request } from "@/api/request";
import {
  createRoomUtilityMeter,
  createRoomUtilityRecord,
  createUnitUtilityRecords,
  previewUnitUtilityRecords,
  setUtilityMeterKind,
  voidUtilityRecord,
  correctUtilityRecord,
} from "@/services/utilities";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

describe("utilities service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({ data: {}, meta: { request_id: "test" } });
  });

  it("previews and creates issued utility records directly", async () => {
    const scope = {
      utility_type: "water" as const,
      billing_year: 2026,
      billing_month: 8,
      unit_price: "3.5000",
      due_date: "2026-08-31",
    };
    await previewUnitUtilityRecords("unit/1", scope);
    await createUnitUtilityRecords("unit/1", {
      ...scope,
      preview_token: "a".repeat(64),
      entries: [{ room_id: "room-1", current_reading: "120.000" }],
    });
    expect(request).toHaveBeenNthCalledWith(1, expect.objectContaining({
      path: "/units/unit%2F1/utility-records/actions/batch-preview",
    }));
    expect(request).toHaveBeenNthCalledWith(2, expect.objectContaining({
      path: "/units/unit%2F1/utility-records/actions/batch-create",
    }));
  });

  it("supports direct room creation and only void/correct actions", async () => {
    await createRoomUtilityMeter("room-1", {
      utility_type: "water",
      meter_kind: "property",
      initial_reading: "0.000",
    });
    await createRoomUtilityRecord("room-1", {
      utility_type: "water",
      billing_year: 2026,
      billing_month: 8,
      current_reading: "112.345",
      unit_price: "3.5000",
      due_date: "2026-08-31",
    });
    await voidUtilityRecord("record-1", { version: 1, reason: "录入错误" });
    await correctUtilityRecord("record-1", {
      version: 2,
      reason: "更正读数",
      current_reading: "113.000",
      unit_price: "3.5000",
      due_date: "2026-08-31",
    });
    expect(request).toHaveBeenNthCalledWith(1, {
      path: "/rooms/room-1/utility-meters",
      method: "POST",
      data: {
        utility_type: "water",
        meter_kind: "property",
        initial_reading: "0.000",
      },
    });
    expect(request).toHaveBeenNthCalledWith(3, expect.objectContaining({
      path: "/utility-records/record-1/actions/void",
    }));
    expect(request).toHaveBeenNthCalledWith(4, expect.objectContaining({
      path: "/utility-records/record-1/actions/correct",
    }));
  });

  it("sets the active meter kind without replacing the meter", async () => {
    await setUtilityMeterKind("meter-1", { version: 3, meter_kind: "fixed" });
    expect(request).toHaveBeenCalledWith({
      path: "/utility-meters/meter-1/actions/set-kind",
      method: "POST",
      data: { version: 3, meter_kind: "fixed" },
    });
  });
});
