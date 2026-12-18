// Verify the three UI changes on the building home: community centered on
// top, building row below, no + 户号; then open the create sheet and record
// that the single/multi unit toggle is gone. Diagnostic, not CI.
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
  let page = await miniProgram.currentPage();
  console.log("PAGE", page?.path);

  const pill = await page.$(".unit-add-pill");
  console.log("ADD_ROOM_PILL", pill ? "STILL_THERE" : "REMOVED");
  const eyebrow = await page.$(".community-context__eyebrow");
  console.log("COMMUNITY_EYEBROW", eyebrow ? "STILL_THERE" : "REMOVED");
  const communityTop = await page.$(".community-top");
  console.log("COMMUNITY_TOP", communityTop ? "PRESENT" : "MISSING");

  await miniProgram.screenshot({ path: `${outDir}09-home-restructured.png` });

  const addButton = await page.$(".building-add");
  console.log("ADD_BUILDING_BUTTON", addButton ? "FOUND" : "MISSING");
  if (addButton) {
    await addButton.tap();
    await sleep(2000);
    page = await miniProgram.currentPage();
    const sheet = await page.$(".building-create-sheet");
    console.log("CREATE_SHEET", sheet ? "OPEN" : "NOT_OPEN");
    const unitMode = await page.$(".unit-mode");
    console.log("UNIT_MODE_TOGGLE", unitMode ? "STILL_THERE" : "REMOVED");
    await miniProgram.screenshot({ path: `${outDir}10-create-sheet.png` });
  }
  console.log("DONE");
} finally {
  await miniProgram.disconnect();
}
