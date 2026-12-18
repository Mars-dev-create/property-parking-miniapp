import {
  allByClass,
  byClass,
  byTestId,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

async function closeEditor(ctx) {
  const page = await ctx.currentPage();
  const close = await byClass(page, "group-create-sheet__close");
  if (close) {
    await close.tap();
    await ctx.sleep(400);
  }
}

export default {
  id: "invite-code",
  title: "邀请码未生成/已生成时的按钮文案",
  async run(ctx) {
    const page = await ctx.reLaunch("/pages/profile/groups/index");
    await waitForSettled(page).catch(() => {});
    if (await byTestId(page, "app-state-error")) {
      ctx.assert(false, "我的群组页面加载失败");
    }

    const rows = await allByClass(page, "group-row");
    const ownerManage = await byTestId(page, "owner-group-manage");
    if (!rows.length && !ownerManage) {
      ctx.skip("当前小区没有可管理的群组");
    }

    if (ownerManage) {
      await ownerManage.tap();
      await ctx
        .waitFor(() => byTestId(page, "group-editor"), {
          timeout: 8_000,
          label: "负责人组配置弹层",
        })
        .catch(() => null);
      const invite = await byTestId(page, "group-editor-invite");
      if (invite) {
        const codeElement = await byClass(page, "group-invite-card__code");
        const actionElement = await byClass(page, "group-invite-card__action");
        ctx.assert(codeElement, "群组配置里缺少邀请码文本");
        ctx.assert(actionElement, "群组配置里缺少邀请码操作按钮");
        const code = (await elementText(codeElement)).trim();
        const action = (await elementText(actionElement)).trim();
        const hasCode = code !== "未生成";
        const expected = hasCode ? "重新生成" : "生成邀请码";
        ctx.assert(
          action === expected,
          `邀请码状态「${code}」与按钮文案「${action}」不匹配，期望「${expected}」`,
        );
        const revoke = await allByClass(
          page,
          "group-invite-card__action--muted",
        );
        ctx.assert(
          Boolean(revoke.length) === hasCode,
          `邀请码状态「${code}」与「停用」按钮显示不一致`,
        );
        ctx.note(`负责人组邀请码：${hasCode ? "已生成" : "未生成"} → ${action}`);
        await ctx.screenshot("group-invite-wording");
        await closeEditor(ctx);
        return;
      }
      await closeEditor(ctx);
    }

    for (let index = 0; index < Math.min(rows.length, 5); index += 1) {
      await rows[index].tap();
      const editor = await ctx
        .waitFor(() => byTestId(page, "group-editor"), {
          timeout: 5_000,
          label: "群组配置弹层",
        })
        .catch(() => null);
      if (!editor) continue;

      const invite = await byTestId(page, "group-editor-invite");
      if (!invite) {
        await closeEditor(ctx);
        continue;
      }

      const codeElement = await byClass(page, "group-invite-card__code");
      const actionElement = await byClass(page, "group-invite-card__action");
      ctx.assert(codeElement, "群组配置里缺少邀请码文本");
      ctx.assert(actionElement, "群组配置里缺少邀请码操作按钮");

      const code = (await elementText(codeElement)).trim();
      const action = (await elementText(actionElement)).trim();
      const hasCode = code !== "未生成";
      const expected = hasCode ? "重新生成" : "生成邀请码";
      ctx.assert(
        action === expected,
        `邀请码状态「${code}」与按钮文案「${action}」不匹配，期望「${expected}」`,
      );

      const revoke = await allByClass(
        page,
        "group-invite-card__action--muted",
      );
      ctx.assert(
        Boolean(revoke.length) === hasCode,
        `邀请码状态「${code}」与「停用」按钮显示不一致`,
      );

      ctx.note(`邀请码状态：${hasCode ? "已生成" : "未生成"} → ${action}`);
      await ctx.screenshot("group-invite-wording");
      await closeEditor(ctx);
      return;
    }

    ctx.skip("当前账号没有可管理邀请码的群组");
  },
};
