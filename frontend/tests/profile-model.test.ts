import { describe, expect, it } from "vitest";

import { roleNames } from "@/pages/profile/model";

describe("profile home model", () => {
  it("uses the same server role naming as the authorization matrix", () => {
    expect(roleNames(["OWNER", "UTILITY_WORKER"])).toBe("负责人 · 水电工");
    expect(roleNames([])).toBe("未分配角色");
  });
});
