import type { VipEntitlement, VipScene } from "./types";

export type SubscriptionErrorCode =
  | "PLAN_NOT_FOUND"
  | "PLAN_DISABLED"
  | "IDEMPOTENCY_CONFLICT"
  | "ENTITLEMENT_REQUIRED"
  | "INVALID_TENANT"
  | "PAYMENT_NOT_AVAILABLE";

export class SubscriptionDomainError extends Error {
  constructor(
    readonly code: SubscriptionErrorCode,
    message: string,
  ) {
    super(message);
    this.name = "SubscriptionDomainError";
  }
}

export class VipEntitlementRequiredError extends SubscriptionDomainError {
  constructor(
    readonly entitlement: VipEntitlement,
    readonly scene: VipScene,
  ) {
    super("ENTITLEMENT_REQUIRED", "当前操作需要开通 VIP 会员");
    this.name = "VipEntitlementRequiredError";
  }
}

export function getSubscriptionErrorMessage(error: unknown): string {
  if (error instanceof SubscriptionDomainError) return error.message;
  return "会员服务暂时不可用，请稍后重试";
}
