import { beforeEach, describe, expect, it, vi } from "vitest";

import { request, requestCancelable } from "@/api/request";
import {
  createStatisticsExport,
  getStatisticsDashboard,
  listStatisticsRoomFeatureRooms,
  statisticsApi,
} from "@/services/statistics";

vi.mock("@/api/request", () => ({ request: vi.fn(), requestCancelable: vi.fn() }));

describe("statistics service", () => {
  const abort = vi.fn();

  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(requestCancelable).mockReturnValue({
      promise: Promise.resolve({
        data: { filters: { year: 2026 } },
        meta: { request_id: "statistics-service-test" },
      }),
      abort,
    });
  });

  it("loads the archived dashboard contract with scoped filters", async () => {
    const operation = getStatisticsDashboard({
      year: 2026,
      month: 8,
      building_id: "building id",
      data_type: "shop",
    });

    await expect(operation.promise).resolves.toEqual({
      filters: { year: 2026 },
    });
    expect(requestCancelable).toHaveBeenCalledWith({
      path: "/statistics/dashboard?year=2026&month=8&data_type=shop&building_id=building%20id",
    });
    operation.abort();
    expect(abort).toHaveBeenCalledTimes(1);
  });

  it("omits progressive filters for the all-scope defaults", async () => {
    await getStatisticsDashboard({ year: 2026, data_type: "all" }).promise;
    expect(requestCancelable).toHaveBeenCalledWith({
      path: "/statistics/dashboard?year=2026&data_type=all",
    });
  });

  it("keeps the selected month on fee and utility detail requests", async () => {
    vi.mocked(request).mockResolvedValue({
      data: { items: [], total: 0, page: 2, page_size: 15 },
      meta: { request_id: "statistics-month-detail-test" },
    });

    await statisticsApi.getPropertyFeeDetails(2026, 8, 2, 15, { buildingId: "building id" });
    await statisticsApi.getShopFeeDetails(2026, 8, 2, 15, { buildingId: "building id" });
    await statisticsApi.getUtilityDetails(2026, 8, 2, 15, {
      buildingId: "building id",
      parkingLedgerId: "parking ledger",
    });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/statistics/property-fee-details?year=2026&month=8&page=2&page_size=15&building_id=building%20id" },
      { path: "/statistics/shop-fee-details?year=2026&month=8&page=2&page_size=15&building_id=building%20id" },
      { path: "/statistics/utility-details?year=2026&month=8&page=2&page_size=15&building_id=building%20id&parking_ledger_id=parking%20ledger" },
    ]);
  });

  it("keeps the selected month and building on arrears requests", async () => {
    vi.mocked(request).mockResolvedValue({
      data: { year: 2026, summary: { households: 0, amount: "0.00" }, items: [], total: 0, page: 1, page_size: 20 },
      meta: { request_id: "statistics-arrears-scope-test" },
    });

    await statisticsApi.getArrears(2026, 1, 20, { buildingId: "building id", month: 9 });

    expect(request).toHaveBeenCalledWith({
      path: "/statistics/arrears?year=2026&page=1&page_size=20&month=9&building_id=building%20id",
    });
  });

  it("passes the selected month to a detail export task", async () => {
    vi.mocked(request).mockResolvedValue({
      data: { job: { export_id: "export-id" }, idempotency_replayed: false },
      meta: { request_id: "statistics-month-export-test" },
    });

    await createStatisticsExport(
      "property_fee_arrears",
      { buildingId: "building-id" },
      2026,
      8,
    );

    expect(request).toHaveBeenCalledWith({
      path: "/exports",
      method: "POST",
      data: {
        export_type: "property_fee_arrears",
        output_format: "xlsx",
        year: 2026,
        month: 8,
        building_id: "building-id",
      },
    });
  });

  it("loads a cursor-paginated room feature drill-down without sensitive notes", async () => {
    const data = {
      feature_code: "elderly" as const,
      feature_label: "老人",
      value_kind: "quantity" as const,
      unit: "人",
      definition: "当前实际居住人员中年龄 60 岁及以上的人数。",
      items: [],
      next_cursor: null,
      has_more: false,
    };
    vi.mocked(request).mockResolvedValue({
      data,
      meta: { request_id: "statistics-room-feature-test" },
    });

    await expect(
      listStatisticsRoomFeatureRooms({
        feature_code: "elderly",
        building_id: "building id",
        cursor: "next page",
        page_size: 20,
      }),
    ).resolves.toEqual(data);
    expect(request).toHaveBeenCalledWith({
      path: "/statistics/room-features/elderly/rooms?building_id=building%20id&cursor=next%20page&page_size=20",
    });
  });

  it("passes the remark keyword and building on room-details search", async () => {
    vi.mocked(request).mockResolvedValue({
      data: { items: [], total: 0, page: 1, page_size: 20 },
      meta: { request_id: "statistics-room-details-keyword-test" },
    });

    await statisticsApi.getRoomDetails(1, 20, {
      buildingId: "building id",
      keyword: "重点关注",
    });

    expect(request).toHaveBeenCalledWith({
      path: "/statistics/room-details?page=1&page_size=20&building_id=building%20id&keyword=%E9%87%8D%E7%82%B9%E5%85%B3%E6%B3%A8",
    });
  });
});
