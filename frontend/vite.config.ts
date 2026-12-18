import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import uni from "@dcloudio/vite-plugin-uni";
import { defineConfig, loadEnv } from "vite";

const packageJson = JSON.parse(
  readFileSync(new URL("./package.json", import.meta.url), "utf8"),
) as { version: string };
const appBuildDate =
  process.env.VITE_APP_BUILD_DATE ?? new Date().toISOString().slice(0, 10);

export default defineConfig(({ mode }) => {
  const fileEnv = loadEnv(mode, process.cwd(), "");
  const appEnvironment = process.env.VITE_APP_ENV ?? fileEnv.VITE_APP_ENV;
  const developmentLoginEnabled =
    appEnvironment === "development" &&
    (process.env.VITE_DEV_LOGIN_ENABLED ?? fileEnv.VITE_DEV_LOGIN_ENABLED) ===
      "true";
  const developmentLoginPanel = fileURLToPath(
    new URL(
      developmentLoginEnabled
        ? "./src/pages/auth/login/DevelopmentLoginPanel.vue"
        : "./src/pages/auth/login/DisabledDevelopmentLoginPanel.vue",
      import.meta.url,
    ),
  );

  return {
    plugins: [uni()],
    define: {
      __APP_VERSION__: JSON.stringify(packageJson.version),
      __APP_BUILD_DATE__: JSON.stringify(appBuildDate),
    },
    resolve: {
      alias: [
        {
          // uni 自带的 @ 别名会先命中，这里用正则匹配文件名，确保生产构建换成空壳组件
          find: /DevelopmentLoginPanel\.vue$/,
          replacement: developmentLoginPanel,
        },
      ],
    },
  };
});
