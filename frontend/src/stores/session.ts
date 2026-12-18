import { computed, ref } from "vue";
import { defineStore } from "pinia";


export const useSessionStore = defineStore("session", () => {
  const accessToken = ref<string | null>(null);
  const refreshToken = ref<string | null>(null);
  const expiresAt = ref<number | null>(null);
  const refreshExpiresAt = ref<number | null>(null);
  const userId = ref<string | null>(null);
  const developmentPreview = ref(false);

  const isAuthenticated = computed(() => {
    if (!accessToken.value || expiresAt.value === null) {
      return false;
    }

    return expiresAt.value > Date.now();
  });

  function setSession(next: {
    accessToken: string;
    refreshToken: string;
    expiresAt: number;
    refreshExpiresAt: number;
    userId: string;
  }) {
    accessToken.value = next.accessToken;
    refreshToken.value = next.refreshToken;
    expiresAt.value = next.expiresAt;
    refreshExpiresAt.value = next.refreshExpiresAt;
    userId.value = next.userId;
    // 登录成功后必须退出演示/游客态，否则本地仓储仍走演示数据。
    developmentPreview.value = false;
  }

  function clearSession() {
    accessToken.value = null;
    refreshToken.value = null;
    expiresAt.value = null;
    refreshExpiresAt.value = null;
    userId.value = null;
    developmentPreview.value = false;
  }

  function enableDevelopmentPreview() {
    developmentPreview.value = true;
  }

  /**
   * 游客浏览：未登录也能看演示数据，满足微信「先体验功能、再选择授权登录」的要求。
   * 与 developmentPreview 共用同一套演示数据路径，但语义上独立，便于区分来源。
   */
  function enableGuestBrowse() {
    developmentPreview.value = true;
  }

  return {
    accessToken,
    refreshToken,
    expiresAt,
    refreshExpiresAt,
    userId,
    developmentPreview,
    isAuthenticated,
    setSession,
    clearSession,
    enableDevelopmentPreview,
    enableGuestBrowse,
  };
});
