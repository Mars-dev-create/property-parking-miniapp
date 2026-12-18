import { describe, expect, it } from "vitest";

import {
  latestIssuedMeterRecord,
  meterReadingMetaText,
  meterReadingText,
  utilityUnitLabel,
} from "@/domain/utilities/readings";

const electricityMeter = {
  meter_id: "meter-e",
  utility_type: "electricity" as const,
  meter_number: "E-20",
  initial_reading: "12.000",
};

const waterMeter = {
  meter_id: "meter-w",
  utility_type: "water" as const,
  meter_number: "123",
  initial_reading: "12.000",
};

function record(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    meter_id: "meter-e",
    utility_type: "electricity" as const,
    billing_year: 2026,
    billing_month: 10,
    current_reading: "24.000",
    reading_status: "issued",
    ...overrides,
  };
}

describe("表计读数口径", () => {
  it("单位按水电区分", () => {
    expect(utilityUnitLabel("water")).toBe("吨");
    expect(utilityUnitLabel("electricity")).toBe("度");
  });

  it("只认已生效账单，已作废和已更正都不算当前读数", () => {
    const records = [
      record({ current_reading: "25.000", reading_status: "void" }),
      record({ current_reading: "24.000", reading_status: "corrected" }),
      record({ current_reading: "23.000", reading_status: "issued" }),
    ];
    expect(latestIssuedMeterRecord(records, electricityMeter)?.current_reading).toBe("23.000");
  });

  it("取账期最新的已生效账单，而不是版本最新的记录", () => {
    const records = [
      record({ billing_year: 2026, billing_month: 9, current_reading: "20.000" }),
      record({ billing_year: 2026, billing_month: 11, current_reading: "25.000" }),
      record({ billing_year: 2025, billing_month: 12, current_reading: "9.000" }),
    ];
    expect(latestIssuedMeterRecord(records, electricityMeter)?.current_reading).toBe("25.000");
  });

  it("别的表计或别的能源类型的账单不参与取值", () => {
    const records = [
      record({ meter_id: "meter-other", current_reading: "99.000" }),
      record({ utility_type: "water", current_reading: "88.000" }),
    ];
    expect(latestIssuedMeterRecord(records, electricityMeter)).toBeNull();
  });

  it("有生效账单时显示读数加单位，并给出账期", () => {
    const records = [
      record({
        meter_id: "meter-e",
        billing_year: 2026,
        billing_month: 11,
        current_reading: "25.000",
      }),
    ];
    expect(meterReadingText(electricityMeter, records)).toBe("读数 25.000度");
    expect(meterReadingMetaText(electricityMeter, records)).toBe("表号 E-20 · 2026年11月");
  });

  it("账单作废后不把初始读数当成读数", () => {
    const records = [
      record({
        meter_id: "meter-w",
        utility_type: "water" as const,
        billing_month: 10,
        current_reading: "24.000",
        reading_status: "void",
      }),
    ];
    expect(meterReadingText(waterMeter, records)).toBe("尚未抄表");
    expect(meterReadingMetaText(waterMeter, records)).toBe("表号 123 · 初始读数 12.000吨");
  });

  it("初始读数为 0 或没有表号时只说表号", () => {
    const fresh = { ...waterMeter, meter_id: "meter-new", initial_reading: "0.000" };
    expect(meterReadingMetaText(fresh, [])).toBe("表号 123");
    const noNumber = { ...fresh, meter_number: "  " };
    expect(meterReadingMetaText(noNumber, [])).toBe("表号 未登记");
  });
});
