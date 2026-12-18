import {
  allByClass,
  byClass,
  byState,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

async function settleOrSkip(ctx, page, path, label) {
  if (!ctx.pathIs(page, path)) {
    ctx.skip(`${label}被重定向到 ${page?.path ?? "未知页面"}`);
  }
  await waitForSettled(page).catch(() => {});
  if (await byState(page, "no-permission")) {
    ctx.skip(`${label}当前账号无权限`);
  }
  ctx.assert(!(await byState(page, "error")), `${label}加载失败`);
}

export default {
  id: "parking-detail",
  title: "车位详情、主体与收费页面只读检查",
  async run(ctx) {
    const space = ctx.sample.space;
    if (!space) {
      ctx.skip("当前小区没有车位样本");
    }

    const detail = await ctx.reLaunchAny(
      `/pages/parking-extra/detail/index?id=${encodeURIComponent(space.space_id)}`,
    );
    await settleOrSkip(
      ctx,
      detail,
      "/pages/parking-extra/detail/index",
      "车位详情",
    );
    const heroNo = await byClass(detail, "asset-hero-no");
    ctx.assert(
      heroNo && (await elementText(heroNo)).trim().length > 0,
      "车位详情缺少车位号",
    );
    const facts = await allByClass(detail, "space-fact");
    ctx.assert(facts.length >= 6, `车位基础字段不足：${facts.length}`);
    await ctx.screenshot("parking-detail");

    const subjects = await ctx.reLaunchAny(
      `/pages/parking-extra/subjects/index?id=${encodeURIComponent(space.space_id)}`,
    );
    await settleOrSkip(
      ctx,
      subjects,
      "/pages/parking-extra/subjects/index",
      "车位主体",
    );
    ctx.assert(
      Boolean(await byClass(subjects, "parking-relation__title")),
      "车位主体页缺少主体区",
    );
    ctx.assert(
      !(await byClass(subjects, "parking-subject-operation-sheet")),
      "只读打开主体页时不应自动弹出编辑表单",
    );
    await ctx.screenshot("parking-subjects");

    const operations = await ctx.reLaunchAny(
      `/pages/parking-extra/operations/index?id=${encodeURIComponent(
        space.space_id,
      )}`,
    );
    await settleOrSkip(
      ctx,
      operations,
      "/pages/parking-extra/operations/index",
      "车位收费与预留",
    );
    const pageTitle = await byClass(operations, "page-title");
    ctx.assert(
      pageTitle && (await elementText(pageTitle)).trim().length > 0,
      "收费页缺少车位号",
    );
    const sectionTitles = (
      await Promise.all(
        (await allByClass(operations, "section-title")).map(elementText),
      )
    ).map((text) => text.trim());
    ctx.assert(
      sectionTitles.includes("车位预留") && sectionTitles.includes("车位费账单"),
      `收费页分区缺失：${sectionTitles.join(",")}`,
    );
    ctx.note("车位详情、主体、收费与预留页均只读加载正常");
    await ctx.screenshot("parking-operations");
  },
};
