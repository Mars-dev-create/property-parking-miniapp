/// <reference types="vite/client" />

declare const __APP_VERSION__: string;
declare const __APP_BUILD_DATE__: string;

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_APP_ENV?: "development" | "staging" | "production";
  readonly VITE_WECHAT_LOGIN_ENABLED?: "true" | "false";
  readonly VITE_DEV_LOGIN_ENABLED?: "true" | "false";
  readonly VITE_H5_PREVIEW_ENABLED?: "true" | "false";
  readonly VITE_VIP_ENABLED?: "true" | "false";
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
