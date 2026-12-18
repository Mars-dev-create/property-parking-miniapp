import { SubscriptionDomainError } from "@/domain/subscription/errors";
import {
  addNaturalMonths,
  getRenewalBase,
  refreshSubscriptionStatus,
} from "@/domain/subscription/date-rules";
import { createPaymentId } from "@/domain/subscription/payment";
import type {
  OrganizationSubscription,
  PaymentRecord,
  SimulatePurchaseInput,
  SimulatePurchaseOutput,
  SubscriptionPaymentsStateV1,
  SubscriptionPlan,
  SubscriptionStateV1,
} from "@/domain/subscription/types";
import type { StorageDriver } from "@/repositories/assets/storage";
import { UniStorageDriver } from "@/repositories/assets/storage";

import type { SubscriptionRepository } from "./contracts";

const SUBSCRIPTIONS_KEY = "property-parking:subscriptions:v1";
const PLANS_KEY = "property-parking:subscription-plans:v1";
const PAYMENTS_KEY = "property-parking:subscription-payments:v1";

interface EnvelopeV1<T> {
  schemaVersion: 1;
  data: T;
}

const DEFAULT_PLANS: readonly SubscriptionPlan[] = [
  {
    code: "monthly",
    name: "月卡",
    priceCents: 990,
    originalPriceCents: 1990,
    durationMonths: 1,
    badge: null,
    enabled: true,
  },
  {
    code: "quarterly",
    name: "季卡",
    priceCents: 2490,
    originalPriceCents: 5970,
    durationMonths: 3,
    badge: "最受欢迎",
    enabled: true,
  },
  {
    code: "yearly",
    name: "年卡",
    priceCents: 8990,
    originalPriceCents: 23880,
    durationMonths: 12,
    badge: "超值优惠",
    enabled: true,
  },
];

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function emptySubscriptionState(): SubscriptionStateV1 {
  return { subscriptions: {} };
}

function emptyPaymentsState(): SubscriptionPaymentsStateV1 {
  return { payments: [] };
}

function assertTenantId(tenantId: string): void {
  if (!tenantId.trim()) {
    throw new SubscriptionDomainError("INVALID_TENANT", "缺少物业组织信息");
  }
}

function createEmptySubscription(tenantId: string, now: string): OrganizationSubscription {
  return {
    tenantId,
    status: "none",
    planCode: null,
    startsAt: null,
    expiresAt: null,
    trialGrantedAt: null,
    version: 0,
    updatedAt: now,
    source: "local_demo",
  };
}

export class LocalSubscriptionRepository implements SubscriptionRepository {
  constructor(
    private readonly storage: StorageDriver = new UniStorageDriver(),
  ) {}

  async listPlans(): Promise<SubscriptionPlan[]> {
    const stored = this.readPlans();
    return clone(stored.filter((plan) => plan.enabled));
  }

  async getSubscription(
    tenantId: string,
    now: string = new Date().toISOString(),
  ): Promise<OrganizationSubscription> {
    assertTenantId(tenantId);
    const stored = this.readSubscriptions().subscriptions[tenantId];
    return refreshSubscriptionStatus(
      stored ? clone(stored) : createEmptySubscription(tenantId, now),
      now,
    );
  }

  async ensureTrialGranted(
    tenantId: string,
    createdAt: string,
  ): Promise<OrganizationSubscription> {
    assertTenantId(tenantId);
    const state = this.readSubscriptions();
    const current = state.subscriptions[tenantId];
    if (current?.trialGrantedAt || (current && current.planCode !== null)) {
      return refreshSubscriptionStatus(clone(current), createdAt);
    }
    const trial: OrganizationSubscription = {
      tenantId,
      status: "trial",
      planCode: "trial",
      startsAt: createdAt,
      expiresAt: addNaturalMonths(createdAt, 1),
      trialGrantedAt: createdAt,
      version: (current?.version ?? 0) + 1,
      updatedAt: createdAt,
      source: "local_demo",
    };
    state.subscriptions[tenantId] = trial;
    this.writeSubscriptions(state);
    return clone(trial);
  }

  async simulatePurchase(input: SimulatePurchaseInput): Promise<SimulatePurchaseOutput> {
    assertTenantId(input.tenantId);
    const plan = this.readPlans().find((item) => item.code === input.planCode);
    if (!plan) {
      throw new SubscriptionDomainError("PLAN_NOT_FOUND", "未找到所选会员套餐");
    }
    if (!plan.enabled) {
      throw new SubscriptionDomainError("PLAN_DISABLED", "所选会员套餐暂不可购买");
    }

    const paymentsState = this.readPayments();
    const previous = paymentsState.payments.find(
      (payment) => payment.idempotencyKey === input.idempotencyKey,
    );
    if (previous) {
      const isSameRequest =
        previous.tenantId === input.tenantId &&
        previous.planCode === input.planCode &&
        previous.result === input.result;
      if (!isSameRequest) {
        throw new SubscriptionDomainError(
          "IDEMPOTENCY_CONFLICT",
          "同一支付请求标识对应了不同的套餐或结果",
        );
      }
      return {
        payment: clone(previous),
        subscription: await this.getSubscription(input.tenantId, input.paidAt),
        replayed: true,
      };
    }

    const subscriptionsState = this.readSubscriptions();
    const originalSubscriptionsState = clone(subscriptionsState);
    const current = subscriptionsState.subscriptions[input.tenantId] ??
      createEmptySubscription(input.tenantId, input.paidAt);
    let subscription = refreshSubscriptionStatus(current, input.paidAt);
    if (input.result === "success") {
      const renewalBase = getRenewalBase(subscription, input.paidAt);
      subscription = {
        ...subscription,
        status: "active",
        planCode: plan.code,
        startsAt: subscription.startsAt ?? input.paidAt,
        expiresAt: addNaturalMonths(renewalBase, plan.durationMonths),
        version: subscription.version + 1,
        updatedAt: input.paidAt,
        source: "local_demo",
      };
      subscriptionsState.subscriptions[input.tenantId] = subscription;
    }

    const payment: PaymentRecord = {
      id: createPaymentId(input.idempotencyKey),
      idempotencyKey: input.idempotencyKey,
      tenantId: input.tenantId,
      planCode: input.planCode,
      amountCents: plan.priceCents,
      result: input.result,
      requestedAt: input.paidAt,
      completedAt: input.paidAt,
      subscriptionVersion:
        input.result === "success" ? subscription.version : null,
    };

    paymentsState.payments.push(payment);
    try {
      if (input.result === "success") this.writeSubscriptions(subscriptionsState);
      this.writePayments(paymentsState);
    } catch (error) {
      // 本地 Storage 没有跨 key 事务，支付记录写入失败时补偿回滚订阅。
      if (input.result === "success") this.writeSubscriptions(originalSubscriptionsState);
      throw error;
    }
    return {
      payment: clone(payment),
      subscription: refreshSubscriptionStatus(clone(subscription), input.paidAt),
      replayed: false,
    };
  }

  async listPayments(tenantId: string): Promise<PaymentRecord[]> {
    assertTenantId(tenantId);
    return clone(
      this.readPayments().payments.filter((payment) => payment.tenantId === tenantId),
    );
  }

  async resetDemoData(): Promise<void> {
    this.storage.removeItem(SUBSCRIPTIONS_KEY);
    this.storage.removeItem(PLANS_KEY);
    this.storage.removeItem(PAYMENTS_KEY);
  }

  private readPlans(): SubscriptionPlan[] {
    const raw = this.storage.getItem(PLANS_KEY);
    if (!raw) {
      this.writePlans([...DEFAULT_PLANS]);
      return clone([...DEFAULT_PLANS]);
    }
    try {
      const parsed = JSON.parse(raw) as EnvelopeV1<SubscriptionPlan[]> | SubscriptionPlan[];
      const plans = Array.isArray(parsed) ? parsed : parsed.data;
      if (Array.isArray(plans) && plans.length > 0) return clone(plans);
    } catch {
      // 套餐配置损坏时回退到显式的本地演示配置。
    }
    this.writePlans([...DEFAULT_PLANS]);
    return clone([...DEFAULT_PLANS]);
  }

  private readSubscriptions(): SubscriptionStateV1 {
    const raw = this.storage.getItem(SUBSCRIPTIONS_KEY);
    if (!raw) return emptySubscriptionState();
    try {
      const parsed = JSON.parse(raw) as
        | EnvelopeV1<SubscriptionStateV1>
        | SubscriptionStateV1;
      const data = "schemaVersion" in parsed ? parsed.data : parsed;
      if (data && typeof data.subscriptions === "object") return clone(data);
    } catch {
      // 损坏的本地订阅不能被当作有效 VIP，按无订阅安全回退。
    }
    return emptySubscriptionState();
  }

  private readPayments(): SubscriptionPaymentsStateV1 {
    const raw = this.storage.getItem(PAYMENTS_KEY);
    if (!raw) return emptyPaymentsState();
    try {
      const parsed = JSON.parse(raw) as
        | EnvelopeV1<SubscriptionPaymentsStateV1>
        | SubscriptionPaymentsStateV1;
      const data = "schemaVersion" in parsed ? parsed.data : parsed;
      if (Array.isArray(data.payments)) return clone(data);
    } catch {
      // 支付模拟记录损坏时丢弃记录，不授予任何权益。
    }
    return emptyPaymentsState();
  }

  private writePlans(plans: SubscriptionPlan[]): void {
    this.storage.setItem(
      PLANS_KEY,
      JSON.stringify({ schemaVersion: 1, data: clone(plans) } satisfies EnvelopeV1<SubscriptionPlan[]>),
    );
  }

  private writeSubscriptions(state: SubscriptionStateV1): void {
    this.storage.setItem(
      SUBSCRIPTIONS_KEY,
      JSON.stringify({ schemaVersion: 1, data: clone(state) } satisfies EnvelopeV1<SubscriptionStateV1>),
    );
  }

  private writePayments(state: SubscriptionPaymentsStateV1): void {
    this.storage.setItem(
      PAYMENTS_KEY,
      JSON.stringify({ schemaVersion: 1, data: clone(state) } satisfies EnvelopeV1<SubscriptionPaymentsStateV1>),
    );
  }
}
