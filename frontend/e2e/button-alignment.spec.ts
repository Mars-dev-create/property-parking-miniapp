import { expect, test, type Locator, type Page } from "@playwright/test";

async function openRoute(page: Page, route: string, expectedText: string) {
  await page.goto("/#/pages/auth/login/index");
  await page.waitForLoadState("networkidle");
  const previewButton = page.getByText("进入功能预览", { exact: true });
  if (await previewButton.isVisible()) {
    await previewButton.click();
    await expect(page.getByTestId("community-workbench")).toBeVisible();
  }
  await page.evaluate((nextRoute) => {
    window.location.hash = `#/${nextRoute}`;
  }, route);
  await expect(
    page.locator("uni-page-body").getByText(expectedText, { exact: true }).first(),
  ).toBeVisible();
}

async function elementCenterDelta(container: Locator, child: Locator): Promise<number> {
  const [containerBox, childBox] = await Promise.all([
    container.boundingBox(),
    child.boundingBox(),
  ]);
  if (!containerBox || !childBox) throw new Error("elements must be visible");
  return childBox.y + childBox.height / 2 - (containerBox.y + containerBox.height / 2);
}

async function directTextCenterDelta(button: Locator): Promise<number> {
  return button.evaluate((element) => {
    const textNode = [...element.childNodes].find(
      (node) => node.nodeType === Node.TEXT_NODE && node.textContent?.trim(),
    );
    if (!textNode) throw new Error("button does not contain a direct text node");
    const range = document.createRange();
    range.selectNodeContents(textNode);
    const buttonRect = element.getBoundingClientRect();
    const textRect = range.getBoundingClientRect();
    return textRect.y + textRect.height / 2 - (buttonRect.y + buttonRect.height / 2);
  });
}

test.describe("跨端按钮文字基线", () => {
  test.use({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 1,
    isMobile: true,
    hasTouch: true,
  });

  test("我的菜单标题在完整触控行内保持垂直居中", async ({ page }) => {
    await openRoute(page, "pages/profile/index", "账户管理");

    const profileRow = page.getByTestId("profile-action-members");
    const profileTitle = profileRow.locator(".profile-menu__title");
    await expect(profileRow).toHaveCSS("display", "flex");
    await expect(profileRow).toHaveCSS("align-items", "center");
    const box = await profileRow.boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(52);
    const delta = await elementCenterDelta(profileRow, profileTitle);
    expect(Math.abs(delta)).toBeLessThanOrEqual(2);
  });

  test("原生分段按钮继承统一排版且保留触控高度", async ({ page }) => {
    await openRoute(page, "pages/onboarding/index", "建立你的物业工作空间");

    const createMode = page.getByText("创建物业", { exact: true });
    await expect(createMode).toHaveCSS("display", "flex");
    await expect(createMode).toHaveCSS("align-items", "center");
    await expect(createMode).toHaveCSS("justify-content", "center");
    const lineHeight = await createMode.evaluate((element) =>
      Number.parseFloat(getComputedStyle(element).lineHeight),
    );
    expect(lineHeight).toBeLessThan(20);

    const box = await createMode.boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
    const delta = await directTextCenterDelta(createMode);
    expect(Math.abs(delta)).toBeLessThanOrEqual(2);
  });

  test("手机端 AppButton 高度统一为 44-48px", async ({ page }) => {
    await openRoute(page, "pages/onboarding/index", "建立你的物业工作空间");

    const primaryButton = page.locator("uni-button.app-button--primary").first();
    await expect(primaryButton).toBeVisible();
    const box = await primaryButton.boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
    expect(box?.height ?? 0).toBeLessThanOrEqual(48);
  });
});
