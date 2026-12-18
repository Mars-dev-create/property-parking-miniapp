// DevTools automation: drive the login page against the local development
// backend and record where the app lands. Diagnostic script, not part of CI.
import automator from "miniprogram-automator";
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";

// DevTools may answer Tool.getInfo without SDKVersion while the simulator is
// still warming up, which crashes automator's version comparison. Tolerate a
// missing version; each step also retries until the simulator is ready.
const require = createRequire(import.meta.url);
const miniProgramModule = require("miniprogram-automator/out/MiniProgram.js");
const MiniProgramClass = miniProgramModule.default ?? miniProgramModule;
MiniProgramClass.prototype.checkVersion = async function checkVersionTolerant() {};

const outDir = new URL("../../harness/evidence/runs/20260928-devtools-login/", import.meta.url)
  .pathname.replace(/^\/([A-Za-z]:)/, "$1");
mkdirSync(outDir, { recursive: true });

const wsEndpoint = process.argv[2] ?? "ws://127.0.0.1:9421";
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function connectWithRetry() {
  let client = null;
  for (let attempt = 1; attempt <= 15; attempt += 1) {
    try {
      client = await automator.connect({ wsEndpoint });
      return client;
    } catch (error) {
      console.log("CONNECT_RETRY", attempt, String(error).slice(0, 100));
      await sleep(5000);
    }
  }
  return null;
}

async function currentPageSafe(client) {
  for (let attempt = 1; attempt <= 10; attempt += 1) {
    try {
      return await client.currentPage();
    } catch (error) {
      console.log("PAGE_RETRY", attempt, String(error).slice(0, 100));
      await sleep(5000);
    }
  }
  return null;
}

const miniProgram = await connectWithRetry();
if (!miniProgram) {
  console.log("CONNECT_FAILED");
  process.exit(1);
}

try {
  let page = await currentPageSafe(miniProgram);
  if (!page) {
    console.log("NO_PAGE");
    process.exit(1);
  }
  console.log("CURRENT_PAGE", page.path);

  if (!page.path.includes("auth/login")) {
    await miniProgram.reLaunch("/pages/auth/login/index");
    await sleep(2000);
    page = await currentPageSafe(miniProgram);
    console.log("RELAUNCHED_TO", page && page.path);
  }

  await miniProgram.screenshot({ path: `${outDir}01-before-login.png` });

  const label = await page.$(".consent-label");
  if (!label) {
    console.log("NO_CONSENT_LABEL");
    const fallback = await page.$("checkbox");
    if (!fallback) {
      console.log("NO_CHECKBOX_EITHER");
      process.exit(1);
    }
    await fallback.tap();
  } else {
    await label.tap();
  }
  await sleep(800);

  const button = await page.$(".wechat-action");
  if (!button) {
    console.log("NO_LOGIN_BUTTON");
    process.exit(1);
  }
  console.log("BUTTON_DISABLED_ATTR", JSON.stringify(await button.attribute("disabled")));
  await button.tap();

  let landed = null;
  for (let i = 0; i < 25; i++) {
    await sleep(1000);
    const current = await currentPageSafe(miniProgram);
    if (current && current.path !== page.path) {
      landed = current;
      break;
    }
  }

  console.log("LANDED", landed ? landed.path : "STILL_ON_LOGIN");
  await sleep(1000);
  await miniProgram.screenshot({ path: `${outDir}02-after-login.png` });
  console.log("DONE", landed ? landed.path : "still on login page");
} finally {
  await miniProgram.disconnect();
}
