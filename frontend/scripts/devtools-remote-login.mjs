// Login against the deployed backend without relying on UI taps:
// 1. miniProgram.callWxMethod("login") → wx.login code from the simulator
// 2. POST /auth/wechat/login from Node
// 3. Plant the persisted refresh session into storage
// 4. reLaunch the building tab and record what renders.
// Diagnostic script, not part of CI.
import automator from "miniprogram-automator";
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const miniProgramModule = require("miniprogram-automator/out/MiniProgram.js");
const MiniProgramClass = miniProgramModule.default ?? miniProgramModule;
MiniProgramClass.prototype.checkVersion = async function checkVersionTolerant() {};

const outDir = new URL("../../harness/evidence/runs/20260928-devtools-login/", import.meta.url)
  .pathname.replace(/^\/([A-Za-z]:)/, "$1");
mkdirSync(outDir, { recursive: true });

const apiBase = process.argv[2] ?? "https://api.joesix.cloud/api/v1";
const SESSION_KEY = "property-auth-refresh-v1";
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const miniProgram = await automator.connect({ wsEndpoint: "ws://127.0.0.1:9421" });
try {
  const loginResult = await miniProgram.callWxMethod("login");
  console.log("WX_LOGIN_KEYS", Object.keys(loginResult ?? {}));
  const code = loginResult?.code ?? loginResult?.data?.code;
  if (!code) throw new Error("wx.login returned no code");
  console.log("CODE_LENGTH", code.length);

  const response = await fetch(`${apiBase}/auth/wechat/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      code,
      privacy_consent: {
        privacy_policy_version: "2026-08-04-v1",
        service_terms_version: "2026-08-04-v1",
        agreed: true,
        consented_at: new Date().toISOString(),
      },
    }),
  });
  const payload = await response.json().catch(() => null);
  console.log("LOGIN_STATUS", response.status);
  if (!response.ok) {
    console.log("LOGIN_ERROR", JSON.stringify(payload)?.slice(0, 400));
    process.exit(1);
  }
  const data = payload?.data ?? payload;
  console.log("USER", data?.user?.id, "onboarding:", data?.user?.requires_onboarding);

  const refreshExpiresAt = Date.parse(data.refresh_expires_at);
  if (!Number.isFinite(refreshExpiresAt)) throw new Error("invalid refresh_expires_at");

  await miniProgram.callWxMethod("setStorageSync", SESSION_KEY, {
    refreshToken: data.refresh_token,
    refreshExpiresAt,
  });
  const stored = await miniProgram.callWxMethod("getStorageSync", SESSION_KEY);
  console.log("STORED_REFRESH", Boolean(stored?.refreshToken));

  await miniProgram.reLaunch("/pages/building/index");
  await sleep(4000);
  const page = await miniProgram.currentPage();
  console.log("PAGE", page?.path);
  await miniProgram.screenshot({ path: `${outDir}06-building-tab.png` });
  console.log("DONE");
} finally {
  await miniProgram.disconnect();
}
