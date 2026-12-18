import { describe, expect, it } from "vitest";

import {
  getStatisticsModuleConfig,
  statisticsArrearsRoute,
  statisticsModuleCardIsLocked,
  statisticsDetailRoute,
  statisticsModuleRoute,
  statisticsRoomFeaturesRoute,
} from "@/pages/statistics/module-model";

describe("statistics overview modules", () => {
  it("maps the four overview KPIs to dedicated module routes", () => {
    expect(statisticsModuleRoute("building_utilities")).toBe("/pages/statistics/building-utilities/index");
    expect(statisticsModuleRoute("property_fee")).toBe("/pages/statistics/property-fee/index");
    expect(statisticsModuleRoute("parking")).toBe("/pages/statistics/parking/index");
    expect(statisticsModuleRoute("shop")).toBe("/pages/statistics/shop/index");
  });

  it("uses short homepage entry labels without changing module page titles", () => {
    expect(getStatisticsModuleConfig("building_utilities").entryLabel).toBe("水电费");
    expect(getStatisticsModuleConfig("property_fee").entryLabel).toBe("物业");
    expect(getStatisticsModuleConfig("parking").entryLabel).toBe("车位");
    expect(getStatisticsModuleConfig("shop").entryLabel).toBe("商铺");
    expect(getStatisticsModuleConfig("building_utilities").title).toBe("楼栋与水电");
    expect(getStatisticsModuleConfig("property_fee").title).toBe("物业费");
    expect(getStatisticsModuleConfig("parking").title).toBe("车位");
    expect(getStatisticsModuleConfig("shop").title).toBe("商铺");
  });

  it("keeps module pages free of helper captions", () => {
    expect(getStatisticsModuleConfig("building_utilities").description).toBe("");
    expect(getStatisticsModuleConfig("property_fee").description).toBe("");
    expect(getStatisticsModuleConfig("parking").description).toBe("");
    expect(getStatisticsModuleConfig("shop").description).toBe("");
  });

  it("keeps the confirmed card groups together", () => {
    expect(getStatisticsModuleConfig("building_utilities").cards.map((card) => card.type)).toEqual([
      "structure",
      "utilities",
    ]);
    expect(getStatisticsModuleConfig("shop").cards.map((card) => card.type)).toEqual([
      "shop",
      "shop_fee",
    ]);
    expect(getStatisticsModuleConfig("property_fee").cards.map((card) => card.type)).toEqual([
      "property_fee",
    ]);
    expect(getStatisticsModuleConfig("parking").cards.map((card) => card.type)).toEqual([
      "parking",
    ]);
  });

  it("marks missing entitlement cards as locked without inventing data", () => {
    expect(statisticsModuleCardIsLocked(null)).toBe(true);
    expect(statisticsModuleCardIsLocked(undefined)).toBe(true);
    expect(statisticsModuleCardIsLocked({ key: "shop" })).toBe(false);
  });

  it("preserves the active filters when opening a detail page", () => {
    expect(statisticsDetailRoute({
      type: "shop_fee",
      year: 2026,
      buildingId: "building id",
      parkingLedgerId: "ledger/id",
    })).toBe("/pages/statistics/detail/index?type=shop_fee&year=2026&building_id=building%20id&parking_ledger_id=ledger%2Fid");
  });

  it("passes year, month and building into the arrears page", () => {
    expect(statisticsArrearsRoute({
      year: 2026,
      month: 9,
      buildingId: "building id",
    })).toBe("/pages/statistics/arrears/index?year=2026&month=9&building_id=building%20id");
    expect(statisticsArrearsRoute({ year: 2026 })).toBe("/pages/statistics/arrears/index?year=2026");
  });

  it("defaults pets and tags to the pet union and encodes the current building", () => {
    expect(statisticsRoomFeaturesRoute()).toBe(
      "/pages/statistics/room-features/index?feature_code=pet",
    );
    expect(statisticsRoomFeaturesRoute({ featureCode: "pet" })).toBe(
      "/pages/statistics/room-features/index?feature_code=pet",
    );
    expect(statisticsRoomFeaturesRoute({
      featureCode: "pet",
      buildingId: "building id",
    })).toBe("/pages/statistics/room-features/index?feature_code=pet&building_id=building%20id");
  });
});
