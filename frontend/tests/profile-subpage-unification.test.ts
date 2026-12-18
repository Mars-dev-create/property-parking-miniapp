import { describe, expect, it } from "vitest";

import settingsPage from "@/pages/profile/settings/index.vue?raw";
import accountPage from "@/pages/profile/account/index.vue?raw";
import profilePage from "@/pages/profile/index.vue?raw";
import groupRow from "@/components/base/AppGroupRow.vue?raw";
import groupSection from "@/components/base/AppGroupSection.vue?raw";

describe("「我的」子页统一（公共段/行组件）", () => {
  it("公共组件提供固定列宽的行与段容器", () => {
    expect(groupRow).toContain("group-row__icon");
    expect(groupRow).toContain("group-row__title");
    expect(groupRow).toContain("group-row__sub");
    expect(groupRow).toContain("group-row__value");
    expect(groupRow).toContain('name="trailing"');
    // 纯展示行不该挂 button 语义
    expect(groupRow).toMatch(/role="interactive \? 'button' : 'none'"/);
    expect(groupSection).toContain("group-section__title");
    expect(groupSection).toContain("group-section__hint");
  });

  it("系统设置改用公共组件，并且保留全部既有入口与开关", () => {
    expect(settingsPage).toContain("AppGroupSection");
    expect(settingsPage).toContain("AppGroupRow");
    for (const testId of [
      "room-mark-catalog",
      "in-app-notifications",
      "wechat-notifications",
      "clear-local-cache",
      "save-settings",
    ]) {
      expect(settingsPage).toContain(testId);
    }
    expect(settingsPage).not.toContain("compact-mode");
    expect(settingsPage).not.toContain("紧凑模式");
    // 标签颜色常显，不写死数量
    expect(settingsPage).toContain('data-testid="room-mark-catalog"');
    expect(settingsPage).toMatch(/v-for="code in ROOM_MARK_CODES"/);
    expect(settingsPage).not.toContain("6 种标签颜色");
  });
});

describe("个人资料页的反馈与头像流程", () => {
  it("选好图直接上传，不再有第二次「上传 Logo」确认", () => {
    expect(accountPage).toMatch(/selectedImage\.value = image;[\s\S]{0,120}await submitAvatar\(\);/);
    expect(accountPage).not.toContain("upload-profile-avatar");
    expect(accountPage).not.toContain("avatar-upload");
  });

  it("保存成功走 toast，失败走弹窗，页面顶部不再挂 inline 提示", () => {
    expect(accountPage).toMatch(/uni\.showToast\(\{ title: "个人资料已保存"/);
    expect(accountPage).toMatch(/showOperationError\(errorText\(error, "个人资料保存失败/);
    expect(accountPage).not.toContain("account-notice");
  });

  it("身份卡不再带小字说明", () => {
    expect(accountPage).not.toContain("account-identity__hint");
    expect(accountPage).not.toContain("点头像或右侧按钮更换");
  });

  it("上传失败要撤掉本地预览，不能让用户以为已经换好了", () => {
    expect(accountPage).toMatch(
      /catch \(error\) \{[\s\S]{0,160}selectedImage\.value = null;[\s\S]{0,160}showOperationError\(errorText\(error, "Logo 上传失败/,
    );
  });

  it("身份卡名称与职位分成两行：容器必须是纵向 flex", () => {
    expect(accountPage).toMatch(
      /\.account-identity__copy \{[\s\S]{0,200}flex-direction: column;/,
    );
  });
});

describe("小区切换入口的返回行为", () => {
  it("从「我的」进入选择小区要保留页面栈，原生导航栏才会显示返回箭头", () => {
    expect(profilePage).toMatch(
      /function openScopeSelector\(\) \{[\s\S]{0,400}uni\.navigateTo\(\{ url: "\/pages\/onboarding\/scopes\/index" \}\)/,
    );
    expect(profilePage).not.toMatch(
      /function openScopeSelector\(\) \{[\s\S]{0,200}uni\.reLaunch/,
    );
  });
});
