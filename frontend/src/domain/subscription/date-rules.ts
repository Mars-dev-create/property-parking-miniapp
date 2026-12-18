import type {
  OrganizationSubscription,
  SubscriptionStatus,
} from "./types";

const SHANGHAI_OFFSET_MS = 8 * 60 * 60 * 1000;
const DAY_MS = 24 * 60 * 60 * 1000;

function parseTimestamp(value: string): number {
  const timestamp = Date.parse(value);
  if (!Number.isFinite(timestamp)) {
    throw new TypeError(`无效的时间：${value}`);
  }
  return timestamp;
}

function daysInUtcMonth(year: number, monthIndex: number): number {
  return new Date(Date.UTC(year, monthIndex + 1, 0)).getUTCDate();
}

// 中国大陆没有夏令时，固定 +08:00 可稳定计算业务自然月。
export function addNaturalMonths(isoTime: string, months: number): string {
  if (!Number.isInteger(months) || months <= 0) {
    throw new RangeError("自然月数量必须是大于 0 的整数");
  }
  const shanghaiTime = new Date(parseTimestamp(isoTime) + SHANGHAI_OFFSET_MS);
  const year = shanghaiTime.getUTCFullYear();
  const month = shanghaiTime.getUTCMonth();
  const day = shanghaiTime.getUTCDate();
  const targetMonthValue = month + months;
  const targetYear = year + Math.floor(targetMonthValue / 12);
  const targetMonth = ((targetMonthValue % 12) + 12) % 12;
  const targetDay = Math.min(day, daysInUtcMonth(targetYear, targetMonth));
  const targetShanghaiTimestamp = Date.UTC(
    targetYear,
    targetMonth,
    targetDay,
    shanghaiTime.getUTCHours(),
    shanghaiTime.getUTCMinutes(),
    shanghaiTime.getUTCSeconds(),
    shanghaiTime.getUTCMilliseconds(),
  );
  return new Date(targetShanghaiTimestamp - SHANGHAI_OFFSET_MS).toISOString();
}

export function getDaysRemaining(expiresAt: string | null, now: string): number | null {
  if (!expiresAt) return null;
  return Math.max(0, Math.ceil((parseTimestamp(expiresAt) - parseTimestamp(now)) / DAY_MS));
}

export function resolveSubscriptionStatus(
  subscription: Pick<OrganizationSubscription, "planCode" | "expiresAt">,
  now: string,
): SubscriptionStatus {
  if (!subscription.expiresAt || !subscription.planCode) return "none";
  const remainingMs = parseTimestamp(subscription.expiresAt) - parseTimestamp(now);
  if (remainingMs <= 0) return "expired";
  if (remainingMs <= 7 * DAY_MS) return "expiring";
  return subscription.planCode === "trial" ? "trial" : "active";
}

export function refreshSubscriptionStatus(
  subscription: OrganizationSubscription,
  now: string,
): OrganizationSubscription {
  return {
    ...subscription,
    status: resolveSubscriptionStatus(subscription, now),
  };
}

export function getRenewalBase(
  subscription: OrganizationSubscription,
  paidAt: string,
): string {
  return subscription.expiresAt &&
    parseTimestamp(subscription.expiresAt) > parseTimestamp(paidAt)
    ? subscription.expiresAt
    : paidAt;
}
