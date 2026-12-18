import { describe, expect, it } from "vitest";

import {
  createPrivacyConsentDraft,
  CURRENT_PRIVACY_POLICY_VERSION,
  CURRENT_SERVICE_TERMS_VERSION,
} from "../src/auth/consent";


describe("privacy consent draft", () => {
  it("captures exact agreement versions and UTC time", () => {
    const draft = createPrivacyConsentDraft(new Date("2026-08-04T01:00:00+08:00"));

    expect(draft).toEqual({
      privacy_policy_version: CURRENT_PRIVACY_POLICY_VERSION,
      service_terms_version: CURRENT_SERVICE_TERMS_VERSION,
      agreed: true,
      consented_at: "2026-08-03T17:00:00.000Z",
    });
  });
});
