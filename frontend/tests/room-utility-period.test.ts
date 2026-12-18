import { describe, expect, it } from "vitest";

import {
  chargeFormForKind,
  nextFixedReading,
  planUtilityPeriod,
  readingCharge,
  readingOnTop,
  utilityYearChoices,
} from "@/pages/building-extra/room-utility/period";

const september = {
  record_id: "bill-9",
  billing_year: 2026,
  billing_month: 9,
  previous_reading: "10.000",
  current_reading: "12.000",
  unit_price: "5",
  amount_paid: "0.00",
};

describe("水电费账期", () => {
  it("年份从 2000 覆盖到业务年的下一年", () => {
    expect(utilityYearChoices(2026)).toEqual(
      Array.from({ length: 28 }, (_, index) => 2000 + index),
    );
  });

  it("没有账单时从上期 0 新开任意月份", () => {
    const plan = planUtilityPeriod({
      bills: [],
      year: 2024,
      month: 3,
      initialReading: "0",
      fallbackPrice: "5",
    });
    expect(plan.mode).toBe("create");
    expect(plan.previous).toBe("0");
    expect(plan.notice).toContain("不和以前的读数比较");
  });

  it("选中已有月份时更正该张账单并锁定原上期读数", () => {
    const plan = planUtilityPeriod({
      bills: [september],
      year: 2026,
      month: 9,
      initialReading: "0",
      fallbackPrice: "5",
    });
    expect(plan.mode).toBe("correct");
    expect(plan.previous).toBe("10.000");
    expect(plan.reading).toBe("12.000");
    expect(plan.needsReversal).toBe(false);
  });

  it("已缴费账单先要求撤销", () => {
    const plan = planUtilityPeriod({
      bills: [{ ...september, amount_paid: "60.00" }],
      year: 2026,
      month: 9,
      initialReading: "0",
      fallbackPrice: "5",
    });
    expect(plan.needsReversal).toBe(true);
    expect(plan.notice).toContain("撤销缴费");
  });

  it("已有更晚账单时不能插入空月", () => {
    const plan = planUtilityPeriod({
      bills: [september],
      year: 2026,
      month: 8,
      initialReading: "0",
      fallbackPrice: "5",
    });
    expect(plan.mode).toBe("blocked");
    expect(plan.notice).toContain("不能插入空月");
  });

  it("业主表按本期读数计费，不和上一期比较", () => {
    expect(chargeFormForKind("fixed")).toBe("amount");
    expect(chargeFormForKind("manual")).toBe("reading");
    expect(chargeFormForKind("property")).toBe("none");
    expect(nextFixedReading("12.000")).toBe("13.000");
    expect(readingCharge("12", "5")).toEqual({ usage: "12.000", amount: "60.00" });
    expect(readingCharge("0", "5")).toBeNull();
    expect(readingOnTop("12.000", "12")).toBe("24.000");
  });

  it("跳月新开时上期仍取最近账单并提示用量并入", () => {
    const plan = planUtilityPeriod({
      bills: [september],
      year: 2026,
      month: 11,
      initialReading: "0",
      fallbackPrice: "5",
    });
    expect(plan.mode).toBe("create");
    expect(plan.previous).toBe("12.000");
    expect(plan.notice).toContain("不累计以前的用量");
  });
});
