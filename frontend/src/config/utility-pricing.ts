import type { UtilityType } from "@/services/utilities";

/**
 * 录表页的默认单价只是可编辑预填值，真正的金额快照由后端在发布读数时保存。
 * 所有录水电入口必须共用同一组默认值，避免同一小区同一月出现两种单价。
 */
export const DEFAULT_UTILITY_UNIT_PRICES: Readonly<Record<UtilityType, string>> = Object.freeze({
  water: "3.5000",
  electricity: "0.5500",
});

export function defaultUtilityUnitPrice(type: UtilityType): string {
  return DEFAULT_UTILITY_UNIT_PRICES[type];
}
