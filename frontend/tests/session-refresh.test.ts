import { afterEach, describe, expect, it } from "vitest";

import {
  refreshSessionOnce,
  setSessionRefreshHandler,
} from "../src/api/session-refresh";

afterEach(() => {
  setSessionRefreshHandler(null);
});

describe("session refresh single flight", () => {
  it("shares one refresh operation across concurrent callers", async () => {
    let calls = 0;
    let resolveRefresh: ((value: boolean) => void) | undefined;
    setSessionRefreshHandler(
      () =>
        new Promise<boolean>((resolve) => {
          calls += 1;
          resolveRefresh = resolve;
        }),
    );

    const first = refreshSessionOnce();
    const second = refreshSessionOnce();
    expect(calls).toBe(1);

    resolveRefresh?.(true);
    await expect(first).resolves.toBe(true);
    await expect(second).resolves.toBe(true);
  });

  it("returns false when no refresh handler is configured", async () => {
    await expect(refreshSessionOnce()).resolves.toBe(false);
  });
});
