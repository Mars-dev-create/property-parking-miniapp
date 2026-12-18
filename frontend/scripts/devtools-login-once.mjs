// One-shot: consent is currently unchecked, tap it once, then the inner login
// button, then watch where the app lands. Diagnostic, not part of CI.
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
const miniProgram = await automator.connect({ wsEndpoint: "ws://127.0.0.1:9421" });

try {
  let page = await miniProgram.currentPage();
  console.log("CURRENT_PAGE", page.path);
  if (!page.path.includes("auth/login")) {
    await miniProgram.reLaunch("/pages/auth/login/index");
    await sleep(2000);
    page = await miniProgram.currentPage();
  }

  const checkbox = await page.$(".consent-label checkbox");
  if (checkbox) {
    try {
      console.log("CHECKBOX_CHECKED", JSON.stringify(await checkbox.property("checked")));
    } catch {
      console.log("CHECKBOX_CHECKED", "unreadable");
    }
  }

  const consent = await page.$(".consent-label");
  await consent.tap();
  await sleep(900);
  await miniProgram.screenshot({ path: `${outDir}04-consent-on.png` });

  const inner = await page.$(".wechat-action >>> .app-button");
  console.log("INNER_BUTTON", inner ? "FOUND" : "NULL");
  await inner.tap();

  let landed = null;
  for (let i = 0; i < 25; i++) {
    await sleep(1000);
    const current = await miniProgram.currentPage().catch(() => null);
    if (current && current.path !== page.path) {
      landed = current;
      break;
    }
  }
  console.log("LANDED", landed ? landed.path : "STILL_ON_LOGIN");
  await sleep(1000);
  await miniProgram.screenshot({ path: `${outDir}05-result.png` });

  const final = await miniProgram.currentPage().catch(() => null);
  const notice = await page.$(".capability-notice").catch(() => null);
  if (notice) console.log("NOTICE", JSON.stringify(await notice.text().catch(() => "?")));
  console.log("FINAL", final && final.path);
} finally {
  await miniProgram.disconnect();
}
