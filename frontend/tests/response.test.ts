import { describe, expect, it } from "vitest";

import {
  ApiClientError,
  parseApiError,
  parseApiSuccess,
} from "../src/api/response";

describe("API response contract", () => {
  it("parses a successful response and preserves request_id", () => {
    const result = parseApiSuccess<{ status: string }>({
      data: { status: "ok" },
      meta: { request_id: "req_test" },
    });

    expect(result.data.status).toBe("ok");
    expect(result.meta.request_id).toBe("req_test");
  });

  it("rejects a success payload without metadata", () => {
    expect(() => parseApiSuccess({ data: { status: "ok" } })).toThrow(
      ApiClientError,
    );
  });

  it("maps a structured API error", () => {
    const error = parseApiError(
      {
        error: {
          code: "PERMISSION_DENIED",
          message: "无权执行此操作",
          request_id: "req_denied",
          details: { permission: "building.delete" },
        },
      },
      403,
    );

    expect(error.statusCode).toBe(403);
    expect(error.code).toBe("PERMISSION_DENIED");
    expect(error.requestId).toBe("req_denied");
    expect(error.details).toEqual({ permission: "building.delete" });
  });

  it("uses a safe fallback for an unknown server response", () => {
    const error = parseApiError("gateway error", 502);

    expect(error.code).toBe("NETWORK_OR_SERVER_ERROR");
    expect(error.requestId).toBe("unknown");
    expect(error.message).not.toContain("gateway error");
  });
});
