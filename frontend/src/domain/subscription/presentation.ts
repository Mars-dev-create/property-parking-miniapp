import type {
  OrganizationSubscription,
  PaymentSimulationResult,
  SubscriptionStatus,
} from "./types";

export const SUBSCRIPTION_STATUS_LABELS: Record<SubscriptionStatus, string> = {
  none: "未开通",
  trial: "免费试用中",
  active: "VIP 有效",
  expiring: "即将到期",
  expired: "已到期",
};

export const PAYMENT_RESULT_COPY: Record<
  PaymentSimulationResult,
  { title: string; description: string }
> = {
  success: { title: "开通成功", description: "当前组织的 VIP 权益已立即生效。" },
  cancelled: { title: "支付已取消", description: "套餐和到期时间没有变化，可重新发起。" },
  failed: { title: "支付未完成", description: "套餐和到期时间没有变化，请稍后重试。" },
};

export function formatPriceCents(value: number): string {
  return (value / 100).toFixed(value % 100 === 0 ? 0 : 1);
}

export function formatSubscriptionDate(value: string | null): string {
  if (!value) return "--";
  const date = new Date(value);
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}.${month}.${day}`;
}

export function getSubscriptionPlanLabel(
  subscription: Pick<OrganizationSubscription, "planCode">,
): string {
  if (subscription.planCode === "trial") return "1 个月免费试用";
  if (subscription.planCode === "monthly") return "月卡";
  if (subscription.planCode === "quarterly") return "季卡";
  if (subscription.planCode === "yearly") return "年卡";
  return "免费版";
}
