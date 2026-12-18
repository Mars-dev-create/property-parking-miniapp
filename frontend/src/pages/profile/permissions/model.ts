import type { ProfilePermissionAccessData } from "@/services/profile";

export type PermissionDisplayState =
  | "available"
  | "role-denied"
  | "plan-locked"
  | "read-only";

const READ_PERMISSIONS = new Set([
  "building.read",
  "parking.read",
  "shop.read",
  "statistics.read",
  "room_feature.read",
  "room_feature.statistics",
]);

export function permissionDisplayState(
  permission: ProfilePermissionAccessData,
): PermissionDisplayState {
  if (!permission.granted) return "role-denied";
  if (!permission.entitlement_available) return "plan-locked";
  if (!permission.entitlement_write_allowed && !READ_PERMISSIONS.has(permission.code)) {
    return "read-only";
  }
  return "available";
}

export function permissionDisplayLabel(state: PermissionDisplayState): string {
  if (state === "role-denied") return "角色未授权";
  if (state === "plan-locked") return "套餐未开通";
  if (state === "read-only") return "只读受限";
  return "可用";
}
