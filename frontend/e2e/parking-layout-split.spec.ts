import { expect, test, type Page, type Locator } from "@playwright/test";

async function enterPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("进入功能预览", { exact: true })).toBeVisible();
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

async function openParking(page: Page) {
  await page.evaluate(() => {
    window.location.hash = "#/pages/parking/index";
  });
  await page.waitForTimeout(1200);
}

// Wide H5: both panes visible side-by-side, ledger on the left, no view switch.
test("宽屏下列表在左、地图在右并排收起切换按钮", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await enterPreview(page);
  await openParking(page);
  await expect(page.locator(".workspace")).toBeVisible();
  await expect(page.locator(".workspace__ledger")).toBeVisible();
  await expect(page.locator(".workspace__map")).toBeVisible();
  // 宽屏下切换按钮被 v-if="!isWide" 隐藏
  await expect(page.locator(".view-switch")).toHaveCount(0);
  // 卡片标题已改名
  await expect(page.locator(".grid-heading")).toContainText("车位列表");
});

// Narrow (phone / miniapp): keep the map/ledger toggle as a single button, no workspace split.
test("窄屏保留单个切换按钮且可往返切换列表/地图", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enterPreview(page);
  await openParking(page);

  // 车位统计只保留总数、已登记、空位；总数没有百分比和进度条
  await expect(page.locator(".summary-item")).toHaveCount(3);
  await expect(page.locator(".summary-track")).toHaveCount(2);
  await expect(page.locator(".summary-track__fill")).toHaveCount(2);
  const totalCard = page.locator(".summary-item").first();
  await expect(totalCard).toContainText("总数");
  await expect(totalCard).not.toContainText("%");
  await expect(totalCard.locator(".summary-track")).toHaveCount(0);

  const switchBtn = page.locator(".view-switch").first();
  await expect(switchBtn).toBeVisible();
  await expect(page.locator(".workspace")).toHaveCount(0);

  // 默认 viewMode='ledger' → 显示列表卡片，按钮文案「布局图」
  await expect(page.locator(".grid-heading")).toContainText("车位列表");
  const initialText = (await switchBtn.innerText()).trim();
  expect(["布局图", "列表"]).toContain(initialText);

  // 点击切换到布局图：按钮文案翻转为「列表」，出现布局图画布
  await switchBtn.click();
  await expect(page.locator(".map-view")).toBeVisible();
  const afterMap = (await switchBtn.innerText()).trim();
  expect(afterMap).toBe("列表");

  // 布局图不能遮住筛选栏，筛选仍可点击
  const filterBox = await page.locator(".filter-bar").boundingBox();
  const mapBox = await page.locator(".map-view").boundingBox();
  expect(filterBox).not.toBeNull();
  expect(mapBox).not.toBeNull();
  expect(filterBox!.y + filterBox!.height).toBeLessThanOrEqual(mapBox!.y + 1);
  await page.locator(".chip").nth(1).click();
  await expect(page.locator(".chip").nth(1)).toHaveClass(/chip--active/);

  // 再次点击切回列表：按钮文案回到「布局图」，出现列表卡片
  await switchBtn.click();
  await expect(page.locator(".grid-heading")).toContainText("车位列表");
  const afterLedger = (await switchBtn.innerText()).trim();
  expect(afterLedger).toBe("布局图");

  // 往返切换需再次能切到地图（说明可反复切换）
  await switchBtn.click();
  await expect(page.locator(".map-view")).toBeVisible();
  await switchBtn.click();
  await expect(page.locator(".grid-heading")).toContainText("车位列表");
});

test("车位统计在 320 窄屏下不横向溢出", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 844 });
  await enterPreview(page);
  await openParking(page);
  const overflow = await page.locator(".summary-item").evaluateAll((items) =>
    items.some((item) => item.scrollWidth > item.clientWidth + 1),
  );
  expect(overflow).toBe(false);
});

test("欠费筛选切回全部后选中态同步清除", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enterPreview(page);
  await openParking(page);

  const overdue = page.locator(".chip").filter({ hasText: "欠费" });
  const all = page.locator(".chip").filter({ hasText: "全部" });
  await overdue.click();
  await expect(overdue).toHaveClass(/chip--active/);
  await all.click();
  await expect(all).toHaveClass(/chip--active/);
  await expect(overdue).not.toHaveClass(/chip--active/);
});

// 面包屑：一条 车库名 · 楼层 · 分区 ▾ 替代原两行楼层/分区筛选，点击弹层级选择器并走原筛选逻辑
test("楼层与分区收成一条面包屑且点击后筛选值变化", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enterPreview(page);
  await openParking(page);

  // 默认第一个车库：面包屑包含 车库名 · B1 · A 分区，不再渲染楼层/分区两行 filter chips
  const breadcrumb = page.locator(".filter-breadcrumb");
  await expect(breadcrumb).toBeVisible();
  await expect(breadcrumb).toContainText("地下停车场");
  await expect(breadcrumb).toContainText("·");
  await expect(breadcrumb).toContainText("B1");
  await expect(breadcrumb).toContainText("A 分区");
  await expect(page.locator(".ledger-selector__chip")).toHaveCount(0);

  // 点击整条面包屑 → 弹出层级选择器（车库/楼层/分区三组）
  await breadcrumb.click();
  const sheet = page.locator(".level-pick");
  await expect(sheet).toBeVisible();
  await expect(sheet).toContainText("车库");
  await expect(sheet).toContainText("楼层");
  await expect(sheet).toContainText("分区");

  // 切到另一楼层 B2：面板保持打开（B2 有 3 个分区可继续细选），选定分区后面板收起
  await sheet.locator(".level-pick__row", { hasText: "B2" }).click();
  await expect(page.locator(".level-pick")).toBeVisible();
  await sheet.locator(".level-pick__row", { hasText: "B 分区" }).click();
  await expect(page.locator(".level-pick")).toHaveCount(0);
  await expect(breadcrumb).toContainText("B2");
  await expect(breadcrumb).toContainText("B 分区");

  // 再经面包屑切到另一个车库：车库只有一层一个分区，选完自动收起，面包屑变成该车库与它的楼层/分区
  await breadcrumb.click();
  await page.locator(".level-pick__row", { hasText: "东侧地面停车区" }).click();
  await expect(page.locator(".level-pick")).toHaveCount(0);
  await expect(breadcrumb).toContainText("东侧地面停车区");
  await expect(breadcrumb).toContainText("G1");
  await expect(breadcrumb).toContainText("A 分区");
});
