// Full restoration against the deployed backend the user actually uses:
// login → bind the simon/wu scope on that session → plant the refresh session
// into storage → the next app cold start restores a bound workspace.
// Diagnostic script, not part of CI.
import automator from "miniprogram-automator";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const miniProgramModule = require("miniprogram-automator/out/MiniProgram.js");
const MiniProgramClass = miniProgramModule.default ?? miniProgramModule;
MiniProgramClass.prototype.checkVersion = async function checkVersionTolerant() {};

const apiBase = process.argv[2] ?? "https://api.joesix.cloud/api/v1";
const SESSION_KEY = "property-auth-refresh-v1";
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

  const loginResponse = await fetch(`${apiBase}/auth/wechat/login`, {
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
  const loginPayload = await loginResponse.json();
  if (!loginResponse.ok) {
    console.log("LOGIN_ERROR", JSON.stringify(loginPayload).slice(0, 300));
    process.exit(1);
  }
  const data = loginPayload.data;
  console.log("USER", data.user.id);

  const scopesResponse = await fetch(`${apiBase}/auth/session/scopes`, {
    headers: { Authorization: `Bearer ${data.access_token}` },
  });
  const scopesPayload = await scopesResponse.json();
  const scopes = scopesPayload.data ?? [];
  console.log("SCOPES", scopes.map((s) => `${s.tenant_name}/${s.community_name}`).join(", "));
  if (!scopes.length) {
    console.log("NO_SCOPES");
    process.exit(1);
  }
  const selected = scopes[0];

  const bindResponse = await fetch(`${apiBase}/auth/session/scope`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${data.access_token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      tenant_id: selected.tenant_id,
      community_id: selected.community_id,
    }),
  });
  const bindPayload = await bindResponse.json();
  console.log(
    "BIND_STATUS",
    bindResponse.status,
    bindPayload?.data?.tenant_id ? "bound" : JSON.stringify(bindPayload).slice(0, 200),
  );

  const refreshExpiresAt = Date.parse(data.refresh_expires_at);
  await miniProgram.callWxMethod("setStorageSync", SESSION_KEY, {
    refreshToken: data.refresh_token,
    refreshExpiresAt,
  });
  const stored = await miniProgram.callWxMethod("getStorageSync", SESSION_KEY);
  console.log("STORED_REFRESH", Boolean(stored?.refreshToken));
  console.log("READY_FOR_RESTART");
} finally {
  await miniProgram.disconnect();
}
