import { describe, expect, it } from "vitest";

import type { ShopDetail } from "@/services/shops";
import {
  buildShopUpdate,
  emptyShopDraft,
  emptyShopNumberRule,
  formatYuanGrouped,
  letterAt,
  shopNoRange,
  type ShopNumberRule,
  OWNER_RELATION_OPTIONS,
  parseBusinessHours,
  shopBillPeriodLabel,
  shopBillStatusLabel,
  shopBillSubline,
  shopFeeTotals,
  shopOwnerBindings,
  shopSubjectCardSummary,
  shopSubjectRelationCopy,
  shopTenantBindings,
  shopUtilityRelationCopy,
  TENANT_RELATION_OPTIONS,
  validateShopDraft,
} from "@/pages/shop/model";
import type { ShopBillData } from "@/services/billing";
import type { ShopSubjectBindingData } from "@/services/shops";
import type { UtilityRecordData } from "@/services/utilities";

describe("shop model", () => {
  it("builds normalized create input", () => {
    const result = validateShopDraft({
      ...emptyShopDraft(),
      buildingId: "building-1",
      shopNo: " A  101 ",
      floorNo: "-1",
      areaSqm: "88.5",
      remark: " 临街商铺 ",
    });

    expect(result).toEqual({
      ok: true,
      value: {
        building_id: "building-1",
        shop_no: "A 101",
        name: null,
        floor_no: -1,
        area_sqm: "88.50",
        business_type: "retail",
        operation_status: "vacant",
        contact_name: null,
        contact_phone: null,
        business_hours: null,
        address: null,
        remark: "临街商铺",
      },
    });
  });

  it("normalizes merchant register fields and rejects bad phone", () => {
    const result = validateShopDraft({
      ...emptyShopDraft(),
      shopNo: "A101",
      name: " 老王社区便利店 ",
      areaSqm: "88.5",
      contactName: " 王建国 ",
      contactPhone: "138.0013-8000",
      businessHours: " 09:00-22:00 ",
      address: " 1 层 A101 铺 ",
    });

    expect(result).toEqual({
      ok: true,
      value: {
        building_id: null,
        shop_no: "A101",
        name: "老王社区便利店",
        floor_no: 1,
        area_sqm: "88.50",
        business_type: "retail",
        operation_status: "vacant",
        contact_name: "王建国",
        contact_phone: "13800138000",
        business_hours: "09:00-22:00",
        address: "1 层 A101 铺",
        remark: null,
      },
    });

    expect(
      validateShopDraft({
        ...emptyShopDraft(),
        shopNo: "A101",
        areaSqm: "88",
        contactPhone: "12345",
      }),
    ).toMatchObject({ ok: false, field: "contactPhone" });
    expect(result).toMatchObject({ ok: true });
  });

  it("rejects zero floor and invalid area", () => {
    expect(validateShopDraft({ ...emptyShopDraft(), shopNo: "A101", floorNo: "0", areaSqm: "88" })).toMatchObject({
      ok: false,
      field: "floorNo",
    });
    expect(validateShopDraft({ ...emptyShopDraft(), shopNo: "A101", areaSqm: "0" })).toMatchObject({
      ok: false,
      field: "areaSqm",
    });
  });

  it("normalizes non-string mini-program input values instead of throwing", () => {
    const result = validateShopDraft({
      ...emptyShopDraft(),
      shopNo: 101 as unknown as string,
      floorNo: 3 as unknown as string,
      areaSqm: 66.8 as unknown as string,
      remark: null as unknown as string,
    });

    expect(result).toMatchObject({
      ok: true,
      value: {
        shop_no: "101",
        floor_no: 3,
        area_sqm: "66.80",
        remark: null,
      },
    });
  });

  it("only sends fields that actually changed on update", () => {
    const detail: ShopDetail = {
      shop_id: "shop/1",
      building_id: "building-1",
      building_name: "1 栋",
      shop_no: "A101",
      name: "老王社区便利店",
      floor_no: 1,
      area_sqm: "86.50",
      business_type: "retail",
      operation_status: "leased",
      contact_name: "王建国",
      contact_phone: "13800138000",
      business_hours: "09:00-22:00",
      address: "1 层 A101 铺",
      status: "active",
      version: 3,
      has_remark: true,
      tenant_id: "tenant/1",
      community_id: "community/1",
      remark: "临街商铺",
      created_at: "2026-09-01T00:00:00Z",
      updated_at: "2026-09-01T00:00:00Z",
    };

    expect(
      buildShopUpdate(
        {
          building_id: "building-1",
          shop_no: "A101",
          name: "老王社区便利店",
          floor_no: 1,
          area_sqm: "86.50",
          business_type: "retail",
          operation_status: "leased",
          contact_name: "王建国",
          contact_phone: "13800138000",
          business_hours: "09:00-22:00",
          address: "1 层 A101 铺",
          remark: "临街商铺",
        },
        detail,
      ),
    ).toBeNull();

    expect(
      buildShopUpdate(
        {
          building_id: "building-1",
          shop_no: "A101",
          name: "老王社区便利店",
          floor_no: 1,
          area_sqm: "86.50",
          business_type: "retail",
          operation_status: "leased",
          contact_name: "王建国",
          contact_phone: "13900001111",
          business_hours: "09:00-22:00",
          address: "1 层 A101 铺",
          remark: "临街商铺",
        },
        detail,
      ),
    ).toEqual({ contact_phone: "13900001111" });

    expect(
      buildShopUpdate(
        {
          building_id: null,
          shop_no: "A101",
          name: "老王社区便利店",
          floor_no: 1,
          area_sqm: "86.50",
          business_type: "retail",
          operation_status: "leased",
          contact_name: "王建国",
          contact_phone: null,
          business_hours: "09:00-22:00",
          address: "1 层 A101 铺",
          remark: "临街商铺",
        },
        detail,
      ),
    ).toEqual({ building_id: null, contact_phone: null });
  });

  it("parses business hours keeping start and end", () => {
    expect(parseBusinessHours("09:00-22:00")).toEqual({ start: "09:00", end: "22:00" });
    expect(parseBusinessHours(" 08:30-20:30 ")).toEqual({ start: "08:30", end: "20:30" });
  });

  it("rejects malformed business hours", () => {
    expect(parseBusinessHours("")).toBeNull();
    expect(parseBusinessHours("9:00-22:00")).toBeNull();
    expect(parseBusinessHours("09:00-22:00-23:00")).toBeNull();
    expect(parseBusinessHours("09:60-22:00")).toBeNull();
    expect(parseBusinessHours("全天营业")).toBeNull();
  });

  it("validates business hours format in the draft", () => {
    expect(
      validateShopDraft({
        ...emptyShopDraft(),
        shopNo: "A101",
        areaSqm: "88",
        businessHours: "24:00-08:00",
      }),
    ).toMatchObject({ ok: false, field: "businessHours" });
    expect(
      validateShopDraft({
        ...emptyShopDraft(),
        shopNo: "A101",
        areaSqm: "88",
        businessHours: "09:00-22:00",
      }),
    ).toMatchObject({ ok: true });
    expect(
      validateShopDraft({ ...emptyShopDraft(), shopNo: "A101", areaSqm: "88", businessHours: "" }),
    ).toMatchObject({ ok: true, value: { business_hours: null } });
  });

  it("keeps owner rows free of tenant bindings", () => {
    const owner = {
      relation_type: "owner",
      subject: {
        display_name: "虚构店主张三",
        contacts: [{ display_value: "13800001111", full_value: "13800001111" }],
      },
    } as ShopSubjectBindingData;
    const operator = {
      relation_type: "operator",
      subject: {
        display_name: "虚构经营者赵六",
        contacts: [{ display_value: "13600004444", full_value: "13600004444" }],
      },
    } as ShopSubjectBindingData;
    const tenant = {
      relation_type: "tenant",
      subject: {
        display_name: "虚构租户李四",
        contacts: [{ display_value: "13900002222", full_value: "13900002222" }],
      },
    } as ShopSubjectBindingData;

    expect(shopOwnerBindings([owner, operator, tenant])).toEqual([owner]);
    expect(shopTenantBindings([owner, operator, tenant])).toEqual([tenant]);
    expect(shopSubjectCardSummary(shopOwnerBindings([tenant]))).toBe("");
    expect(shopSubjectCardSummary(shopTenantBindings([tenant]))).toBe("虚构租户李四 · 13900002222");
    expect(OWNER_RELATION_OPTIONS.map((item) => item.value)).toEqual(["owner"]);
    expect(TENANT_RELATION_OPTIONS.map((item) => item.value)).toEqual(["tenant"]);
  });

  it("copies the four shop relations for the detail grid", () => {
    const primary = {
      is_primary: true,
      subject: { display_name: "虚构店主张三" },
    } as ShopSubjectBindingData;
    const extra = {
      is_primary: false,
      subject: { display_name: "虚构共有人王五" },
    } as ShopSubjectBindingData;

    expect(shopSubjectRelationCopy([], "owner")).toEqual({
      value: "未登记",
      sub: "尚未登记业主",
      empty: true,
    });
    expect(shopSubjectRelationCopy([], "tenant")).toEqual({
      value: "未登记",
      sub: "尚未登记租户",
      empty: true,
    });
    expect(shopSubjectRelationCopy([primary], "owner")).toEqual({
      value: "虚构店主张三",
      sub: "主业主 · 已登记",
      empty: false,
    });
    expect(shopSubjectRelationCopy([extra, primary], "tenant")).toEqual({
      value: "虚构店主张三 等 2 人",
      sub: "主租户 · 已登记",
      empty: false,
    });

    const outstanding = {
      status: "issued",
      amount_payable: "200.00",
      outstanding_amount: "150.50",
    } as ShopBillData;
    const settled = {
      status: "paid",
      amount_payable: "80.00",
      outstanding_amount: "0.00",
    } as ShopBillData;
    const voided = {
      status: "void",
      amount_payable: "999.00",
      outstanding_amount: "999.00",
    } as ShopBillData;

    // 作废账单不进合计；待缴与应缴分列，详情卡与独立页共用同一口径。
    expect(shopFeeTotals([voided])).toEqual({ payableCents: 0, outstandingCents: 0, count: 0 });
    expect(shopFeeTotals([outstanding, voided])).toEqual({
      payableCents: 20000,
      outstandingCents: 15050,
      count: 1,
    });
    expect(shopFeeTotals([settled])).toEqual({
      payableCents: 8000,
      outstandingCents: 0,
      count: 1,
    });

    const issued = {
      billing_month: 9,
      reading_status: "issued",
    } as UtilityRecordData;
    const earlier = {
      billing_month: 3,
      reading_status: "corrected",
    } as UtilityRecordData;
    const voidRecord = {
      billing_month: 12,
      reading_status: "void",
    } as UtilityRecordData;

    expect(shopUtilityRelationCopy([], [])).toEqual({
      value: "暂无表计",
      sub: "尚未登记水电",
      empty: true,
    });
    expect(
      shopUtilityRelationCopy(
        [
          { utility_type: "water", status: "active" },
          { utility_type: "water", status: "inactive" },
          { utility_type: "electricity", status: "active" },
        ],
        [issued, earlier, voidRecord],
      ),
    ).toEqual({
      value: "水表 1 · 电表 1",
      sub: "09 月已生效",
      empty: false,
    });
    expect(
      shopUtilityRelationCopy([{ utility_type: "electricity", status: "active" }], [voidRecord]),
    ).toEqual({
      value: "水表 0 · 电表 1",
      sub: "已登记表计",
      empty: false,
    });
  });

  it("formats shop bill rows for the s05 list", () => {
    expect(shopBillPeriodLabel("2026-09-01", "2026-09-30")).toBe("2026-09");
    expect(shopBillPeriodLabel("2026-01-01", "2026-12-31")).toBe("2026-01–12");
    expect(shopBillPeriodLabel("2025-11-01", "2026-02-28")).toBe("2025-11–2026-02");

    expect(shopBillStatusLabel("issued")).toBe("待缴");
    expect(shopBillStatusLabel("partially_paid")).toBe("部分缴");
    expect(shopBillStatusLabel("paid")).toBe("已缴");
    expect(shopBillStatusLabel("overdue")).toBe("逾期");
    expect(shopBillStatusLabel("void")).toBe("已作废");

    expect(
      shopBillSubline({ amount_paid: "200.00", due_date: "2026-09-30", status: "partially_paid" }),
    ).toBe("已缴 ¥200.00 · 到期 2026-09-30");
    expect(
      shopBillSubline({ amount_paid: "0.00", due_date: "2026-08-31", status: "overdue" }),
    ).toBe("到期 2026-08-31");
    expect(
      shopBillSubline({ amount_paid: "648.00", due_date: "2026-07-31", status: "paid" }),
    ).toBe("已缴 ¥648.00");

    expect(formatYuanGrouped("7776.00")).toBe("¥7,776.00");
    expect(formatYuanGrouped("648.00")).toBe("¥648.00");
    expect(formatYuanGrouped("-400.00")).toBe("¥-400.00");
  });
});

describe("商铺门牌号号段", () => {
  const rule = (patch: Partial<ShopNumberRule>): ShopNumberRule => ({
    ...emptyShopNumberRule(),
    ...patch,
  });

  it("纯数字：按间隔递增，默认间隔 1", () => {
    expect(shopNoRange(rule({ startNo: "101", count: "5" }))).toEqual([
      "101",
      "102",
      "103",
      "104",
      "105",
    ]);
    expect(shopNoRange(rule({ startNo: "101", step: "2", count: "3" }))).toEqual([
      "101",
      "103",
      "105",
    ]);
  });

  it("纯数字：保留前导零与数字前的文字", () => {
    expect(shopNoRange(rule({ startNo: "09", count: "3" }))).toEqual(["09", "10", "11"]);
    expect(shopNoRange(rule({ startNo: "A109", count: "2" }))).toEqual(["A109", "A110"]);
  });

  it("数字+字母：数字共用，字母递增", () => {
    expect(shopNoRange(rule({ mode: "suffix_letter", startNo: "101", letter: "A", count: "3" }))).toEqual([
      "101A",
      "101B",
      "101C",
    ]);
  });

  it("数字+字母：字母超过 Z 继续进位而不是回到符号", () => {
    expect(letterAt(24)).toBe("Y");
    expect(letterAt(25)).toBe("Z");
    expect(letterAt(26)).toBe("AA");
    expect(shopNoRange(rule({ mode: "suffix_letter", startNo: "1", letter: "Y", count: "3" }))).toEqual([
      "1Y",
      "1Z",
      "1AA",
    ]);
  });

  it("字母+数字：前缀固定，数字递增", () => {
    expect(shopNoRange(rule({ mode: "prefix_letter", letter: "A", startNo: "101", count: "3" }))).toEqual([
      "A101",
      "A102",
      "A103",
    ]);
  });

  it("必填项为空时可以留空，不生成任何号段", () => {
    expect(shopNoRange(rule({ startNo: "", count: "5" }))).toEqual([]);
    expect(shopNoRange(rule({ mode: "suffix_letter", startNo: "", count: "5" }))).toEqual([]);
    expect(shopNoRange(rule({ mode: "prefix_letter", letter: "", startNo: "101" }))).toEqual([]);
  });

  it("起始号末尾没有数字时视为无有效号段", () => {
    expect(shopNoRange(rule({ startNo: "东侧铺", count: "3" }))).toEqual([]);
  });

  it("数量非法时至少生成一间", () => {
    expect(shopNoRange(rule({ startNo: "101", count: "" }))).toEqual(["101"]);
    expect(shopNoRange(rule({ startNo: "101", count: "0" }))).toEqual(["101"]);
  });
});
