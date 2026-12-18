export type SubscriptionStatus =
  | "none"
  | "trial"
  | "active"
  | "expiring"
  | "expired";

export type SubscriptionPlanCode = "monthly" | "quarterly" | "yearly";

export type SubscriptionSource = "local_demo" | "remote";

export type VipEntitlement =
  | "shop.write"
  | "shop.advanced"
  | "parking.write"
  | "statistics.export"
  | "member.manage";

export type VipScene = "shop" | "parking" | "statistics" | "member";

export type PaymentSimulationResult = "success" | "cancelled" | "failed";

export interface SubscriptionPlan {
  code: SubscriptionPlanCode;
  name: string;
  priceCents: number;
  originalPriceCents: number;
  durationMonths: number;
  badge: string | null;
  enabled: boolean;
}

export interface OrganizationSubscription {
  tenantId: string;
  status: SubscriptionStatus;
  planCode: SubscriptionPlanCode | "trial" | null;
  startsAt: string | null;
  expiresAt: string | null;
  trialGrantedAt: string | null;
  version: number;
  updatedAt: string;
  source: SubscriptionSource;
  entitlements?: VipEntitlement[];
}

export interface SubscriptionSummary extends OrganizationSubscription {
  entitlements: VipEntitlement[];
  daysRemaining: number | null;
  isVip: boolean;
  isExpiring: boolean;
}

export interface PaymentRecord {
  id: string;
  idempotencyKey: string;
  tenantId: string;
  planCode: SubscriptionPlanCode;
  amountCents: number;
  result: PaymentSimulationResult;
  requestedAt: string;
  completedAt: string;
  subscriptionVersion: number | null;
}

export interface SimulatePurchaseInput {
  tenantId: string;
  planCode: SubscriptionPlanCode;
  result: PaymentSimulationResult;
  paidAt: string;
  idempotencyKey: string;
}

export interface SimulatePurchaseOutput {
  payment: PaymentRecord;
  subscription: OrganizationSubscription;
  replayed: boolean;
}

export interface SubscriptionStateV1 {
  subscriptions: Record<string, OrganizationSubscription>;
}

export interface SubscriptionPaymentsStateV1 {
  payments: PaymentRecord[];
}

export const ALL_VIP_ENTITLEMENTS: readonly VipEntitlement[] = [
  "shop.write",
  "shop.advanced",
  "parking.write",
  "statistics.export",
  "member.manage",
];
