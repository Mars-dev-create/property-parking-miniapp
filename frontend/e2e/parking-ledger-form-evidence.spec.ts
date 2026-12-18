import { expect, test, type Page } from "@playwright/test";
import path from "node:path";
import fs from "node:fs";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20260920-车位表单与主题统一/parking-ledger-form",
);
fs.mkdirSync(evidenceDirectory, { recursive: true });

async function saveEvidence(page: Page, fileName: string) {
  await page.screenshot({
    path: path.join(evidenceDirectory, fileName),
    fullPage: true,
    animations: "disabled",
  });
}

async function enterPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("进入功能预览", { exact: true })).toBeVisible();
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

test("新增车位表单楼层区域可读性（标签/标号/编号示例/展开提示）", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enterPreview(page);
  await page.evaluate(() => {
    window.location.hash = "#/pages/parking-extra/ledger-form/index";
  });
  await page.waitForTimeout(1200);

  // 顶部可展开提示：一行 + 点开看完整说明
  const tip = page.getByTestId("ledger-form-tip");
  await expect(tip.getByText("按 楼层 → 区域 → 车位数 填写", { exact: true })).toBeVisible();
  await expect(tip.getByText("示例 ›", { exact: true })).toBeVisible();
  await tip.click();
  await expect(page.getByTestId("ledger-form-tip-detail")).toContainText("车位编号由楼层、区域与序号自动生成");

  // 楼层卡：楼层 1 标号 + 楼层号标签 + 输入值 B1
  await expect(page.getByText("楼层 1", { exact: true })).toBeVisible();
  await expect(page.getByText("楼层号", { exact: true })).toBeVisible();
  await expect(page.locator("input").nth(1)).toHaveValue("B1");

  // 区域块：区域代号 / 车位数标签 + 初始 A / 50
  await expect(page.getByText("区域代号", { exact: true })).toBeVisible();
  await expect(page.getByText("车位数", { exact: true }).first()).toBeVisible();
  await expect(page.locator("input").nth(2)).toHaveValue("A");
  await expect(page.locator("input").nth(3)).toHaveValue("50");

  // 预计生成 + 编号示例（按真实编号规则推导：楼层-区域+序号，如 B1-A001）
  await expect(page.getByText("预计生成", { exact: true })).toBeVisible();
  await expect(page.getByText("50 个车位", { exact: true })).toBeVisible();
  await expect(page.getByText(/编号示例　B1-A\d{3} ~ B1-A\d{3}/)).toBeVisible();
  await expect(page.getByText("编号规则：楼层-区域-序号", { exact: true })).toBeVisible();
  await expect(page.getByText("序号按区域独立编号；相同编号已存在时保存会提示，不会重复生成。", { exact: true })).toBeVisible();

  // 删除动作为图标且分层级：楼层卡头与区域行尾各有 ×（aria-label 区分层级）
  const removeFloor = page.getByTestId("ledger-form-remove-floor");
  await expect(removeFloor).toBeVisible();
  await expect(removeFloor).toHaveAttribute("aria-label", /删除楼层/);
  const removeZone = page.getByTestId("ledger-form-remove-zone").first();
  await expect(removeZone).toBeVisible();
  await expect(removeZone).toHaveAttribute("aria-label", /删除区域/);

  // 增加区域后出现 B 行
  await page.getByTestId("ledger-form-add-zone").click();
  await expect(page.locator("input").nth(4)).toHaveValue("B");

  await saveEvidence(page, "ledger-form-readable-390.png");

  // 主题统一：底栏主按钮为品牌暖橙
  const saveButton = page.locator(".bottom-button--primary").first();
  await expect(saveButton).toBeVisible();
  await expect(saveButton).toHaveCSS("background-color", "rgb(234, 88, 12)");
});

test("新增车位表单桌面视口无横向溢出", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await enterPreview(page);
  await page.evaluate(() => {
    window.location.hash = "#/pages/parking-extra/ledger-form/index";
  });
  await page.waitForTimeout(1200);
  await expect(page.getByText("楼层与区域", { exact: true })).toBeVisible();
  await expect(page.getByText(/编号示例　B1-A\d{3} ~ B1-A\d{3}/)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await saveEvidence(page, "ledger-form-desktop-1280.png");
});