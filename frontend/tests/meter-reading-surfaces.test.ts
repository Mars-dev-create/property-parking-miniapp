import { describe, expect, it } from "vitest";

import roomQuickSheet from "@/pages/building/components/RoomQuickSheet.vue?raw";
import shopPage from "@/pages/shop/index.vue?raw";
import utilitiesSection from "@/components/utilities/RoomUtilitiesSection.vue?raw";

describe("表计读数展示口径", () => {
  it("户号弹层的水电行显示读数口径与来历，不再直接拼初始读数", () => {
    expect(roomQuickSheet).toMatch(/meterReadingText\(meter, utilityRecords\.value\)/);
    expect(roomQuickSheet).toMatch(/meterReadingMetaText\(meter, utilityRecords\.value\)/);
    expect(roomQuickSheet).toMatch(/\{\{ meterReading\(meter\) \}\}/);
    expect(roomQuickSheet).toMatch(/\{\{ meterMeta\(meter\) \}\}/);
    expect(roomQuickSheet).not.toMatch(/meter\.initial_reading \?\? "0"/);
  });

  it("商户水电表计行同样显示读数或尚未抄表", () => {
    expect(shopPage).toMatch(/meterReadingText\(meter, shopUtilityRecords\.value\)/);
    expect(shopPage).toMatch(/meterReadingMetaText\(meter, shopUtilityRecords\.value\)/);
    expect(shopPage).toMatch(/\{\{ meterReadingLabel\(meter\) \}\}/);
    expect(shopPage).toMatch(/\{\{ meterReadingMeta\(meter\) \}\}/);
    expect(shopPage).not.toMatch(/meterLatestReading/);
  });

  it("资产详情的水电卡片只把已生效账单当成最新读数", () => {
    expect(utilitiesSection).toMatch(
      /selectedRecords\.value\.find\(\(record\) => record\.reading_status === "issued"\)/,
    );
    expect(utilitiesSection).not.toMatch(/selectedRecords\.value\[0\] \?\? null/);
    // 月度记录列表继续展示已作废、已更正的记录，方便追溯
    expect(utilitiesSection).toMatch(/v-for="record in selectedRecords"/);
  });
});
