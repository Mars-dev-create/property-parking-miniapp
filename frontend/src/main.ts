import { createSSRApp } from "vue";
import { createPinia } from "pinia";

import App from "./App.vue";
import { setCapabilityRefreshHandler } from "./api/capability-refresh";
import {
  resetAuthenticationRequiredNotification,
  setAuthenticationRequiredHandler,
} from "./api/auth-required";
import { clearRefreshSession } from "./auth/session-persistence";
import { appConfig } from "./config/env";
import { setApiContextProvider } from "./api/context";
import { setSessionRefreshHandler } from "./api/session-refresh";
import { refreshAuthentication, refreshCapabilities } from "./services/auth";
import { useScopeStore } from "./stores/scope";
import { useSessionStore } from "./stores/session";

export function createApp() {
  const app = createSSRApp(App);
  const pinia = createPinia();
  app.use(pinia);

  const sessionStore = useSessionStore(pinia);
  const scopeStore = useScopeStore(pinia);
  setApiContextProvider(() => ({
    accessToken: sessionStore.accessToken,
    tenantId: scopeStore.tenantId,
    communityId: scopeStore.communityId,
  }));
  setSessionRefreshHandler(() =>
    refreshAuthentication(sessionStore, scopeStore),
  );
  setCapabilityRefreshHandler(() => refreshCapabilities(scopeStore));
  setAuthenticationRequiredHandler(() => {
    // 开发预览没有正式会话；个别页面漏掉预览守卫时不能被 401 踢回登录页。
    if (sessionStore.developmentPreview) {
      resetAuthenticationRequiredNotification();
      return;
    }
    sessionStore.clearSession();
    scopeStore.clearScope();
    clearRefreshSession();
    // 游客浏览开启时，会话失效后回到首页以游客身份继续体验，避免强制跳登录页。
    if (appConfig.guestBrowseEnabled) {
      sessionStore.enableGuestBrowse();
      resetAuthenticationRequiredNotification();
      uni.switchTab({ url: "/pages/building/index" });
      return;
    }
    uni.reLaunch({ url: "/pages/auth/login/index" });
  });

  return { app };
}
