import {
  byState,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

const CASES = [
  {
    label: "商铺费",
    url: "/pages/shop-extra/fee/index",
    path: "/pages/shop-extra/fee/index",
    keyword: "缺少商铺编号",
  },
  {
    label: "商铺水电",
    url: "/pages/shop-extra/utility/index",
    path: "/pages/shop-extra/utility/index",
    keyword: "缺少商铺编号",
  },
  {
    label: "业主信息",
    url: "/pages/building-extra/room-owner/index",
    path: "/pages/building-extra/room-owner/index",
    keyword: "缺少户号编号",
  },
  {
    label: "租户信息",
    url: "/pages/building-extra/room-tenant/index",
    path: "/pages/building-extra/room-tenant/index",
    keyword: "缺少户号编号",
  },
  {
    label: "住户与居住详情",
    url: "/pages/building-extra/room-resident/index",
    path: "/pages/building-extra/room-resident/index",
    keyword: "缺少户号编号",
  },
  {
    label: "户号物业费",
    url: "/pages/building-extra/room-fee/index",
    path: "/pages/building-extra/room-fee/index",
    keyword: "缺少户号编号",
  },
  {
    label: "户号水电费",
    url: "/pages/building-extra/room-utility/index",
    path: "/pages/building-extra/room-utility/index",
    keyword: "缺少户号编号",
  },
];

export default {
  id: "missing-params",
  title: "商铺与户号子页缺参时的错误态",
  async run(ctx) {
    let checked = 0;
    for (const item of CASES) {
      const page = await ctx.reLaunchAny(item.url);
      if (!ctx.pathIs(page, item.path)) {
        ctx.note(`${item.label}被重定向到 ${page?.path ?? "未知页面"}`);
        continue;
      }
      await waitForSettled(page).catch(() => {});
      const error = await byState(page, "error");
      if (!error) {
        const loading = await byState(page, "loading");
        ctx.assert(
          false,
          `${item.label}缺参时没有错误态${loading ? "，仍停在加载态" : ""}`,
        );
      }
      const text = (await elementText(error)).trim();
      ctx.assert(
        text.includes(item.keyword),
        `${item.label}错误文案异常：${text}`,
      );
      checked += 1;
    }
    ctx.assert(checked > 0, "没有任何缺参页面可验证");
    ctx.note(`${checked} 个缺参页面均进入错误态，没有卡在加载中`);
    await ctx.screenshot("missing-params");
  },
};
