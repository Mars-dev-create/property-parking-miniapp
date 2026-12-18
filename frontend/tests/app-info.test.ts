import { describe, expect, it } from "vitest";

import { appInfo, appVersionLabel } from "@/config/app-info";

describe("app info", () => {
  it("uses the build version instead of a hardcoded design version", () => {
    expect(appInfo.version).toMatch(/^\d+\.\d+\.\d+$/);
    expect(appInfo.buildDate).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(appVersionLabel).toBe(`v${appInfo.version} · ${appInfo.buildDate}`);
    expect(appVersionLabel).not.toContain("v2.1.0");
  });
});
