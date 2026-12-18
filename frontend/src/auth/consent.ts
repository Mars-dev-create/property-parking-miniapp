export const CURRENT_PRIVACY_POLICY_VERSION = "2026-10-25-v1";
export const CURRENT_SERVICE_TERMS_VERSION = "2026-10-25-v1";

export type PrivacyConsentDraft = {
  privacy_policy_version: string;
  service_terms_version: string;
  agreed: true;
  consented_at: string;
};

export function createPrivacyConsentDraft(now = new Date()): PrivacyConsentDraft {
  return {
    privacy_policy_version: CURRENT_PRIVACY_POLICY_VERSION,
    service_terms_version: CURRENT_SERVICE_TERMS_VERSION,
    agreed: true,
    consented_at: now.toISOString(),
  };
}
