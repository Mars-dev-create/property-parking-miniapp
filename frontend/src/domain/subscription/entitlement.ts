import { getDaysRemaining, resolveSubscriptionStatus } from "./date-rules";
import type {
  OrganizationSubscription,
  SubscriptionSummary,
  VipEntitlement,
  VipScene,
} from "./types";
import { ALL_VIP_ENTITLEMENTS } from "./types";

const SCENE_ENTITLEMENT: Record<VipScene, VipEntitlement> = {
  shop: "shop.write",
  parking: "parking.write",
  statistics: "statistics.export",
  member: "member.manage",
};

export function listSubscriptionEntitlements(
  subscription: OrganizationSubscription,
  now: string,
): VipEntitlement[] {
  const status = resolveSubscriptionStatus(subscription, now);
  if (status !== "trial" && status !== "active" && status !== "expiring") {
    return [];
  }
  return subscription.source === "remote" && subscription.entitlements
    ? [...subscription.entitlements]
    : [...ALL_VIP_ENTITLEMENTS];
}

export function hasVipEntitlement(
  subscription: OrganizationSubscription,
  entitlement: VipEntitlement,
  now: string,
): boolean {
  return listSubscriptionEntitlements(subscription, now).includes(entitlement);
}

export function getSceneEntitlement(scene: VipScene): VipEntitlement {
  return SCENE_ENTITLEMENT[scene];
}

export function createSubscriptionSummary(
  subscription: OrganizationSubscription,
  now: string,
): SubscriptionSummary {
  const status = resolveSubscriptionStatus(subscription, now);
  const entitlements = listSubscriptionEntitlements(subscription, now);
  return {
    ...subscription,
    status,
    entitlements,
    daysRemaining: getDaysRemaining(subscription.expiresAt, now),
    isVip: entitlements.length > 0,
    isExpiring: status === "expiring",
  };
}
