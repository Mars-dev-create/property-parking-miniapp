import type {
  OrganizationSubscription,
  PaymentRecord,
  SimulatePurchaseInput,
  SimulatePurchaseOutput,
  SubscriptionPlan,
} from "@/domain/subscription/types";

export interface SubscriptionRepository {
  listPlans(): Promise<SubscriptionPlan[]>;
  getSubscription(
    tenantId: string,
    now?: string,
  ): Promise<OrganizationSubscription>;
  ensureTrialGranted(
    tenantId: string,
    createdAt: string,
  ): Promise<OrganizationSubscription>;
  simulatePurchase(input: SimulatePurchaseInput): Promise<SimulatePurchaseOutput>;
  listPayments(tenantId: string): Promise<PaymentRecord[]>;
  resetDemoData(): Promise<void>;
}
