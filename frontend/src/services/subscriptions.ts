import { request } from "@/api/request";

export type SubscriptionStatus =
  | "trial"
  | "active"
  | "grace"
  | "cancelled"
  | "expired";
export type SubscriptionAccessMode = "full" | "read_only";
export type EntitlementKind = "boolean" | "limit";

export type PlanPrice = {
  currency: string;
  monthly_cents: number | null;
  quarterly_cents: number | null;
  annual_cents: number | null;
  billing_period_months: number;
  purchasable: boolean;
};

export type PlanEntitlement = {
  code: string;
  name: string;
  description: string;
  kind: EntitlementKind;
  value: boolean | number;
};

export type Plan = {
  plan_id: string;
  code: string;
  name: string;
  trial_days: number;
  price: PlanPrice;
  entitlements: PlanEntitlement[];
};

export type CurrentSubscription = {
  subscription_id: string;
  tenant_id: string;
  status: SubscriptionStatus;
  source: "trial" | "admin" | "purchase";
  starts_at: string;
  ends_at: string;
  grace_ends_at: string | null;
  access_ends_at: string;
  remaining_days: number;
  access_mode: SubscriptionAccessMode;
  plan: Plan;
};

export type EffectiveEntitlement = PlanEntitlement & {
  available: boolean;
  write_allowed: boolean;
};

export type CurrentEntitlements = {
  subscription_id: string;
  tenant_id: string;
  plan_code: string;
  subscription_status: SubscriptionStatus;
  access_mode: SubscriptionAccessMode;
  access_ends_at: string;
  entitlements: EffectiveEntitlement[];
};

export type SubscriptionOverview = {
  plans: Plan[];
  subscription: CurrentSubscription;
  entitlements: CurrentEntitlements;
};

const statusLabels: Record<SubscriptionStatus, string> = {
  trial: "试用中",
  active: "服务中",
  grace: "宽限期",
  cancelled: "已取消，周期内可用",
  expired: "已到期",
};

export function subscriptionStatusLabel(status: SubscriptionStatus): string {
  return statusLabels[status];
}

export function subscriptionStatusTone(
  status: SubscriptionStatus,
): "success" | "warning" | "error" {
  if (status === "trial" || status === "active") return "success";
  if (status === "grace" || status === "cancelled") return "warning";
  return "error";
}

export function accessModeLabel(mode: SubscriptionAccessMode): string {
  return mode === "full" ? "可正常使用" : "仅可查看历史数据";
}

export function subscriptionDateLabel(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
}

function moneyLabel(cents: number, currency: string): string {
  const amount = cents / 100;
  const formatted = Number.isInteger(amount)
    ? amount.toFixed(0)
    : String(Number(amount.toFixed(2)));
  return currency === "CNY" ? `¥${formatted}` : `${currency} ${formatted}`;
}

function planCyclePrice(plan: Plan): number | null {
  const candidates = [
    plan.price.monthly_cents,
    plan.price.quarterly_cents,
    plan.price.annual_cents,
  ];
  return candidates.find((value): value is number => typeof value === "number" && value > 0) ?? null;
}

function planPeriodLabel(months: number): string {
  if (months === 3) return "季";
  if (months === 12) return "年";
  return "月";
}

export function planPriceLabel(plan: Plan): string {
  if (!plan.price.purchasable) {
    return plan.trial_days > 0 ? `${plan.trial_days} 天试用` : "暂不单独销售";
  }
  const price = planCyclePrice(plan);
  if (price === null) return "联系开通";
  const months = plan.price.billing_period_months || 1;
  return `${moneyLabel(price, plan.price.currency)}/${planPeriodLabel(months)}`;
}

export function planSecondaryPriceLabel(plan: Plan): string {
  if (!plan.price.purchasable) return "";
  const price = planCyclePrice(plan);
  const months = plan.price.billing_period_months || 1;
  if (price === null || months <= 1) return "";
  const perMonth = Math.round(price / months);
  return `折合 ${moneyLabel(perMonth, plan.price.currency)}/月`;
}

export function entitlementValueLabel(item: EffectiveEntitlement): string {
  if (item.kind === "limit") {
    const unit =
      item.code === "members.limit"
        ? "人"
        : item.code === "data.records.limit"
          ? "条"
          : "项";
    return typeof item.value === "number"
      ? `${item.value.toLocaleString("zh-CN")} ${unit}`
      : `0 ${unit}`;
  }
  if (!item.available) return "未包含";
  return item.write_allowed ? "可使用" : "仅查看";
}

export function entitlementStateTone(
  item: EffectiveEntitlement,
): "success" | "warning" | "muted" {
  if (!item.available) return "muted";
  return item.write_allowed ? "success" : "warning";
}

export function visiblePlanFeatures(plan: Plan): string {
  const included = plan.entitlements
    .filter((item) => item.kind === "boolean" && item.value === true)
    .map((item) => item.name);
  return included.slice(0, 4).join("、") || "基础物业管理能力";
}

export async function listPlans(): Promise<Plan[]> {
  const response = await request<Plan[]>({ path: "/plans" });
  return response.data;
}

export async function getCurrentSubscription(): Promise<CurrentSubscription> {
  const response = await request<CurrentSubscription>({
    path: "/subscription/current",
  });
  return response.data;
}

export async function getCurrentEntitlements(): Promise<CurrentEntitlements> {
  const response = await request<CurrentEntitlements>({
    path: "/entitlements/current",
  });
  return response.data;
}

export async function getSubscriptionOverview(): Promise<SubscriptionOverview> {
  const [plans, subscription, entitlements] = await Promise.all([
    listPlans(),
    getCurrentSubscription(),
    getCurrentEntitlements(),
  ]);
  return { plans, subscription, entitlements };
}


export type BillingCycle = "monthly" | "quarterly" | "annual";

export type SubscriptionOrder = {
  order_id: string;
  tenant_id: string;
  plan_id: string;
  plan_code: string;
  plan_name: string;
  billing_cycle: BillingCycle;
  amount_cents: number;
  currency: string;
  status:
    | "pending"
    | "paid"
    | "failed"
    | "expired"
    | "cancelled"
    | "refund_pending"
    | "refunded";
  provider: "huifu";
  req_seq_id: string;
  provider_order_id: string | null;
  provider_transaction_id: string | null;
  pay_params: Record<string, string> | null;
  expires_at: string;
  paid_at: string | null;
  failure_message: string | null;
  created_at: string;
};

export function planAmountForCycle(plan: Plan, cycle: BillingCycle): number | null {
  const value =
    cycle === "monthly"
      ? plan.price.monthly_cents
      : cycle === "quarterly"
        ? plan.price.quarterly_cents
        : plan.price.annual_cents;
  return typeof value === "number" && value > 0 ? value : null;
}

export function planPriceForCycleLabel(plan: Plan, cycle: BillingCycle): string {
  const amount = planAmountForCycle(plan, cycle);
  if (amount === null) return "该周期未开放";
  return `${moneyLabel(amount, plan.price.currency)}/${cycle === "annual" ? "年" : cycle === "quarterly" ? "季" : "月"}`;
}

export function billingCycleLabel(cycle: BillingCycle): string {
  return cycle === "annual" ? "按年" : cycle === "quarterly" ? "按季" : "按月";
}

export async function createSubscriptionOrder(
  planCode: string,
  billingCycle: BillingCycle,
): Promise<SubscriptionOrder> {
  const response = await request<SubscriptionOrder>({
    path: "/subscriptions/orders",
    method: "POST",
    data: { plan_code: planCode, billing_cycle: billingCycle },
  });
  return response.data;
}

export async function getSubscriptionOrder(orderId: string): Promise<SubscriptionOrder> {
  const response = await request<SubscriptionOrder>({
    path: `/subscriptions/orders/${encodeURIComponent(orderId)}`,
  });
  return response.data;
}

export type SubscriptionRefund = {
  refund_id: string;
  order_id: string;
  amount_cents: number;
  status: string;
  provider_refund_id: string | null;
  created_at: string;
};

export async function refundSubscriptionOrder(
  orderId: string,
  reason: string,
  amountCents?: number,
): Promise<SubscriptionRefund> {
  const response = await request<SubscriptionRefund>({
    path: `/subscriptions/orders/${encodeURIComponent(orderId)}/actions/refund`,
    method: "POST",
    data: { reason, ...(amountCents ? { amount_cents: amountCents } : {}) },
  });
  return response.data;
}
