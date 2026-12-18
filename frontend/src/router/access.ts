import type { AppEnvironment } from "@/config/env";


export type RouteAccessInput = {
  environment: AppEnvironment;
  previewEnabled?: boolean;
  authenticated: boolean;
  hasActiveScope: boolean;
  requiresScope: boolean;
  developmentPreview: boolean;
  /** 游客浏览：未登录也可进入，用演示数据展示界面（微信审核要求）。 */
  guestBrowseEnabled?: boolean;
};

export type RouteAccessDecision =
  | "allow"
  | "redirect-login"
  | "redirect-scope-selection";

export function decideProtectedRouteAccess(
  input: RouteAccessInput,
): RouteAccessDecision {
  if (input.authenticated) {
    return !input.requiresScope || input.hasActiveScope
      ? "allow"
      : "redirect-scope-selection";
  }
  // 游客浏览：未登录且明确开启时直接放行，让用户先体验功能再决定登录。
  if (input.guestBrowseEnabled) {
    return "allow";
  }
  const previewEnabled =
    input.environment === "development"
      ? input.previewEnabled ?? true
      : input.environment === "staging" && input.previewEnabled === true;
  if (previewEnabled && input.developmentPreview) {
    return "allow";
  }
  return "redirect-login";
}
