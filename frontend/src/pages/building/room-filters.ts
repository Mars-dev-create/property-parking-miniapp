import type {
  CustomerType,
  LivingStatus,
  RoomBillingStatus,
  RoomGridItemData,
  RoomOwnerRegistrationStatus,
} from "@/services/buildings";
import { CUSTOMER_TYPE_OPTIONS, CUSTOMER_NATURE_OPTIONS, LIVING_STATUS_OPTIONS } from "./model";

/** 六个条件都是单选，null 表示「全部」。 */
export type RoomFilterState = {
  livingStatus: LivingStatus | null;
  billingStatus: RoomBillingStatus | null;
  floor: string | null;
  customerType: CustomerType | null;
  customerNature: number | null;
  ownerRegistration: RoomOwnerRegistrationStatus | null;
};

export type RoomFilterOption<T> = {
  value: T;
  label: string;
  /** 选择面板里展示的说明，只有客户类型与客户性质有。 */
  description?: string;
  color?: string;
};

export const ROOM_FILTER_ANY_LABEL = "全部";

export const ROOM_BILLING_OPTIONS: ReadonlyArray<RoomFilterOption<RoomBillingStatus>> = [
  { value: "not_created", label: "未出账" },
  { value: "unpaid", label: "未缴费" },
  { value: "partially_paid", label: "部分缴费" },
  { value: "overdue", label: "欠费" },
  { value: "paid", label: "已缴清" },
];

export const ROOM_LIVING_OPTIONS: ReadonlyArray<RoomFilterOption<LivingStatus>> =
  LIVING_STATUS_OPTIONS.map((option) => ({ value: option.value, label: option.label }));

export const ROOM_CUSTOMER_TYPE_OPTIONS: ReadonlyArray<RoomFilterOption<CustomerType>> =
  CUSTOMER_TYPE_OPTIONS.map((option) => ({
    value: option.value,
    label: option.label,
    description: option.description,
    color: option.color,
  }));

export const ROOM_CUSTOMER_NATURE_OPTIONS: ReadonlyArray<RoomFilterOption<number>> =
  CUSTOMER_NATURE_OPTIONS.map((option) => ({
    value: option.value,
    label: option.label,
    description: option.description,
    color: option.color,
  }));

export const ROOM_OWNER_REGISTRATION_OPTIONS: ReadonlyArray<
  RoomFilterOption<RoomOwnerRegistrationStatus>
> = [
  { value: "registered", label: "已登记" },
  { value: "not_registered", label: "未登记" },
];

export function defaultRoomFilters(): RoomFilterState {
  return {
    livingStatus: null,
    billingStatus: null,
    floor: null,
    customerType: null,
    customerNature: null,
    ownerRegistration: null,
  };
}

export function cloneRoomFilters(filters: RoomFilterState): RoomFilterState {
  return { ...filters };
}

export function activeRoomFilterCount(filters: RoomFilterState): number {
  return Object.values(filters).filter((value) => value !== null).length;
}

export function roomFiltersActive(filters: RoomFilterState): boolean {
  return activeRoomFilterCount(filters) > 0;
}

export function applyRoomFilters(
  rooms: readonly RoomGridItemData[],
  filters: RoomFilterState,
): RoomGridItemData[] {
  if (!roomFiltersActive(filters)) return [...rooms];
  return rooms.filter((room) => matchesRoomFilters(room, filters));
}

function matchesRoomFilters(room: RoomGridItemData, filters: RoomFilterState): boolean {
  if (filters.livingStatus !== null && room.living_status !== filters.livingStatus) return false;
  // 「欠费」不是一种 billing_status：后端只产出 not_created/unpaid/partially_paid/paid，
  // 逾期是独立的 is_overdue 布尔，账单状态本身仍是未缴类。按 billing_status 比会永远筛出 0 户。
  if (filters.billingStatus === "overdue") {
    if (room.is_overdue !== true) return false;
  } else if (filters.billingStatus !== null && room.billing_status !== filters.billingStatus) {
    return false;
  }
  // 服务端纯数字楼层输出 int、字母楼层输出 str，筛选态统一按字符串比较。
  if (filters.floor !== null && String(room.floor_no) !== filters.floor) return false;
  if (filters.customerType !== null && (room.customer_type ?? null) !== filters.customerType) {
    return false;
  }
  if (
    filters.customerNature !== null &&
    (room.customer_nature_score ?? null) !== filters.customerNature
  ) {
    return false;
  }
  if (
    filters.ownerRegistration !== null &&
    room.owner_registration_status !== filters.ownerRegistration
  ) {
    return false;
  }
  return true;
}

/** 下拉的选项文案，首项固定为「全部」。 */
export function roomFilterPickerRange<T>(
  options: ReadonlyArray<RoomFilterOption<T>>,
  format: (option: RoomFilterOption<T>) => string = (option) => option.label,
): string[] {
  return [ROOM_FILTER_ANY_LABEL, ...options.map((option) => format(option))];
}

/** 由选择器下标还原成条件值，0 表示「全部」。 */
export function roomFilterValueAt<T>(
  options: ReadonlyArray<RoomFilterOption<T>>,
  index: number,
): T | null {
  return index > 0 ? (options[index - 1]?.value ?? null) : null;
}

export function roomFilterLabel<T>(
  value: T | null,
  options: ReadonlyArray<RoomFilterOption<T>>,
): string {
  if (value === null) return ROOM_FILTER_ANY_LABEL;
  return options.find((option) => option.value === value)?.label ?? ROOM_FILTER_ANY_LABEL;
}
