import type { ApiRequestContext } from "@/api/context";


export type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
export type TransportMethod = Exclude<HttpMethod, "PATCH">;

export type RequestPolicyInput = {
  method?: HttpMethod;
  header?: Record<string, string>;
  idempotencyKey?: string;
  timeoutMs?: number;
};

export type RequestPolicy = {
  method: TransportMethod;
  header: Record<string, string>;
  timeoutMs: number;
  requestId: string;
};

const WRITE_METHODS = new Set<HttpMethod>(["POST", "PUT", "PATCH", "DELETE"]);
const RESERVED_HEADERS = new Set([
  "authorization",
  "x-tenant-id",
  "x-community-id",
  "x-request-id",
  "idempotency-key",
  "x-http-method-override",
]);

function sanitizeCallerHeaders(
  header: Record<string, string> | undefined,
): Record<string, string> {
  if (!header) {
    return {};
  }

  return Object.fromEntries(
    Object.entries(header).filter(
      ([name]) => !RESERVED_HEADERS.has(name.toLowerCase()),
    ),
  );
}

export function buildRequestPolicy(
  input: RequestPolicyInput,
  context: ApiRequestContext,
  requestId: string,
  createIdempotencyKey: () => string,
): RequestPolicy {
  const method = input.method ?? "GET";
  const transportMethod: TransportMethod = method === "PATCH" ? "POST" : method;
  const header = sanitizeCallerHeaders(input.header);
  header["X-Request-ID"] = requestId;

  if (context.accessToken) {
    header.Authorization = `Bearer ${context.accessToken}`;
  }
  if (context.tenantId) {
    header["X-Tenant-ID"] = context.tenantId;
  }
  if (context.communityId) {
    header["X-Community-ID"] = context.communityId;
  }
  if (WRITE_METHODS.has(method)) {
    header["Idempotency-Key"] = input.idempotencyKey ?? createIdempotencyKey();
  }
  if (method === "PATCH") {
    header["X-HTTP-Method-Override"] = "PATCH";
  }

  return {
    method: transportMethod,
    header,
    timeoutMs: input.timeoutMs ?? (WRITE_METHODS.has(method) ? 30_000 : 15_000),
    requestId,
  };
}
