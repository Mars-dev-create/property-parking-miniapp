import { chromium } from "@playwright/test";

const BASE = "http://127.0.0.1:5173";
const OUT = "D:\\property-parking-miniapp-main\\shots";

const browser = await chromium.launch({
  executablePath: "D:\\cache\\playwright\\chromium-1248\\chrome-win64\\chrome.exe",
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});
const ctx = await browser.newContext({
  viewport: { width: 414, height: 896 },
  deviceScaleFactor: 2,
  isMobile: true,
  hasTouch: true,
  userAgent:
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
});
const page = await ctx.newPage();
page.on("pageerror", (e) => console.log("[pageerror] " + String(e).slice(0, 200)));

async function shot(name) {
  await page.screenshot({ path: OUT + "\\" + name + ".png", fullPage: false });
  console.log("OK " + name);
}

// 登录页
await page.goto(BASE + "/#/pages/auth/login/index", { waitUntil: "networkidle", timeout: 90000 });
await page.waitForTimeout(3000);
await shot("01-login");

// 点进功能预览
await page.locator("text=进入功能预览").first().click({ force: true });
await page.waitForTimeout(4000);
await shot("02-building");

// 遍历 tab 与主要页面（hash 路由）
const ROUTES = [
  ["03-shop", "/#/pages/shop/index"],
  ["04-parking", "/#/pages/parking/index"],
  ["05-statistics", "/#/pages/statistics/index"],
  ["06-profile", "/#/pages/profile/index"],
  ["07-building-create", "/#/pages/building-extra/create/index"],
  ["08-building-detail", "/#/pages/building-extra/detail/index?id=00000000-0000-4000-8000-000000000101"],
  ["09-parking-detail", "/#/pages/parking-extra/detail/index"],
  ["10-parking-map-editor", "/#/pages/parking-extra/map-editor/index"],
  ["11-shop-fee", "/#/pages/shop-extra/fee/index"],
  ["12-shop-utility", "/#/pages/shop-extra/utility/index"],
  ["13-statistics-parking", "/#/pages/statistics/parking/index"],
  ["14-statistics-arrears", "/#/pages/statistics/arrears/index"],
  ["15-statistics-trend", "/#/pages/statistics/trend/index"],
  ["16-profile-members", "/#/pages/profile/members/index"],
  ["17-profile-roles", "/#/pages/profile/roles/index"],
  ["18-profile-audit", "/#/pages/profile/audit/index"],
  ["19-profile-subscription", "/#/pages/profile/subscription/index"],
  ["20-chat-room", "/#/pages/chat/room/index"],
  ["21-onboarding", "/#/pages/onboarding/index"],
  ["22-auth-privacy", "/#/pages/auth/privacy/index"],
  ["23-auth-terms", "/#/pages/auth/terms/index"],
];

for (const [name, route] of ROUTES) {
  try {
    await page.goto(BASE + route, { waitUntil: "networkidle", timeout: 60000 });
    await page.waitForTimeout(2800);
    await shot(name);
    const t = (await page.locator("body").innerText().catch(() => "")).replace(/\s+/g, " ").slice(0, 150);
    console.log("    text: " + t);
  } catch (e) {
    console.log("FAIL " + name + " :: " + String(e).slice(0, 150));
  }
}

await browser.close();
console.log("ALL DONE");
