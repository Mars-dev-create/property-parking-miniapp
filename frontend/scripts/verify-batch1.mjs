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
page.on("pageerror", (e) => console.log("[pageerror] " + String(e).slice(0, 200)));

// 进预览模式
await page.goto(BASE + "/#/pages/auth/login/index", { waitUntil: "networkidle", timeout: 90000 });
await page.waitForTimeout(3000);
await page.locator("text=进入功能预览").first().click({ force: true });
await page.waitForTimeout(4000);
console.log("预览已进入, url=" + page.url());

// 测量楼栋首页网格
const grid = await page.evaluate(() => {
  const cell = document.querySelector(".outer-room-cell");
  const floor = document.querySelector(".outer-room-grid__floor");
  const rooms = document.querySelector(".outer-room-grid__rooms");
  const scroll = document.querySelector(".outer-room-grid__scroll");
  const close = document.querySelector(".room-quick-sheet__close");
  const gear = document.querySelector(".community-menu__trigger");
  const r = (el) => (el ? el.getBoundingClientRect() : null);
  const cs = (el) => (el ? getComputedStyle(el) : null);
  return {
    cell: r(cell),
    cellMinHeight: cs(cell)?.minHeight,
    cellNumberFont: cs(document.querySelector(".outer-room-cell__number"))?.fontSize,
    cellStatusFont: cs(document.querySelector(".outer-room-cell__status"))?.fontSize,
    floor: r(floor),
    floorWhiteSpace: cs(floor)?.whiteSpace,
    floorText: floor?.textContent,
    roomsCols: cs(rooms)?.gridTemplateColumns,
    hasScrollView: Boolean(scroll),
    gear: r(gear),
    close: r(close),
  };
});
console.log("=== 楼栋首页测量 ===");
console.log(JSON.stringify(grid, null, 2));

// 测量页面可滚动性
const scrollable = await page.evaluate(() => {
  const doc = document.documentElement;
  return {
    bodyScrollHeight: document.body.scrollHeight,
    docScrollHeight: doc.scrollHeight,
    innerHeight: window.innerHeight,
    canScroll: doc.scrollHeight > window.innerHeight,
  };
});
console.log("=== 楼栋页滚动 ===");
console.log(JSON.stringify(scrollable, null, 2));

await page.screenshot({ path: OUT + "\\fix-building.png", fullPage: false });

// 打开一个户号详情（点击第一个方块）
const firstCell = page.locator(".outer-room-cell").first();
if (await firstCell.count()) {
  await firstCell.click();
  await page.waitForTimeout(4000);
  console.log("户号详情 url=" + page.url());
  const roomInfo = await page.evaluate(() => {
    const doc = document.documentElement;
    return {
      scrollHeight: doc.scrollHeight,
      innerHeight: window.innerHeight,
      canScroll: doc.scrollHeight > window.innerHeight,
      scrollTop: doc.scrollTop,
    };
  });
  console.log("=== 户号详情滚动 ===");
  console.log(JSON.stringify(roomInfo, null, 2));

  // 尝试滚动到底
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await page.waitForTimeout(1000);
  const afterScroll = await page.evaluate(() => ({
    scrollTop: document.documentElement.scrollTop,
    maxScroll: document.documentElement.scrollHeight - window.innerHeight,
  }));
  console.log("=== 滚动到底结果 ===");
  console.log(JSON.stringify(afterScroll, null, 2));
  await page.screenshot({ path: OUT + "\\fix-room-detail.png", fullPage: false });
}

await browser.close();
console.log("DONE");
