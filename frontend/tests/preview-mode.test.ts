import { describe, expect, it } from "vitest";

import {
  getPreviewBuildingList,
  getPreviewParkingLedgerList,
  getPreviewShopList,
  getPreviewStatisticsArrears,
  getPreviewStatisticsDashboard,
  getPreviewStatisticsFilterOptions,
  shouldUsePreviewData,
} from "../src/preview/demo-data";

describe("H5 preview mode", () => {
  it("uses local preview data only for an unauthenticated preview session", () => {
    expect(
      shouldUsePreviewData({ developmentPreview: true, authenticated: false }),
    ).toBe(true);
    expect(
      shouldUsePreviewData({ developmentPreview: true, authenticated: true }),
    ).toBe(false);
    expect(
      shouldUsePreviewData({ developmentPreview: false, authenticated: false }),
    ).toBe(false);
  });

  it("provides deterministic read-only building demo data", () => {
    const result = getPreviewBuildingList();

    expect(result.items.length).toBeGreaterThan(0);
    expect(result.items[0]).toMatchObject({
      name: "1 栋",
      status: "active",
    });
    expect(result.has_more).toBe(false);
    expect(result.next_cursor).toBeNull();
  });

  it("provides deterministic shop and parking demo data", () => {
    const shops = getPreviewShopList();
    const parking = getPreviewParkingLedgerList();

    expect(shops.items.length).toBeGreaterThan(0);
    expect(shops.items[0]).toMatchObject({
      shop_no: "A101",
      status: "active",
    });
    expect(parking.items.length).toBeGreaterThan(0);
    expect(parking.items[0]).toMatchObject({
      name: "地下车库一期",
      status: "active",
    });
    expect(shops.has_more).toBe(false);
    expect(parking.has_more).toBe(false);
    expect(getPreviewShopList({ keyword: "b203" }).items.map((item) => item.shop_no)).toEqual(["B203"]);
    expect(getPreviewShopList({ keyword: "missing" }).items).toEqual([]);
  });

  it("provides a complete statistics dashboard for preview rendering", () => {
    const dashboard = getPreviewStatisticsDashboard(2026);

    expect(dashboard.filters.year).toBe(2026);
    expect(dashboard.summary.metrics.length).toBeGreaterThan(0);
    expect(dashboard.payment_status.items.length).toBe(5);
    expect(dashboard.fee_trends.series.length).toBeGreaterThan(0);
    expect(dashboard.asset_trends.series.length).toBeGreaterThan(0);
  });

  it("provides compact unpaid and overdue rooms for the homepage list", () => {
    const arrears = getPreviewStatisticsArrears(2026);
    expect(arrears.items.map((item) => item.status)).toEqual([
      "unpaid",
      "unpaid",
      "overdue",
      "overdue",
    ]);
    expect(arrears.items.map((item) => item.room_name)).toEqual(["101", "102", "201", "301"]);
  });

  it("provides stable filter options for preview module pages", () => {
    const options = getPreviewStatisticsFilterOptions(2026);
    expect(options.years).toEqual([2026]);
    expect(options.buildings.length).toBe(3);
    expect(options.parking_ledgers.length).toBe(2);
    expect(options.data_types).toContain("utilities");
  });
});
