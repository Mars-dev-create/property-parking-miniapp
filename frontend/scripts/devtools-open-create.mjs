// Open the building create sheet by toggling the page state directly (UI tap
// proved unreliable in automation) and record the form. Diagnostic, not CI.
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
  await sleep(5000);
  const page = await miniProgram.currentPage();

  const opened = await miniProgram.evaluate(() => {
    const pages = getCurrentPages();
    const vm = pages[pages.length - 1].$vm;
    const state = vm?.setupState ?? {};
    const ref = state.createSheetOpen;
    if (ref && typeof ref === "object" && "value" in ref) {
      ref.value = true;
      return "ref-set";
    }
    return "no-state";
  });
  console.log("OPEN_ATTEMPT", opened);
  await sleep(2500);

  const sheet = await page.$(".building-create-sheet");
  console.log("CREATE_SHEET", sheet ? "OPEN" : "NOT_OPEN");
  const unitMode = await page.$(".unit-mode");
  console.log("UNIT_MODE_TOGGLE", unitMode ? "STILL_THERE" : "REMOVED");
  const nameField = await page.$(".building-create-sheet__form");
  console.log("FORM_PRESENT", nameField ? "YES" : "NO");
  await miniProgram.screenshot({ path: `${outDir}10-create-sheet.png` });
  console.log("DONE");
} finally {
  await miniProgram.disconnect();
}
