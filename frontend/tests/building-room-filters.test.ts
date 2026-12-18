import { describe, expect, it } from "vitest";

import {
  activeRoomFilterCount,
  applyRoomFilters,
  defaultRoomFilters,
  roomFilterLabel,
  roomFilterPickerRange,
  roomFilterValueAt,
  roomFiltersActive,
  ROOM_LIVING_OPTIONS,
  type RoomFilterState,
} from "@/pages/building/room-filters";
import type { RoomGridItemData } from "@/services/buildings";

function room(overrides: Partial<RoomGridItemData>): RoomGridItemData {
  return {
    room_id: "room-1",
    floor_no: "1",
    room_no: "1-01",
    display_name: "1-01",
    status: "active",
    living_status: "long_stay",
    owner_registration_status: "registered",
    billing_year: 2026,
    billing_status: "paid",
    version: 1,
    ...overrides,
  } as RoomGridItemData;
}

const ROOMS: RoomGridItemData[] = [
  room({ room_id: "a", floor_no: "1", living_status: "long_stay", billing_status: "paid", customer_type: "A", customer_nature_score: 5 }),
  room({ room_id: "b", floor_no: "2", living_status: "vacant", billing_status: "unpaid", customer_type: "B", customer_nature_score: 3 }),
  room({ room_id: "c", floor_no: "2", living_status: "renovating", billing_status: "overdue", customer_type: null, customer_nature_score: null, owner_registration_status: "not_registered" }),
  room({ room_id: "d", floor_no: "3", living_status: "rented", billing_status: "partially_paid" }),
];

function withFilters(patch: Partial<RoomFilterState>): RoomFilterState {
  return { ...defaultRoomFilters(), ...patch };
}

function ids(filters: RoomFilterState): string[] {
  return applyRoomFilters(ROOMS, filters).map((item) => item.room_id);
}

describe("楼栋房源筛选模型", () => {
  it("默认六个条件都是全部，不筛选任何房源", () => {
    const filters = defaultRoomFilters();
    expect(roomFiltersActive(filters)).toBe(false);
    expect(activeRoomFilterCount(filters)).toBe(0);
    expect(ids(filters)).toEqual(["a", "b", "c", "d"]);
  });

  it("每个条件都是单选", () => {
    expect(ids(withFilters({ livingStatus: "vacant" }))).toEqual(["b"]);
    expect(ids(withFilters({ billingStatus: "unpaid" }))).toEqual(["b"]);
    expect(ids(withFilters({ floor: "2" }))).toEqual(["b", "c"]);
    expect(ids(withFilters({ customerType: "A" }))).toEqual(["a"]);
    expect(ids(withFilters({ customerNature: 3 }))).toEqual(["b"]);
    expect(ids(withFilters({ ownerRegistration: "not_registered" }))).toEqual(["c"]);
  });

  it("客户类型或性质为空的房源在该条件下被排除", () => {
    expect(ids(withFilters({ customerType: "B" }))).toEqual(["b"]);
    expect(ids(withFilters({ customerNature: 5 }))).toEqual(["a"]);
  });

  it("多个条件之间是并且关系", () => {
    expect(ids(withFilters({ floor: "2", livingStatus: "vacant" }))).toEqual(["b"]);
    expect(ids(withFilters({ floor: "2", livingStatus: "long_stay" }))).toEqual([]);
  });

  it("已选数量只统计非全部的条件", () => {
    expect(activeRoomFilterCount(withFilters({ livingStatus: "long_stay" }))).toBe(1);
    expect(
      activeRoomFilterCount(withFilters({ livingStatus: "long_stay", floor: "1", customerNature: 5 })),
    ).toBe(3);
  });

  it("楼层可以用 0 以外的任意层数，且不把 0 当成全部", () => {
    expect(activeRoomFilterCount(withFilters({ floor: "0" }))).toBe(1);
    expect(ids(withFilters({ floor: "0" }))).toEqual([]);
  });

  it("选择器文案首项是全部，其余按选项顺序展开", () => {
    const range = roomFilterPickerRange(ROOM_LIVING_OPTIONS);
    expect(range[0]).toBe("全部");
    expect(range.slice(1)).toEqual(ROOM_LIVING_OPTIONS.map((option) => option.label));
    expect(range.length).toBe(ROOM_LIVING_OPTIONS.length + 1);
  });

  it("选择器下标可以还原成条件值，0 表示全部", () => {
    expect(roomFilterValueAt(ROOM_LIVING_OPTIONS, 0)).toBeNull();
    expect(roomFilterValueAt(ROOM_LIVING_OPTIONS, 1)).toBe(ROOM_LIVING_OPTIONS[0]!.value);
    expect(roomFilterValueAt(ROOM_LIVING_OPTIONS, 999)).toBeNull();
  });

  it("条件值可以还原成展示文案", () => {
    expect(roomFilterLabel(null, ROOM_LIVING_OPTIONS)).toBe("全部");
    expect(roomFilterLabel("long_stay", ROOM_LIVING_OPTIONS)).toBe("长住");
    expect(roomFilterLabel("vacant", ROOM_LIVING_OPTIONS)).toBe("空置");
  });
});
