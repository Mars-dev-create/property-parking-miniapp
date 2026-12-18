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
});
const page = await ctx.newPage();
page.on("pageerror", (e) => console.log("[pageerror] " + String(e).slice(0, 300)));

await page.goto(BASE + "/#/pages/auth/login/index", { waitUntil: "networkidle", timeout: 90000 });
await page.waitForTimeout(2500);
await page.locator("text=进入功能预览").first().click({ force: true });
await page.waitForTimeout(3500);

// 网格截图
await page.screenshot({ path: OUT + "\\grid-after.png", fullPage: false });
const gridBox = await page.locator(".outer-room-grid").boundingBox();
console.log("网格区域: " + JSON.stringify(gridBox));

// 点击户号方块
const cell = page.locator(".outer-room-cell").first();
console.log("方块数量=" + await page.locator(".outer-room-cell").count());
await cell.click();
await page.waitForTimeout(4000);
console.log("点击后 url=" + page.url());

// 列出所有可见的 section 标题
const sections = await page.evaluate(() => {
  const nodes = document.querySelectorAll(".room-form__title, .room-section__title, [class*='__title']");
  return Array.from(nodes).slice(0, 25).map((n) => n.textContent?.trim()).filter(Boolean);
});
console.log("页面标题节点: " + JSON.stringify(sections, null, 2));

const info = await page.evaluate(() => {
  const doc = document.documentElement;
  const body = document.body;
  const appPage = document.querySelector(".app-page");
  const appContent = document.querySelector(".app-page__content");
  return {
    docScrollHeight: doc.scrollHeight,
    bodyScrollHeight: body.scrollHeight,
    innerHeight: window.innerHeight,
    appPageHeight: appPage?.getBoundingClientRect().height,
    appContentHeight: appContent?.getBoundingClientRect().height,
    appPageOverflowY: appPage ? getComputedStyle(appPage).overflowY : null,
    bodyOverflowY: getComputedStyle(body).overflowY,
    docOverflowY: getComputedStyle(doc).overflowY,
  };
});
console.log("=== 详情页滚动诊断 ===");
console.log(JSON.stringify(info, null, 2));
await page.screenshot({ path: OUT + "\\room-detail-after.png", fullPage: false });

await browser.close();
console.log("DONE");
