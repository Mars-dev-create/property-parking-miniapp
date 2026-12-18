import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import {
  buildingFloorRows,
  compareFloorNo,
  floorSortKey,
  groupRoomGrid,
} from "@/pages/building/model";
import type { BuildingFloorRoom } from "@/pages/building/model";
import type { RoomGridItemData } from "@/services/buildings";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const sheet = readFileSync(
  `${ROOT}src/pages/building/components/RoomCreateSheet.vue`,
  "utf8",
);

function floorRoom(
  partial: Pick<BuildingFloorRoom, "room_id" | "floor_no" | "room_no"> &
    Partial<BuildingFloorRoom>,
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

function gridRoom(floorNo: string, roomNo: string): RoomGridItemData {
  return {
    room_id: `r-${floorNo}-${roomNo}`,
    floor_no: floorNo,
    room_no: roomNo,
    display_name: roomNo,
    status: "active",
    living_status: "long_stay",
    owner_registration_status: "registered",
    billing_year: 2026,
    billing_status: "unpaid",
    version: 1,
  } as RoomGridItemData;
}

describe("楼层排序：数字优先，字母与中文在后", () => {
  it("数字楼层按数值而非字典序", () => {
    const sorted = ["10", "2", "1"].sort(compareFloorNo);
    expect(sorted).toEqual(["1", "2", "10"]);
  });

  it("地下层排在最前", () => {
    const sorted = ["1", "-1", "-2", "2"].sort(compareFloorNo);
    expect(sorted).toEqual(["-2", "-1", "1", "2"]);
  });

  it("字母与中文楼层排在数字之后", () => {
    const sorted = ["J", "1", "夹层", "3A", "2"].sort(compareFloorNo);
    // 数字在前；非数字之间按 localeCompare，字母通常先于汉字
    expect(sorted.slice(0, 2)).toEqual(["1", "2"]);
    expect(sorted.slice(2)).toContain("3A");
    expect(sorted.slice(2)).toContain("J");
    expect(sorted.slice(2)).toContain("夹层");
  });

  it("排序键对纯数字与非数字分档", () => {
    expect(floorSortKey("12")).toEqual([0, 12, ""]);
    expect(floorSortKey("J")).toEqual([1, 0, "J"]);
  });
});

describe("楼层分组：非数字楼层不会丢失", () => {  it("groupRoomGrid 按数字升序、字母在后", () => {
    const rows = groupRoomGrid([
      gridRoom("J", "J01"),
      gridRoom("2", "201"),
      gridRoom("1", "101"),
      gridRoom("3A", "3A01"),
    ]);
    expect(rows.map((row) => row.floorNo)).toEqual(["1", "2", "3A", "J"]);
  });

  it("buildingFloorRows 把字母楼层追加在数字楼层之后", () => {
    const rows = buildingFloorRows(
      [
        floorRoom({ room_id: "a", floor_no: "1", room_no: "101" }),
        floorRoom({ room_id: "b", floor_no: "J", room_no: "J01" }),
        floorRoom({ room_id: "c", floor_no: "3A", room_no: "3A01" }),
      ],
      { start_floor: 1, highest_floor: 1, skipped_floors: [], floor_overrides: [] },
    );
    expect(rows.map((row) => row.floorNo)).toEqual(["1", "3A", "J"]);
  });

  it("夹层这类中文楼层也能成行", () => {
    const rows = buildingFloorRows(
      [floorRoom({ room_id: "m", floor_no: "夹层", room_no: "M01" })],
      { start_floor: 1, highest_floor: 1, skipped_floors: [], floor_overrides: [] },
    );
    expect(rows.map((row) => row.floorNo)).toEqual(["夹层"]);
  });
});

describe("新增户号弹层允许字母与中文楼层", () => {
  it("不再使用数字键盘", () => {
    expect(sheet).not.toContain('input-type="number"');
  });

  it("提示文案给出字母楼层示例", () => {
    expect(sheet).toContain("J、3A");
  });

  it("提交时只对纯数字楼层校验范围", () => {
    const start = sheet.indexOf("async function submit");
    const body = sheet.slice(start, start + 1600);
    expect(body).toContain("/^-?\\d+$/.test(floor)");
    expect(body).toContain("floor_no: floor");
    // 非数字楼层不能走 Number() 转换
    expect(body).not.toContain("const floor = Number(");
  });

  it("空楼层与超长楼层仍然拦截", () => {
    const start = sheet.indexOf("async function submit");
    const body = sheet.slice(start, start + 1600);
    expect(body).toContain("请填写楼层");
    expect(body).toContain("楼层最多 16 个字");
  });
});

describe("楼层区间遍历不会死循环", () => {
  // 回归：generation 的 start_floor 若是字符串或缺失，`floor += 1` 会变成
  // 字符串拼接（"1" -> "11" -> "111"…），页面直接卡死、网格永久空白。
  const rooms = [
    floorRoom({ room_id: "a", floor_no: "1", room_no: "01" }),
    floorRoom({ room_id: "b", floor_no: "2", room_no: "01" }),
    floorRoom({ room_id: "c", floor_no: "9", room_no: "01" }),
    floorRoom({ room_id: "d", floor_no: "18", room_no: "01" }),
  ];

  it("字符串型 start/highest 也能正常出结果", () => {
    const rows = buildingFloorRows(
      rooms,
      { start_floor: "1", highest_floor: "18", skipped_floors: [], floor_overrides: [] } as never,
      { includeRefugeRows: true },
    );
    expect(rows.map((row) => row.floorNo)).toEqual(["1", "2", "9", "18"]);
  });

  it("start_floor 缺失时用房间自身楼层兜底", () => {
    const rows = buildingFloorRows(
      rooms,
      { highest_floor: 18, skipped_floors: [], floor_overrides: [] } as never,
      { includeRefugeRows: true },
    );
    expect(rows.length).toBe(4);
  });

  it("floor_overrides 缺失不抛错", () => {
    const rows = buildingFloorRows(
      rooms,
      { start_floor: 1, highest_floor: 18 } as never,
      { includeRefugeRows: true },
    );
    expect(rows.length).toBe(4);
  });

  it("避难层覆盖的起止为字符串时不会死循环", () => {
    const rows = buildingFloorRows(
      rooms,
      {
        start_floor: 1,
        highest_floor: 18,
        skipped_floors: [],
        floor_overrides: [{ start_floor: "4", end_floor: "5", usage: "refuge" }],
      } as never,
      { includeRefugeRows: true },
    );
    // 4/5 层没有房间，只应有避难占位；关键是能在毫秒级返回而不是卡死
    expect(rows.some((row) => row.kind === "refuge")).toBe(true);
  });
});
describe("服务端楼层输出类型兼容（旧版小程序）", () => {
  // 服务端对纯数字楼层输出 int（兼容旧版按 number 处理），
  // 字母/中文楼层输出 str。前端必须两种都能处理。
  const mixed = [
    floorRoom({ room_id: "a", floor_no: 1 as never, room_no: "01" }),
    floorRoom({ room_id: "b", floor_no: 2 as never, room_no: "01" }),
    floorRoom({ room_id: "c", floor_no: "J" as never, room_no: "J01" }),
  ];

  it("int 与 str 混合时仍能正确分组排序", () => {
    const rows = buildingFloorRows(
      mixed,
      { start_floor: 1, highest_floor: 2, skipped_floors: [], floor_overrides: [] },
      { includeRefugeRows: false },
    );
    expect(rows.map((row) => row.floorNo)).toEqual(["1", "2", "J"]);
  });

  it("compareFloorNo 同时接受 int 与 str", () => {
    expect(compareFloorNo(1, "2")).toBeLessThan(0);
    expect(compareFloorNo("2", 10)).toBeLessThan(0);
    expect(compareFloorNo(2, "J")).toBeLessThan(0);
  });

  it("floorSortKey 对 int 输入也返回数值档", () => {
    expect(floorSortKey(12)).toEqual([0, 12, ""]);
    expect(floorSortKey("J")).toEqual([1, 0, "J"]);
  });
});