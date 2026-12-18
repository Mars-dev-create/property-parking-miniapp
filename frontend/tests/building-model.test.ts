import { describe, expect, it } from "vitest";

import {
  availableBuildingActions,
  buildSubjectSearchInput,
  buildUpdateSubjectInput,
  buildVehicleSearchInput,
  createSubjectDraft,
  createVehicleDraft,
  createRoomDraft,
  createDefaultBuildingDraft,
  estimateBuildingDraft,
  CUSTOMER_NATURE_OPTIONS,
  CUSTOMER_TYPE_OPTIONS,
  customerNatureColor,
  customerTypeColor,
  livingStatusColor,
  livingStatusLabel,
  isLivingStatusLight,
  LIVING_STATUS_GROUPS,
  LIVING_STATUS_OPTIONS,
  roomGridCustomerType,
  applyPendingToRoomDetail,
  buildRoomUpdateFromPending,
  mergePendingRoomEdits,
  overlayRoomGridWithPending,
  pendingRoomEditHasChanges,
  pendingSubmitLabel,
  defaultPropertyFeeYears,
  propertyFeeBillActions,
  propertyFeeCanReversePayment,
  propertyFeeCollectionScript,
  propertyFeePaidAtIso,
  propertyFeeActiveShortcut,
  propertyFeeApplyMonth,
  propertyFeePeriodView,
  propertyFeeShortcutSpan,
  propertyFeeSpanEndYear,
  propertyFeeSpanIndexRange,
  propertyFeeSpanLabel,
  propertyFeeUnpaidTotalText,
  formatPropertyFeeAmount,
  buildingFloorRows,
  readableRequestFailure,
  groupRoomGrid,
  isRoomMarkCode,
  buildingListFocusAfterSave,
  defaultRoomMeterKind,
  meterInitialReading,
  utilityPeriodReadings,
  buildingFloorChoices,
  previewAdditionalUnit,
  manualRoomSuffix,
  normalizeBuildingName,
  roomBillingStatusLabel,
  roomFeatureCodeToMark,
  roomGridMarkCodes,
  roomMarkColor,
  roomMarkHint,
  roomMarkLabel,
  formatPhoneForDisplay,
  roomSheetIdentity,
  roomSubjectCardSummary,
  subjectRelationLabel,
  subjectTypeLabel,
  validateBuildingDraft,
  validateExistingSubjectBinding,
  validateSubjectDraft,
  validateRoomDraft,
  validateExistingVehicleBinding,
  validateUnbindReason,
  validateVehicleDraft,
  vehiclePlateColorLabel,
  vehicleRelationLabel,
  vehicleTypeLabel,
  type BuildingFloorRoom,
} from "@/pages/building/model";

describe("business search input", () => {
  it("builds protected subject and vehicle search payloads", () => {
    expect(buildSubjectSearchInput("name", "  张 晓敏  ")).toEqual({
      ok: true,
      value: { name: "张 晓敏", page_size: 20 },
    });
    expect(buildSubjectSearchInput("phone", "138 0000 1234")).toEqual({
      ok: true,
      value: { phone: "13800001234", page_size: 20 },
    });
    expect(buildSubjectSearchInput("credit_code", "9135 0211-M000100Y43")).toEqual({
      ok: true,
      value: { credit_code: "91350211M000100Y43", page_size: 20 },
    });
    expect(buildVehicleSearchInput("plate", "粤b·12 345")).toEqual({
      ok: true,
      value: { plate_number: "粤B12345", page_size: 20 },
    });
    expect(buildVehicleSearchInput("brand", "  比亚迪 海豚  ")).toEqual({
      ok: true,
      value: { brand: "比亚迪 海豚", page_size: 20 },
    });
  });

  it("supports initial lists and rejects incomplete sensitive lookups", () => {
    expect(buildSubjectSearchInput("name", "")).toEqual({
      ok: true,
      value: { page_size: 20 },
    });
    expect(buildSubjectSearchInput("phone", "123")).toMatchObject({ ok: false });
    expect(buildSubjectSearchInput("credit_code", "91350211")).toMatchObject({
      ok: false,
    });
    expect(buildVehicleSearchInput("plate", "粤B1")).toMatchObject({ ok: false });
  });
});

describe("building draft validation", () => {
  it("normalizes a valid default structure without anchoring defaults", () => {
    const result = validateBuildingDraft({
      ...createDefaultBuildingDraft(),
      name: "  1号   楼  ",
      unitCount: "2",
      startFloor: "B1",
      highestFloor: "10",
      defaultRoomsPerFloor: "4",
      skippedFloors: "4,9",
    });

    expect(result).toEqual({
      ok: true,
      value: {
        name: "1号 楼",
        start_floor: -1,
        highest_floor: 10,
        default_rooms_per_floor: 4,
        numbering_style: "floor_dash_sequence",
        skipped_floors: [4, 9],
        units: [
          { unit_no: 1, name: "1单元" },
          { unit_no: 2, name: "2单元" },
        ],
        floor_overrides: [],
      },
    });
  });

  it("rejects a highest floor lower than the start floor", () => {
    const result = validateBuildingDraft({
      ...createDefaultBuildingDraft(),
      name: "2号楼",
      startFloor: "5",
      highestFloor: "4",
    });

    expect(result).toEqual({
      ok: false,
      field: "highestFloor",
      message: "最高楼层不能低于起始楼层",
    });
  });

  it("rejects out-of-range and duplicate skipped floors", () => {
    const outOfRange = validateBuildingDraft({
      ...createDefaultBuildingDraft(),
      name: "3号楼",
      startFloor: "1",
      highestFloor: "10",
      defaultRoomsPerFloor: "2",
      skippedFloors: "11",
    });
    const duplicate = validateBuildingDraft({
      ...createDefaultBuildingDraft(),
      name: "3号楼",
      startFloor: "1",
      highestFloor: "10",
      defaultRoomsPerFloor: "2",
      skippedFloors: "4,4",
    });

    expect(outOfRange).toMatchObject({ ok: false, field: "skippedFloors" });
    expect(duplicate).toEqual({
      ok: false,
      field: "skippedFloors",
      message: "跳过楼层不能重复",
    });
  });

  it("builds refuge floors and excluded rooms in the compact plan", () => {
    const draft = {
      ...createDefaultBuildingDraft(),
      name: "1号楼",
      unitCount: "2",
      startFloor: "1",
      highestFloor: "3",
      defaultRoomsPerFloor: "4",
      refugeFloors: "2",
      excludedRoomNumbers: "101, 202",
    };

    expect(validateBuildingDraft(draft)).toMatchObject({
      ok: true,
      value: {
        excluded_room_numbers: ["101", "202"],
        floor_overrides: [{ start_floor: 2, end_floor: 2, usage: "refuge", rooms_per_floor: 0 }],
        skipped_floors: [],
      },
    });
  });

  it("estimates room numbers with the same floor-dash padding as generation", () => {
    expect(estimateBuildingDraft({
      ...createDefaultBuildingDraft(),
      name: "2栋",
      unitCount: "2",
      startFloor: "1",
      highestFloor: "2",
      defaultRoomsPerFloor: "4",
    })).toEqual({
      unitCount: 2,
      floorCount: 2,
      roomsPerFloor: 4,
      roomCount: 16,
      adjusted: false,
      firstRoom: "1-01",
      lastRoom: "2-04",
    });
    expect(estimateBuildingDraft(createDefaultBuildingDraft())).toBeNull();
  });
});

describe("building lifecycle presentation", () => {
  it("exposes only delete for an active building", () => {
    expect(availableBuildingActions("active")).toEqual(["delete"]);
  });

  it("normalizes editable building names", () => {
    expect(normalizeBuildingName("  迎宾   1号楼 ")).toBe("迎宾 1号楼");
    expect(normalizeBuildingName("   ")).toBeNull();
    expect(
      buildingFloorChoices({
        start_floor: -1,
        highest_floor: 3,
        skipped_floors: [2],
      }),
    ).toEqual([
      { floorNo: "-1", label: "B1" },
      { floorNo: "1", label: "1" },
      { floorNo: "3", label: "3" },
    ]);
    expect(manualRoomSuffix("1", " 1-05 ")).toBe("05");
    expect(manualRoomSuffix("B1", "b1-02")).toBe("02");
    expect(manualRoomSuffix("1", "   ")).toBeNull();
    expect(previewAdditionalUnit({
      version: 2,
      mode: "rules",
      start_floor: 11,
      highest_floor: 12,
      default_rooms_per_floor: 4,
      numbering_style: "floor_dash_sequence",
      skipped_floors: [],
      units: [
        { unit_no: 1, name: "1单元" },
        { unit_no: 2, name: "2单元" },
      ],
      floor_overrides: [],
    }, [1, 2])).toEqual({
      nextNo: 3,
      defaultName: "3单元",
      roomCount: 8,
      floorCount: 2,
      floorRange: "11 – 12 层",
      roomsPerFloorLabel: "4 户",
      roomRule: "12-01 … 12-04",
      empty: false,
    });
    expect(previewAdditionalUnit({
      version: 2,
      mode: "rules",
      start_floor: 1,
      highest_floor: 2,
      default_rooms_per_floor: 2,
      numbering_style: "floor_dash_sequence",
      skipped_floors: [2],
      excluded_room_numbers: ["101"],
      units: [
        { unit_no: 1, name: "1单元" },
        { unit_no: 2, name: "2单元" },
      ],
      floor_overrides: [
        { unit_no: 1, start_floor: 1, end_floor: 1, usage: "residential", room_numbers: ["A"] },
      ],
    }, [1, 2])).toMatchObject({
      nextNo: 3,
      roomCount: 1,
      floorRange: "1 层",
      roomRule: "1-02",
      empty: false,
    });
    expect(previewAdditionalUnit({
      version: 2,
      mode: "rules",
      start_floor: 1,
      highest_floor: 1,
      default_rooms_per_floor: 1,
      numbering_style: "floor_dash_sequence",
      skipped_floors: [],
      excluded_room_numbers: ["101"],
      units: [{ unit_no: 1, name: "1单元" }],
      floor_overrides: [],
    }, [1])?.empty).toBe(true);
    expect(previewAdditionalUnit({
      version: 2,
      mode: "rules",
      start_floor: 1,
      highest_floor: 1,
      default_rooms_per_floor: 1,
      numbering_style: "floor_dash_sequence",
      skipped_floors: [],
      units: [],
      floor_overrides: [],
    }, Array.from({ length: 99 }, (_, index) => index + 1))).toBeNull();
  });

  it("keeps the full building list and selects the building just saved", () => {
    expect(buildingListFocusAfterSave("building-new")).toEqual({
      statisticsBuildingId: "",
      selectedBuildingId: "building-new",
      selectedFilter: "all",
    });
  });
});

describe("customer classification colors", () => {
  it("maps living statuses to 物小业 grid fills", () => {
    expect(livingStatusLabel("undelivered")).toBe("未收楼");
    expect(livingStatusLabel("long_stay")).toBe("长住");
    expect(livingStatusLabel("vacation")).toBe("度假");
    expect(livingStatusLabel("rented")).toBe("已租");
    expect(livingStatusLabel("awaiting_rental")).toBe("待租");
    expect(livingStatusLabel("delivered")).toBe("已收楼");
    expect(livingStatusLabel("renovating")).toBe("装修中");
    expect(livingStatusLabel("unknown")).toBe("未登记");
    expect(livingStatusColor("undelivered")).toBe("#e7e2db");
    expect(livingStatusColor("long_stay")).toBe("#0d9488");
    expect(livingStatusColor("vacation")).toBe("#0891b2");
    expect(livingStatusColor("rented")).toBe("#eab308");
    expect(livingStatusColor("awaiting_rental")).toBe("#f97316");
    expect(livingStatusColor("delivered")).toBe("#57534e");
    expect(livingStatusColor("renovating")).toBe("#dc2626");
    expect(livingStatusColor("vacant")).toBe("#e7e2db");
    expect(livingStatusColor("unknown")).toBe("#e7e2db");
    expect(isLivingStatusLight("undelivered")).toBe(true);
    expect(isLivingStatusLight("unknown")).toBe(true);
    expect(isLivingStatusLight("vacant")).toBe(true);
    expect(isLivingStatusLight("long_stay")).toBe(false);
    expect(LIVING_STATUS_GROUPS.map((group) => group.label)).toEqual(["自住", "出租", "空置", "其他"]);
    expect(LIVING_STATUS_GROUPS.flatMap((group) => group.options.map((item) => item.value))).toEqual([
      "long_stay",
      "vacation",
      "rented",
      "awaiting_rental",
      "delivered",
      "undelivered",
      "renovating",
    ]);
    expect(new Set(LIVING_STATUS_GROUPS.flatMap((group) => group.options.map((item) => item.value))).size).toBe(7);
    expect(LIVING_STATUS_OPTIONS.find((item) => item.value === "rented")?.label).toBe("已租");
  });

  it("maps nature scores and type letters to 物小业 palette", () => {
    expect(customerNatureColor(5)).toBe("#22c55e");
    expect(customerNatureColor(4)).toBe("#3b82f6");
    expect(customerNatureColor(3)).toBe("#94a3b8");
    expect(customerNatureColor(2)).toBe("#f59e0b");
    expect(customerNatureColor(1)).toBe("#ef4444");
    expect(customerNatureColor(null)).toBeNull();
    expect(customerTypeColor("A")).toBe("#16a34a");
    expect(customerTypeColor("B")).toBe("#2563eb");
    expect(customerTypeColor("C")).toBe("#f59e0b");
    expect(customerTypeColor("D")).toBe("#ef4444");
    expect(customerTypeColor(null)).toBeNull();
    expect(CUSTOMER_NATURE_OPTIONS.map((item) => item.value)).toEqual([5, 4, 3, 2, 1]);
    expect(CUSTOMER_TYPE_OPTIONS.map((item) => item.value)).toEqual(["A", "B", "C", "D"]);
  });
});

describe("real room grid and form", () => {
  const room = {
    room_id: "room-1",
    tenant_id: "tenant-1",
    community_id: "community-1",
    building_id: "building-1",
    building_name: "1号楼",
    unit_id: "unit-1",
    unit_no: 1,
    unit_name: "1单元",
    floor_no: "2",
    room_no: "01",
    display_name: "2-01",
    status: "active" as const,
    version: 1,
    area_sqm: "98.50",
    living_status: "long_stay" as const,
    room_tags: ["老人", "重点关注"],
    usage_purpose: "self_use" as const,
    customer_nature_score: null,
    customer_type: null,
    property_fee_mode: "prepay" as const,
    property_fee_months: 0,
    property_fee_monthly_fee: "0.00",
    property_fee_period_start: null,
    property_fee_period_end: null,
    owner_voice: "",
    move_in_date: null,
    resident_count: null,
  };

  it("groups real server rooms from the first floor downward", () => {
    const rows = groupRoomGrid([
      {
        ...room,
        room_id: "room-2",
        floor_no: "1",
        room_no: "02",
        display_name: "1-02",
        owner_registration_status: "not_registered" as const,
        billing_year: 2026,
        billing_status: "not_created" as const,
      },
      {
        ...room,
        owner_registration_status: "registered" as const,
        billing_year: 2026,
        billing_status: "unpaid" as const,
      },
      {
        ...room,
        room_id: "room-3",
        floor_no: "1",
        room_no: "01",
        display_name: "1-01",
        owner_registration_status: "registered" as const,
        billing_year: 2026,
        billing_status: "partially_paid" as const,
      },
    ]);

    expect(rows.map((row) => row.floorNo)).toEqual(["1", "2"]);
    expect(rows[0]?.rooms.map((item) => item.room_no)).toEqual(["01", "02"]);
    expect(roomBillingStatusLabel("not_created")).toBe("未建账");
    expect(roomBillingStatusLabel("unpaid")).toBe("待缴");
    expect(roomBillingStatusLabel("partially_paid")).toBe("部分缴");
    expect(roomBillingStatusLabel("overdue")).toBe("逾期");
  });

  it("uses complete building name and display room number for the sheet header", () => {
    expect(roomSheetIdentity(room)).toEqual({
      buildingName: "1号楼",
      roomNo: "2-01",
    });
    expect(
      roomSheetIdentity({
        building_name: " 迎宾 1号楼 ",
        display_name: "18-1801",
        floor_no: "18",
        room_no: "1801",
      }),
    ).toEqual({
      buildingName: "迎宾 1号楼",
      roomNo: "1801",
    });
    expect(roomSheetIdentity(null)).toEqual({
      buildingName: "楼栋",
      roomNo: "",
    });
  });

  it("joins owner names with unmasked phone numbers for the sheet summary", () => {
    expect(formatPhoneForDisplay("+8617318485586")).toBe("17318485586");
    expect(formatPhoneForDisplay("8617318485586")).toBe("17318485586");
    expect(formatPhoneForDisplay("17318485586")).toBe("17318485586");
    expect(formatPhoneForDisplay("+14155550123")).toBe("+14155550123");
    expect(
      roomSubjectCardSummary([
        {
          binding_id: "bind-1",
          room_id: "room-1",
          relation_type: "primary_owner",
          source: "manual",
          status: "active",
          started_at: "2026-01-01T00:00:00Z",
          ended_at: null,
          version: 1,
          idempotency_replayed: false,
          subject: {
            subject_id: "sub-1",
            tenant_id: "tenant-1",
            subject_type: "individual",
            display_name: "joe",
            individual_name: "joe",
            organization_name: null,
            display_credit_code: null,
            full_credit_code: null,
            status: "active",
            version: 1,
            contacts: [
              {
                contact_id: "c-1",
                contact_type: "phone",
                label: "mobile",
                is_primary: true,
                display_value: "138****5678",
                full_value: "+8613812345678",
              },
            ],
            assets: [],
            has_note: false,
            note: null,
            idempotency_replayed: false,
          },
        },
        {
          binding_id: "bind-2",
          room_id: "room-1",
          relation_type: "co_owner",
          source: "manual",
          status: "active",
          started_at: "2026-01-01T00:00:00Z",
          ended_at: null,
          version: 1,
          idempotency_replayed: false,
          subject: {
            subject_id: "sub-2",
            tenant_id: "tenant-1",
            subject_type: "individual",
            display_name: "李四",
            individual_name: "李四",
            organization_name: null,
            display_credit_code: null,
            full_credit_code: null,
            status: "active",
            version: 1,
            contacts: [],
            assets: [],
            has_note: false,
            note: null,
            idempotency_replayed: false,
          },
        },
      ]),
    ).toBe("joe · 13812345678、李四");
  });

  it("creates and validates an editable room draft", () => {
    const draft = createRoomDraft(room);
    expect(draft.roomTags).toBe("老人、重点关注");
    expect(validateRoomDraft({ ...draft, roomNo: " 01a " }, 1)).toEqual({
      ok: true,
      value: {
        version: 1,
        room_no: "01A",
        // 显示名跟随户号原值，不再由前端拼装：服务端按「楼层-房号」或用户自定义值保存。
        display_name: room.display_name,
        area_sqm: "98.50",
        living_status: "long_stay",
        room_tags: ["老人", "重点关注"],
        usage_purpose: "self_use",
      },
    });
  });

  it("rejects invalid decimal area and duplicate tags", () => {
    const draft = createRoomDraft(room);
    expect(validateRoomDraft({ ...draft, areaSqm: "98.555" }, 1)).toMatchObject({
      ok: false,
      field: "areaSqm",
    });
    expect(validateRoomDraft({ ...draft, roomTags: "老人、老人" }, 1)).toEqual({
      ok: false,
      field: "roomTags",
      message: "标签不能重复",
    });
  });
});

describe("room register marks and yearly fees", () => {
  it("maps eight household marks to distinct colors", () => {
    expect(isRoomMarkCode("party_member")).toBe(true);
    expect(isRoomMarkCode("pet_dog")).toBe(false);
    expect(roomFeatureCodeToMark("pet_dog")).toBe("pet");
    expect(roomMarkLabel("party_member")).toBe("党员");
    expect(roomMarkColor("party_member")).toBe("#e23d3d");
    expect(roomMarkColor("elderly")).not.toBe(roomMarkColor("child"));
  });

  it("maps selected household marks to one-character grid hints", () => {
    expect(roomMarkHint("for_sale")).toBe("售");
    expect(roomMarkHint("child")).toBe("孩");
    expect(roomMarkHint("pet")).toBe("宠");
    expect(roomMarkHint("elderly")).toBe("老");
    expect(roomMarkHint("disabled")).toBe("残");
    expect(roomMarkHint("vehicle")).toBe("车");
    expect(roomMarkHint("party_member")).toBe("党");
    expect(roomMarkHint("low_income_household")).toBe("保");
  });

  it("exposes customer type letters for the room grid badge", () => {
    expect(
      roomGridCustomerType({
        room_id: "room-1",
        floor_no: "1",
        room_no: "01",
        display_name: "1-01",
        status: "active",
        living_status: "unknown",
        owner_registration_status: "not_registered",
        billing_year: 2026,
        billing_status: "not_created",
        customer_type: "A",
        version: 1,
      }),
    ).toBe("A");
    expect(customerTypeColor("A")).toBe("#16a34a");
    expect(customerTypeColor("B")).toBe("#2563eb");
    expect(customerTypeColor("C")).toBe("#f59e0b");
    expect(customerTypeColor("D")).toBe("#ef4444");
  });

  it("queues room edits locally until submit all", () => {
    expect(pendingSubmitLabel(2)).toBe("提交所有修改 (2项)");
    const first = mergePendingRoomEdits(undefined, {
      roomId: "room-1",
      version: 3,
      customer_type: "A",
    });
    const merged = mergePendingRoomEdits(first, {
      roomId: "room-1",
      version: 3,
      features: [
        {
          code: "party_member",
          version: 1,
          presence: "present",
          quantity: 1,
          flag_value: null,
          note: null,
        },
      ],
      markCodes: ["party_member"],
    });
    expect(pendingRoomEditHasChanges(merged)).toBe(true);
    expect(merged.customer_type).toBe("A");
    expect(buildRoomUpdateFromPending(merged)).toEqual({
      version: 3,
      customer_type: "A",
    });
    expect(
      overlayRoomGridWithPending(
        {
          room_id: "room-1",
          floor_no: "1",
          room_no: "01",
          display_name: "1-01",
          status: "active",
          living_status: "unknown",
          owner_registration_status: "not_registered",
          billing_year: 2026,
          billing_status: "not_created",
          version: 3,
        },
        merged,
      ),
    ).toMatchObject({
      customer_type: "A",
      feature_summary: [{ code: "party_member", label: "党员", quantity: 1, unit: null }],
    });
    expect(
      applyPendingToRoomDetail(
        {
          room_id: "room-1",
          tenant_id: "t",
          community_id: "c",
          building_id: "b",
          building_name: "楼",
          unit_id: "u",
          unit_no: 1,
          unit_name: "1单元",
          floor_no: "1",
          room_no: "01",
          display_name: "1-01",
          status: "active",
          version: 3,
          area_sqm: null,
          living_status: "unknown",
          room_tags: [],
          usage_purpose: "unknown",
          customer_nature_score: null,
          customer_type: null,
          property_fee_mode: "prepay",
          property_fee_months: 0,
          property_fee_monthly_fee: "0.00",
          property_fee_period_start: null,
          property_fee_period_end: null,
          owner_voice: "",
          move_in_date: null,
          resident_count: null,
        },
        merged,
      ).customer_type,
    ).toBe("A");
  });

  it("keeps only grid-visible household marks from a room summary", () => {
    expect(
      roomGridMarkCodes({
        room_id: "room-1",
        floor_no: "2",
        room_no: "01",
        display_name: "2-01",
        status: "active",
        living_status: "long_stay",
        owner_registration_status: "registered",
        billing_year: 2026,
        billing_status: "unpaid",
        version: 1,
        feature_summary: [
          { code: "party_member", label: "党员", quantity: 1, unit: "人" },
          { code: "pet_dog", label: "狗", quantity: 1, unit: "只" },
          { code: "for_sale", label: "在售", quantity: null, unit: null },
        ],
      }),
    ).toEqual(["party_member", "pet", "for_sale"]);
  });

  it("defaults property fee years to the current year and previous two", () => {
    expect(defaultPropertyFeeYears(2026)).toEqual([2026, 2025, 2024]);
    expect(formatPropertyFeeAmount("2400.00")).toBe("¥2400.00");
  });

  it("账期快捷项选择连续月份，点首尾两个月框出区间", () => {
    const today = new Date(2026, 8, 30);

    expect(propertyFeeShortcutSpan("all", 2026, today)).toEqual({ year: 2026, start: 1, end: 12 });
    expect(propertyFeeShortcutSpan("h1", 2026, today)).toEqual({ year: 2026, start: 1, end: 6 });
    expect(propertyFeeShortcutSpan("h2", 2026, today)).toEqual({ year: 2026, start: 7, end: 12 });
    expect(propertyFeeShortcutSpan("quarter", 2025, today)).toEqual({ year: 2026, start: 7, end: 9 });
    expect(propertyFeeShortcutSpan("recent12", 2025, today)).toEqual({ year: 2026, start: 1, end: 9 });
    expect(propertyFeeActiveShortcut({ year: 2026, start: 7, end: 9 }, today)).toBe("quarter");
    expect(propertyFeeActiveShortcut({ year: 2026, start: 7, end: 12 }, today)).toBe("h2");
    expect(propertyFeeActiveShortcut({ year: 2026, start: 1, end: 6 }, today)).toBe("h1");
    expect(propertyFeeSpanLabel({ year: 2026, start: 1, end: 6 })).toBe("2026 年 · 1-6 月");
    expect(propertyFeeSpanLabel({ year: 2026, start: 7, end: 12 })).toBe("2026 年 · 7-12 月");
    expect(propertyFeeSpanLabel({ year: 2026, start: 3, end: 3 })).toBe("2026 年 · 3 月");
    expect(propertyFeeSpanLabel({ year: 2026, start: 1, end: 12 })).toBe("2026 年 · 整年");
    expect(propertyFeeSpanLabel({ year: 2026, start: 10, end: 3, endYear: 2027 })).toBe(
      "2026 年 10 月 – 2027 年 3 月",
    );

    const first = propertyFeeApplyMonth({ year: 2026, start: 3, end: 3 }, null, { year: 2026, month: 1 });
    expect(first).toEqual({ span: { year: 2026, start: 1, end: 1 }, anchor: { year: 2026, month: 1 } });
    expect(propertyFeeApplyMonth(first.span, first.anchor, { year: 2026, month: 6 })).toEqual({
      span: { year: 2026, start: 1, end: 6 },
      anchor: null,
    });
    expect(
      propertyFeeApplyMonth({ year: 2026, start: 1, end: 1 }, { year: 2026, month: 1 }, { year: 2026, month: 1 }),
    ).toEqual({
      span: { year: 2026, start: 1, end: 1 },
      anchor: null,
    });
  });

  it("账期可以跨年：起点 2026 年 10 月、终点 2027 年 3 月", () => {
    const cross = propertyFeeApplyMonth(
      { year: 2026, start: 10, end: 10 },
      { year: 2026, month: 10 },
      { year: 2027, month: 3 },
    );
    expect(cross.span).toEqual({ year: 2026, start: 10, end: 3, endYear: 2027 });
    expect(propertyFeeSpanEndYear(cross.span)).toBe(2027);
    expect(propertyFeeSpanIndexRange(cross.span)).toEqual({
      from: 2026 * 12 + 9,
      to: 2027 * 12 + 2,
    });
    // 反着点也归一成同一段
    expect(
      propertyFeeApplyMonth({ year: 2027, start: 3, end: 3 }, { year: 2027, month: 3 }, { year: 2026, month: 10 }).span,
    ).toEqual({ year: 2026, start: 10, end: 3, endYear: 2027 });
    // 跨年区间不属于任何单年快捷项
    expect(propertyFeeActiveShortcut(cross.span, new Date("2026-09-30T00:00:00Z"))).toBeNull();
  });

  it("跨年的账期视图和月卡跨过年度边界", () => {
    const view = propertyFeePeriodView({
      year: 2026,
      month: 11,
      monthEnd: 2,
      monthEndYear: 2027,
      recordedAmount: null,
      bills: [
        {
          billId: "bill-2026-12",
          periodStart: "2026-12-01",
          periodEnd: "2026-12-31",
          status: "issued",
          payable: "1200.00",
          paid: "0.00",
          outstanding: "1200.00",
        },
      ],
    });
    expect(view.title).toBe("2026年11月-2027年2月");
    expect(view.cards.map((card) => card.periodLabel)).toEqual([
      "2027年2月",
      "2027年1月",
      "2026年12月",
      "2026年11月",
    ]);
    expect(view.cards.map((card) => card.missing)).toEqual([true, true, false, true]);
    expect(view.feeText).toBe("¥1200.00");
  });

  it("按所选年月汇总物业费和缴费状态，没有账单时只显示该年已登记金额", () => {
    const bills = [
      {
        billId: "march",
        periodStart: "2026-03-01",
        periodEnd: "2026-03-01",
        payable: "100.00",
        paid: "100.00",
        outstanding: "0.00",
        status: "paid" as const,
      },
      {
        billId: "august",
        periodStart: "2026-08-01",
        periodEnd: "2026-08-01",
        payable: "80.00",
        paid: "0.00",
        outstanding: "80.00",
        status: "overdue" as const,
      },
      {
        billId: "voided",
        periodStart: "2026-08-01",
        periodEnd: "2026-08-01",
        payable: "50.00",
        paid: "0.00",
        outstanding: "50.00",
        status: "void" as const,
      },
    ];

    expect(
      propertyFeePeriodView({ year: 2026, month: "all", recordedAmount: "2400.00", bills }),
    ).toMatchObject({
      title: "2026年",
      feeText: "¥180.00",
      paidText: "¥100.00",
      outstandingText: "¥80.00",
      statusLabel: "待缴",
      overdue: true,
      recordedText: "",
    });
    expect(
      propertyFeePeriodView({ year: 2026, month: "all", recordedAmount: "2400.00", bills }).bills.find(
        (bill) => bill.billId === "august",
      ),
    ).toMatchObject({ statusLabel: "待缴", overdue: true, periodLabel: "2026年8月" });
    expect(
      propertyFeePeriodView({ year: 2026, month: "all", recordedAmount: "2400.00", bills }).cards.find(
        (card) => card.month === 5,
      ),
    ).toMatchObject({ missing: true, periodLabel: "2026年5月", statusLabel: "尚未出账" });
    expect(
      propertyFeePeriodView({ year: 2026, month: "all", recordedAmount: "2400.00", bills }).cards.some(
        (card) => card.month === 8 && card.missing,
      ),
    ).toBe(false);
    expect(
      propertyFeePeriodView({
        year: 2026,
        month: 8,
        recordedAmount: null,
        bills: [
          {
            billId: "partial",
            periodStart: "2026-08-01",
            periodEnd: "2026-08-31",
            payable: "80.00",
            paid: "30.00",
            outstanding: "50.00",
            status: "overdue",
          },
        ],
      }),
    ).toMatchObject({ statusLabel: "部分缴费", overdue: true });
    expect(
      propertyFeePeriodView({ year: 2026, month: 3, recordedAmount: "2400.00", bills }).statusLabel,
    ).toBe("已缴清");
    expect(
      propertyFeePeriodView({ year: 2026, month: 5, recordedAmount: "2400.00", bills }),
    ).toMatchObject({ feeText: "—", statusLabel: "尚未出账", recordedText: "" });
    expect(
      propertyFeePeriodView({ year: 2026, month: "all", recordedAmount: "2400.00", bills: [] }),
    ).toMatchObject({ feeText: "¥2400.00", statusLabel: "尚未出账", recordedText: "¥2400.00" });
    expect(
      propertyFeePeriodView({ year: 2026, month: 1, monthEnd: 6, recordedAmount: "2400.00", bills }).cards.map(
        (card) => card.month,
      ),
    ).toEqual([6, 5, 4, 3, 2, 1]);
    expect(
      propertyFeePeriodView({ year: 2026, month: 1, monthEnd: 6, recordedAmount: "2400.00", bills }),
    ).toMatchObject({ title: "2026年1-6月", feeText: "¥100.00", statusLabel: "已缴清", recordedText: "" });
  });

  it("催缴金额只合计未作废账单的未缴，不使用备忘月数", () => {
    expect(
      propertyFeeUnpaidTotalText([
        { status: "paid", outstanding: "0.00" },
        { status: "void", outstanding: "50.00" },
        { status: "issued", outstanding: "80.00" },
        { status: "partially_paid", outstanding: "10.50" },
      ]),
    ).toBe("90.50");
    expect(propertyFeeUnpaidTotalText([])).toBe("0");
  });

  it("年月页只允许未缴清登记、未缴费作废，催缴话术使用未缴合计", () => {
    const issued = {
      billId: "issued",
      periodStart: "2026-01-01",
      periodEnd: "2026-01-31",
      payable: "100.00",
      paid: "0.00",
      outstanding: "100.00",
      status: "issued" as const,
      isOverdue: true,
    };
    const partial = { ...issued, billId: "partial", paid: "40.00", outstanding: "60.00", status: "partially_paid" as const };
    const paid = { ...issued, billId: "paid", paid: "100.00", outstanding: "0.00", status: "paid" as const, isOverdue: false };
    const voided = { ...issued, billId: "voided", status: "void" as const, isOverdue: false };

    expect(propertyFeeBillActions(issued)).toEqual({ canRegisterPayment: true, canVoid: true });
    expect(propertyFeeBillActions(partial)).toEqual({ canRegisterPayment: true, canVoid: false });
    expect(propertyFeeBillActions(paid)).toEqual({ canRegisterPayment: false, canVoid: false });
    expect(propertyFeeBillActions(voided)).toEqual({ canRegisterPayment: false, canVoid: false });
    expect(propertyFeeCanReversePayment({ status: "partially_paid" }, { source: "manual", status: "succeeded" })).toBe(true);
    expect(propertyFeeCanReversePayment({ status: "void" }, { source: "manual", status: "succeeded" })).toBe(false);
    expect(propertyFeeCanReversePayment({ status: "issued" }, { source: "reversal", status: "succeeded" })).toBe(false);

    const script = propertyFeeCollectionScript({
      kind: "urgent",
      community: "锦云花园",
      houseLabel: "1栋101",
      lines: [
        { periodStart: "2026-03-01", outstanding: "80.00", status: "issued" },
        { periodStart: "2025-12-01", outstanding: "10.50", status: "partially_paid" },
        { periodStart: "2026-01-01", outstanding: "50.00", status: "void" },
        { periodStart: "2026-02-01", outstanding: "0.00", status: "paid" },
      ],
    });
    expect(script).toContain("2025年未缴10.50元");
    expect(script).toContain("- 2025年12月 未缴10.50元");
    expect(script).toContain("2026年未缴80元");
    expect(script).toContain("- 2026年3月 未缴80元");
    expect(script).toContain("未缴合计人民币90.50元");
    expect(script).not.toContain("2026年1月");
    expect(script).not.toContain("个月");
    expect(script).not.toContain("违约金");
  });

  it("accepts a local payment time and keeps a zoned timestamp", () => {
    expect(propertyFeePaidAtIso("2026-09-30 14:30")).toMatch(/^2026-09-30T14:30:00[+-]\d{2}:\d{2}$/);
    expect(propertyFeePaidAtIso("2026-09-30T06:30:00Z")).toBe("2026-09-30T06:30:00Z");
    expect(propertyFeePaidAtIso("2026-02-31 10:00")).toBeNull();
    expect(propertyFeePaidAtIso("")).toBeNull();
  });
});

describe("room subject forms", () => {
  it("normalizes a new individual and makes the first non-empty contact primary", () => {
    const draft = createSubjectDraft();
    Object.assign(draft, {
      individualName: "  张   晓敏 ",
      note: "  夜班后联系 ",
      contacts: [
        { value: "138 1234 5678", label: "mobile" as const },
        { value: "+86 139-1234-5678", label: "work" as const },
      ],
    });

    expect(validateSubjectDraft(draft)).toEqual({
      ok: true,
      value: {
        subject_type: "individual",
        individual_name: "张 晓敏",
        organization_name: null,
        credit_code: null,
        contacts: [
          {
            value: "+8613812345678",
            contact_type: "phone",
            label: "mobile",
            is_primary: true,
          },
          {
            value: "+8613912345678",
            contact_type: "phone",
            label: "work",
            is_primary: false,
          },
        ],
        note: "夜班后联系",
      },
    });
  });

  it("validates organizations independently from ownership relationships", () => {
    expect(
      validateSubjectDraft({
        ...createSubjectDraft(),
        subjectType: "organization",
        organizationName: "  锦云   商业运营有限公司 ",
        creditCode: "9135 0211-M000100Y43",
        contacts: [],
      }),
    ).toEqual({
      ok: true,
      value: {
        subject_type: "organization",
        individual_name: null,
        organization_name: "锦云 商业运营有限公司",
        credit_code: "91350211M000100Y43",
        contacts: [],
        note: null,
      },
    });
    expect(subjectTypeLabel("organization")).toBe("企业主体");
    expect(subjectRelationLabel("operator")).toBe("经营者");
  });

  it("rejects duplicate contacts and invalid existing Subject IDs", () => {
    expect(
      validateSubjectDraft({
        ...createSubjectDraft(),
        individualName: "李芳",
        note: "",
        contacts: [
          { value: "13812345678", label: "mobile" },
          { value: "+8613812345678", label: "work" },
        ],
      }),
    ).toEqual({ ok: false, field: "contacts", message: "联系电话不能重复" });
    expect(
      validateSubjectDraft({
        ...createSubjectDraft(),
        individualName: "李芳",
        contacts: [{ value: "1381234567", label: "mobile" }],
      }),
    ).toEqual({ ok: false, field: "contacts", message: "第 1 个联系电话必须是 11 位手机号" });
    expect(
      validateExistingSubjectBinding({ subjectId: "subject-1", relationType: "contact" }),
    ).toEqual({ ok: false, field: "subjectId", message: "请选择有效主体" });
  });

  it("builds updates and labels relationship roles", () => {
    const subject = {
      subject_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      tenant_id: "tenant-1",
      subject_type: "individual" as const,
      display_name: "李芳",
      individual_name: "李芳",
      organization_name: null,
      display_credit_code: null,
      full_credit_code: null,
      status: "active" as const,
      version: 3,
      contacts: [
        {
          contact_id: "contact-1",
          contact_type: "phone" as const,
          label: "mobile" as const,
          is_primary: true,
          display_value: "+8613****5678",
          full_value: "+8613812345678",
        },
      ],
      assets: [],
      has_note: true,
      note: "工作日联系",
      idempotency_replayed: false,
    };
    const draft = createSubjectDraft(subject);
    expect(draft.contacts[0]?.value).toBe("13812345678");

    expect(buildUpdateSubjectInput(draft, subject.version)).toMatchObject({
      ok: true,
      value: { version: 3, individual_name: "李芳", note: "工作日联系" },
    });
    expect(subjectRelationLabel("primary_owner")).toBe("主业主");
    expect(validateUnbindReason("  信息登记错误 ")).toEqual({
      ok: true,
      value: "信息登记错误",
    });
  });
});

describe("room vehicle forms", () => {
  it("normalizes a new vehicle with the same rule as the backend", () => {
    expect(
      validateVehicleDraft({
        ...createVehicleDraft(),
        plateNumber: " 粤b·12 345 ",
        brand: "  比亚迪   海豚 ",
        relationType: "resident",
      }),
    ).toEqual({
      ok: true,
      value: {
        vehicle: {
          plate_number: "粤B12345",
          plate_color: "blue",
          vehicle_type: "small_car",
          brand: "比亚迪 海豚",
        },
        relation_type: "resident",
        source: "manual",
      },
    });
  });

  it("rejects invalid plates and invalid existing Vehicle IDs", () => {
    expect(
      validateVehicleDraft({ ...createVehicleDraft(), plateNumber: "粤A" }),
    ).toEqual({
      ok: false,
      field: "plateNumber",
      message: "车牌号应为 5–16 个中文、字母或数字",
    });
    expect(
      validateVehicleDraft({ ...createVehicleDraft(), plateNumber: "粤A12#45" }),
    ).toMatchObject({ ok: false, field: "plateNumber" });
    expect(
      validateExistingVehicleBinding({ vehicleId: "vehicle-1", relationType: "tenant" }),
    ).toEqual({
      ok: false,
      field: "vehicleId",
      message: "请输入有效的 Vehicle ID",
    });
  });

  it("builds an existing binding and exposes stable labels", () => {
    expect(
      validateExistingVehicleBinding({
        vehicleId: " aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa ",
        relationType: "visitor",
      }),
    ).toEqual({
      ok: true,
      value: {
        vehicle_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
        relation_type: "visitor",
        source: "manual",
      },
    });
    expect(vehiclePlateColorLabel("green")).toBe("绿牌");
    expect(vehicleTypeLabel("motorcycle")).toBe("摩托车");
    expect(vehicleRelationLabel("resident")).toBe("住户车辆");
  });
});

describe("room meter kind and period readings", () => {
  it("defaults to the first active meter, otherwise manual", () => {
    expect(defaultRoomMeterKind([])).toBe("manual");
    expect(
      defaultRoomMeterKind([
        { status: "inactive", meter_kind: "fixed" },
        { status: "active", meter_kind: "property" },
      ]),
    ).toBe("property");
  });

  it("reads the current period, otherwise the previous month's closing reading", () => {
    const records = [
      {
        utility_type: "water" as const,
        billing_year: 2026,
        billing_month: 8,
        previous_reading: "10.000",
        current_reading: "18.500",
        reading_status: "issued",
      },
      {
        utility_type: "water" as const,
        billing_year: 2026,
        billing_month: 9,
        previous_reading: "18.500",
        current_reading: "21.000",
        reading_status: "void",
      },
      {
        utility_type: "electricity" as const,
        billing_year: 2026,
        billing_month: 9,
        previous_reading: "100.000",
        current_reading: "140.000",
        reading_status: "issued",
      },
    ];
    expect(utilityPeriodReadings(records, "water", 2026, 9)).toEqual({
      previous: "18.500",
      current: "",
    });
    expect(utilityPeriodReadings(records, "electricity", 2026, 9)).toEqual({
      previous: "100.000",
      current: "140.000",
    });
    expect(utilityPeriodReadings(records, "water", 2026, 1)).toEqual({
      previous: "",
      current: "",
    });
  });

  it("uses the current reading, then the previous reading, then zero", () => {
    expect(meterInitialReading(" 12.500 ", " 13.000 ")).toBe("13.000");
    expect(meterInitialReading(" 12.500 ", " ")).toBe("12.500");
    expect(meterInitialReading("", "")).toBe("0.000");
  });
});

describe("readableRequestFailure", () => {
  it("hides the raw wechat transport failure", () => {
    expect(readableRequestFailure({ code: "NETWORK_ERROR", message: "request:fail" }, "小区列表暂时没有加载出来")).toBe(
      "小区列表暂时没有加载出来",
    );
    expect(readableRequestFailure({ code: "STATE_CONFLICT", message: "小区已停用" }, "小区列表暂时没有加载出来")).toBe(
      "小区已停用",
    );
  });
});

describe("buildingFloorRows", () => {
  function floorRoom(
    partial: Pick<BuildingFloorRoom, "room_id" | "floor_no" | "room_no"> & Partial<BuildingFloorRoom>,
  ): BuildingFloorRoom {
    return {
      display_name: partial.display_name ?? partial.room_no,
      status: "active",
      living_status: "long_stay",
      owner_registration_status: "registered",
      billing_year: 2026,
      billing_status: "unpaid",
      version: 1,
      ...partial,
    };
  }

  it("lists floors from the bottom, inserts refuge spacers, and hides skipped or empty floors", () => {
    const rows = buildingFloorRows(
      [
        floorRoom({ room_id: "f6-u2", floor_no: "6", room_no: "01", unit_no: 2 }),
        floorRoom({ room_id: "f6-u1-10", floor_no: "6", room_no: "10", unit_no: 1 }),
        floorRoom({ room_id: "f6-u1-2", floor_no: "6", room_no: "2", unit_no: 1 }),
        floorRoom({ room_id: "f3", floor_no: "3", room_no: "01", unit_no: 1 }),
        floorRoom({ room_id: "f1", floor_no: "1", room_no: "01", unit_no: 1 }),
        floorRoom({ room_id: "skipped", floor_no: "2", room_no: "01", unit_no: 1 }),
        floorRoom({ room_id: "above", floor_no: "7", room_no: "01", unit_no: 1 }),
      ],
      {
        start_floor: 1,
        highest_floor: 6,
        skipped_floors: [2],
        floor_overrides: [{ start_floor: 4, end_floor: 5, usage: "refuge" }],
      },
    );

    // 数字楼层按 generation 范围遍历（跳过 2、4/5 输出避难占位）；
    // 范围外的数字楼层（7）与数字楼层之外的楼层作为补充行追加在后面。
    expect(rows.map((row) => (row.kind === "refuge" ? `refuge-${row.floorNo}` : row.floorNo))).toEqual([
      "1",
      "3",
      "refuge-4",
      "refuge-5",
      "6",
      "2",
      "7",
    ]);
    const top = rows.find((row) => row.kind === "rooms" && row.floorNo === "6");
    expect(top?.kind).toBe("rooms");
    if (top?.kind === "rooms") {
      expect(top.rooms.map((room) => `${room.unit_no}-${room.room_no}`)).toEqual(["1-2", "1-10", "2-01"]);
    }
  });

  it("keeps real rooms when a refuge floor still has them", () => {
    const rows = buildingFloorRows(
      [floorRoom({ room_id: "refuge-room", floor_no: "4", room_no: "01", unit_no: 1 })],
      {
        start_floor: 1,
        highest_floor: 4,
        floor_overrides: [{ start_floor: 4, end_floor: 4, usage: "refuge" }],
      },
    );

    expect(rows).toEqual([
      expect.objectContaining({ kind: "rooms", floorNo: "4" }),
    ]);
  });

  it("筛选态下不再插避难层占位行", () => {
    const generation = {
      start_floor: 1,
      highest_floor: 6,
      floor_overrides: [{ start_floor: 4, end_floor: 4, usage: "refuge" }],
    };
    const rooms = [
      floorRoom({ room_id: "f1", floor_no: "1", room_no: "01" }),
      floorRoom({ room_id: "f6", floor_no: "6", room_no: "01" }),
    ];

    expect(
      buildingFloorRows(rooms, generation, { includeRefugeRows: false }).map((row) => row.kind),
    ).toEqual(["rooms", "rooms"]);
    expect(buildingFloorRows(rooms, generation).map((row) => row.kind)).toEqual([
      "rooms",
      "refuge",
      "rooms",
    ]);
  });
});
