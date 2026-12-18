import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const page = readFileSync(resolve(root, "src/pages/building/index.vue"), "utf8");
const model = readFileSync(resolve(root, "src/pages/building/model.ts"), "utf8");
const sheet = readFileSync(resolve(root, "src/pages/building/components/RoomQuickSheet.vue"), "utf8");

function cellMarkup(): string {
  return page.slice(
    page.indexOf('class="outer-room-grid__rooms"'),
    page.indexOf("building-load-more"),
  );
}

describe("楼栋户格居住状态与客户类型标签", () => {
  it("户格根节点是 view 而不是微信原生 button", () => {
    const markup = cellMarkup();
    expect(markup).toMatch(/<view[\s\S]*class="outer-room-cell"/);
    expect(markup).toMatch(/role="button"/);
    expect(markup).not.toMatch(/<button/);
    expect(markup).not.toMatch(/<\/button>/);
  });

  it("整卡按居住状态上色（欠费优先红底），选定状态即显示对应颜色", () => {
    const markup = cellMarkup();
    expect(markup).toMatch(
      /:style="\{\s*\n\s*background: roomCellTone\(room\.living_status, room\.billing_status, room\.is_overdue\)\.background,\s*\n\s*color: roomCellTone\(room\.living_status, room\.billing_status, room\.is_overdue\)\.color,\s*\n\s*\}"/,
    );
    const cellCss = page.slice(
      page.indexOf(".outer-room-cell {"),
      page.indexOf(".outer-room-cell::after"),
    );
    expect(cellCss).toMatch(/position: relative/);
    expect(cellCss).not.toMatch(/background:/);
    expect(cellCss).toMatch(/box-shadow/);
  });

  it("户格不展示业主与物业费文字行", () => {
    const markup = cellMarkup();
    expect(markup).not.toMatch(/业主：/);
    expect(markup).not.toMatch(/物业费：/);
    expect(page).not.toMatch(/outer-room-cell__meta/);
    expect(page).not.toMatch(/outer-room-cell__bar/);
  });

  it("居住状态色值统一来自同一套色表并驱动户格底色", () => {
    expect(page).toMatch(/roomCellTone\(room\.living_status, room\.billing_status, room\.is_overdue\)/);
    expect(page).toMatch(/livingStatusColor\(livingStatus\)/);
  });

  it("房号在上、居住状态在下，状态小字可读（继承底色文字并保留 aria-label）", () => {
    expect(page).toMatch(/class="outer-room-cell__status"/);
    expect(page).toMatch(/livingStatusLabel\(room\.living_status\)/);
    expect(page.indexOf('class="outer-room-cell__number"')).toBeLessThan(
      page.indexOf('class="outer-room-cell__status"'),
    );
    const statusCss = page.slice(
      page.indexOf(".outer-room-cell__status {"),
      page.indexOf(".outer-room-cell__type {"),
    );
    expect(statusCss).toMatch(/font-size: 22rpx/);
    expect(statusCss).toMatch(/color: inherit/);
    expect(statusCss).toMatch(/text-shadow/);
    expect(cellMarkup()).toMatch(
      /aria-label="`\$\{room\.display_name\} \$\{room\.floor_no\}层 \$\{livingStatusLabel\(room\.living_status\)\}`"/,
    );
  });

  it("A–D 是白底彩色字母，不再用白字小色块", () => {
    const typeCss = page.slice(
      page.indexOf(".outer-room-cell__type {"),
      page.indexOf(".outer-room-cell__marks {"),
    );
    expect(typeCss).toMatch(/position: absolute/);
    expect(typeCss).toMatch(/top: 6rpx/);
    expect(typeCss).toMatch(/right: 6rpx/);
    expect(typeCss).toMatch(/width: 36rpx/);
    expect(typeCss).toMatch(/height: 36rpx/);
    expect(typeCss).toMatch(/font-size: 24rpx/);
    expect(typeCss).toMatch(/background: rgba\(255, 255, 255, 0\.96\)/);
    expect(typeCss).not.toMatch(/color: #ffffff/);
    expect(page).toContain(
      ':style="{ color: customerTypeColor(roomGridCustomerType(room)) ?? undefined }"',
    );
    expect(page).toContain(
      '<text :style="{ color: customerTypeColor(roomGridCustomerType(room)) ?? undefined }">{{ roomGridCustomerType(room) }}</text>',
    );
  });

  it("只有渲染了角标才为角标让位，否则房号在真机被省略号截断", () => {
    expect(page).toMatch(/'outer-room-cell--typed': Boolean\(roomGridCustomerType\(room\)\)/);
    const numberCss = page.slice(
      page.indexOf(".outer-room-cell__number {"),
      page.indexOf(".outer-room-cell__status {"),
    );
    expect(numberCss).toMatch(/max-width: 100%/);
    const typedCss = numberCss.slice(numberCss.indexOf(".outer-room-cell--typed"));
    // 角标 36rpx 靠右 6rpx，落在内容框里 30rpx；让位 34rpx 刚好留 4rpx 缝。
    expect(typedCss).toMatch(/max-width: calc\(100% - 34rpx\)/);
  });
});

describe("楼层号置顶徽章", () => {
  it("楼层号是单行软色徽章，垂直居中于整行", () => {
    const rowCss = page.slice(
      page.indexOf(".outer-room-grid__row {"),
      page.indexOf(".outer-room-grid__floor {"),
    );
    const floorCss = page.slice(
      page.indexOf(".outer-room-grid__floor {"),
      page.indexOf(".outer-room-grid__rooms {"),
    );
    expect(rowCss).toMatch(/align-items: start/);
    expect(floorCss).toMatch(/background: \$color-primary-soft/);
    expect(floorCss).toMatch(/color: \$color-primary-text/);
    // 高度压到 40rpx 并把空白处理改成 nowrap：两层楼以上时 10层 不再折成两行
    expect(floorCss).toMatch(/min-height: 40rpx/);
    expect(floorCss).toMatch(/white-space: nowrap/);
    expect(floorCss).not.toMatch(/min-height: 148rpx/);
  });

  it("户格内显示楼层小字，并支持每层横向滑动", () => {
    // 方块内自带楼层，不必回头对照左侧标签
    expect(page).toMatch(/class="outer-room-cell__floor-no"/);
    expect(page).toMatch(/\{\{ room\.floor_no \}\}层/);
    // 每层独立 scroll-view，户数多时向右滑查看其余户号
    expect(page).toMatch(/<scroll-view scroll-x class="outer-room-grid__scroll"/);
    // 列数上限从 4 放开到 8
    expect(page).toMatch(/Math\.min\(Math\.max\(1, \.\.\.perFloor\), 8\)/);
  });
});

function viewBlockEnd(source: string, openAt: number): number {
  const tagRe = /<view\b[^>]*?\/>|<\/view>|<view\b[^>]*?>/g;
  tagRe.lastIndex = openAt;
  let depth = 0;
  let match: RegExpExecArray | null;
  while ((match = tagRe.exec(source))) {
    const raw = match[0];
    if (raw.endsWith("/>")) continue;
    if (raw.startsWith("</")) {
      depth -= 1;
      if (depth === 0) return match.index;
    } else {
      depth += 1;
    }
  }
  return -1;
}

describe("楼层网格与吸顶", () => {
  it("去掉单元与户号，避难层做成间隔行，标题和指标卡跟户号网格在同一层里整块吸顶", () => {
    expect(page).not.toContain("单元与户号");
    expect(page).toContain('class="floor-refuge-row"');
    const refuge = page.slice(page.indexOf('class="floor-refuge-row"'), page.indexOf('class="outer-room-grid__row"'));
    expect(refuge).toContain("{{ row.floorNo }}");
    expect(refuge).toContain("避难层");
    const sticky = page.slice(page.indexOf(".building-sticky {"), page.indexOf(".building-context {"));
    expect(sticky).toMatch(/position: sticky/);
    expect(sticky).toContain("top: 0");
    expect(page).toContain("padding-top: calc(var(--native-navigation-top, 0px) + #{$spacing-half})");
    expect(page).toContain(":deep(.building-app--pinned .app-page)");
    const workbench = page.indexOf('<view class="community-workbench"');
    const stickyOpen = page.indexOf('<view class="building-sticky"');
    const stickyEnd = viewBlockEnd(page, stickyOpen);
    const stickyMarkup = page.slice(stickyOpen, stickyEnd);
    const context = page.indexOf('class="building-context"');
    const grid = page.indexOf('class="outer-room-grid"');
    const workbenchEnd = viewBlockEnd(page, workbench);
    expect(workbench).toBeGreaterThan(-1);
    expect(workbench).toBeLessThan(stickyOpen);
    expect(stickyMarkup).toContain('data-testid="user-brand-header"');
    expect(stickyMarkup).toContain('class="building-context"');
    expect(stickyMarkup).not.toContain('class="outer-room-grid"');
    expect(context).toBeLessThan(grid);
    expect(stickyEnd).toBeLessThan(grid);
    expect(grid).toBeLessThan(workbenchEnd);
  });
});

describe("户号弹层", () => {
  it("去掉与户号设置重复的完整详情入口", () => {
    expect(sheet).not.toContain("查看户号完整详情");
    expect(sheet).not.toContain('data-testid="room-sheet-detail"');
    expect(sheet).not.toContain("/pages/building-extra/room/index");
  });

  it("户号可以就地修改，客户性质和类型按选项上色", () => {
    expect(sheet).toContain('aria-label="修改户号"');
    expect(sheet).toContain('aria-label="确认户号"');
    expect(sheet).toContain("room_no: next");
    expect(sheet).toContain(":style=\"natureChipStyle\"");
    expect(sheet).toContain(":style=\"typeChipStyle\"");
    expect(sheet).toContain("customerNatureColor");
    expect(sheet).toContain("customerTypeColor");
  });

  it("内容区和底部 Tab 之间留出空隙", () => {
    const content = sheet.slice(
      sheet.indexOf(".room-quick-sheet__content {"),
      sheet.indexOf(".room-quick-sheet__grid {"),
    );
    expect(content).toContain("48rpx");
    expect(content).not.toContain("32rpx 8rpx");
    expect(sheet).toContain('data-testid="room-sheet-content"');
    expect(sheet).toContain("住户信息");
  });
});
