import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const page = readFileSync(`${ROOT}src/pages/chat/room/index.vue`, "utf8");
const service = readFileSync(`${ROOT}src/services/chat.ts`, "utf8");

describe("群设置：群内昵称与群备注", () => {
  it("头部有群设置入口", () => {
    expect(page).toContain('data-testid="chat-settings-entry"');
    expect(page).toContain("openGroupSettings");
    expect(page).toContain("群设置");
  });

  it("弹层含昵称与备注两个输入", () => {
    expect(page).toContain('data-testid="chat-settings-sheet"');
    expect(page).toContain('test-id="chat-settings-nickname"');
    expect(page).toContain('test-id="chat-settings-remark"');
    expect(page).toContain('data-testid="chat-settings-save"');
  });

  it("两个字段都限制 40 字，与后端一致", () => {
    const start = page.indexOf("async function saveGroupSettings");
    const body = page.slice(start, start + 2200);
    expect(body).toContain("昵称最多 40 个字");
    expect(body).toContain("备注最多 40 个字");
    expect(page).toMatch(/test-id="chat-settings-nickname"[\s\S]{0,200}:maxlength="40"/);
    expect(page).toMatch(/test-id="chat-settings-remark"[\s\S]{0,200}:maxlength="40"/);
  });

  it("打开时用服务端当前值预填", () => {
    const start = page.indexOf("function openGroupSettings");
    const body = page.slice(start, start + 400);
    expect(body).toContain("roomMeta.value?.my_nickname");
    expect(body).toContain("roomMeta.value?.my_remark");
  });

  it("只提交变化的字段，没变就不发请求", () => {
    const start = page.indexOf("async function saveGroupSettings");
    const body = page.slice(start, start + 2200);
    expect(body).toContain("const patch: UpdateMyMembershipInput = {}");
    expect(body).toContain("if (nickname !== (roomMeta.value?.my_nickname ?? \"\"))");
    expect(body).toContain("if (remark !== (roomMeta.value?.my_remark ?? \"\"))");
    expect(body).toContain("Object.keys(patch).length === 0");
  });

  it("清空时显式传 null", () => {
    const start = page.indexOf("async function saveGroupSettings");
    const body = page.slice(start, start + 2200);
    expect(body).toContain("patch.nickname = nickname || null");
    expect(body).toContain("patch.remark = remark || null");
  });

  it("保存成功后刷新消息，让历史消息同步显示群昵称", () => {
    const start = page.indexOf("async function saveGroupSettings");
    const body = page.slice(start, start + 2400);
    expect(body).toContain("updateMyGroupMembership(groupId.value, patch)");
    expect(body).toContain("reload()");
    expect(body).toContain("settingsError.value =");
  });

  it("群标题优先显示我给的备注", () => {
    expect(page).toContain("const displayGroupName");
    const start = page.indexOf("const displayGroupName");
    const body = page.slice(start, start + 260);
    expect(body).toContain("roomMeta.value?.my_remark");
    // 备注变化后要同步原生标题
    expect(page).toContain("watch(displayGroupName");
    expect(page).toContain("setNavigationBarTitle");
  });

  it("只读群组也能改，不受 canSend 限制", () => {
    const idx = page.indexOf('data-testid="chat-settings-entry"');
    const zone = page.slice(Math.max(0, idx - 300), idx);
    expect(zone).not.toContain("canSend");
  });

  it("不再写全局个人资料", () => {
    // 群昵称落 group_members，与 UserProfile 无关
    expect(page).not.toContain("services/profile");
    expect(page).not.toContain("updateProfile(");
    expect(page).not.toContain("getProfile(");
  });
});

describe("chat service 契约", () => {
  it("群信息带我的昵称与备注", () => {
    const start = service.indexOf("export type ChatGroupData");
    const body = service.slice(start, start + 520);
    expect(body).toContain("my_nickname");
    expect(body).toContain("my_remark");
  });

  it("提供 updateMyGroupMembership 并指向成员自身路径", () => {
    expect(service).toContain("export async function updateMyGroupMembership");
    expect(service).toContain("/groups/${encodeURIComponent(groupId)}/members/me");
    expect(service).toContain('method: "PATCH"');
  });

  it("请求体支持只传一个字段", () => {
    const start = service.indexOf("export type UpdateMyMembershipInput");
    const body = service.slice(start, start + 260);
    expect(body).toMatch(/nickname\?: string \| null/);
    expect(body).toMatch(/remark\?: string \| null/);
  });
});

describe("我的群组列表：备注优先", () => {
  const groupsPage = readFileSync(
    `${ROOT}src/pages/profile/groups/index.vue`,
    "utf8",
  );

  it("列表标题显示备注而不是群名", () => {
    expect(groupsPage).toContain("function groupDisplayName");
    const start = groupsPage.indexOf("function groupDisplayName");
    const body = groupsPage.slice(start, start + 340);
    expect(body).toContain("my_remark");
    expect(body).toContain("membership.group_name");
    // 备注为空才回落到群名
    expect(body).toContain("remark || membership.group_name");
  });

  it("标题与进群参数都用同一个显示名", () => {
    expect(groupsPage).toContain("{{ groupDisplayName(membership) }}");
    expect(groupsPage).toContain("openChat(membership.group_id, groupDisplayName(membership))");
  });

  it("资料 service 类型带备注字段", () => {
    const profileService = readFileSync(`${ROOT}src/services/profile.ts`, "utf8");
    const start = profileService.indexOf("export type ProfileGroupMembershipData");
    const body = profileService.slice(start, start + 900);
    expect(body).toContain("my_remark");
    expect(body).toContain("my_nickname");
  });
});
