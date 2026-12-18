import { describe, expect, it } from "vitest";

import type { ApiRequestContext } from "../src/api/context";
import { buildRequestPolicy } from "../src/api/policy";


const authenticatedContext: ApiRequestContext = {
  accessToken: "test-access-token",
  tenantId: "tenant-test",
  communityId: "community-test",
};

describe("API request policy", () => {
  it("injects trusted read context with the read timeout", () => {
    const policy = buildRequestPolicy(
      { method: "GET", header: { Accept: "application/json" } },
      authenticatedContext,
      "client_request_1",
      () => "unused",
    );

    expect(policy.timeoutMs).toBe(15_000);
    expect(policy.header).toEqual({
      Accept: "application/json",
      Authorization: "Bearer test-access-token",
      "X-Tenant-ID": "tenant-test",
      "X-Community-ID": "community-test",
      "X-Request-ID": "client_request_1",
    });
    expect(policy.header["Idempotency-Key"]).toBeUndefined();
  });

  it("prevents caller headers from overriding trusted context", () => {
    const policy = buildRequestPolicy(
      {
        header: {
          authorization: "Bearer attacker-value",
          "X-Tenant-ID": "other-tenant",
          "x-community-id": "other-community",
          "x-request-id": "other-request",
        },
      },
      authenticatedContext,
      "trusted-request",
      () => "unused",
    );

    expect(policy.header.Authorization).toBe("Bearer test-access-token");
    expect(policy.header["X-Tenant-ID"]).toBe("tenant-test");
    expect(policy.header["X-Community-ID"]).toBe("community-test");
    expect(policy.header["X-Request-ID"]).toBe("trusted-request");
    expect(policy.header.authorization).toBeUndefined();
  });

  it("adds an idempotency key and write timeout for POST", () => {
    const policy = buildRequestPolicy(
      { method: "POST" },
      authenticatedContext,
      "client_request_2",
      () => "generated-idempotency-key",
    );

    expect(policy.timeoutMs).toBe(30_000);
    expect(policy.header["Idempotency-Key"]).toBe("generated-idempotency-key");
  });

  it("keeps an explicitly supplied idempotency key", () => {
    const policy = buildRequestPolicy(
      { method: "PATCH", idempotencyKey: "stable-action-key", timeoutMs: 20_000 },
      authenticatedContext,
      "client_request_3",
      () => "should-not-be-used",
    );

    expect(policy.timeoutMs).toBe(20_000);
    expect(policy.method).toBe("POST");
    expect(policy.header["Idempotency-Key"]).toBe("stable-action-key");
    expect(policy.header["X-HTTP-Method-Override"]).toBe("PATCH");
  });

  it("does not create authorization or scope headers without context", () => {
    const policy = buildRequestPolicy(
      {},
      { accessToken: null, tenantId: null, communityId: null },
      "anonymous-request",
      () => "unused",
    );

    expect(policy.header).toEqual({ "X-Request-ID": "anonymous-request" });
  });
});
