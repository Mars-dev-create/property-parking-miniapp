import { expect, test, type Locator, type Page, type Response } from "@playwright/test";

const apiPrefix = "http://127.0.0.1:8000/api/v1";

type CommunityListItem = {
  community_id: string;
  name: string;
  version: number;
};

type CommunityListPayload = {
  data: {
    items: CommunityListItem[];
  };
};

async function loginOwner(page: Page): Promise<Response> {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  await page.locator("uni-checkbox .uni-checkbox-input").click();
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  const communitiesResponse = page.waitForResponse(
    (response) =>
      response.url() === `${apiPrefix}/communities` &&
      response.request().method() === "GET",
  );
  await page.locator(".scope-row", { hasText: "锦云府（演示）" }).click();
  const response = await communitiesResponse;
  expect(response.status()).toBe(200);
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
  return response;
}

async function fillField(container: Locator, label: string, value: string) {
  await container.locator(".app-field", { hasText: label }).locator("input").fill(value);
}

async function runtimeApiHeaders(response: Response): Promise<Record<string, string>> {
  const headers = await response.request().allHeaders();
  expect(headers.authorization).toBeTruthy();
  return {
    Authorization: headers.authorization ?? "",
    "X-Tenant-ID": headers["x-tenant-id"] ?? "",
    "X-Community-ID": headers["x-community-id"] ?? "",
  };
}

test("负责人完成小区新增、编辑、切换、停用、删除与业务数据保护", async ({ page }) => {
  test.setTimeout(120_000);
  const initialResponse = await loginOwner(page);
  const initialPayload = (await initialResponse.json()) as CommunityListPayload;
  const protectedCommunity = initialPayload.data.items.find(
    (item) => item.name === "锦云府（演示）",
  );
  if (!protectedCommunity) throw new Error("确定性演示数据缺少锦云府");

  const workbench = page.getByTestId("community-workbench");
  await expect(workbench).toContainText("宏景物业服务（演示）");
  await expect(workbench).toContainText("锦云府（演示）");
  await expect(workbench).toContainText("2 个可用小区");

  const uniqueSuffix = Date.now().toString().slice(-8);
  const createdName = `晨光园${uniqueSuffix}`;
  const editedName = `晨光园南区${uniqueSuffix}`;

  await page.getByTestId("open-community-menu").click();
      await page.getByTestId("open-community-create").click();
  let editor = page.getByTestId("community-editor");
  await expect(editor).toContainText("名称是唯一必填项");
  await fillField(editor, "小区名称", createdName);
  await editor.locator(".community-advanced-toggle").click();
  await fillField(editor, "城市代码", "110105");
  await fillField(editor, "详细地址", "北京市朝阳区演示路 8 号");

  const createResponse = page.waitForResponse(
    (response) =>
      response.url() === `${apiPrefix}/communities` &&
      response.request().method() === "POST",
  );
  await page.getByTestId("submit-community").click();
  const createdResponse = await createResponse;
  expect(createdResponse.status()).toBe(201);
  const createdCommunity = (await createdResponse.json()).data as CommunityListItem;
  await expect(editor).toBeHidden();
  await expect(workbench).toContainText(createdName);
  await expect(workbench).toContainText("3 个可用小区");

  await page.getByTestId("open-community-menu").click();
      await page.getByTestId("open-community-manager").click();
  let manager = page.getByTestId("community-manager");
  let createdRow = page.getByTestId(`community-row-${createdCommunity.community_id}`);
  await expect(createdRow).toContainText(createdName);
  await expect(createdRow).toContainText("0 栋 · 0 户 · 0 商铺 · 0 个车位台账");

  const detailResponse = page.waitForResponse(
    (response) =>
      response.url() === `${apiPrefix}/communities/${createdCommunity.community_id}` &&
      response.request().method() === "GET",
  );
  await createdRow.getByText("编辑", { exact: true }).click();
  expect((await detailResponse).status()).toBe(200);
  editor = page.getByTestId("community-editor");
  await fillField(editor, "小区名称", editedName);
  await fillField(editor, "城市代码", "110106");
  await fillField(editor, "详细地址", "北京市朝阳区演示路 10 号");
  await fillField(editor, "修改原因", "补充南区名称和地址");
  const updateResponse = page.waitForResponse(
    (response) =>
      response.url() === `${apiPrefix}/communities/${createdCommunity.community_id}` &&
      response.request().method() === "POST" &&
      response.request().headers()["x-http-method-override"] === "PATCH",
  );
  await page.getByTestId("submit-community").click();
  expect((await updateResponse).status()).toBe(200);
  await expect(page.getByTestId("community-manager")).toBeVisible();
  await expect(createdRow).toContainText(editedName);
  await page.goBack();
  await expect(workbench).toContainText(editedName);

  const switchResponse = page.waitForResponse(
    (response) =>
      response.url() === `${apiPrefix}/auth/session/scope` &&
      response.request().method() === "POST",
  );
  await workbench.getByLabel("切换小区").click();
  await workbench.locator(".community-dropdown__option", { hasText: "锦云府（演示）" }).click();
  expect((await switchResponse).status()).toBe(200);
  await expect(workbench.locator(".community-dropdown__name")).toContainText("锦云府（演示）");

  await page.getByTestId("open-community-menu").click();
      await page.getByTestId("open-community-manager").click();
  manager = page.getByTestId("community-manager");
  createdRow = page.getByTestId(`community-row-${createdCommunity.community_id}`);
  await createdRow.getByText("停用", { exact: true }).click();
  let risk = manager.locator(".community-risk");
  await fillField(risk, "操作原因", "暂停空小区业务验收");
  const deactivateResponse = page.waitForResponse(
    (response) =>
      response.url() ===
        `${apiPrefix}/communities/${createdCommunity.community_id}/actions/deactivate` &&
      response.request().method() === "POST",
  );
  await page.getByTestId("confirm-community-risk").click();
  expect((await deactivateResponse).status()).toBe(200);
  await expect(createdRow).toContainText("停用");
  await expect(createdRow.getByText("删除", { exact: true })).toBeVisible();

  await createdRow.getByText("删除", { exact: true }).click();
  risk = manager.locator(".community-risk");
  await fillField(risk, "操作原因", "删除空小区验收数据");
  const deleteResponse = page.waitForResponse(
    (response) =>
      response.url() === `${apiPrefix}/communities/${createdCommunity.community_id}` &&
      response.request().method() === "DELETE",
  );
  await page.getByTestId("confirm-community-risk").click();
  expect((await deleteResponse).status()).toBe(200);
  await expect(createdRow).toHaveCount(0);
  await page.goBack();
  await expect(workbench).toContainText("2 个可用小区");

  const protectedRow = manager.locator(".community-management-row", {
    hasText: "锦云府（演示）",
  });
  await expect(protectedRow).toContainText("已有楼栋、户号、商铺或车位业务数据");
  await expect(protectedRow.getByText("删除", { exact: true })).toHaveCount(0);

  const protectedDelete = await page.request.delete(
    `${apiPrefix}/communities/${protectedCommunity.community_id}`,
    {
      headers: {
        ...(await runtimeApiHeaders(initialResponse)),
        "Idempotency-Key": crypto.randomUUID(),
      },
      data: {
        expected_version: protectedCommunity.version,
        reason: "验证业务数据删除保护",
      },
    },
  );
  expect(protectedDelete.status()).toBe(409);
  const protectedPayload = await protectedDelete.json();
  expect(protectedPayload.error.code).toBe("STATE_CONFLICT");

  await page.setViewportSize({ width: 390, height: 844 });
  const mobileAudit = await page.evaluate(() => {
    const overflow =
      document.documentElement.scrollWidth > document.documentElement.clientWidth + 1;
    const smallTargets = [...document.querySelectorAll<HTMLElement>(
      ".community-workbench button, .community-workbench uni-button, .community-panel button, .community-panel uni-button",
    )]
      .filter((element) => {
        const rect = element.getBoundingClientRect();
        const style = getComputedStyle(element);
        return style.display !== "none" && rect.width > 0 && rect.height > 0;
      })
      .filter((element) => {
        const rect = element.getBoundingClientRect();
        return rect.width < 44 || rect.height < 44;
      })
      .map((element) => ({
        text: element.innerText.slice(0, 24),
        width: element.getBoundingClientRect().width,
        height: element.getBoundingClientRect().height,
      }));
    return { overflow, smallTargets };
  });
  expect(mobileAudit.overflow).toBe(false);
  expect(mobileAudit.smallTargets).toEqual([]);
});
