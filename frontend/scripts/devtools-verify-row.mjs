// Screenshot the merged context row, then open the long-press building action
// sheet by invoking the page handler state and record it. Diagnostic, not CI.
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
  await miniProgram.reLaunch("/pages/building/index");
  await sleep(6000);
  const page = await miniProgram.currentPage();
  console.log("PAGE", page?.path);

  const stage = await page.$(".building-stage");
  console.log("STAGE_CARD", stage ? "STILL_THERE" : "REMOVED");
  const entry = await page.$(".building-detail-entry");
  console.log("ARCHIVE_ENTRY", entry ? "STILL_THERE" : "REMOVED");
  const chips = await page.$$(".building-chip");
  console.log("CHIP_COUNT", chips.length);

  await miniProgram.screenshot({ path: `${outDir}11-merged-row.png` });

  // Long-press the second chip via a dispatched longpress event (uni-app maps
  // @longpress to the native bindlongpress on mp-weixin).
  const second = chips[1];
  if (second) {
    await second.dispatchEvent({ eventName: "longpress" });
    await sleep(1200);
  }
  let sheet = await page.$(".building-actions");
  console.log("ACTION_SHEET_LONGPRESS", sheet ? "OPEN" : "NOT_OPEN");
  await miniProgram.screenshot({ path: `${outDir}12-action-sheet.png` });
  console.log("DONE");
} finally {
  await miniProgram.disconnect();
}
