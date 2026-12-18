export type LoginGateState = {
  capabilityAvailable: boolean;
  privacyConsented: boolean;
  submitting: boolean;
};

export type PostLoginNavigation =
  | { method: "reLaunch"; url: "/pages/building/index" }
  | { method: "reLaunch"; url: "/pages/onboarding/index" }
  | { method: "reLaunch"; url: "/pages/onboarding/scopes/index" };

export function canStartWechatLogin(state: LoginGateState): boolean {
  return (
    state.capabilityAvailable && state.privacyConsented && !state.submitting
  );
}

export function getLoginBlockedMessage(state: LoginGateState): string | null {
  if (!state.capabilityAvailable) {
    return "当前环境未启用微信登录";
  }
  if (!state.privacyConsented) {
    return "请先阅读并同意隐私保护说明";
  }
  if (state.submitting) {
    return "登录请求正在处理中";
  }
  return null;
}

export function getPostLoginNavigation(
  requiresOnboarding: boolean,
  hasAvailableScopes: boolean | null,
): PostLoginNavigation {
  const shouldOnboard =
    hasAvailableScopes === null ? requiresOnboarding : !hasAvailableScopes;
  return shouldOnboard
    ? { method: "reLaunch", url: "/pages/building/index" }
    : { method: "reLaunch", url: "/pages/onboarding/scopes/index" };
}
