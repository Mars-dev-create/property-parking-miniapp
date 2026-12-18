import { afterEach, describe, expect, it } from "vitest";

import {
  refreshCapabilitiesOnce,
  setCapabilityRefreshHandler,
} from "@/api/capability-refresh";

afterEach(() => {
  setCapabilityRefreshHandler(null);
});

describe("capability refresh single flight", () => {
  it("shares one snapshot refresh across concurrent forbidden responses", async () => {
    let calls = 0;
    let resolveRefresh: (() => void) | undefined;
    setCapabilityRefreshHandler(
      () =>
        new Promise<void>((resolve) => {
          calls += 1;
          resolveRefresh = resolve;
        }),
    );

    const first = refreshCapabilitiesOnce();
    const second = refreshCapabilitiesOnce();
    expect(calls).toBe(1);

    resolveRefresh?.();
    await expect(Promise.all([first, second])).resolves.toEqual([
      undefined,
      undefined,
    ]);
  });

  it("resolves without work when no handler is configured", async () => {
    await expect(refreshCapabilitiesOnce()).resolves.toBeUndefined();
  });
});
