export const appInfo = Object.freeze({
  version: __APP_VERSION__,
  buildDate: __APP_BUILD_DATE__,
});

export const appVersionLabel = `v${appInfo.version} · ${appInfo.buildDate}`;
