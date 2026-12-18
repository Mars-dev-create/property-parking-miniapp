import { describe, expect, it } from "vitest";

import shopFeePage from "@/pages/shop-extra/fee/index.vue?raw";
import shopUtilityPage from "@/pages/shop-extra/utility/index.vue?raw";
import roomFeePage from "@/pages/building-extra/room-fee/index.vue?raw";
import residentPage from "@/pages/building-extra/room-resident/index.vue?raw";
import detailPage from "@/pages/building-extra/detail/index.vue?raw";
import quickSheet from "@/pages/building/components/RoomQuickSheet.vue?raw";
import parkingQuickSheet from "@/pages/parking-extra/components/ParkingQuickSheet.vue?raw";
import parkingMapApi from "@/repositories/parking-map/api.ts?raw";

describe("商户费 / 水电页的数据口径", () => {
  it("汇总直接由已加载数据派生，数据到达就会重算", () => {
    expect(shopFeePage).toMatch(/const summary = computed<BillAggregate>\(\(\) => aggregateShopBills\(filterBills\(\)\)\)/);
    expect(shopFeePage).not.toMatch(/summaryBills = ref/);
    expect(shopUtilityPage).toMatch(/const summary = computed<UtilityAggregate>\(\(\) => aggregateUtilityRecords\(filterRecords\(\)\)\)/);
    expect(shopUtilityPage).not.toMatch(/summaryRecords = ref/);
  });

  it("年份范围来自不带年份过滤的一次查询，年份切换不再被锁死", () => {
    expect(shopFeePage).toMatch(/const data = await listShopBills\(shopId\.value\);/);
    expect(shopUtilityPage).toMatch(/const data = await listShopUtilityRecords\(shopId\.value\);/);
    expect(shopFeePage).not.toMatch(/listShopBills\(shopId\.value, year\.value\)/);
    expect(shopUtilityPage).not.toMatch(/listShopUtilityRecords\(shopId\.value, year\.value\)/);
  });
});

describe("楼栋页的三处缺陷", () => {
  it("继续批量抄表会先切到抄表工作台再调用", () => {
    expect(detailPage).toMatch(/activeWorkbench\.value = "utility";/);
    expect(detailPage).toMatch(/nextTick\(\(\) => utilityWorkbenchRef\.value\?\.openWorkbench\(payload\)\)/);
  });

  it("缴费流水只认最后一次点击，加载态跟着被点的账单走", () => {
    expect(roomFeePage).toMatch(/const token = paymentsRequestId\.value \+ 1;/);
    expect(roomFeePage).toMatch(/if \(token !== paymentsRequestId\.value\) return;/);
    expect(roomFeePage).toMatch(/paymentsLoadingBillId === card\.billId \? "…"/);
    expect(roomFeePage).not.toMatch(/if \(paymentsLoading\.value\) return;/);
  });

  it("欠费标签与危险色同源，不再用乱码字面量比较", () => {
    expect(quickSheet).toMatch(/const ARREARS_TAG = "欠费";/);
    expect(quickSheet).toMatch(/hasArrears\.value \? ARREARS_TAG : ""/);
    expect(quickSheet).toMatch(/tag === ARREARS_TAG/);
    expect(quickSheet).not.toMatch(/Ƿ/);
    // 欠费排在第一位，否则会被 slice(0, 3) 截掉，危险色也看不到
    expect(quickSheet).toMatch(/const tags = \[\s*\/\/ 欠费是这张卡最该被看到的信息[\s\S]{0,80}hasArrears\.value \? ARREARS_TAG : "",/);
  });

  it("住户页的校验范围等于保存范围，并能切到出错的那一页签", () => {
    expect(residentPage).toMatch(/for \(const person of \[\.\.\.ownerPeople\.value, \.\.\.residentPeople\.value\]\)/);
    expect(residentPage).toMatch(/if \(!dirtyPerson\(person\)\) continue;/);
    expect(residentPage).toMatch(/const owners = ownerPeople\.value\.filter\(dirtyPerson\);/);
    expect(residentPage).toMatch(/function revealPersonTab\(person: PersonDraft\)/);
  });
});

describe("车位其他修复", () => {
  it("快捷面板在已有主要主体时不再硬塞 is_primary", () => {
    expect(parkingQuickSheet).toMatch(/const hasPrimary = props\.subjects\.some\(\(item\) => item\.is_primary\);/);
    expect(parkingQuickSheet).toMatch(/is_primary: subjectRelationType\.value !== "contact" && !hasPrimary,/);
  });

  it("地图发布真的写一版；历史版本回滚如实报错", () => {
    expect(parkingMapApi).toMatch(/publishDraft\(input: PublishParkingMapInput\): Promise<ParkingMapVersion>/);
    expect(parkingMapApi).toMatch(/data: \{\s*expected_version: input\.expectedDraftVersion,\s*document: input\.document,\s*\}/);
    expect(parkingMapApi).toMatch(/NOT_SUPPORTED/);
    expect(parkingMapApi).toMatch(/当前后台暂不支持回滚到历史版本/);
  });
});
