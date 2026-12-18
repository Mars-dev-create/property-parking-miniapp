import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  testMatch: "payment-flow.spec.ts",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  reporter: [
    ["line"],
    [
      "allure-playwright",
      {
        resultsDir:
          "../harness/evidence/runs/20261030-payment-ui/allure-results",
        detail: true,
        suiteTitle: true,
      },
    ],
  ],
  outputDir: "./test-results/payment-allure",
  use: {
    baseURL: "http://127.0.0.1:4175",
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
    colorScheme: "light",
    reducedMotion: "reduce",
    screenshot: "off",
    trace: "off",
    video: "off",
  },
  webServer: {
    command:
      "env VITE_APP_ENV=development VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1 VITE_DEV_LOGIN_ENABLED=false VITE_H5_PREVIEW_ENABLED=true VITE_VIP_ENABLED=true pnpm dev:h5 --host 127.0.0.1 --port 4175",
    url: "http://127.0.0.1:4175",
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
