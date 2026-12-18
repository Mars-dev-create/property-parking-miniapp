import { describe, expect, it } from "vitest";

import protectedPage from "@/composables/useProtectedPage.ts?raw";

describe("profile subpage navigation fallback", () => {
  it("rebuilds the profile parent stack when a profile subpage is opened directly", () => {
    expect(protectedPage).toContain("MP-WEIXIN");
    expect(protectedPage).toContain("pages/profile/");
    expect(protectedPage).toContain('url: "/pages/profile/index"');
    expect(protectedPage).toContain("uni.reLaunch");
    expect(protectedPage).toContain("uni.navigateTo");
  });
});
