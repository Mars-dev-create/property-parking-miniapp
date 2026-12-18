import { describe, expect, it } from "vitest";

import {
  normalizeInvitationCode,
  validateCreatePropertyDraft,
  validateJoinPropertyDraft,
} from "../src/pages/onboarding/model";

describe("onboarding form validation", () => {
  it("normalizes valid tenant and community names", () => {
    expect(
      validateCreatePropertyDraft({
        tenantName: "  安心   物业  ",
        communityName: " 安心家园一期 ",
      }),
    ).toEqual({
      ok: true,
      value: {
        tenantName: "安心 物业",
        communityName: "安心家园一期",
      },
    });
  });

  it("rejects missing or oversized organization names", () => {
    expect(
      validateCreatePropertyDraft({ tenantName: " ", communityName: "安心家园" }),
    ).toMatchObject({ ok: false });
    expect(
      validateCreatePropertyDraft({
        tenantName: "物".repeat(101),
        communityName: "安心家园",
      }),
    ).toMatchObject({ ok: false });
  });

  it("rejects a missing community name", () => {
    expect(
      validateCreatePropertyDraft({
        tenantName: "安心物业",
        communityName: "A",
      }),
    ).toEqual({ ok: false, message: "请输入至少 2 个字符的小区名称" });
  });

  it("normalizes lowercase invitation codes", () => {
    expect(normalizeInvitationCode(" a1b2c3 ")).toBe("A1B2C3");
    expect(validateJoinPropertyDraft({ invitationCode: " a1b2c3 " })).toEqual({
      ok: true,
      value: { invitationCode: "A1B2C3" },
    });
  });

  it("rejects malformed invitation codes", () => {
    for (const invitationCode of ["ABC12", "ABC-12", "邀请码1", "ABC 12"]) {
      expect(validateJoinPropertyDraft({ invitationCode })).toEqual({
        ok: false,
        message: "请输入 6 位大写字母或数字邀请码",
      });
    }
  });
});
