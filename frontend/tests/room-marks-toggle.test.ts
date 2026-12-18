import { describe, expect, it } from "vitest";

import { pickMarkToggleTargets } from "@/pages/building/model";
import type { RoomFeatureItemData } from "@/services/buildings";

function feature(
  code: string,
  presence: RoomFeatureItemData["presence"] = "unregistered",
): RoomFeatureItemData {
  return {
    code: code as RoomFeatureItemData["code"],
    label: code,
    group: "people",
    value_kind: "flag",
    unit: null,
    definition: "",
    display_order: 0,
    grid_visible: true,
    presence,
    quantity: null,
    flag_value: null,
    has_note: false,
    note: null,
    verified_at: null,
    verified_by_member_id: null,
    verified_by_name: null,
    version: 1,
  };
}

describe("pickMarkToggleTargets", () => {
  it("多 feature 对应同一 mark（宠物）时选中第一个未选中的项", () => {
    const items = [feature("pet_dog"), feature("pet_cat"), feature("pet_other")];
    const targets = pickMarkToggleTargets(items, "pet");
    expect(targets.map((item) => item.code)).toEqual(["pet_dog"]);
  });

  it("已选中时返回全部选中的项（用于取消选择）", () => {
    const items = [feature("pet_dog", "present"), feature("pet_cat", "present")];
    const targets = pickMarkToggleTargets(items, "pet");
    expect(targets.map((item) => item.code)).toEqual(["pet_dog", "pet_cat"]);
  });

  it("同名 mark（党员）直接命中", () => {
    const items = [feature("party_member"), feature("pet_dog")];
    const targets = pickMarkToggleTargets(items, "party_member");
    expect(targets.map((item) => item.code)).toEqual(["party_member"]);
  });

  it("无对应 feature 时返回空数组", () => {
    const targets = pickMarkToggleTargets([feature("pet_dog")], "vehicle");
    expect(targets).toEqual([]);
  });
});
