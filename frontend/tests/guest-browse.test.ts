import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { decideProtectedRouteAccess } from "../src/router/access";
import { shouldUsePreviewData } from "../src/preview/demo-data";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const read = (p: string) => readFileSync(`${ROOT}${p}`, "utf8");

describe("审核整改：游客先体验再登录", () => {
  it("未登录且开启游客浏览时，路由守卫放行", () => {
    expect(
      decideProtectedRouteAccess({
        environment: "staging",
        authenticated: false,
        hasActiveScope: false,
        requiresScope: true,
        developmentPreview: false,
        guestBrowseEnabled: true,
      }),
    ).toBe("allow");
  });

  it("未开启游客浏览时仍跳登录", () => {
    expect(
      decideProtectedRouteAccess({
        environment: "staging",
        authenticated: false,
        hasActiveScope: false,
        requiresScope: true,
        developmentPreview: false,
      }),
    ).toBe("redirect-login");
  });

  it("已登录用户不受游客开关影响", () => {
    expect(
      decideProtectedRouteAccess({
        environment: "staging",
        authenticated: true,
        hasActiveScope: true,
        requiresScope: true,
        developmentPreview: false,
        guestBrowseEnabled: true,
      }),
    ).toBe("allow");
  });

  it("未登录 + 游客开关开启时使用演示数据", () => {
    expect(
      shouldUsePreviewData({
        developmentPreview: false,
        authenticated: false,
        guestBrowseEnabled: true,
      }),
    ).toBe(true);
  });

  it("已登录时永远用真实数据", () => {
    expect(
      shouldUsePreviewData({
        developmentPreview: true,
        authenticated: true,
        guestBrowseEnabled: true,
      }),
    ).toBe(false);
  });

  it("游客开关关闭时未登录不显示演示数据", () => {
    expect(
      shouldUsePreviewData({
        developmentPreview: false,
        authenticated: false,
        guestBrowseEnabled: false,
      }),
    ).toBe(false);
  });

  it("构建配置开启游客浏览", () => {
    const buildScript = read("scripts/build-mp-weixin-staging.mjs");
    expect(buildScript).toContain('VITE_GUEST_BROWSE_ENABLED: "true"');
  });

  it("生产配置显式开启游客浏览，且未配置时默认开启", () => {
    const productionEnv = read(".env.production");
    expect(productionEnv).toContain("VITE_GUEST_BROWSE_ENABLED=true");
    const envSource = read("src/config/env.ts");
    expect(envSource).toMatch(
      /VITE_GUEST_BROWSE_ENABLED === undefined[\s\S]{0,40}\? true/,
    );
  });

  it("首页与个人中心在游客态自动启用演示", () => {
    const building = read("src/pages/building/index.vue");
    const profile = read("src/pages/profile/index.vue");
    expect(building).toContain("guestBrowseEnabled: appConfig.guestBrowseEnabled");
    expect(building).toContain("enableGuestBrowse()");
    expect(profile).toContain("enableGuestBrowse()");
  });

  it("登录页提供返回入口，不强制登录", () => {
    const login = read("src/pages/auth/login/index.vue");
    expect(login).toContain('data-testid="login-back"');
    expect(login).toContain('data-testid="login-skip"');
    expect(login).toContain("暂不登录，先浏览功能");
    expect(login).toContain("function cancelLogin");
    expect(login).toContain("uni.navigateBack()");
    expect(login).toContain("uni.switchTab({ url: \"/pages/building/index\" })");
  });

  it("所有受保护页面在游客态自动进入演示并补齐作用域", () => {
    const guard = read("src/composables/useProtectedPage.ts");
    expect(guard).toContain("guestBrowseEnabled: appConfig.guestBrowseEnabled");
    expect(guard).toContain("sessionStore.enableGuestBrowse()");
    expect(guard).toContain("scopeStore.setScope(");
    expect(guard).toContain("guestBrowseEnabled: appConfig.guestBrowseEnabled,");
  });

  it("会话失效回调在游客模式下回首页而非登录页", () => {
    const main = read("src/main.ts");
    expect(main).toContain("appConfig.guestBrowseEnabled");
    expect(main).toContain('uni.switchTab({ url: "/pages/building/index" })');
  });
});
