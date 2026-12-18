export type OnboardingMode = "create" | "join";

export type CreatePropertyDraft = {
  tenantName: string;
  communityName: string;
};

export type JoinPropertyDraft = {
  invitationCode: string;
};

export type ValidationResult<T> =
  | { ok: true; value: T }
  | { ok: false; message: string };

function normalizeName(value: string): string {
  return value.trim().replace(/\s+/g, " ");
}

function validateName(value: string, label: string): ValidationResult<string> {
  const normalized = normalizeName(value);
  if (normalized.length < 2) {
    return { ok: false, message: `请输入至少 2 个字符的${label}` };
  }
  if (normalized.length > 100) {
    return { ok: false, message: `${label}不能超过 100 个字符` };
  }
  return { ok: true, value: normalized };
}

export function validateCreatePropertyDraft(
  draft: CreatePropertyDraft,
): ValidationResult<CreatePropertyDraft> {
  const tenantName = validateName(draft.tenantName, "物业组织名称");
  if (!tenantName.ok) {
    return tenantName;
  }
  const communityName = validateName(draft.communityName, "小区名称");
  if (!communityName.ok) {
    return communityName;
  }
  return {
    ok: true,
    value: {
      tenantName: tenantName.value,
      communityName: communityName.value,
    },
  };
}

export function normalizeInvitationCode(value: string): string {
  return value.trim().toUpperCase();
}

export function validateJoinPropertyDraft(
  draft: JoinPropertyDraft,
): ValidationResult<JoinPropertyDraft> {
  const invitationCode = normalizeInvitationCode(draft.invitationCode);
  if (!/^[A-Z0-9]{6}$/.test(invitationCode)) {
    return { ok: false, message: "请输入 6 位大写字母或数字邀请码" };
  }
  return { ok: true, value: { invitationCode } };
}
