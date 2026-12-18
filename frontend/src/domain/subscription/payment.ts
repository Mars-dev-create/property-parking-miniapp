export function createPaymentId(idempotencyKey: string): string {
  let hash = 2166136261;
  for (let index = 0; index < idempotencyKey.length; index += 1) {
    hash ^= idempotencyKey.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return `payment-${(hash >>> 0).toString(36)}`;
}

export function createPaymentIdempotencyKey(
  tenantId: string,
  planCode: string,
): string {
  return `${tenantId}:${planCode}:${Date.now().toString(36)}:${Math.random().toString(36).slice(2, 8)}`;
}
