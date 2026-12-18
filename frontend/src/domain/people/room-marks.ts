import type { RoomFeatureCode } from "@/services/buildings";

export const ROOM_MARK_CODES = [
  "party_member",
  "elderly",
  "child",
  "pet",
  "disabled",
  "low_income_household",
  "for_sale",
  "vehicle",
] as const;

export type RoomMarkCode = (typeof ROOM_MARK_CODES)[number];

export const ROOM_MARK_COLORS: Record<RoomMarkCode, string> = {
  party_member: "#e23d3d",
  elderly: "#f08a24",
  child: "#3d8bfd",
  pet: "#22a06b",
  disabled: "#7b61ff",
  low_income_household: "#c45c26",
  for_sale: "#d948a0",
  vehicle: "#1f8a8a",
};

export const ROOM_MARK_LABELS: Record<RoomMarkCode, string> = {
  party_member: "党员",
  elderly: "老人",
  child: "小孩",
  pet: "宠物",
  disabled: "残障",
  low_income_household: "低保",
  for_sale: "在售",
  vehicle: "车辆",
};

export const ROOM_MARK_HINTS: Record<RoomMarkCode, string> = {
  party_member: "党",
  elderly: "老",
  child: "孩",
  pet: "宠",
  disabled: "残",
  low_income_household: "保",
  for_sale: "售",
  vehicle: "车",
};

export function roomMarkColor(code: string): string {
  return ROOM_MARK_COLORS[code as RoomMarkCode] ?? "#8a8a8a";
}

export function roomMarkLabel(code: string): string {
  return ROOM_MARK_LABELS[code as RoomMarkCode] ?? code;
}

export function roomMarkHint(code: string): string {
  return ROOM_MARK_HINTS[code as RoomMarkCode] ?? roomMarkLabel(code).slice(0, 1);
}

export function isRoomMarkCode(code: RoomFeatureCode | string): code is RoomMarkCode {
  return (ROOM_MARK_CODES as readonly string[]).includes(code);
}

export function roomFeatureCodeToMark(code: string): RoomMarkCode | null {
  if (isRoomMarkCode(code)) return code;
  if (code === "pet_cat" || code === "pet_dog" || code === "pet_other") return "pet";
  return null;
}
