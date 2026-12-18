// Tap the login button through the AppButton custom component boundary and
// observe the result closely. Diagnostic script, not part of CI.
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

const wsEndpoint = process.argv[2] ?? "ws://127.0.0.1:9421";
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const miniProgram = await automator.connect({ wsEndpoint });
try {
  let page = await miniProgram.currentPage();
  console.log("CURRENT_PAGE", page.path);
  if (!page.path.includes("auth/login")) {
    await miniProgram.reLaunch("/pages/auth/login/index");
    await sleep(2000);
    page = await miniProgram.currentPage();
  }

  const consent = await page.$(".consent-label");
  let inner = await page.$(".wechat-action >>> .app-button");
  const disabledAttr = inner ? await inner.attribute("disabled") : null;
  console.log("INNER_DISABLED", JSON.stringify(disabledAttr));
  if (consent && disabledAttr !== null) {
    // Native button renders disabled while consent is unchecked; one tap checks it.
    await consent.tap();
    await sleep(800);
    inner = await page.$(".wechat-action >>> .app-button");
    console.log("INNER_DISABLED_AFTER_CONSENT", JSON.stringify(inner && (await inner.attribute("disabled"))));
  }

  console.log("INNER_BUTTON", inner ? "FOUND" : "NULL");
  const target = inner ?? (await page.$(".wechat-action"));
  if (!target) {
    console.log("NO_TARGET");
    process.exit(1);
  }
  console.log("TARGET_TEXT", JSON.stringify(await target.text()));

  await target.tap();
  for (const delay of [1500, 3000, 6000]) {
    await sleep(delay === 1500 ? 1500 : delay - (delay === 3000 ? 1500 : 3000));
    const current = await miniProgram.currentPage().catch(() => null);
    const text = target.text().catch(() => "?");
    console.log("AFTER_TAP", delay, current && current.path, "btn:", JSON.stringify(await text));
  }

  await miniProgram.screenshot({ path: `${outDir}03-after-tap.png` });
  const final = await miniProgram.currentPage().catch(() => null);
  console.log("FINAL", final && final.path);
  const notice = await page.$(".capability-notice");
  if (notice) console.log("NOTICE", JSON.stringify(await notice.text()));
} finally {
  await miniProgram.disconnect();
}
