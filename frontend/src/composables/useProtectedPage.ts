import { onHide, onLoad, onShow, onUnload } from "@dcloudio/uni-app";

import { appConfig } from "@/config/env";
import { decideProtectedRouteAccess } from "@/router/access";
import { ensureAuthenticationRestored } from "@/services/auth";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";

export type ProtectedPageOptions = {
  requiresScope?: boolean;
  onReady?: () => Promise<void> | void;
};

export function useProtectedPage(options: ProtectedPageOptions = {}) {
  const sessionStore = useSessionStore();
  const scopeStore = useScopeStore();
  let lifecycleGeneration = 0;
  let resolveReady: ((allowed: boolean) => void) | undefined;
  const ready = new Promise<boolean>((resolve) => {
    resolveReady = resolve;
  });

  // #ifdef MP-WEIXIN
  // 小程序原生导航在页面栈只有一层时会把返回键换成“返回首页”，
  // 深链/编译模式直接打开「我的」子页时会跳去楼栋 Tab。这里补齐「我的」父页面。
  onLoad((query) => {
    const pages = getCurrentPages();
    if (pages.length !== 1) return;
    const route = pages[0]?.route ?? "";
    if (!route.startsWith("pages/profile/") || route === "pages/profile/index") {
      return;
    }
    const queryString = Object.entries(query ?? {})
      .filter(([, value]) => value !== undefined && value !== "")
      .map(
        ([key, value]) =>
          `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`,
      )
      .join("&");
    const target = `/${route}${queryString ? `?${queryString}` : ""}`;
    uni.reLaunch({
      url: "/pages/profile/index",
      success: () => {
        setTimeout(() => uni.navigateTo({ url: target }), 0);
      },
    });
  });
  // #endif

  onShow(async () => {
    const generation = ++lifecycleGeneration;
    // 只有已明确进入演示态才跳过会话恢复；游客浏览开启时仍要先恢复会话，
    // 否则已登录用户冷启动会被误判成游客，落到演示数据上。
    if (!sessionStore.developmentPreview) {
      await ensureAuthenticationRestored(sessionStore, scopeStore);
    }
    if (generation !== lifecycleGeneration) return;
    // 游客浏览：未登录直接进入演示态并补齐演示作用域，任何入口进来都能先看功能。
    if (
      appConfig.guestBrowseEnabled &&
      !sessionStore.isAuthenticated &&
      !sessionStore.developmentPreview
    ) {
      sessionStore.enableGuestBrowse();
      if (!scopeStore.hasActiveScope) {
        scopeStore.setScope(
          "00000000-0000-4000-8000-000000000001",
          "00000000-0000-4000-8000-000000000002",
          {
            tenantName: "功能预览物业",
            communityName: "演示小区",
            businessTimezone: "Asia/Shanghai",
            businessDate: new Date().toISOString().slice(0, 10),
            businessYear: new Date().getFullYear(),
            roleCodes: ["OWNER"],
            permissions: [
              "building.read",
              "building.write",
              "building.delete",
              "room_feature.read",
              "room_feature.write",
              "room_feature.statistics",
              "parking.read",
              "parking.write",
              "parking.delete",
              "shop.read",
              "shop.write",
              "shop.delete",
              "statistics.read",
              "export.execute",
              "utility_fee.write",
              "member.manage",
              "property_fee.record",
              "shop_fee.record",
            ],
          },
        );
      }
    }
    const decision = decideProtectedRouteAccess({
      environment: appConfig.environment,
      previewEnabled: appConfig.previewEnabled,
      authenticated: sessionStore.isAuthenticated,
      hasActiveScope: scopeStore.hasActiveScope,
      requiresScope: options.requiresScope ?? true,
      developmentPreview: sessionStore.developmentPreview,
      guestBrowseEnabled: appConfig.guestBrowseEnabled,
    });

    if (decision === "redirect-login") {
      uni.reLaunch({ url: "/pages/auth/login/index" });
      resolveReady?.(false);
      return;
    } else if (decision === "redirect-scope-selection") {
      uni.reLaunch({ url: "/pages/onboarding/scopes/index" });
      resolveReady?.(false);
      return;
    }
    resolveReady?.(true);
    await options.onReady?.();
  });

  const invalidateLifecycle = () => {
    lifecycleGeneration += 1;
  };
  onHide(invalidateLifecycle);
  onUnload(invalidateLifecycle);

  return { ready };
}
