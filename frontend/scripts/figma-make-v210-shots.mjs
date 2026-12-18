// Figma Make v2.1.0 二改取证：预览模式逐屏实拍，输出到 harness/evidence/figma-make-v210/
// 运行：node scripts/figma-make-v210-shots.mjs   （需先启动 H5 预览 127.0.0.1:4174）
import { chromium } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BASE = process.env.GALLERY_BASE_URL ?? "http://127.0.0.1:4174";
const OUT = path.resolve(
  process.env.GALLERY_OUT_DIR ??
    path.join(__dirname, "..", "harness", "evidence", "figma-make-v210"),
);

const log = (...a) => console.log(...a);

const capture = async (page, name) => {
  try {
    await page.waitForTimeout(900);
    await page.screenshot({ path: path.join(OUT, `${name}.png`) });
    log("ok  ", name);
    return true;
  } catch (e) {
    log("FAIL", name, String(e).slice(0, 120));
    return false;
  }
};

// uni-app H5 是 hash 路由：改 hash 不重载页面，Pinia 中的预览会话得以保留。
const goHash = async (page, hash, wait = 2400) => {
  await page.evaluate((h) => {
    window.location.hash = h;
  }, hash);
  await page.waitForTimeout(wait);
};

const enterPreview = async (page) => {
  await page.evaluate(() => {
    const host = document.querySelector(".primary-action");
    const inner = host?.querySelector("button");
    (inner ?? host)?.click();
  });
  await page.waitForTimeout(4500);
};

// 与 figma-make-gallery 的 12 屏一一对应
const PAGES = [
  ["pages/auth/privacy/index", "v210-02-privacy"],
  ["pages/auth/terms/index", "v210-03-terms"],
  ["pages/onboarding/index", "v210-04-onboarding"],
  ["pages/building/index", "v210-05-building"],
  ["pages/shop/index", "v210-06-shop"],
  ["pages/parking/index", "v210-07-parking"],
  ["pages/parking-extra/ledger-form/index", "v210-08-garage-create"],
  ["pages/parking-extra/space-form/index", "v210-09-space-form"],
  ["pages/statistics/index", "v210-10-statistics"],
  ["pages/profile/index", "v210-11-profile"],
];

const DESKTOP = [
  ["pages/building/index", "v210-d1-building"],
  ["pages/shop/index", "v210-d2-shop"],
  ["pages/parking/index", "v210-d3-parking"],
  ["pages/statistics/index", "v210-d4-statistics"],
  ["pages/profile/index", "v210-d5-profile"],
];

const launchOptions = () => {
  const fallback = path.join(
    process.env.LOCALAPPDATA ?? "",
    "ms-playwright",
    "chromium-1228",
    "chrome-win64",
    "chrome.exe",
  );
  return existsSync(fallback) ? { executablePath: fallback } : {};
};

// 交互态采集：点开面板/弹层。失败不阻塞。
const INTERACTIONS = [
  {
    name: "v210-05b-room-sheet",
    route: "pages/building/index",
    run: async (page) => {
      await page.evaluate(() => {
        const cells = document.querySelectorAll(
          "[class*='room-cell'], [class*='room-card'], [class*='outer-room-cell']",
        );
        for (const c of cells) {
          const el = c;
          if (el instanceof HTMLElement && el.offsetHeight > 20) {
            el.click();
            return true;
          }
        }
        return false;
      });
    },
  },
  {
    name: "v210-06b-shop-filter",
    route: "pages/shop/index",
    run: async (page) => {
      await page.evaluate(() => {
        const all = Array.from(document.querySelectorAll("button, [role='button'], div"));
        const btn = all.find((el) =>
          /筛选|过滤/.test((el.textContent || "").trim()),
        );
        if (btn instanceof HTMLElement) btn.click();
      });
    },
  },
  {
    name: "v210-10b-statistics-detail",
    route: "pages/statistics/index",
    run: async (page) => {
      await page.evaluate(() => {
        const all = Array.from(document.querySelectorAll("div, span, button"));
        const tab = all.find((el) => (el.textContent || "").trim() === "明细");
        if (tab instanceof HTMLElement) tab.click();
      });
    },
  },
  {
    name: "v210-07b-parking-map",
    route: "pages/parking/index",
    run: async (page) => {
      await page.evaluate(() => {
        const all = Array.from(document.querySelectorAll("div, span, button"));
        const tab = all.find((el) => (el.textContent || "").trim() === "地图");
        if (tab instanceof HTMLElement) tab.click();
      });
    },
  },
];

const main = async () => {
  await mkdir(OUT, { recursive: true });
  const browser = await chromium.launch(launchOptions());

  // ---------- 手机视图 390×844 ----------
  const mobile = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
    colorScheme: "light",
  });
  const page = await mobile.newPage();
  const pageErrors = [];
  page.on("pageerror", (e) => {
    pageErrors.push(e.message.slice(0, 180));
    log("[pageerror]", e.message.slice(0, 180));
  });

  await page.goto(`${BASE}/`, { waitUntil: "networkidle", timeout: 120_000 });
  await page.waitForTimeout(3000);
  await goHash(page, "#/pages/auth/login/index", 2600);
  await capture(page, "v210-01-login");
  await enterPreview(page);
  await goHash(page, "#/pages/building/index");

  for (const [route, name] of PAGES) {
    await goHash(page, `#/${route}`);
    await capture(page, name);
  }

  for (const it of INTERACTIONS) {
    try {
      await goHash(page, `#/${it.route}`);
      await it.run(page);
      await capture(page, it.name);
    } catch (e) {
      log("SKIP", it.name, String(e).slice(0, 100));
    }
  }
  await mobile.close();

  // ---------- 桌面视图 1280×900 ----------
  const desktop = await browser.newContext({
    viewport: { width: 1280, height: 900 },
    deviceScaleFactor: 2,
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
    colorScheme: "light",
  });
  const wide = await desktop.newPage();
  await wide.goto(`${BASE}/`, { waitUntil: "networkidle", timeout: 120_000 });
  await wide.waitForTimeout(3000);
  await goHash(wide, "#/pages/auth/login/index", 2400);
  await enterPreview(wide);
  for (const [route, name] of DESKTOP) {
    await goHash(wide, `#/${route}`, 2600);
    await capture(wide, name);
  }
  await desktop.close();

  await browser.close();
  log("\npageerrors:", pageErrors.length ? pageErrors : "none");
  log("done ->", OUT);
};

main().catch((e) => {
  console.error("FATAL", e);
  process.exitCode = 1;
});
