import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20260905-building-ui-optimization/ui-h5",
);

function evidencePath(fileName: string): string {
  fs.mkdirSync(evidenceDirectory, { recursive: true });
  return path.join(evidenceDirectory, fileName);
}

async function saveEvidence(page: Page, fileName: string, fullPage = true) {
  await page.screenshot({
    path: evidencePath(fileName),
    fullPage,
    animations: "disabled",
  });
}

async function expectNoHorizontalOverflow(page: Page) {
  await expect
    .poll(() =>
      page.evaluate(
        () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
      ),
    )
    .toBe(true);
}

async function waitForTransientFeedback(page: Page) {
  const toast = page.locator(".uni-toast");
  if (await toast.count()) {
    await expect(toast).toBeHidden({ timeout: 4_000 });
  }
}

async function enableDevelopmentPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
  await page.locator("uni-tabbar").getByText("楼栋", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

const ids = {
  building: "11111111-1111-4111-8111-111111111111",
  unit: "22222222-2222-4222-8222-222222222222",
  room: "33333333-3333-4333-8333-333333333333",
  tenant: "44444444-4444-4444-8444-444444444444",
  community: "55555555-5555-4555-8555-555555555555",
};

function createBuildingDetail() {
  return {
    building_id: ids.building,
    tenant_id: ids.tenant,
    community_id: ids.community,
    name: "迎宾 1号楼",
    status: "active",
    version: 1,
    unit_count: 1,
    floor_count: 2,
    room_count: 4,
    generation: {
      version: 2,
      mode: "rules",
      start_floor: 1,
      highest_floor: 2,
      default_rooms_per_floor: 2,
      numbering_style: "floor_dash_sequence",
      skipped_floors: [],
      units: [{ unit_no: 1, name: "1单元" }],
      floor_overrides: [],
    },
    units: [
      {
        unit_id: ids.unit,
        unit_no: 1,
        name: "1单元",
        status: "active",
        room_count: 4,
      },
    ],
  };
}

function createRoomDetail() {
  return {
    room_id: ids.room,
    tenant_id: ids.tenant,
    community_id: ids.community,
    building_id: ids.building,
    building_name: "迎宾 1号楼",
    unit_id: ids.unit,
    unit_no: 1,
    unit_name: "1单元",
    floor_no: 2,
    room_no: "01",
    display_name: "2-01",
    status: "active",
    version: 1,
    area_sqm: null,
    living_status: "unknown",
    room_tags: [],
    usage_purpose: "unknown",
  };
}

test.describe("Phase 1L-C-B 楼栋与户号详情 UI 验收", () => {
  test("活动楼栋名称和真实户号编辑形成完整链路", async ({ page }) => {
    const building = createBuildingDetail();
    const room = createRoomDetail();
    let roomPatchPayload: unknown = null;

    await page.route(/\/api\/v1\/buildings(?:\?.*)?$/, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            items: [
              {
                building_id: building.building_id,
                name: building.name,
                status: building.status,
                unit_count: building.unit_count,
                room_count: building.room_count,
                completeness_status: "incomplete",
                overdue_count: 0,
                version: building.version,
              },
            ],
            total: 1,
          },
          meta: { request_id: "ui-lifecycle-list" },
        }),
      });
    });
    await page.route(
      `http://127.0.0.1:8000/api/v1/buildings/${ids.building}`,
      async (route) => {
        const override = route.request().headers()["x-http-method-override"];
        if (override === "PATCH") {
          const payload = route.request().postDataJSON();
          expect(payload).toEqual({ name: "迎宾主楼", version: 1 });
          building.name = payload.name;
          building.version = 2;
        }
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ data: building, meta: { request_id: "ui-building" } }),
        });
      },
    );
    await page.route(
      new RegExp(`http://127\\.0\\.0\\.1:8000/api/v1/units/${ids.unit}/rooms(?:\\?.*)?$`),
      async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: {
              unit_id: ids.unit,
              unit_no: 1,
              unit_name: "1单元",
              building_id: ids.building,
              items: [
                {
                  room_id: ids.room,
                  floor_no: 2,
                  room_no: room.room_no,
                  display_name: room.display_name,
                  status: room.status,
                  owner_registration_status: "not_registered",
                  billing_year: 2026,
                  billing_status: "not_created",
                  version: room.version,
                },
              ],
              total: 1,
            },
            meta: { request_id: "ui-real-rooms" },
          }),
        });
      },
    );
    await page.route(`http://127.0.0.1:8000/api/v1/rooms/${ids.room}`, async (route) => {
      const override = route.request().headers()["x-http-method-override"];
      if (override === "PATCH") {
        roomPatchPayload = route.request().postDataJSON();
        Object.assign(room, {
          room_no: "01A",
          display_name: "2-01A",
          area_sqm: "98.50",
          room_tags: ["重点关注"],
          version: room.version + 1,
        });
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ data: room, meta: { request_id: "ui-room" } }),
      });
    });
    for (const resource of ["people", "vehicles"]) {
      await page.route(
        `http://127.0.0.1:8000/api/v1/rooms/${ids.room}/${resource}`,
        async (route) => {
          await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({
              data: { room_id: ids.room, items: [], total: 0 },
              meta: { request_id: `ui-room-${resource}-empty` },
            }),
          });
        },
      );
    }

    await page.setViewportSize({ width: 390, height: 844 });
    await enableDevelopmentPreview(page);
    await page.goto(`/#/pages/building-extra/detail/index?building_id=${ids.building}`);
    // 楼栋详情页现在只保留三块工作台入口（户号网格在楼栋首页）
    await expect(page.getByText("物业费批量生成", { exact: true })).toBeVisible();
    await expect(page.getByText("批量抄表", { exact: true })).toBeVisible();
    await expect(page.getByText("表计初始化", { exact: true })).toBeVisible();
    await saveEvidence(page, "01-building-detail-active-mobile-390.png");

    await page.getByText("修改名称", { exact: true }).click();
    await page.getByRole("textbox").fill("迎宾主楼");
    await page.locator(".sticky-actions").getByText("保存", { exact: true }).click();
    await expect(page.getByTestId("building-saved")).toBeVisible();
    // 编辑保存返回上一个子页面（楼栋详情），按钮文案与返回层级随编辑模式
    await page.getByText("返回楼栋详情", { exact: true }).click();
    await expect(page.locator(".uni-page-head__title")).toHaveText("迎宾主楼");
    await waitForTransientFeedback(page);
    await saveEvidence(page, "02-building-name-updated-mobile-390.png");

    // 弹层不再提供进户号详情的入口，直接进入该页
    await page.goto(`/#/pages/building-extra/room/index?room_id=${ids.room}`);
    await page.getByTestId("edit-room-profile").click();
    await expect(page.getByText("保存户号资料", { exact: true })).toBeVisible();
    await saveEvidence(page, "04-room-detail-default-mobile-390.png");

    const textboxes = page.getByRole("textbox");
    await textboxes.nth(0).fill("01A");
    await page.getByRole("spinbutton").fill("98.50");
    await textboxes.nth(1).fill("重点关注");
    await page.getByText("保存户号资料", { exact: true }).click();
    await expect(page.getByText("2-01A", { exact: true }).first()).toBeVisible();
    expect(roomPatchPayload).toEqual({
      version: 1,
      room_no: "01A",
      area_sqm: "98.50",
      living_status: "unknown",
      room_tags: ["重点关注"],
      usage_purpose: "unknown",
    });
    await waitForTransientFeedback(page);
    await page.evaluate(() => window.scrollTo(0, 0));
    await saveEvidence(page, "05-room-detail-saved-mobile-390.png");

    await page.setViewportSize({ width: 320, height: 720 });
    await page.evaluate(() => window.scrollTo(0, 0));
    await expectNoHorizontalOverflow(page);
    await saveEvidence(page, "06-room-detail-small-mobile-320.png");

    await page.setViewportSize({ width: 844, height: 390 });
    await page.evaluate(() => window.scrollTo(0, 0));
    await expectNoHorizontalOverflow(page);
    await saveEvidence(page, "07-room-detail-landscape-844x390.png", false);
  });

  test("户号无权限状态明确可辨", async ({ page }) => {
    await page.route(/\/api\/v1\/buildings(?:\?.*)?$/, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ data: { items: [], total: 0 }, meta: { request_id: "ui-empty" } }),
      });
    });
    await page.route(`http://127.0.0.1:8000/api/v1/rooms/${ids.room}`, async (route) => {
      await route.fulfill({
        status: 403,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "PERMISSION_DENIED",
            message: "当前角色没有楼栋操作权限",
            request_id: "ui-room-permission",
            details: {},
          },
        }),
      });
    });

    await page.setViewportSize({ width: 390, height: 844 });
    await enableDevelopmentPreview(page);
    await page.evaluate((roomId) => {
      window.location.hash = `#/pages/building-extra/room/index?room_id=${roomId}`;
    }, ids.room);
    await expect(page.getByText("无权查看户号详情", { exact: true })).toBeVisible();
    await saveEvidence(page, "08-room-detail-no-permission-mobile-390.png");
  });
});
