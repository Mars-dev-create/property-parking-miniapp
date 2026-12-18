import {
  allByClass,
  byState,
  byTestId,
  elementText,
  tapButtonByText,
  waitForSettled,
} from "../helpers.mjs";

async function lastFieldError(page) {
  const errors = await allByClass(page, "app-field__message--error");
  if (!errors.length) return "";
  return (await elementText(errors[errors.length - 1])).trim();
}

async function submitAndExpect(ctx, page, expected) {
  ctx.assert(
    await tapButtonByText(page, "预览并保存"),
    "找不到「预览并保存」按钮",
  );
  await ctx.sleep(400);
  const error = await lastFieldError(page);
  ctx.assert(error.includes(expected), `期望「${expected}」，实际「${error}」`);
  return error;
}

export default {
  id: "building-form",
  title: "楼栋创建表单必填与结构校验",
  async run(ctx) {
    const page = await ctx.reLaunch("/pages/building-extra/create/index");
    await waitForSettled(page).catch(() => {});
    if (await byState(page, "no-permission")) {
      ctx.skip("当前账号没有楼栋写权限");
    }
    ctx.assert(!(await byState(page, "error")), "楼栋创建页加载失败");

    for (const testId of [
      "building-name",
      "building-unit-count",
      "building-start-floor",
      "building-highest-floor",
      "building-rooms-per-floor",
    ]) {
      ctx.assert(Boolean(await byTestId(page, testId)), `缺少字段 ${testId}`);
    }

    const name = await byTestId(page, "building-name");
    const units = await byTestId(page, "building-unit-count");
    const start = await byTestId(page, "building-start-floor");
    const highest = await byTestId(page, "building-highest-floor");
    const rooms = await byTestId(page, "building-rooms-per-floor");
    const refuge = await byTestId(page, "building-refuge-floors");
    const skipped = await byTestId(page, "building-skipped-floors");
    const excluded = await byTestId(page, "building-excluded-rooms");

    // 草稿可能来自上一次运行，先归零，保证用例可重复。
    await name.input("");
    await units.input("1");
    await start.input("");
    await highest.input("");
    await rooms.input("");
    if (refuge) await refuge.input("");
    if (skipped) await skipped.input("");
    if (excluded) await excluded.input("");

    await submitAndExpect(ctx, page, "请输入楼栋名称");

    await name.input("自动化校验楼栋");
    await units.input("0");
    await submitAndExpect(ctx, page, "单元数应在 1–99 之间");

    await units.input("1");
    await start.input("abc");
    await submitAndExpect(ctx, page, "起始楼层请输入 -20–200 的楼层");

    await start.input("1");
    await highest.input("0");
    await submitAndExpect(ctx, page, "最高楼层请输入 -20–200 的楼层");

    await highest.input("1");
    await rooms.input("0");
    await submitAndExpect(ctx, page, "默认每层户数应在 1–50 之间");

    await rooms.input("1");
    await refuge.input("5");
    await submitAndExpect(ctx, page, "避难层必须位于楼栋起止楼层范围内");

    ctx.note("楼栋名称/单元数/楼层/每层户数/避难层校验均已拦截");
    await ctx.screenshot("building-form-validation");
  },
};
