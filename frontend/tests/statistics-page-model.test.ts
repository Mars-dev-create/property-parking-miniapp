import { describe, expect, it } from "vitest";

import {
  buildPaymentArrearsRoomGroups,
  buildResidenceRemarkSearchItems,
  buildStatisticsDonutSegments,
  buildStatisticsDonutSegmentsFromValues,
  buildStatisticsPaymentAnalysis,
  buildStatisticsAssetTrendChart,
  countArrearsMonths,
  defaultPaymentArrearsExpandedKey,
  formatPaymentArrearsRoomLabel,
  normalizeResidenceRemarkKeyword,
  resolveStatisticsLoadContext,
  resolveStatisticsRoomFeatureCode,
  STATISTICS_ROOM_FEATURE_CHIPS,
  statisticsAssetTrendPresentation,
  statisticsRelativeBarPercent,
  statisticsLifecycleEffects,
  statisticsRoomFeaturePageTitle,
  statisticsRoomFeatureValueLabel,
} from "@/pages/statistics/model";

describe("statistics page load context", () => {
  it("returns the server business year when the protected scope is ready", () => {
    expect(resolveStatisticsLoadContext(2026)).toEqual({
      ready: true,
      businessYear: 2026,
    });
  });

  it("returns a recoverable error instead of an infinite loading state", () => {
    expect(resolveStatisticsLoadContext(null)).toEqual({
      ready: false,
      errorMessage: "当前小区业务年度尚未就绪，请重新加载或重新选择小区",
    });
  });

  it("keeps the latest Dashboard request alive while a tab page is hidden", () => {
    expect(statisticsLifecycleEffects("hide")).toEqual({
      cancelRequest: false,
      stopPolling: true,
    });
    expect(statisticsLifecycleEffects("unload")).toEqual({
      cancelRequest: true,
      stopPolling: true,
    });
  });
});

describe("statistics donut segments", () => {
  it("normalizes rounded service ratios into one complete ring", () => {
    const segments = buildStatisticsDonutSegments([
      { status: "unbilled", ratioBasisPoints: 2_500 },
      { status: "due", ratioBasisPoints: 2_500 },
      { status: "partial", ratioBasisPoints: 2_500 },
      { status: "overdue", ratioBasisPoints: 2_499 },
      { status: "paid", ratioBasisPoints: 0 },
    ]);

    expect(segments[0]).toEqual({
      status: "unbilled",
      startBasisPoints: 0,
      endBasisPoints: expect.closeTo(2_500.25, 2),
    });
    expect(segments[3]?.endBasisPoints).toBe(10_000);
    expect(segments[4]).toEqual({
      status: "paid",
      startBasisPoints: 10_000,
      endBasisPoints: 10_000,
    });
  });

  it("returns an empty ring when every category is zero or unavailable", () => {
    expect(
      buildStatisticsDonutSegments([
        { status: "unbilled", ratioBasisPoints: null },
        { status: "due", ratioBasisPoints: 0 },
      ]),
    ).toEqual([
      { status: "unbilled", startBasisPoints: 0, endBasisPoints: 0 },
      { status: "due", startBasisPoints: 0, endBasisPoints: 0 },
    ]);
  });

  it("builds a complete composition ring from exact money values", () => {
    const segments = buildStatisticsDonutSegmentsFromValues([
      { status: "property", value: 220_000 },
      { status: "shop", value: 90_000 },
      { status: "parking", value: 50_000 },
      { status: "utility", value: 20_000 },
    ]);

    expect(segments[0]?.endBasisPoints).toBeCloseTo(5_789.47, 2);
    expect(segments[3]?.endBasisPoints).toBe(10_000);
  });

  it("keeps value-based empty rings neutral", () => {
    expect(
      buildStatisticsDonutSegmentsFromValues([
        { status: "collected", value: null },
        { status: "uncollected", value: 0 },
      ]),
    ).toEqual([
      { status: "collected", startBasisPoints: 0, endBasisPoints: 0 },
      { status: "uncollected", startBasisPoints: 0, endBasisPoints: 0 },
    ]);
  });
});

describe("statistics payment analysis households", () => {
  it("mirrors the property-fee card when nothing is billed", () => {
    const analysis = buildStatisticsPaymentAnalysis({
      billedHouseholds: 0,
      paidHouseholds: 0,
      unpaidHouseholds: 0,
      overdueHouseholds: 0,
    });

    expect(analysis).toEqual({
      totalHouseholds: 0,
      paidHouseholds: 0,
      unpaidHouseholds: 0,
      overdueHouseholds: 0,
      normalHouseholds: 0,
    });
  });

  it("uses billed households as the donut total instead of structure rooms", () => {
    const analysis = buildStatisticsPaymentAnalysis({
      billedHouseholds: 144,
      paidHouseholds: 106,
      unpaidHouseholds: 38,
      overdueHouseholds: 6,
    });

    expect(analysis).toEqual({
      totalHouseholds: 144,
      paidHouseholds: 106,
      unpaidHouseholds: 38,
      overdueHouseholds: 6,
      normalHouseholds: 32,
    });
    expect(analysis.paidHouseholds + analysis.overdueHouseholds + analysis.normalHouseholds).toBe(
      analysis.totalHouseholds,
    );
  });
});

describe("statistics payment arrears room groups", () => {
  const today = new Date(2026, 8, 13);

  it("counts overdue months from the due date without inventing extra buckets", () => {
    expect(countArrearsMonths("2026-09-20", today)).toBe(1);
    expect(countArrearsMonths("2026-09-01", today)).toBe(1);
    expect(countArrearsMonths("2026-07-01", today)).toBe(2);
    expect(countArrearsMonths("not-a-date", today)).toBe(1);
  });

  it("shows building and room as the compact row label", () => {
    expect(
      formatPaymentArrearsRoomLabel({
        room_id: "room-1",
        building_name: "1栋",
        unit_name: "1单元",
        room_name: "101",
        due_date: "2026-09-01",
        status: "unpaid",
      }),
    ).toBe("1栋 · 101");
    expect(
      formatPaymentArrearsRoomLabel({
        room_id: "room-2",
        building_name: "",
        unit_name: "1单元",
        room_name: "11-03",
        due_date: "2026-09-01",
        status: "unpaid",
      }),
    ).toBe("11-03");
  });

  it("groups unique rooms by unpaid and overdue, keeping the longer overdue span", () => {
    const groups = buildPaymentArrearsRoomGroups(
      [
        {
          room_id: "room-unpaid",
          building_name: "1栋",
          unit_name: "1单元",
          room_name: "101",
          due_date: "2026-09-20",
          status: "unpaid",
        },
        {
          room_id: "room-overdue",
          building_name: "1栋",
          unit_name: "1单元",
          room_name: "202",
          due_date: "2026-08-01",
          status: "unpaid",
        },
        {
          room_id: "room-overdue",
          building_name: "1栋",
          unit_name: "1单元",
          room_name: "202",
          due_date: "2026-07-01",
          status: "overdue",
        },
      ],
      today,
    );

    expect(groups.map((group) => group.key)).toEqual(["unpaid", "overdue"]);
    expect(groups[0]).toMatchObject({
      title: "未缴 · 房号列表",
      count: 1,
      rooms: [{ roomId: "room-unpaid", roomLabel: "1栋 · 101", overdueMonths: 1, status: "unpaid" }],
    });
    expect(groups[1]).toMatchObject({
      title: "逾期 · 房号列表",
      count: 1,
      rooms: [{ roomId: "room-overdue", roomLabel: "1栋 · 202", overdueMonths: 2, status: "overdue" }],
    });
    expect(defaultPaymentArrearsExpandedKey(groups)).toBe("unpaid");
    expect(defaultPaymentArrearsExpandedKey(groups.slice(1))).toBe("overdue");
    expect(defaultPaymentArrearsExpandedKey([])).toBeNull();
  });
});

describe("statistics relative comparison bars", () => {
  it("normalizes visible feature counts against the current maximum", () => {
    expect(statisticsRelativeBarPercent(1, 4)).toBe(25);
    expect(statisticsRelativeBarPercent(4, 4)).toBe(100);
  });

  it("returns zero for unavailable, zero, or invalid scales", () => {
    expect(statisticsRelativeBarPercent(null, 4)).toBe(0);
    expect(statisticsRelativeBarPercent(0, 4)).toBe(0);
    expect(statisticsRelativeBarPercent(3, 0)).toBe(0);
  });
});

describe("statistics asset trend presentation", () => {
  it("uses a chart only after four valid monthly ratios", () => {
    const points = [
      ["2026-01-01", 4_000],
      ["2026-02-01", 5_000],
      ["2026-03-01", null],
      ["2026-04-01", 6_000],
      ["2026-05-01", 7_000],
    ].map(([snapshotMonth, ratio]) => ({
      snapshotMonth: String(snapshotMonth),
      primaryRatioBasisPoints: ratio as number | null,
    }));

    expect(statisticsAssetTrendPresentation(points.slice(0, 4))).toBe("list");
    expect(statisticsAssetTrendPresentation(points)).toBe("chart");
    expect(statisticsAssetTrendPresentation([])).toBe("empty");
  });

  it("keeps missing months as explicit chart breaks", () => {
    const chart = buildStatisticsAssetTrendChart([
      {
        snapshotMonth: "2026-01-01",
        primaryRatioBasisPoints: 4_000,
        secondaryRatioBasisPoints: 2_000,
      },
      {
        snapshotMonth: "2026-02-01",
        primaryRatioBasisPoints: 5_000,
        secondaryRatioBasisPoints: 3_000,
      },
      {
        snapshotMonth: "2026-04-01",
        primaryRatioBasisPoints: 6_000,
        secondaryRatioBasisPoints: 4_000,
      },
    ]);

    expect(chart[0]).toMatchObject({
      label: "2026年1月",
      shortLabel: "1月",
      primaryTopPercent: 60,
      secondaryTopPercent: 80,
      missingMonthsAfter: 0,
    });
    expect(chart[0]?.primaryConnector).toEqual({
      horizontalTopPercent: 60,
      verticalTopPercent: 50,
      verticalHeightPercent: 10,
    });
    expect(chart[1]?.missingMonthsAfter).toBe(1);
    expect(chart[1]?.primaryConnector).toBeNull();
    expect(chart[1]?.secondaryConnector).toBeNull();
  });
});

describe("statistics room feature chips", () => {
  it("keeps the eight household-sheet tags in sheet order", () => {
    expect(STATISTICS_ROOM_FEATURE_CHIPS.map((item) => item.code)).toEqual([
      "elderly",
      "child",
      "pet",
      "disabled",
      "party_member",
      "low_income_household",
      "for_sale",
      "vehicle",
    ]);
    expect(STATISTICS_ROOM_FEATURE_CHIPS.map((item) => item.label)).toEqual([
      "老人",
      "小孩",
      "宠物",
      "残障",
      "党员",
      "低保",
      "在售",
      "车辆",
    ]);
  });

  it("falls back cat, dog, other, missing and unknown codes to pet", () => {
    expect(resolveStatisticsRoomFeatureCode("elderly")).toBe("elderly");
    expect(resolveStatisticsRoomFeatureCode("party_member")).toBe("party_member");
    expect(resolveStatisticsRoomFeatureCode("low_income_household")).toBe("low_income_household");
    expect(resolveStatisticsRoomFeatureCode("pet_cat")).toBe("pet");
    expect(resolveStatisticsRoomFeatureCode("pet_dog")).toBe("pet");
    expect(resolveStatisticsRoomFeatureCode("pet_other")).toBe("pet");
    expect(resolveStatisticsRoomFeatureCode("")).toBe("pet");
    expect(resolveStatisticsRoomFeatureCode(undefined)).toBe("pet");
    expect(resolveStatisticsRoomFeatureCode("unknown")).toBe("pet");
  });

  it("titles the page with the short chip label instead of the catalog long name", () => {
    expect(statisticsRoomFeaturePageTitle("pet")).toBe("宠物户号");
    expect(statisticsRoomFeaturePageTitle("child")).toBe("小孩户号");
    expect(statisticsRoomFeaturePageTitle("disabled")).toBe("残障户号");
    expect(statisticsRoomFeaturePageTitle("low_income_household")).toBe("低保户号");
    expect(statisticsRoomFeaturePageTitle("party_member")).toBe("党员户号");
  });

  it("always shows confirmed for pet and keeps quantity labels for other chips", () => {
    expect(statisticsRoomFeatureValueLabel({
      chipCode: "pet",
      valueKind: "flag",
      quantity: null,
      flagValue: true,
    })).toBe("已确认");
    expect(statisticsRoomFeatureValueLabel({
      chipCode: "pet",
      valueKind: "quantity",
      quantity: 2,
      flagValue: null,
      unit: "只",
    })).toBe("已确认");
    expect(statisticsRoomFeatureValueLabel({
      chipCode: "elderly",
      valueKind: "quantity",
      quantity: 2,
      flagValue: null,
      unit: "人",
    })).toBe("2人");
    expect(statisticsRoomFeatureValueLabel({
      chipCode: "for_sale",
      valueKind: "flag",
      quantity: null,
      flagValue: true,
    })).toBe("已确认");
  });
});

describe("residence remark search", () => {
  it("trims the homepage remark keyword", () => {
    expect(normalizeResidenceRemarkKeyword("  重点关注  ")).toBe("重点关注");
    expect(normalizeResidenceRemarkKeyword("   ")).toBe("");
  });

  it("renders room label and joined plaintext tags for remark search rows", () => {
    expect(
      buildResidenceRemarkSearchItems([
        {
          building_name: "1 栋",
          unit_name: "1单元",
          floor_no: 1,
          room_no: "101",
          display_name: "1-1-101",
          room_tags: ["老人", "重点关注"],
        },
      ]),
    ).toEqual([
      {
        key: "1 栋-1单元-1-101",
        roomLabel: "1 栋 · 1-1-101",
        remark: "老人、重点关注",
      },
    ]);
  });
});
