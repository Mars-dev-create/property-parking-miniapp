import {
  byClass,
  byTestId,
  elementText,
  tapTestId,
  waitForSettled,
} from "../helpers.mjs";

export default {
  id: "room-fee",
  title: "户号物业费全年预览、空值与零值拦截",
  async run(ctx) {
    const room = ctx.sample.room;
    if (!room) {
      ctx.skip("当前小区没有户号样本");
    }
    const url = `/pages/building-extra/room-fee/index?room_id=${encodeURIComponent(
      room.room_id,
    )}`;
    const page = await ctx.reLaunchAny(url);
    if (!ctx.pathIs(page, "/pages/building-extra/room-fee/index")) {
      ctx.skip(`物业费页被重定向到 ${page?.path ?? "未知页面"}`);
    }
    await waitForSettled(page).catch(() => {});
    if (await byTestId(page, "app-state-error")) {
      ctx.assert(false, "户号物业费页面加载失败");
    }

    const createYear = await byTestId(page, "room-fee-create-year");
    const createMonth = await byTestId(page, "room-fee-create");
    const opener = createYear ?? createMonth;
    if (!opener) {
      ctx.skip("当前户号没有可用的生成账单入口");
    }
    await opener.tap();
    await ctx.waitFor(() => byTestId(page, "room-fee-operation"), {
      timeout: 10_000,
      label: "物业费生成表单",
    });

    const amount = await byTestId(page, "room-fee-amount");
    ctx.assert(amount, "生成表单缺少每月金额输入框");
    const preview = await byTestId(page, "room-fee-year-preview");
    const submit = await byTestId(page, "room-fee-submit");
    ctx.assert(submit, "生成表单缺少提交按钮");

    if (preview) {
      const initial = (await elementText(preview)).trim();
      ctx.assert(
        initial.includes("填写每月金额后显示全年合计"),
        `空金额预览文案异常：${initial}`,
      );
    }

    await tapTestId(page, "room-fee-submit");
    const emptyError = await ctx.waitFor(
      () => byClass(page, "app-notice--error"),
      { timeout: 6_000, label: "空金额错误提示" },
    );
    const emptyText = (await elementText(emptyError)).trim();
    ctx.assert(
      emptyText.includes("必须大于 0"),
      `空金额没有提示必须大于 0：${emptyText}`,
    );

    await amount.input("100");
    await ctx.sleep(500);
    if (preview) {
      const previewText = (await elementText(preview)).trim();
      ctx.assert(
        previewText.includes("每月 ¥100.00 × 12 个月 = 合计 ¥1200.00"),
        `全年预览计算不正确：${previewText}`,
      );
      ctx.note("全年预览：每月 ¥100.00 × 12 = ¥1200.00");
    } else {
      ctx.note("当前为单月生成，跳过全年预览断言");
    }
    await ctx.screenshot("room-fee-preview");

    await amount.input("0");
    await tapTestId(page, "room-fee-submit");
    const zeroError = await byClass(page, "app-notice--error");
    const zeroText = zeroError ? (await elementText(zeroError)).trim() : "";
    ctx.assert(
      zeroText.includes("必须大于 0"),
      `零金额没有提示必须大于 0：${zeroText}`,
    );

    await amount.input("0.001");
    await tapTestId(page, "room-fee-submit");
    const formatError = await byClass(page, "app-notice--error");
    const formatText = formatError
      ? (await elementText(formatError)).trim()
      : "";
    ctx.assert(
      formatText.includes("格式不正确"),
      `三位小数没有提示金额格式不正确：${formatText}`,
    );
    ctx.note("金额格式校验：0 → 必须大于 0；0.001 → 格式不正确");

    const cancel = await byTestId(page, "room-fee-operation-cancel");
    if (cancel) {
      await tapTestId(page, "room-fee-operation-cancel");
      await ctx
        .waitFor(
          async () => !(await byTestId(page, "room-fee-operation")),
          { timeout: 8_000, label: "关闭物业费表单" },
        )
        .catch(() => {});
    }
  },
};
