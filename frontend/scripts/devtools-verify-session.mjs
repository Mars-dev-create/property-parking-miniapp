// After an app restart, verify the planted refresh session restores the
// workspace and the building tab shows the user's data. Diagnostic, not CI.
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
  const stored = await miniProgram.callWxMethod("getStorageSync", "property-auth-refresh-v1");
  console.log("REFRESH_TOKEN_PRESENT", Boolean(stored?.refreshToken));

  await miniProgram.reLaunch("/pages/building/index");
  await sleep(6000);
  const page = await miniProgram.currentPage();
  console.log("PAGE", page?.path);
  await miniProgram.screenshot({ path: `${outDir}07-building-restored.png` });
  console.log("DONE");
} finally {
  await miniProgram.disconnect();
}
