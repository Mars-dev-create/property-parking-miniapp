import { describe, expect, it } from "vitest";

import chatRoomPage from "@/pages/chat/room/index.vue?raw";
import reportsPage from "@/pages/chat/reports/index.vue?raw";
import groupsPage from "@/pages/profile/groups/index.vue?raw";
import pagesJson from "@/pages.json?raw";

describe("群组页群聊入口", () => {
  it("加入的群组点行进入聊天，齿轮仍打开成员面板", () => {
    expect(groupsPage).toMatch(
      /data-testid="joined-group-row"[\s\S]{0,400}@click="openChat\(membership\.group_id, groupDisplayName\(membership\)\)"/,
    );
    expect(groupsPage).toMatch(
      /data-testid="joined-group-membership"[\s\S]{0,300}@click\.stop="openMembership\(membership\)"/,
    );
    expect(groupsPage).toContain("function openChat");
    expect(groupsPage).toContain("/pages/chat/room/index?group_id=");
  });

  it("管理的群组点行进入聊天，齿轮调用现有 openEditor", () => {
    expect(groupsPage).toMatch(
      /data-testid="managed-group-row"[\s\S]{0,400}@click="openChat\(group\.group_id, group\.name\)"/,
    );
    expect(groupsPage).toMatch(
      /data-testid="managed-group-editor"[\s\S]{0,300}@click\.stop="openEditor\(group\)"/,
    );
  });

  it("群聊未读与最后消息摘要来自 conversations，加载失败不影响群组页", () => {
    expect(groupsPage).toContain("useChatStore");
    expect(groupsPage).toContain("conversationPreview");
    expect(groupsPage).toContain("conversationUnread");
    expect(groupsPage).toContain("group-chat-preview");
    expect(groupsPage).toContain("group-chat-unread");
    expect(groupsPage).toMatch(
      /status\.value = "ready";[\s\S]{0,180}void chatStore\.loadConversations\(\)/,
    );
    // 未读加载不能阻塞群组页主流程
    expect(groupsPage).not.toContain("await chatStore.loadConversations()");
  });

  it("群组配置面板提供举报处理入口", () => {
    expect(groupsPage).toContain('data-testid="group-reports-entry"');
    expect(groupsPage).toMatch(
      /v-if="canManage && editingGroup\.can_manage"[\s\S]{0,300}data-testid="group-reports-entry"/,
    );
    expect(groupsPage).toContain("function openReports");
    expect(groupsPage).toContain("/pages/chat/reports/index?group_id=");
  });
});

describe("聊天页结构", () => {
  it("覆盖加载、错误、无权限、只读和空消息状态", () => {
    expect(chatRoomPage).toContain('data-testid="chat-loading"');
    expect(chatRoomPage).toContain('data-testid="chat-error"');
    expect(chatRoomPage).toContain('data-testid="chat-no-permission"');
    expect(chatRoomPage).toContain('data-testid="chat-readonly"');
    expect(chatRoomPage).toContain("还没有消息");
    expect(chatRoomPage).toContain("AppStatePanel");
    expect(chatRoomPage).toContain("AppButton");
    expect(chatRoomPage).toContain("AppIcon");
  });

  it("支持历史消息、重连、图片、复制与举报", () => {
    expect(chatRoomPage).toContain('data-testid="chat-load-older"');
    expect(chatRoomPage).toContain('data-testid="chat-offline-banner"');
    expect(chatRoomPage).toContain('data-testid="chat-reconnect"');
    expect(chatRoomPage).toContain("chooseSingleImage");
    expect(chatRoomPage).toContain("sendImage");
    expect(chatRoomPage).toContain("previewImage");
    expect(chatRoomPage).toContain("openMessageActions");
    expect(chatRoomPage).toContain("举报");
    expect(chatRoomPage).toContain("复制");
    expect(chatRoomPage).toContain('data-testid="chat-retry"');
  });

  it("聊天页在 pages/chat 分包中注册", () => {
    expect(pagesJson).toContain('"root": "pages/chat"');
    expect(pagesJson).toContain('"path": "room/index"');
    expect(pagesJson).toContain('"path": "reports/index"');
  });

  it("聊天页区分审核中与未通过审核，并禁用待审图片预览", () => {
    expect(chatRoomPage).toContain("审核中");
    expect(chatRoomPage).toContain("未通过审核");
    expect(chatRoomPage).toContain('data-testid="chat-image-pending"');
    expect(chatRoomPage).toContain('data-testid="chat-image-rejected"');
    expect(chatRoomPage).toMatch(
      /if \(message\.moderation_status !== "approved"\) return;/,
    );
  });
});

describe("举报处理页结构", () => {
  it("覆盖加载、空、错误、无权限与列表操作", () => {
    expect(reportsPage).toContain("loadReports");
    expect(reportsPage).toContain("resolveReport");
    expect(reportsPage).toContain('data-testid="report-row"');
    expect(reportsPage).toContain('data-testid="report-hide"');
    expect(reportsPage).toContain('data-testid="report-dismiss"');
    expect(reportsPage).toContain("隐藏消息");
    expect(reportsPage).toContain("忽略");
    expect(reportsPage).toContain("没有待处理的举报");
    expect(reportsPage).toContain("无法处理该群组举报");
    expect(reportsPage).toContain("举报列表加载失败");
  });
});
