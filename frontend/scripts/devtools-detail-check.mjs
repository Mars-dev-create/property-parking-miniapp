// Open the building detail page (楼栋档案) for the first building and record
// the rendered state including the bottom manage bar. Diagnostic, not CI.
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

const apiBase = "https://api.joesix.cloud/api/v1";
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
  const data = (await loginResponse.json()).data;
  const bound = await fetch(`${apiBase}/auth/session/scope`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${data.access_token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      tenant_id: "b1f6b93f-9b28-471a-a711-015961819ef9",
      community_id: "a2d35585-924e-4615-9893-97063a723e28",
    }),
  });
  console.log("SCOPE_OK", bound.ok);

  const buildingsResponse = await fetch(`${apiBase}/buildings`, {
    headers: { Authorization: `Bearer ${data.access_token}` },
  });
  const buildingsPayload = await buildingsResponse.json();
  const building = (buildingsPayload.data?.items ?? [])[0];
  console.log("BUILDING", building?.name, building?.building_id);
  if (!building) {
    console.log("NO_BUILDING");
    process.exit(1);
  }

  await miniProgram.reLaunch(
    `/pages/building-extra/detail/index?building_id=${encodeURIComponent(building.building_id)}`,
  );
  await sleep(6000);
  const page = await miniProgram.currentPage();
  console.log("PAGE", page?.path);
  await miniProgram.screenshot({ path: `${outDir}08-building-detail.png` });
  console.log("DONE");
} finally {
  await miniProgram.disconnect();
}
