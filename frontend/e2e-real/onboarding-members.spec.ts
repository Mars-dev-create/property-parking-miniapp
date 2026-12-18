import { expect, test, type Browser, type Locator, type Page } from "@playwright/test";

import manifestData from "../../backend/.data/h5-demo-manifest.json";

type H5DemoManifest = {
  invitation_cases: {
    consumed: string;
    expired: string;
    revoked: string;
  };
};

const manifest = manifestData as H5DemoManifest;

async function agreeToPolicies(page: Page) {
  await page.locator("uni-checkbox .uni-checkbox-input").click();
}

async function selectPickerOption(
  page: Page,
  picker: Locator,
  optionLabel: string,
) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({
    width: 844,
    height: Math.max(originalViewport.height, 600),
  });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: optionLabel })
    .click();
  await page.setViewportSize(originalViewport);
}

async function loginPersona(page: Page, label: string) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  await selectPickerOption(
    page,
    page.locator(".development-login uni-picker"),
    label,
  );
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
}

async function logoutFromProfile(page: Page) {
  await page.goto("/#/pages/profile/index");
  await page.locator("uni-button.profile-danger__row").click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(page.getByText("进入工作空间", { exact: true })).toBeVisible();
}

async function createInvitation(
  page: Page,
  options: { maxUses?: string } = {},
): Promise<string> {
  if (options.maxUses) {
    await page.locator("uni-button.invite-settings-toggle").click();
    const settingsPanel = page.locator(".invite-settings-panel");
    await selectPickerOption(
      page,
      settingsPanel.locator(".app-select", { hasText: "最多使用次数" }).locator("uni-picker"),
      `${options.maxUses} 次`,
    );
  }
  const createResponse = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/invites") &&
      response.request().method() === "POST",
  );
  await page.getByText("创建邀请码", { exact: true }).click();
  const response = await createResponse;
  expect(response.status()).toBe(201);
  const payload = (await response.json()) as {
    data: { code: string; max_uses: number };
  };
  await expect(page.locator(".invite-code__value")).toBeVisible();
  await expect(page.locator(".invite-code__value")).toHaveText(payload.data.code);
  if (options.maxUses) {
    expect(payload.data.max_uses).toBe(Number(options.maxUses));
  }
  return payload.data.code;
}

async function joinWithCode(page: Page, code: string) {
  await page
    .locator("uni-button.mode-switch__button")
    .filter({ hasText: "加入物业" })
    .click();
  await page.locator(".app-field", { hasText: "6 位邀请码" }).locator("input").fill(code);
  await page.locator("uni-button.app-button").filter({ hasText: "加入物业" }).click();
}

async function expectInvitationFailure(
  page: Page,
  code: string,
  expectedMessage: string,
) {
  await page.locator(".app-field", { hasText: "6 位邀请码" }).locator("input").fill(code);
  await page.locator("uni-button.app-button").filter({ hasText: "加入物业" }).click();
  await expect(page.locator(".form-error").getByText(expectedMessage, { exact: true })).toBeVisible();
}

async function selectScope(page: Page, communityName: string) {
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: communityName }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
}

async function editMember(
  page: Page,
  options: { role?: string; status?: string; reason: string },
) {
  const memberRow = page.locator(".record-row--member", { hasText: "待邀请成员" });
  await memberRow.getByText("管理", { exact: true }).click();
  const editor = page.locator(".member-editor");
  if (options.role) {
    await selectPickerOption(
      page,
      editor.locator(".app-select", { hasText: "成员角色" }).locator("uni-picker"),
      options.role,
    );
  }
  if (options.status) {
    await selectPickerOption(
      page,
      editor.locator(".app-select", { hasText: "成员状态" }).locator("uni-picker"),
      options.status,
    );
  }
  await editor
    .locator(".app-field", { hasText: "调整原因" })
    .locator("input")
    .fill(options.reason);
  await editor.getByText("保存调整", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(editor).toBeHidden();
}

async function openMemberPage(page: Page) {
  await page.goto("/#/pages/profile/members/index");
  await expect(page.getByText("成员与权限", { exact: true }).first()).toBeVisible();
  // 邀请表单已从页面版块下沉到贴底弹层，先点底部动作条把它展开
  await page.getByTestId("member-invite-open").click();
  await expect(page.getByTestId("member-invite-sheet")).toBeVisible();
}

async function searchAndSelectInvitationGroup(page: Page, query: string, groupName: string) {
  const selector = page.locator(".app-search", { hasText: "邀请加入群组" });
  await selector.locator("input").fill(query);
  const responsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return (
      url.pathname.endsWith("/api/v1/members/group-options") &&
      url.searchParams.get("query") === query &&
      response.request().method() === "GET"
    );
  });
  await selector.getByText("搜索", { exact: true }).click();
  expect((await responsePromise).status()).toBe(200);
  const option = selector.locator(".app-search__result", { hasText: groupName });
  await expect(option).toBeVisible();
  await option.click();
  await expect(option).toHaveClass(/app-search__result--selected/);
}

test("创建物业、邀请加入、调权重登和停用旧会话形成真实闭环", async ({
  page: ownerPage,
  browser,
}) => {
  const tenantName = "澄川物业（H5 真链）";
  const communityName = "澄川雅苑（H5 真链）";

  await loginPersona(ownerPage, "新负责人（未初始化）");
  await expect(ownerPage.getByText("建立你的物业工作空间", { exact: true })).toBeVisible();
  await ownerPage
    .locator(".app-field", { hasText: "物业组织名称" })
    .locator("input")
    .fill(tenantName);
  await ownerPage
    .locator(".app-field", { hasText: "首个小区名称" })
    .locator("input")
    .fill(communityName);
  await ownerPage.getByText("创建工作空间", { exact: true }).click();
  await expect(ownerPage.getByText(communityName, { exact: true }).first()).toBeVisible();

  await openMemberPage(ownerPage);
  const revokedCode = await createInvitation(ownerPage);
  const invitationSection = ownerPage
    .locator(".member-section")
    .filter({ has: ownerPage.getByText("有效邀请码", { exact: true }) });
  await invitationSection.locator(".record-row").first().getByText("撤销", { exact: true }).click();
  const revokeResponse = ownerPage.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/invites/") &&
      response.request().method() === "DELETE",
  );
  await ownerPage.locator(".uni-modal__btn_primary").click();
  expect((await revokeResponse).status()).toBe(200);
  await expect(ownerPage.locator(".uni-modal")).toBeHidden();
  await expect(ownerPage.getByText("当前没有可用邀请码", { exact: true })).toBeVisible();

  const activeCode = await createInvitation(ownerPage, { maxUses: "5" });
  await logoutFromProfile(ownerPage);

  const memberContext = await createMemberContext(browser);
  const memberPage = await memberContext.newPage();
  try {
    await loginPersona(memberPage, "新成员（待邀请）");
    await expect(memberPage.getByText("建立你的物业工作空间", { exact: true })).toBeVisible();
    await joinWithCode(memberPage, revokedCode);
    await expect(memberPage.locator(".form-error").getByText("邀请码已撤销", { exact: true })).toBeVisible();
    await expectInvitationFailure(
      memberPage,
      manifest.invitation_cases.expired,
      "邀请码已过期",
    );
    await expectInvitationFailure(
      memberPage,
      manifest.invitation_cases.consumed,
      "邀请码使用次数已达上限",
    );
    await joinWithCode(memberPage, activeCode);
    await expect(memberPage.getByText(communityName, { exact: true }).first()).toBeVisible();

    await memberPage.goto("/#/pages/onboarding/index");
    await joinWithCode(memberPage, activeCode);
    await expect(memberPage.locator(".form-error").getByText("当前用户已经加入该物业群组", { exact: true })).toBeVisible();
    await memberPage.goto("/#/pages/building/index");
    await expect(memberPage.getByText(communityName, { exact: true }).first()).toBeVisible();

    await loginPersona(ownerPage, "新负责人（未初始化）");
    await selectScope(ownerPage, communityName);
    await openMemberPage(ownerPage);
    await editMember(ownerPage, { role: "会计", reason: "调整为费用岗位" });

    await memberPage.reload();
    await expect(memberPage.getByText("进入工作空间", { exact: true })).toBeVisible();

    await loginPersona(memberPage, "新成员（待邀请）");
    await memberPage.goto("/#/pages/onboarding/scopes/index");
    await expect(
      memberPage.locator(".scope-row", { hasText: communityName }),
    ).toBeVisible();
    await selectScope(memberPage, communityName);

    await editMember(ownerPage, { status: "停用账号", reason: "暂停成员访问" });
    await memberPage.reload();
    await expect(memberPage.getByText("进入工作空间", { exact: true })).toBeVisible();
  } finally {
    await memberContext.close();
  }
});

test("成员邀请设置在小屏和横屏保持可读且无横向溢出", async ({ page }) => {
  const groupRequests: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.endsWith("/api/v1/members/group-options")) {
      groupRequests.push(request.url());
    }
  });
  await loginPersona(page, "负责人（专业版）");
  await selectScope(page, "锦云府（演示）");
  await openMemberPage(page);
  expect(groupRequests.length).toBeGreaterThan(0);
  await searchAndSelectInvitationGroup(page, "锦云府", "锦云府运营团队");
  await page.locator("uni-button.invite-settings-toggle").click();

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    await expect(page.getByText("邀请设置（可选）", { exact: true })).toBeVisible();
    await expect(page.getByText("有效期", { exact: true })).toBeVisible();
    await expect(page.getByText("最多使用次数", { exact: true })).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
    const targets = page
      .locator(".app-search", { hasText: "邀请加入群组" })
      .locator("uni-button, uni-input.app-search__input");
    const sizes = await targets.evaluateAll((nodes) =>
      nodes.map((node) => {
        const rect = node.getBoundingClientRect();
        return { width: rect.width, height: rect.height };
      }),
    );
    expect(sizes.length).toBeGreaterThan(0);
    for (const size of sizes) {
      expect(size.width).toBeGreaterThanOrEqual(44);
      expect(size.height).toBeGreaterThanOrEqual(44);
    }
  }
});

async function createMemberContext(browser: Browser) {
  return browser.newContext({
    baseURL: "http://127.0.0.1:4174",
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
    colorScheme: "light",
    reducedMotion: "reduce",
    viewport: { width: 390, height: 844 },
  });
}
