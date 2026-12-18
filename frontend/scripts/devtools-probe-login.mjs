// Try the same WeChat login against the old production API to see where the
// user's workspace lives. Diagnostic script, not part of CI.
import automator from "miniprogram-automator";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const miniProgramModule = require("miniprogram-automator/out/MiniProgram.js");
const MiniProgramClass = miniProgramModule.default ?? miniProgramModule;
MiniProgramClass.prototype.checkVersion = async function checkVersionTolerant() {};

const apiBase = process.argv[2] ?? "https://api.joesix.cloud/api/v1";
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

let miniProgram = null;
for (let attempt = 1; attempt <= 10; attempt += 1) {
  try {
    miniProgram = await automator.connect({ wsEndpoint: "ws://127.0.0.1:9421" });
    break;
  } catch (error) {
    console.log("CONNECT_RETRY", attempt, String(error).slice(0, 80));
    await sleep(4000);
  }
}
if (!miniProgram) {
  console.log("CONNECT_FAILED");
  process.exit(1);
}
try {
  const loginResult = await miniProgram.callWxMethod("login");
  const code = loginResult?.code;
  if (!code) throw new Error("wx.login returned no code");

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
  console.log("API", apiBase);
  console.log("LOGIN_STATUS", response.status);
  if (response.ok) {
    const data = payload?.data ?? payload;
    console.log("USER", data?.user?.id, "onboarding:", data?.user?.requires_onboarding);
    const scopesResponse = await fetch(`${apiBase}/auth/session/scopes`, {
      headers: { Authorization: `Bearer ${data.access_token}` },
    });
    const scopes = await scopesResponse.json().catch(() => null);
    console.log("SCOPES", JSON.stringify(scopes?.data ?? scopes)?.slice(0, 600));
  } else {
    console.log("LOGIN_ERROR", JSON.stringify(payload)?.slice(0, 300));
  }
} finally {
  await miniProgram.disconnect();
}
