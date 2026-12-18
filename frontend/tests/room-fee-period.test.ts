import { describe, expect, it } from "vitest";

import page from "@/pages/building-extra/room-fee/index.vue?raw";
import { monthFirstDay, propertyFeePeriod } from "@/pages/building-extra/room-fee/period";

describe("物业费账期", () => {
  it("单月账期两端都是当月 1 号", () => {
    expect(propertyFeePeriod({ year: 2026, month: 7 }, false)).toEqual({
      start: "2026-07-01",
      end: "2026-07-01",
    });
    expect(propertyFeePeriod({ year: 2026, month: 12 }, false)).toEqual({
      start: "2026-12-01",
      end: "2026-12-01",
    });
  });

  it("全年账期是 1 月到 12 月的首日，而不是 12-31", () => {
    expect(propertyFeePeriod({ year: 2026, month: 5 }, true)).toEqual({
      start: "2026-01-01",
      end: "2026-12-01",
    });
  });

  it("任何分支都不产出月末日期", () => {
    for (const wholeYear of [false, true]) {
      for (let month = 1; month <= 12; month += 1) {
        const { start, end } = propertyFeePeriod({ year: 2026, month }, wholeYear);
        expect(start.endsWith("-01")).toBe(true);
        expect(end.endsWith("-01")).toBe(true);
      }
    }
    expect(monthFirstDay(2026, 9)).toBe("2026-09-01");
  });

  it("页面用同一个函数拼账期，不再手写 12-31", () => {
    expect(page).toMatch(/import \{ propertyFeePeriod \} from "@\/pages\/building-extra\/room-fee\/period"/);
    expect(page).toMatch(/propertyFeePeriod\(\s*target,\s*createWholeYear\.value,?\s*\)/);
    expect(page).not.toMatch(/-12-31/);
  });

  it("全年账单的标题说全年而不是某个月", () => {
    expect(page).toMatch(/createWholeYear\.value\s*\n?\s*\? `生成\$\{createTarget\.value\.year\}年全年账单`/);
    expect(page).toMatch(/: `生成\$\{createTarget\.value\.year\}年\$\{createTarget\.value\.month\}月账单`/);
  });
});
