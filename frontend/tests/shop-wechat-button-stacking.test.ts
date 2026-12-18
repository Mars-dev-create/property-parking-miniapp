import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

function read(rel: string): string {
  return readFileSync(resolve(root, rel), "utf8");
}

describe("微信原生 button 叠字防护", () => {
  it("登记页关闭控件不用原生 button / AppIconButton", () => {
    const vue = read("src/pages/building/components/RoomRegisterPageShell.vue");
    const nav = vue.slice(vue.indexOf("page-nav-header"), vue.indexOf("<AppPage"));
    expect(nav).not.toMatch(/<AppIconButton/);
    expect(nav).not.toMatch(/<button/);
    // 返回键抽成公共组件后，非原生 button 的约束落在组件自己身上
    expect(nav).toMatch(/page-nav-header__back/);
    expect(nav).toMatch(/<PageBackButton/);
    const back = read("src/components/base/PageBackButton.vue");
    expect(back).not.toMatch(/<button/);
    expect(back).not.toMatch(/<AppIconButton/);
    expect(back).toMatch(/<view[\s\S]*?role="button"/);
  });

  it("商铺绑定操作标题行取消不用 AppButton", () => {
    const vue = read("src/pages/shop-extra/components/ShopSubjectsSection.vue");
    const heading = vue.slice(
      vue.indexOf('class="operation-panel__heading"'),
      vue.indexOf("operationMode === 'create'"),
    );
    expect(heading).not.toMatch(/<AppButton/);
    expect(heading).not.toMatch(/<button/);
    expect(heading).toMatch(/shop-subject-operation-cancel/);
    expect(heading).toMatch(/role="button"/);
  });

  it("搜索选择结果和搜索动作不用原生 button", () => {
    const vue = read("src/components/base/AppSearchSelect.vue");
    expect(vue).not.toMatch(/<button/);
    expect(vue).not.toMatch(/<AppButton/);
    expect(vue).toMatch(/role="button"/);
  });

  it("商铺编辑弹层关闭不用原生 button", () => {
    const vue = read("src/pages/shop/index.vue");
    const header = vue.slice(
      vue.indexOf('class="shop-panel__header"'),
      vue.indexOf("shop-panel__loading"),
    );
    expect(header).not.toMatch(/<button/);
    expect(header).not.toMatch(/<AppIconButton/);
    expect(header).toMatch(/shop-panel__close/);
    expect(header).toMatch(/role="button"/);
  });

  it("商铺物业费操作标题行取消不用原生 button", () => {
    const vue = read("src/pages/shop-extra/components/ShopBillingSection.vue");
    const heading = vue.slice(
      vue.indexOf('class="billing-operation__heading"'),
      vue.indexOf("operationMode === 'create'"),
    );
    expect(heading).not.toMatch(/<button/);
    expect(heading).not.toMatch(/<AppButton/);
    expect(heading).toMatch(/billing-operation__close/);
    expect(heading).toMatch(/role="button"/);
  });

  it("户物业费操作标题行取消不用原生 button", () => {
    const vue = read("src/pages/building-extra/components/RoomBillingSection.vue");
    const heading = vue.slice(
      vue.indexOf('class="billing-operation__heading"'),
      vue.indexOf("operationMode === 'create'"),
    );
    expect(heading).not.toMatch(/<button/);
    expect(heading).not.toMatch(/<AppButton/);
    expect(heading).toMatch(/billing-operation__close/);
    expect(heading).toMatch(/role="button"/);
  });

  it("水电操作标题行取消不用原生 button", () => {
    const vue = read("src/components/utilities/RoomUtilitiesSection.vue");
    const heading = vue.slice(
      vue.indexOf('class="utility-operation__heading"'),
      vue.indexOf("operationMode === 'meter-create'"),
    );
    expect(heading).not.toMatch(/<button/);
    expect(heading).not.toMatch(/<AppButton/);
    expect(heading).toMatch(/utility-operation__close/);
    expect(heading).toMatch(/role="button"/);
  });

  it("商铺批量行标题移除不用原生 button", () => {
    const vue = read("src/pages/shop/index.vue");
    const heading = vue.slice(
      vue.indexOf('class="batch-row__heading"'),
      vue.indexOf("shop-batch-row-remove") + 80,
    );
    expect(heading).not.toMatch(/<button/);
    expect(heading).not.toMatch(/<AppButton/);
    expect(heading).toMatch(/batch-row__remove/);
    expect(heading).toMatch(/role="button"/);
  });

  it("小区切换抽屉标题行关闭不用原生 button", () => {
    const vue = read("src/components/base/AppScopeSwitcher.vue");
    const header = vue.slice(
      vue.indexOf('class="scope-drawer__header"'),
      vue.indexOf("scope-search"),
    );
    expect(header).not.toMatch(/<button/);
    expect(header).not.toMatch(/<AppIconButton/);
    expect(header).toMatch(/scope-drawer__close/);
    expect(header).toMatch(/role="button"/);
  });

  it("楼栋小区弹层标题行关闭不用原生 button", () => {
    const vue = read("src/pages/community-extra/editor/index.vue");
    const headingStart = vue.indexOf('class="community-panel__heading"');
    const heading = vue.slice(headingStart, vue.indexOf("</view>", headingStart));
    expect(heading).not.toMatch(/<button/);
    expect(heading).not.toMatch(/<AppIconButton/);
    expect(heading).not.toMatch(/community-panel__close/);
  });

  it("角色编辑弹层标题行关闭不用原生 button", () => {
    const vue = read("src/components/profile/RoleTemplatesPanel.vue");
    const header = vue.slice(
      vue.indexOf('class="role-editor__header"'),
      vue.indexOf("role-editor__form"),
    );
    expect(header).not.toMatch(/<button/);
    expect(header).not.toMatch(/<AppIconButton/);
    expect(header).toMatch(/role-editor__close/);
    expect(header).toMatch(/role="button"/);
  });

  it("统计导出菜单标题行关闭不用原生 button", () => {
    const vue = read("src/pages/statistics/index.vue");
    const header = vue.slice(
      vue.indexOf("export-menu__header"),
      vue.indexOf("export-menu__list"),
    );
    expect(header).not.toMatch(/<button/);
    expect(header).not.toMatch(/<AppIconButton/);
    expect(header).toMatch(/export-menu__close/);
    expect(header).toMatch(/role="button"/);
  });

  it("楼栋新建页关闭控件不用原生 button / AppIconButton", () => {
    const vue = read("src/pages/building-extra/create/index.vue");
    const nav = vue.slice(vue.indexOf("page-nav-header"), vue.indexOf("<AppPage"));
    expect(nav).not.toMatch(/<AppIconButton/);
    expect(nav).not.toMatch(/<button/);
    expect(nav).toMatch(/role="button"/);
    expect(nav).toMatch(/page-nav-header__back/);
  });
});
