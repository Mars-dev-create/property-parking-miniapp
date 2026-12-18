import { request } from "@/api/request";
import type { ApiSuccess } from "@/api/contracts";
import { ApiClientError } from "@/api/response";
import type { ApiRequester } from "@/api/transport";
import { SubscriptionDomainError } from "@/domain/subscription/errors";
import type {
  OrganizationSubscription,
  PaymentRecord,
  PaymentSimulationResult,
  SimulatePurchaseInput,
  SimulatePurchaseOutput,
  SubscriptionPlan,
  SubscriptionPlanCode,
  VipEntitlement,
} from "@/domain/subscription/types";

import type { SubscriptionRepository } from "./contracts";

type ServerSubscriptionStatus = "trial" | "active" | "grace" | "cancelled" | "expired";

interface ServerPlanPriceDto {
  currency: string;
  monthly_cents: number | null;
  quarterly_cents: number | null;
  annual_cents: number | null;
  billing_period_months: number;
  purchasable: boolean;
}

interface ServerEntitlementDto {
  code: string;
  name: string;
  description: string;
  kind: "boolean" | "limit";
  value: boolean | number;
  available?: boolean;
  write_allowed?: boolean;
}

interface ServerPlanDto {
  plan_id: string;
  name: string;
  code: string;
  trial_days: number;
  price: ServerPlanPriceDto;
  entitlements: ServerEntitlementDto[];
}

interface ServerSubscriptionDto {
  subscription_id: string;
  tenant_id: string;
  status: ServerSubscriptionStatus;
  source: "trial" | "admin" | "purchase";
  starts_at: string;
  ends_at: string;
  grace_ends_at: string | null;
  access_ends_at: string;
  remaining_days: number;
  access_mode: "full" | "read_only";
  plan: ServerPlanDto;
}

interface ServerEntitlementsDto {
  subscription_id: string;
  tenant_id: string;
  plan_code: string;
  subscription_status: ServerSubscriptionStatus;
  access_mode: "full" | "read_only";
  access_ends_at: string;
  entitlements: ServerEntitlementDto[];
}

interface PaymentDto {
  id: string;
  idempotency_key: string;
  tenant_id: string;
  plan_code: SubscriptionPlanCode;
  amount_cents: number;
  result: PaymentSimulationResult;
  requested_at: string;
  completed_at: string;
  subscription_version: number | null;
}

interface SimulatePurchaseDto {
  payment: PaymentDto;
  subscription: ServerSubscriptionDto;
  replayed: boolean;
}

const SERVER_ENTITLEMENT_TO_VIP: Record<string, VipEntitlement> = {
  "shop.enabled": "shop.write",
  "shop.write": "shop.write",
  "parking.enabled": "parking.write",
  "parking.write": "parking.write",
  "export.enabled": "statistics.export",
  "statistics.export": "statistics.export",
  "custom_rbac.enabled": "member.manage",
  "member.manage": "member.manage",
};

function toDomainPlanCode(code: string): SubscriptionPlanCode | "trial" {
  const normalized = code.trim().toUpperCase();
  if (normalized === "TRIAL") return "trial";
  if (normalized.includes("QUARTER")) return "quarterly";
  if (normalized.includes("YEAR") || normalized === "PROFESSIONAL") return "yearly";
  return "monthly";
}

function toPlan(dto: ServerPlanDto): SubscriptionPlan {
  const domainCode = toDomainPlanCode(dto.code);
  const priceCents =
    [
      dto.price.monthly_cents,
      dto.price.quarterly_cents,
      dto.price.annual_cents,
    ].find((value): value is number => typeof value === "number" && value > 0) ?? 0;
  const durationMonths = dto.price.billing_period_months || 1;
  return {
    code: domainCode === "trial" ? "monthly" : domainCode,
    name: dto.name,
    priceCents,
    // 服务端套餐没有“划线原价”字段，不在客户端虚构折扣。
    originalPriceCents: priceCents,
    durationMonths,
    badge: dto.trial_days > 0 ? "试用" : null,
    enabled: true,
  };
}

function isEntitlementAvailable(item: ServerEntitlementDto): boolean {
  if (typeof item.available === "boolean") return item.available;
  return typeof item.value === "boolean" ? item.value : item.value > 0;
}

function toVipEntitlements(items: readonly ServerEntitlementDto[]): VipEntitlement[] {
  const entitlements = new Set<VipEntitlement>();
  for (const item of items) {
    if (!isEntitlementAvailable(item)) continue;
    const mapped = SERVER_ENTITLEMENT_TO_VIP[item.code];
    if (mapped) entitlements.add(mapped);
  }
  return [...entitlements];
}

function toSubscription(
  dto: ServerSubscriptionDto,
  entitlements: readonly ServerEntitlementDto[],
  fallbackNow: string,
): OrganizationSubscription {
  const planCode = toDomainPlanCode(dto.plan.code);
  const expiresAt = dto.status === "grace" || dto.status === "cancelled"
    ? dto.access_ends_at
    : dto.ends_at;
  return {
    tenantId: dto.tenant_id,
    status: planCode === "trial" ? "trial" : "active",
    planCode,
    startsAt: dto.starts_at,
    expiresAt,
    trialGrantedAt: dto.source === "trial" ? dto.starts_at : null,
    version: 0,
    updatedAt: fallbackNow,
    source: "remote",
    entitlements: toVipEntitlements(entitlements),
  };
}

function emptyRemoteSubscription(tenantId: string, now: string): OrganizationSubscription {
  return {
    tenantId,
    status: "none",
    planCode: null,
    startsAt: null,
    expiresAt: null,
    trialGrantedAt: null,
    version: 0,
    updatedAt: now,
    source: "remote",
    entitlements: [],
  };
}

function toPayment(dto: PaymentDto): PaymentRecord {
  return {
    id: dto.id,
    idempotencyKey: dto.idempotency_key,
    tenantId: dto.tenant_id,
    planCode: dto.plan_code,
    amountCents: dto.amount_cents,
    result: dto.result,
    requestedAt: dto.requested_at,
    completedAt: dto.completed_at,
    subscriptionVersion: dto.subscription_version,
  };
}

function mapSubscriptionError(error: unknown): never {
  if (!(error instanceof ApiClientError)) throw error;
  const code = error.code === "ENTITLEMENT_REQUIRED"
    ? "ENTITLEMENT_REQUIRED"
    : error.code === "STATE_CONFLICT"
      ? "IDEMPOTENCY_CONFLICT"
      : error.code === "RESOURCE_NOT_FOUND"
        ? "PLAN_NOT_FOUND"
        : "PAYMENT_NOT_AVAILABLE";
  throw new SubscriptionDomainError(code, error.message);
}

async function apiCall<T>(operation: () => Promise<T>): Promise<T> {
  try {
    return await operation();
  } catch (error) {
    return mapSubscriptionError(error);
  }
}

export class ApiSubscriptionRepository implements SubscriptionRepository {
  constructor(private readonly send: ApiRequester = request) {}

  listPlans(): Promise<SubscriptionPlan[]> {
    return apiCall(async () => {
      const response = await this.send<ServerPlanDto[]>({
        path: "/plans",
      });
      return response.data.map(toPlan);
    });
  }

  getSubscription(
    tenantId: string,
    now: string = new Date().toISOString(),
  ): Promise<OrganizationSubscription> {
    return apiCall(async () => {
      let response: ApiSuccess<ServerSubscriptionDto>;
      try {
        response = await this.send<ServerSubscriptionDto>({
          path: "/subscription/current",
        });
      } catch (error) {
        if (error instanceof ApiClientError && error.statusCode === 404) {
          return emptyRemoteSubscription(tenantId, now);
        }
        throw error;
      }
      if (response.data.tenant_id !== tenantId) {
        throw new SubscriptionDomainError(
          "INVALID_TENANT",
          "服务端套餐不属于当前物业组织",
        );
      }
      let entitlements = response.data.plan.entitlements;
      try {
        const entitlementResponse = await this.send<ServerEntitlementsDto>({
          path: "/entitlements/current",
        });
        if (entitlementResponse.data.tenant_id !== tenantId) {
          throw new SubscriptionDomainError(
            "INVALID_TENANT",
            "服务端权益不属于当前物业组织",
          );
        }
        entitlements = entitlementResponse.data.entitlements;
      } catch (error) {
        if (!(error instanceof ApiClientError && error.statusCode === 404)) {
          throw error;
        }
      }
      return toSubscription(response.data, entitlements, now);
    });
  }

  ensureTrialGranted(
    tenantId: string,
    createdAt: string,
  ): Promise<OrganizationSubscription> {
    return apiCall(async () => {
      const response = await this.send<ServerSubscriptionDto>({
        path: "/subscriptions/actions/ensure-trial",
        method: "POST",
      });
      if (response.data.tenant_id !== tenantId) {
        throw new SubscriptionDomainError("INVALID_TENANT", "试用套餐组织不匹配");
      }
      return toSubscription(response.data, response.data.plan.entitlements, createdAt);
    });
  }

  simulatePurchase(input: SimulatePurchaseInput): Promise<SimulatePurchaseOutput> {
    return apiCall(async () => {
      const response = await this.send<SimulatePurchaseDto>({
        path: "/subscriptions/actions/simulate-purchase",
        method: "POST",
        idempotencyKey: input.idempotencyKey,
        data: {
          plan_code: input.planCode,
          result: input.result,
          paid_at: input.paidAt,
        },
      });
      if (response.data.subscription.tenant_id !== input.tenantId) {
        throw new SubscriptionDomainError("INVALID_TENANT", "支付结果组织不匹配");
      }
      return {
        payment: toPayment(response.data.payment),
        subscription: toSubscription(
          response.data.subscription,
          response.data.subscription.plan.entitlements,
          input.paidAt,
        ),
        replayed: response.data.replayed,
      };
    });
  }

  listPayments(tenantId: string): Promise<PaymentRecord[]> {
    return apiCall(async () => {
      const response = await this.send<PaymentDto[]>({
        path: "/subscriptions/payments",
      });
      const payments = response.data.map(toPayment);
      if (payments.some((payment) => payment.tenantId !== tenantId)) {
        throw new SubscriptionDomainError("INVALID_TENANT", "支付流水组织不匹配");
      }
      return payments;
    });
  }

  resetDemoData(): Promise<void> {
    return Promise.resolve();
  }
}
