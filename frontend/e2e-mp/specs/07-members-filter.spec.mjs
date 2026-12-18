import {
  byClass,
  byTestId,
  waitForSettled,
} from "../helpers.mjs";

export default {
  id: "member-filter",
  title: "成员群组筛选在搜索与返回后保持",
  async run(ctx) {
    const group = ctx.sample.group;
    if (!group) {
      ctx.skip("当前账号没有可用于成员筛选的群组样本");
    }

    const url = `/pages/profile/members/index?group_id=${encodeURIComponent(
      group.group_id,
    )}`;
    const page = await ctx.reLaunchAny(url);
    if (!ctx.pathIs(page, "/pages/profile/members/index")) {
      ctx.skip(`成员页被重定向到 ${page?.path ?? "未知页面"}`);
    }
    await waitForSettled(page).catch(() => {});

    const banner = await byTestId(page, "member-group-filter");
    if (!banner) {
      ctx.skip("当前账号无权查看该群组成员");
    }
    ctx.assert(
      (await banner.text()).includes(group.name),
      `群组筛选条没有显示「${group.name}」`,
    );

    const search = await byClass(page, "member-search__input");
    ctx.assert(search, "成员页缺少搜索框");
    await search.input("a");
    await ctx.sleep(1_200);
    ctx.assert(
      Boolean(await byTestId(page, "member-group-filter")),
      "搜索成员后群组筛选条消失",
    );
    ctx.assert(
      Boolean(await byTestId(page, "member-list")),
      "搜索成员后列表容器消失",
    );
    await ctx.screenshot("member-filter-search");

    await search.input("");
    await ctx.sleep(600);
    await ctx.mp.navigateTo("/pages/auth/privacy/index");
    await ctx.sleep(800);
    await ctx.mp.navigateBack();
    const back = await ctx.waitForPage("/pages/profile/members/index", {
      timeout: 12_000,
    });
    await waitForSettled(back).catch(() => {});
    ctx.assert(
      Boolean(await byTestId(back, "member-group-filter")),
      "从其他页面返回成员页后群组筛选丢失",
    );
    ctx.note(`群组「${group.name}」筛选在搜索与 onShow 后保持`);
    await ctx.screenshot("member-filter-return");
  },
};
