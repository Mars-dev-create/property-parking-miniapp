import { describe, expect, it } from "vitest";

import assetContextStore from "@/stores/asset-context.ts?raw";
import residentPage from "@/pages/building-extra/room-resident/index.vue?raw";
import roomQuickSheet from "@/pages/building/components/RoomQuickSheet.vue?raw";
import buildingPage from "@/pages/building/index.vue?raw";
import roomFeePage from "@/pages/building-extra/room-fee/index.vue?raw";
import parkingQuickSheet from "@/pages/parking-extra/components/ParkingQuickSheet.vue?raw";
import statisticsPage from "@/pages/statistics/index.vue?raw";
import { applyRoomFilters, defaultRoomFilters, type RoomFilterState } from "@/pages/building/room-filters";
import { aggregateShopBills, isUtilitySuperseded, shopFeeTotals } from "@/pages/shop/model";
import type { ShopBillData } from "@/services/billing";
import type { RoomGridItemData } from "@/services/buildings";
import type { UtilityRecordData } from "@/services/utilities";

function room(overrides: Partial<RoomGridItemData>): RoomGridItemData {
  return {
    room_id: "room-1",
    floor_no: 1,
    room_no: "1-01",
    display_name: "1-01",
    status: "active",
    living_status: "long_stay",
    owner_registration_status: "registered",
    billing_year: 2026,
    billing_status: "unpaid",
    version: 1,
    ...overrides,
  } as RoomGridItemData;
}

describe("楼栋「欠费」筛选", () => {
  const rooms = [
    // 后端从不产出 billing_status="overdue"：逾期是独立布尔，账单状态仍是未缴类
    room({ room_id: "overdue", billing_status: "unpaid", is_overdue: true }),
    room({ room_id: "plain-unpaid", billing_status: "unpaid", is_overdue: false }),
    room({ room_id: "paid", billing_status: "paid", is_overdue: false }),
  ];

  function ids(patch: Partial<RoomFilterState>): string[] {
    return applyRoomFilters(rooms, { ...defaultRoomFilters(), ...patch }).map((item) => item.room_id);
  }

  it("按 is_overdue 判断，而不是拿 billing_status 比 overdue", () => {
    expect(ids({ billingStatus: "overdue" })).toEqual(["overdue"]);
  });

  it("其它缴费状态仍按 billing_status 过滤", () => {
    expect(ids({ billingStatus: "unpaid" })).toEqual(["overdue", "plain-unpaid"]);
    expect(ids({ billingStatus: "paid" })).toEqual(["paid"]);
  });
});

describe("商铺费与水电汇总口径", () => {
  it("汇总返回不带货币符号的元字符串，页面再补 ¥ 与千分位", () => {
    const bills = [
      { status: "issued", amount_payable: "1200.00", amount_paid: "0.00", outstanding_amount: "1200.00" },
      { status: "void", amount_payable: "999.00", amount_paid: "0.00", outstanding_amount: "999.00" },
    ] as ShopBillData[];
    expect(aggregateShopBills(bills)).toEqual({
      payable: "1200.00",
      paid: "0.00",
      outstanding: "1200.00",
    });
    expect(shopFeeTotals(bills)).toEqual({ payableCents: 120000, outstandingCents: 120000, count: 1 });
  });

  it("已更正的历史记录与作废记录一样不参与合计", () => {
    const issued = { reading_status: "issued" } as UtilityRecordData;
    const corrected = { reading_status: "corrected" } as UtilityRecordData;
    const voided = { reading_status: "void" } as UtilityRecordData;
    expect(isUtilitySuperseded(issued)).toBe(false);
    expect(isUtilitySuperseded(corrected)).toBe(true);
    expect(isUtilitySuperseded(voided)).toBe(true);
  });
});

describe("车位权限与快捷面板", () => {
  it("权限转发会话作用域，不再用写死的全量权限表", () => {
    expect(assetContextStore).toContain("useScopeStore");
    expect(assetContextStore).toContain("scopeStore.hasPermission(permission)");
    expect(assetContextStore).not.toContain("ALL_PERMISSIONS");
  });

  it("费用明细视图的底部按钮是返回，不会误提交车辆", () => {
    expect(parkingQuickSheet).toContain('data-testid="parking-quick-bills-back"');
    expect(parkingQuickSheet).toMatch(/view === 'bills'[\s\S]{0,200}@click="goBack"/);
    // 车辆提交只留给车辆视图
    expect(parkingQuickSheet).toMatch(/view === 'subject' \? submitSubject\(\) : submitVehicle\(\)/);
  });

  it("账单摘要只合计所标年度的账单", () => {
    expect(parkingQuickSheet).toMatch(/bill\.billingYear === billingYear\.value/);
    expect(parkingQuickSheet).toContain("scopeStore.businessYear");
  });
});

describe("统计首页缴费分析", () => {
  it("条带与图例用剔除逾期后的正常未缴，三段相加等于已出账", () => {
    expect(statisticsPage).not.toMatch(/value: analysis\.unpaidHouseholds/);
    expect(statisticsPage).toMatch(/value: analysis\.normalHouseholds/);
  });
});

describe("保存反馈与报错展示", () => {
  it("住户详情保存后弹「住户信息已保存」，并跳回户号详情定位到住户分区", () => {
    expect(residentPage).toMatch(/uni\.showToast\(\{ title: "住户信息已保存", icon: "success"/);
    // 保存后不能只是 navigateBack 回上一页：用户需要看到数据落在户号详情的哪个分区
    expect(residentPage).toMatch(/anchor=resident/);
    expect(residentPage).toMatch(/setTimeout\(/);
  });

  it("操作失败走弹窗，字段级校验仍留在表单内", () => {
    expect(residentPage).toContain("showOperationError");
    expect(residentPage).not.toMatch(/errorMessage\.value = errorText\(error, "保存失败/);
    expect(roomFeePage).toContain("showOperationError");
    expect(roomFeePage).not.toMatch(/operationError\.value = errorText\(error, "缴费登记失败/);
    expect(roomFeePage).not.toMatch(/operationError\.value = errorText\(error, "生成账单失败/);
    // 就地表单校验不走弹窗
    expect(roomFeePage).toMatch(/operationError\.value = "缴费金额必须大于 0/);
  });

  it("账单行是一条紧凑行，账期/状态/金额/操作依次左排", () => {
    expect(roomFeePage).toContain('class="fee-row__line"');
    // 不允许再把元素推到卡片两端，那是上一版失衡的来源
    expect(roomFeePage).not.toMatch(/\.fee-row__(head|foot)/);
    expect(roomFeePage).not.toMatch(/\.fee-row__line \{[\s\S]{0,200}justify-content: space-between/);
    const line = roomFeePage.slice(
      roomFeePage.indexOf('class="fee-row__line"'),
      roomFeePage.indexOf("fee-row__detail"),
    );
    const order = ["fee-row__period", "fee-period__marks", "fee-row__amount", "fee-row__btn", "fee-row__more"];
    const indexes = order.map((cls) => line.indexOf(cls));
    expect(indexes.every((i) => i >= 0)).toBe(true);
    expect([...indexes].sort((a, b) => a - b)).toEqual(indexes);
  });
});

describe("户号弹层头部与筛选弹层", () => {
  it("客户类型与客户性质同在第二行，标题行只留居住状态，两行都能点开切换", () => {
    const titleRow = roomQuickSheet.slice(
      roomQuickSheet.indexOf('class="room-quick-sheet__title-row"'),
      roomQuickSheet.indexOf('class="room-quick-sheet__meta-row"'),
    );
    expect(titleRow).toContain("room-quick-sheet__status-chip");
    expect(titleRow).not.toContain("room-quick-sheet-type");

    const metaRow = roomQuickSheet.slice(
      roomQuickSheet.indexOf('class="room-quick-sheet__meta-row"'),
      roomQuickSheet.indexOf('class="room-quick-sheet__modern-tags"'),
    );
    expect(metaRow).toContain('data-testid="room-quick-sheet-type"');
    expect(metaRow).toContain('data-testid="room-quick-sheet-nature"');
    expect(metaRow).toMatch(/data-testid="room-quick-sheet-type"[\s\S]{0,240}openClassification\('type'\)/);
    expect(metaRow).toMatch(/data-testid="room-quick-sheet-nature"[\s\S]{0,240}openClassification\('nature'\)/);
    // 「1楼」这行文字已去掉
    expect(roomQuickSheet).not.toContain("sheetMeta");
  });

  it("标签行不再重复居住状态与客户类型", () => {
    expect(roomQuickSheet).toMatch(/const allIdentityTags[\s\S]{0,400}ARREARS_TAG[\s\S]{0,200}room_tags/);
    const tagsBlock = roomQuickSheet.slice(
      roomQuickSheet.indexOf("const allIdentityTags"),
      roomQuickSheet.indexOf("const identityTags"),
    );
    expect(tagsBlock).not.toContain("livingStatusLabel");
    expect(tagsBlock).not.toContain("customerTypeLabel");
  });

  it("租赁合同入口与电话同一行", () => {
    expect(roomQuickSheet).toContain('class="room-quick-sheet__person-phone-line"');
    expect(roomQuickSheet).toMatch(/person-phone-line[\s\S]{0,300}contract-link/);
  });

  it("筛选条件整行可点，值不再做成灰色按钮", () => {
    // 六个条件都用同一个可点容器包住标签与值
    expect(buildingPage.match(/class="room-filter-field__control"/g)?.length).toBe(6);
    expect(buildingPage).not.toMatch(/room-filter-field[\s\S]{0,200}background: \$color-surface-muted/);
    expect(buildingPage).toMatch(/\.room-filter-field__control \{[\s\S]{0,160}flex: 1 1 auto/);
  });
});
