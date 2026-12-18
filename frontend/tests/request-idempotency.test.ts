import { describe, expect, it } from "vitest";

import { createIdempotencyKey } from "../src/api/ids";

describe("request idempotency key", () => {
  it("creates UUID v4 keys accepted by the backend contract", () => {
    const keys = Array.from({ length: 20 }, () => createIdempotencyKey());

    for (const key of keys) {
      expect(key).toMatch(
        /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
      );
    }
    expect(new Set(keys).size).toBe(keys.length);
  });
});
