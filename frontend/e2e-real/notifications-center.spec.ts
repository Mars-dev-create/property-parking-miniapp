import { expect, test, type Locator, type Page } from "@playwright/test";

const apiPrefix = "http://127.0.0.1:8000/api/v1";
const roomId = "aea079cd-6c3c-518c-85dd-13533eb3bb15";

type RequestHeaders = {
  authorization: string;
  tenant: string;
  community: string;
};

async function selectPickerOption(page: Page, picker: Locator, optionLabel: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: new RegExp(`^${optionLabel}$`) })
    .click();
  await page.setViewportSize(originalViewport);
}

async function loginAs(
  page: Page,
  persona: string,
  community: string,
): Promise<RequestHeaders> {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  if (persona !== "负责人（专业版）") {
    await selectPickerOption(page, page.locator(".development-login uni-picker"), persona);
  }
  await page.locator("uni-checkbox .uni-checkbox-input").click();
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: community }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();

  const nextRequest = page.waitForRequest(
    (request) =>
      request.url().startsWith(apiPrefix) && Boolean(request.headers()["authorization"]),
  );
  await page.reload();
  const headers = (await nextRequest).headers();
  return {
    authorization: headers["authorization"] ?? "",
    tenant: headers["x-tenant-id"] ?? "",
    community: headers["x-community-id"] ?? "",
  };
}

function apiHeaders(headers: RequestHeaders) {
  return {
    Authorization: headers.authorization,
    "X-Tenant-ID": headers.tenant,
    "X-Community-ID": headers.community,
  };
}

async function createPaymentNotification(
  page: Page,
  headers: RequestHeaders,
  billingYear: number,
): Promise<string> {
  const generated = await page.request.post(
    `${apiPrefix}/billing/property-bills/actions/generate`,
    {
      headers: { ...apiHeaders(headers), "Idempotency-Key": crypto.randomUUID() },
      data: {
        billing_year: billingYear,
        pricing_method: "fixed",
        fixed_amount: "880.00",
        discount_amount: "0.00",
        due_date: `${billingYear}-12-31`,
        room_id: roomId,
      },
    },
  );
  expect(generated.status()).toBe(201);
  const bill = (await generated.json()).data.items[0] as {
    bill_id: string;
    version: number;
  };

  const issued = await page.request.post(`${apiPrefix}/bills/${bill.bill_id}/actions/issue`, {
    headers: { ...apiHeaders(headers), "Idempotency-Key": crypto.randomUUID() },
    data: { version: bill.version },
  });
  expect(issued.status()).toBe(200);
  return bill.bill_id;
}

async function waitForUnread(page: Page, headers: RequestHeaders, expected: number) {
  await expect
    .poll(
      async () => {
        const response = await page.request.get(`${apiPrefix}/notifications/unread-count`, {
          headers: apiHeaders(headers),
        });
        return (await response.json()).data.count as number;
      },
      { timeout: 15_000 },
    )
    .toBe(expected);
}

test("真实账单事件投影为消息并完成未读、隔离和幂等已读", async ({ browser, page }) => {
  const ownerHeaders = await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await page.request.post(`${apiPrefix}/notifications/read-all`, {
    headers: apiHeaders(ownerHeaders),
  });
  const billId = await createPaymentNotification(page, ownerHeaders, 2090);
  await waitForUnread(page, ownerHeaders, 1);

  await page.goto("/#/pages/profile/index");
  await expect(page.getByTestId("profile-action-notifications")).toContainText("1 条未读");
  await page.getByTestId("profile-action-notifications").click();
  await expect(page.getByText("消息通知", { exact: true }).first()).toBeVisible();
  const message = page.locator(".notification-row", { hasText: "物业费账单已发布" });
  await expect(message).toContainText("未读");
  await expect(message).toContainText("缴费提醒");

  const readResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/notifications/") &&
      response.url().endsWith("/read") &&
      response.request().method() === "POST",
  );
  await message.click();
  expect((await readResponse).status()).toBe(200);

  const feed = await page.request.get(`${apiPrefix}/notifications`, {
    headers: apiHeaders(ownerHeaders),
  });
  const projected = (await feed.json()).data.items.find(
    (item: { business_id: string }) => item.business_id === billId,
  ) as { notification_id: string; is_read: boolean };
  expect(projected.is_read).toBe(true);
  const replay = await page.request.post(
    `${apiPrefix}/notifications/${projected.notification_id}/read`,
    { headers: apiHeaders(ownerHeaders) },
  );
  expect(replay.status()).toBe(200);
  expect((await replay.json()).data.idempotent_replay).toBe(true);

  const accountantContext = await browser.newContext();
  const accountantPage = await accountantContext.newPage();
  try {
    const accountantHeaders = await loginAs(accountantPage, "会计", "锦云府（演示）");
    const accountantFeed = await accountantPage.request.get(`${apiPrefix}/notifications`, {
      headers: apiHeaders(accountantHeaders),
    });
    expect(
      (await accountantFeed.json()).data.items.some(
        (item: { business_id: string }) => item.business_id === billId,
      ),
    ).toBe(false);
    const crossRead = await accountantPage.request.post(
      `${apiPrefix}/notifications/${projected.notification_id}/read`,
      { headers: apiHeaders(accountantHeaders) },
    );
    expect(crossRead.status()).toBe(404);
  } finally {
    await accountantContext.close();
  }
});

test("全部已读、筛选和多视口布局稳定", async ({ page }) => {
  const headers = await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await page.request.post(`${apiPrefix}/notifications/read-all`, {
    headers: apiHeaders(headers),
  });
  await createPaymentNotification(page, headers, 2091);
  await waitForUnread(page, headers, 1);
  await page.goto("/#/pages/profile/notifications/index");
  await expect(
    page.locator(".notification-row--unread", { hasText: "物业费账单已发布" }),
  ).toBeVisible();

  const systemFeed = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/notifications?") &&
      response.url().includes("type=system") &&
      response.request().method() === "GET",
  );
  await page.getByTestId("notifications-filter-system").click();
  const systemPayload = (await (await systemFeed).json()) as {
    data: { items: Array<{ notification_type: string }> };
  };
  const systemRows = page.locator(".notification-row");
  if (systemPayload.data.items.length > 0) {
    await expect(systemRows).toHaveCount(systemPayload.data.items.length);
    for (const item of systemPayload.data.items) {
      expect(item.notification_type).toBe("system");
    }
    for (const row of await systemRows.all()) {
      await expect(row).toContainText("系统");
    }
  } else {
    await expect(page.getByText("暂无消息", { exact: true })).toBeVisible();
  }
  await expect(page.locator(".notification-row", { hasText: "物业费账单已发布" }))
    .toHaveCount(0);
  await page.getByTestId("notifications-filter-payment").click();
  await expect(
    page.locator(".notification-row--unread", { hasText: "物业费账单已发布" }),
  ).toBeVisible();
  await page.getByTestId("notifications-read-all").click();
  await expect(page.getByText(/已将 1 条消息标记为已读/)).toBeVisible();

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    const audit = await page.evaluate(() => {
      const overflow =
        document.documentElement.scrollWidth > document.documentElement.clientWidth + 1;
      const small = [...document.querySelectorAll<HTMLElement>("button")]
        .filter((element) => {
          const style = getComputedStyle(element);
          const rect = element.getBoundingClientRect();
          return style.display !== "none" && rect.width > 0 && rect.height > 0;
        })
        .filter((element) => element.getBoundingClientRect().height < 44)
        .map((element) => ({
          text: element.innerText.slice(0, 24),
          height: element.getBoundingClientRect().height,
        }));
      return { overflow, small };
    });
    expect(audit.overflow).toBe(false);
    expect(audit.small).toEqual([]);
  }
});
