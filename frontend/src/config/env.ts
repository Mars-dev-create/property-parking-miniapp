export type AppEnvironment = "development" | "staging" | "production";

export function normalizeApiBaseUrl(value: string | undefined): string {
  return value?.trim().replace(/\/+$/, "") ?? "";
}

export function parseStrictBoolean(value: string | undefined): boolean {
  return value?.trim().toLowerCase() === "true";
}

const environment = (
  import.meta.env.VITE_APP_ENV ?? "development"
) as AppEnvironment;

export const appConfig = Object.freeze({
  environment,
  apiBaseUrl: normalizeApiBaseUrl(import.meta.env.VITE_API_BASE_URL),
  wechatLoginEnabled: parseStrictBoolean(
    import.meta.env.VITE_WECHAT_LOGIN_ENABLED,
  ),
  // 第一阶段默认关闭 VIP 门禁；显式设置 VITE_VIP_ENABLED=true 可恢复付费门禁。
  vipEnabled:
    import.meta.env.VITE_VIP_ENABLED === undefined
      ? true
      : parseStrictBoolean(import.meta.env.VITE_VIP_ENABLED),
  previewEnabled:
    environment === "development" ||
    (environment === "staging" &&
      parseStrictBoolean(import.meta.env.VITE_H5_PREVIEW_ENABLED)),
  // 未登录也能浏览：微信审核要求「先体验功能，再自行选择授权登录」。
  // 默认开启（未配置即 true），显式写 VITE_GUEST_BROWSE_ENABLED=false 才关闭。
  // 之前依赖显式 true，导致 production 构建没有该变量时游客态失效、首页只剩「暂无楼栋数据」。
  guestBrowseEnabled:
    import.meta.env.VITE_GUEST_BROWSE_ENABLED === undefined
      ? true
      : parseStrictBoolean(import.meta.env.VITE_GUEST_BROWSE_ENABLED),
});

export function requireApiBaseUrl(): string {
  if (!appConfig.apiBaseUrl) {
    throw new Error("缺少 VITE_API_BASE_URL，请从 .env.example 创建本地环境配置");
  }

  return appConfig.apiBaseUrl;
}
