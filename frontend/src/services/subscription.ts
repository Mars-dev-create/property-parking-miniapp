import { appConfig } from "@/config/env";
import { createSubscriptionSummary } from "@/domain/subscription/entitlement";
import { SubscriptionDomainError } from "@/domain/subscription/errors";
import type {
  PaymentSimulationResult,
  SimulatePurchaseOutput,
  SubscriptionPlan,
  SubscriptionPlanCode,
  SubscriptionSummary,
} from "@/domain/subscription/types";
import type { StorageDriver } from "@/repositories/assets/storage";
import {
  createSubscriptionRepository,
  type SubscriptionRepository,
} from "@/repositories/subscription";

export interface SimulatePaymentCommand {
  tenantId: string;
  planCode: SubscriptionPlanCode;
  result: PaymentSimulationResult;
  idempotencyKey: string;
}

export class SubscriptionService {
  constructor(
    private readonly repository: SubscriptionRepository,
    private readonly clock: () => string = () => new Date().toISOString(),
    private readonly simulationEnabled = appConfig.environment === "development",
  ) {}

  async listPlans(): Promise<SubscriptionPlan[]> {
    return this.repository.listPlans();
  }

  async loadSummary(tenantId: string): Promise<SubscriptionSummary> {
    const now = this.clock();
    return createSubscriptionSummary(
      await this.repository.getSubscription(tenantId, now),
      now,
    );
  }

  async ensureTrial(
    tenantId: string,
    createdAt: string = this.clock(),
  ): Promise<SubscriptionSummary> {
    const subscription = await this.repository.ensureTrialGranted(tenantId, createdAt);
    return createSubscriptionSummary(subscription, createdAt);
  }

  async simulatePayment(command: SimulatePaymentCommand): Promise<{
    output: SimulatePurchaseOutput;
    summary: SubscriptionSummary;
  }> {
    if (!this.simulationEnabled) {
      throw new SubscriptionDomainError(
        "PAYMENT_NOT_AVAILABLE",
        "当前环境未接入正式支付，请联系管理员",
      );
    }
    const paidAt = this.clock();
    const output = await this.repository.simulatePurchase({
      ...command,
      paidAt,
    });
    return {
      output,
      summary: createSubscriptionSummary(output.subscription, paidAt),
    };
  }

  async resetDemoData(): Promise<void> {
    await this.repository.resetDemoData();
  }
}

let defaultService: SubscriptionService | null = null;
let previewService: SubscriptionService | null = null;

export function getSubscriptionService(storage?: StorageDriver): SubscriptionService {
  if (storage) {
    previewService ??= new SubscriptionService(createSubscriptionRepository(storage));
    return previewService;
  }
  defaultService ??= new SubscriptionService(createSubscriptionRepository());
  return defaultService;
}
