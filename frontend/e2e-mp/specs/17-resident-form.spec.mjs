import {
  allByClass,
  byClass,
  byState,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

export default {
  id: "resident-form",
  title: "住户与居住详情：页签、添加入口与居住人数校验",
  async run(ctx) {
    if (!ctx.sample.room) {
      ctx.skip("当前小区没有户号样本");
    }
    const url = `/pages/building-extra/room-resident/index?room_id=${encodeURIComponent(
      ctx.sample.room.room_id,
    )}`;
    const page = await ctx.reLaunchAny(url);
    if (!ctx.pathIs(page, "/pages/building-extra/room-resident/index")) {
      ctx.skip(`住户页被重定向到 ${page?.path ?? "未知页面"}`);
    }
    await waitForSettled(page).catch(() => {});
    if (await byState(page, "no-permission")) {
      ctx.skip("当前账号没有楼栋写权限");
    }
    ctx.assert(!(await byState(page, "error")), "住户与居住详情加载失败");

    const identityOptions = await allByClass(page, "identity-option");
    ctx.assert(
      identityOptions.length >= 3,
      `住户身份页签不足：${identityOptions.length}`,
    );

    let switched = false;
    for (const option of identityOptions) {
      if ((await elementText(option)).includes("租户")) {
        await option.tap();
        switched = true;
        break;
      }
    }
    ctx.assert(switched, "没有找到租户身份页签");
    await ctx.sleep(500);
    const activeIdentity = await byClass(page, "identity-option--active");
    ctx.assert(
      activeIdentity && (await elementText(activeIdentity)).includes("租户"),
      "租户页签没有切换成功",
    );
    const addButtons = await allByClass(page, "add-person");
    const addLabels = await Promise.all(addButtons.map(elementText));
    ctx.assert(
      addLabels.some((label) => label.includes("添加租户")),
      "切到租户页签后没有添加租户入口",
    );

    const residentCount = await byClass(page, "field-input");
    ctx.assert(residentCount, "找不到居住人数输入框");
    await residentCount.input("100");

    await ctx.mp.mockWxMethod("showModal", function (options) {
      const app = getApp();
      app.__residentModal = options;
      return { confirm: true, cancel: false };
    });

    const save = await byClass(page, "bottom-button--save");
    ctx.assert(save, "找不到住户保存按钮");
    await save.tap();
    const modal = await ctx
      .waitFor(
        () =>
          ctx.mp.evaluate(function () {
            return getApp().__residentModal ?? null;
          }),
        { timeout: 6_000, interval: 300, label: "居住人数错误弹窗" },
      )
      .catch(() => null);
    ctx.assert(Boolean(modal), "居住人数 100 时没有弹出提示");
    ctx.assert(
      String(modal.content ?? "").includes("居住人数应为 0–99 的整数"),
      `居住人数错误文案异常：${modal.content ?? ""}`,
    );
    await ctx.mp
      .evaluate(function () {
        getApp().__residentModal = null;
        return true;
      })
      .catch(() => {});
    await ctx.mp.restoreWxMethod("showModal").catch(() => {});

    ctx.note("住户身份页签、添加租户入口、居住人数 0–99 校验通过；未保存");
    await ctx.screenshot("resident-form-validation");
  },
};
