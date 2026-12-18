import { appConfig } from "@/config/env";
import {
  getSceneEntitlement,
  hasVipEntitlement,
} from "@/domain/subscription/entitlement";
import { VipEntitlementRequiredError } from "@/domain/subscription/errors";
import type {
  VipEntitlement,
  VipScene,
} from "@/domain/subscription/types";
import {
  createSubscriptionRepository,
  type SubscriptionRepository,
} from "@/repositories/subscription";

const ENTITLEMENT_SCENE: Record<VipEntitlement, VipScene> = {
  "shop.write": "shop",
  "shop.advanced": "shop",
  "parking.write": "parking",
  "statistics.export": "statistics",
  "member.manage": "member",
};

export interface VipAccessGuard {
  require(entitlement: VipEntitlement): Promise<void>;
}

export class VipAccessService {
  constructor(
    private readonly repository: SubscriptionRepository,
    private readonly clock: () => string = () => new Date().toISOString(),
  ) {}

  async can(tenantId: string, entitlement: VipEntitlement): Promise<boolean> {
    if (!appConfig.vipEnabled) return true;
    const now = this.clock();
    const subscription = await this.repository.getSubscription(tenantId, now);
    return hasVipEntitlement(subscription, entitlement, now);
  }

  async requireEntitlement(
    tenantId: string,
    entitlement: VipEntitlement,
  ): Promise<void> {
    if (!(await this.can(tenantId, entitlement))) {
      throw new VipEntitlementRequiredError(
        entitlement,
        ENTITLEMENT_SCENE[entitlement],
      );
    }
  }
}

export function createVipAccessService(
  repository: SubscriptionRepository = createSubscriptionRepository(),
): VipAccessService {
  return new VipAccessService(repository);
}

export function createTenantVipGuard(
  tenantId: string,
  service: VipAccessService = createVipAccessService(),
): VipAccessGuard {
  return {
    require: (entitlement) => service.requireEntitlement(tenantId, entitlement),
  };
}

export function buildVipBenefitsUrl(
  scene: VipScene,
  redirect?: string,
): string {
  const query = [`scene=${encodeURIComponent(scene)}`];
  if (redirect) query.push(`redirect=${encodeURIComponent(redirect)}`);
  return `/pages/profile/subscription/index?${query.join("&")}`;
}

export function getEntitlementForScene(scene: VipScene): VipEntitlement {
  return getSceneEntitlement(scene);
}
