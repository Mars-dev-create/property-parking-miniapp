import { expect, test, type Locator, type Page } from "@playwright/test";

const auditRoutes = [
  "/pages/building/index",
  "/pages/building-extra/create/index",
  "/pages/shop/index",
  "/pages/parking/index",
  "/pages/statistics/index",
  "/pages/profile/index",
  "/pages/profile/account/index",
  "/pages/profile/settings/index",
  "/pages/profile/notifications/index",
  "/pages/profile/members/index",
  "/pages/profile/groups/index",
  "/pages/profile/roles/index",
  "/pages/profile/subscription/index",
  "/pages/profile/audit/index",
  "/pages/profile/import/index",
  "/pages/onboarding/scopes/index",
  "/pages/auth/privacy/index",
  "/pages/auth/terms/index",
] as const;

const auditViewports = [
  { width: 320, height: 740 },
  { width: 390, height: 844 },
  { width: 844, height: 390 },
] as const;

async function selectPickerOption(page: Page, picker: Locator, optionLabel: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: new RegExp(`^${optionLabel.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`) })
    .click();
  await page.locator(".uni-picker-container:visible").waitFor({ state: "hidden" });
  await page.setViewportSize(originalViewport);
}

async function loginAsOwner(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  await selectPickerOption(page, page.locator(".development-login uni-picker"), "负责人（专业版）");
  await page.locator("uni-checkbox .uni-checkbox-input").click();
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: "锦云府（演示）" }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
}

async function waitForSettledRoute(page: Page, route: string) {
  await page.goto(`/#${route}`);
  await expect(page.locator("uni-page-body")).toBeVisible();
  await expect(page.locator(".app-state--loading")).toHaveCount(0, { timeout: 15_000 });
  await expect(page.locator(".app-state--error")).toHaveCount(0);
  await expect(page.locator(".app-state--no-permission")).toHaveCount(0);
}

type RuntimeControl = {
  element: string;
  name: string;
  requiresName: boolean;
  width: number;
  height: number;
  centerDelta: number | null;
};

async function collectRuntimeControls(page: Page): Promise<RuntimeControl[]> {
  return page
    .locator(
      [
        "button:visible",
        "uni-button:visible",
        "uni-input:visible",
        "uni-textarea:visible",
        "select:visible",
        '[role="button"]:visible',
        '[role="switch"]:visible',
        "uni-picker:visible",
        "uni-checkbox:visible",
      ].join(", "),
    )
    .evaluateAll((elements) => {
      const unique = [...new Set(elements)];
      return unique
        .filter((element) => {
          const style = getComputedStyle(element);
          const rect = element.getBoundingClientRect();
          return (
            style.visibility !== "hidden" &&
            style.display !== "none" &&
            style.pointerEvents !== "none" &&
            rect.width > 0 &&
            rect.height > 0 &&
            element.getAttribute("aria-hidden") !== "true"
          );
        })
        .map((element) => {
          const rect = element.getBoundingClientRect();
          const nestedInput = element.querySelector("input, textarea") as
            | HTMLInputElement
            | HTMLTextAreaElement
            | null;
          const name = (
            element.getAttribute("aria-label") ??
            element.getAttribute("title") ??
            nestedInput?.placeholder ??
            nestedInput?.value ??
            element.textContent ??
            ""
          )
            .replace(/\s+/g, " ")
            .trim()
            .slice(0, 80);
          const directTextNode = [...element.childNodes].find(
            (node) => node.nodeType === Node.TEXT_NODE && node.textContent?.trim(),
          );
          let centerDelta: number | null = null;
          if (directTextNode && (element.tagName === "BUTTON" || element.tagName === "UNI-BUTTON")) {
            const range = document.createRange();
            range.selectNodeContents(directTextNode);
            const textRect = range.getBoundingClientRect();
            centerDelta = textRect.y + textRect.height / 2 - (rect.y + rect.height / 2);
          }
          return {
            element: `${element.tagName.toLowerCase()}.${[...element.classList].join(".")}`,
            name,
            requiresName:
              element.tagName === "BUTTON" ||
              element.tagName === "UNI-BUTTON" ||
              element.getAttribute("role") === "button" ||
              element.getAttribute("role") === "switch",
            width: Number(rect.width.toFixed(1)),
            height: Number(rect.height.toFixed(1)),
            centerDelta: centerDelta === null ? null : Number(centerDelta.toFixed(1)),
          };
        });
    });
}

test("OWNER 可达生产页面满足统一移动体验基线", async ({ page }) => {
  test.setTimeout(180_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await loginAsOwner(page);
  const failures: Array<{
    route: string;
    viewport: string;
    type: "overflow" | "unnamed" | "undersized" | "off-center";
    details: unknown;
  }> = [];

  for (const viewport of auditViewports) {
    await page.setViewportSize(viewport);
    for (const route of auditRoutes) {
      await waitForSettledRoute(page, route);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      if (overflow > 1) {
        failures.push({
          route,
          viewport: `${viewport.width}x${viewport.height}`,
          type: "overflow",
          details: overflow,
        });
      }

      const controls = await collectRuntimeControls(page);
      const unnamed = controls.filter((item) => item.requiresName && !item.name);
      if (unnamed.length) {
        failures.push({
          route,
          viewport: `${viewport.width}x${viewport.height}`,
          type: "unnamed",
          details: unnamed.slice(0, 10),
        });
      }

      const undersized = controls.filter((item) => item.width < 44 || item.height < 44);
      if (undersized.length) {
        failures.push({
          route,
          viewport: `${viewport.width}x${viewport.height}`,
          type: "undersized",
          details: undersized.slice(0, 10),
        });
      }

      const offCenter = controls.filter(
        (item) => item.centerDelta !== null && Math.abs(item.centerDelta) > 2,
      );
      if (offCenter.length) {
        failures.push({
          route,
          viewport: `${viewport.width}x${viewport.height}`,
          type: "off-center",
          details: offCenter.slice(0, 10),
        });
      }
    }
  }

  expect(failures).toEqual([]);
});
