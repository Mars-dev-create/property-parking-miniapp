import fs from "node:fs";
import path from "node:path";

import type { Page } from "@playwright/test";

/**
 * 截图写入辅助：Windows 上杀毒/索引/图片预览会短暂占用刚生成的文件，
 * 直接写会抛 UNKNOWN: unknown error，表现为"偶发失败"。
 * 这里在写入失败时退避重试，断言逻辑不受影响。
 */
export async function shootWithRetry(
  page: Page,
  dir: string,
  name: string,
  attempts = 5,
): Promise<void> {
  fs.mkdirSync(dir, { recursive: true });
  const target = path.join(dir, `${name}.png`);
  let lastError: unknown;
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    try {
      await page.screenshot({ path: target, fullPage: true, animations: "disabled" });
      return;
    } catch (error) {
      lastError = error;
      await new Promise((resolve) => setTimeout(resolve, 300 * (attempt + 1)));
    }
  }
  throw lastError;
}
